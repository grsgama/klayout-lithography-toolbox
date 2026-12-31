import pya
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import traceback

# Import register_library to register libraries
import register_library

layout = pya.Layout()
top = layout.create_cell("top")


def check_cell(cell):
    """Raises RuntimeError if the PCell reported an error, or if it produced no
    geometry or shapes that overlap on the same layer (double exposure)."""
    if cell is None:
        raise RuntimeError("create_cell returned None")

    # KLayout does not propagate exceptions from produce_impl: it writes the
    # message as a text on the layout's error layer instead.
    errors = []
    it = cell.begin_shapes_rec(layout.error_layer())
    while not it.at_end():
        shape = it.shape()
        errors.append(shape.text_string if shape.is_text() else str(shape))
        it.next()
    if errors:
        raise RuntimeError("PCell error: " + "; ".join(errors))

    # layer_indexes() does not include the error and guiding shape layers
    if all(pya.Region(cell.begin_shapes_rec(li)).area() == 0 for li in layout.layer_indexes()):
        raise RuntimeError("PCell produced no geometry")

    for li in layout.layer_indexes():
        region = pya.Region(cell.begin_shapes_rec(li))
        region.merged_semantics = False
        overlap = sum(p.area() for p in region.each()) - region.merged().area()
        if overlap > 0:
            area = overlap * layout.dbu**2
            raise RuntimeError(f"Overlapping shapes on layer {layout.get_info(li)}: {area:.6f} um2")


libs = ["NIST_LithoToolbox", "NIST_MEMS_NEMS"]
failed = 0
passed = 0

for lib_name in libs:
    lib = pya.Library.library_by_name(lib_name)
    if lib is None:
        print(f"Library {lib_name} not found!")
        failed += 1
        continue
    
    print(f"\nTesting library: {lib_name}")
    pcell_names = lib.layout().pcell_names()
    for name in pcell_names:
        print(f"Instantiating PCell: {name} ... ", end="")
        sys.stdout.flush()
        try:
            # Get the pcell declaration from library
            pcell_decl = lib.layout().pcell_declaration(name)
            # Create a dictionary of default parameter values
            params_dict = {}
            for p in pcell_decl.get_parameters():
                params_dict[p.name] = p.default
            
            # Instantiate PCell using create_cell
            pcell_cell = layout.create_cell(name, lib_name, params_dict)
            check_cell(pcell_cell)
            pcell_cell_index = pcell_cell.cell_index()
            
            # Insert instance into top cell
            trans = pya.Trans(0, 0)
            top.insert(pya.CellInstArray(pcell_cell_index, trans))
            
            # Check that the generated geometry can be flattened
            pcell_cell.flatten(True)
            
            print("PASSED")
            passed += 1
        except Exception:
            print("FAILED")
            traceback.print_exc()
            failed += 1

print("\nTesting array targets")
for name in ["Rectangular_Array", "Hexagonal_Array", "Polar_Array"]:
    # (library, cell, cell parameters, expected error)
    for lib_name, cell_name, cell_params, error in [
        ("NIST_LithoToolbox", "Ring_Disk", "", None),
        ("NIST_LithoToolbox", "Ring_Disk", "r_outer=3.5; r_inner=2", None),
        ("NIST_MEMS_NEMS", "Gear", "", None),
        ("NIST_LithoToolbox", "missing", "", "not found"),
        ("missing", "Ring_Disk", "", "not found"),
        ("NIST_LithoToolbox", "Ring_Disk", "radius=3", "Unknown parameter"),
        ("NIST_LithoToolbox", "Ring_Disk", "r_outer=3,5", "Invalid value"),
        ("NIST_LithoToolbox", "", "r_outer=3", "no cell to array"),
    ]:
        print(f"{name} of {lib_name}.{cell_name}({cell_params}) ... ", end="")
        try:
            params = {"cell_name": cell_name, "lib_name": lib_name, "cell_params": cell_params}
            # Spacing larger than the target, whose copies must not overlap
            if name == "Polar_Array":
                params.update({"radius_start": 100.0, "radius_end": 200.0, "radius_inc": 100.0, "angle_inc": 90.0})
            else:
                params.update({"dx": 100.0})
                if name == "Rectangular_Array":
                    params.update({"dy": 100.0})
            cell = layout.create_cell(name, "NIST_LithoToolbox", params)
            message = ""
            try:
                check_cell(cell)
            except RuntimeError as e:
                message = str(e)
            if error is None:
                if message:
                    raise RuntimeError(message)
                # The simple shape is drawn directly, a target is instantiated
                if cell.child_instances() == 0:
                    raise RuntimeError("target cell was not used")
            elif error not in message:
                raise RuntimeError(f"expected error '{error}', got '{message}'")
            print("PASSED")
            passed += 1
        except Exception:
            print("FAILED")
            traceback.print_exc()
            failed += 1

print("Hexagonal_Array has the chosen distance between rows ... ", end="")
wrong = []
for target in ({"cell_name": "Ring_Disk"}, {"fallback_shape": "Circle"}):
    for given, row in (({}, 17.321), ({"regular": True}, 8.660)):
        cell = layout.create_cell("Hexagonal_Array", "NIST_LithoToolbox", {"nx": 3, "ny": 3, **target, **given})
        boxes = [i.dbbox() for i in cell.each_inst()] or [s.dbbox() for s in cell.each_shape(layout.layer(1, 0))]
        centers = [(b.center().x, b.center().y) for b in boxes]
        middle = min(centers, key=lambda c: abs(c[0] - 15) + abs(c[1] - row))  # of the second row
        near = sorted(((c[0] - middle[0]) ** 2 + (c[1] - middle[1]) ** 2) ** 0.5 for c in centers)[1:7]
        rows = sorted({round(c[1], 2) for c in centers})
        if len(centers) != 9 or abs(rows[1] - rows[0] - row) > 0.011 or (max(near) - 10 < 0.002) != bool(given):
            wrong.append((target, given, rows, near))
if wrong:
    print(f"FAILED ({wrong})")
    failed += 1
else:
    print("PASSED")
    passed += 1

print("Coupled levers have the metal dots at their centers, and keep the space ... ", end="")
wrong = []


def coupled(name, **given):
    """Front and metal layers."""
    values = {"numElements": 3, "diameter": 1.0, "space": 6.0, "lengthSide": 23.0}
    cell = layout.create_cell(name, "NIST_MEMS_NEMS", {**values, **given})
    return [pya.Region(cell.begin_shapes_rec(layout.layer(n, 0))).merged() for n in (1, 3)]


for name, pieces in (("MARA", 4), ("MATA", 4), ("MATALW", 4), ("MAR2", 6), ("MAT2", 6), ("MAR3", 6), ("MAT3", 6), ("MARC", 4)):
    for given in ({}, {"W1a": 8.0, "W1b": 4.0, "W2a": 8.0, "W2b": 4.0}, {"L1": 47.0, "W1a": 7.0, "W1b": 4.0, "L2": 53.0, "W2a": 6.0, "W2b": 3.0}):
        front, metal = coupled(name, **given)
        if front.count() != pieces:
            wrong.append((name, given, f"{front.count()} pieces"))
        y = metal.bbox().center().y
        levers = []
        for height in (y - 15000, y + 15000):  # out of the overlap
            line = pya.Region(pya.Box(front.bbox().left, height, front.bbox().right, height + 2))
            levers += [p.bbox().center().x for p in (front & line).merged().each()]
        if any(min(abs(p.bbox().center().x - x) for x in levers) > 2 for p in metal.each()):
            wrong.append((name, given, "dots out of the centers"))
        if name in ("MATA", "MATALW") and "L1" not in given and front.space_check(5990).count() > 0:
            wrong.append((name, given, "space"))
# With the same width at both ends, the levers are those of MARA upside down
rectangles, trapezoids = coupled("MARA")[0], coupled("MATA")[0]
rectangles.transform(pya.Trans(pya.Trans.M0))
rectangles.move(0, trapezoids.bbox().bottom - rectangles.bbox().bottom)
if not (rectangles ^ trapezoids).is_empty():
    wrong.append("MATA is not MARA upside down")
if wrong:
    print(f"FAILED ({wrong})")
    failed += 1
else:
    print("PASSED")
    passed += 1

print("Polar_Array has no coincident copies ... ", end="")
cell = layout.create_cell("Polar_Array", "NIST_LithoToolbox", {"cell_name": "Ring_Disk"})
# Default: 4 radii, 0 to 360 degrees in steps of 30
if cell.child_instances() == 4 * 12:
    print("PASSED")
    passed += 1
else:
    print(f"FAILED: {cell.child_instances()} copies instead of 48")
    failed += 1

print("Polar_Array has a single copy at the center ... ", end="")
cell = layout.create_cell("Polar_Array", "NIST_LithoToolbox", {
    "cell_name": "L_Shape", "radius_start": 0.0, "radius_end": 50.0, "radius_inc": 50.0, "angle_start": 30.0, "angle_end": 390.0})
center = [i.dcplx_trans.angle for i in cell.each_inst() if i.trans.disp == pya.Vector(0, 0)]
# One copy at the start angle, and the 12 copies of the second radius
if len(center) == 1 and abs(center[0] - 30.0) < 1e-6 and cell.child_instances() == 1 + 12:
    print("PASSED")
    passed += 1
else:
    print(f"FAILED: angles at the center {center}, {cell.child_instances()} copies in total")
    failed += 1

print("directionalCoupler4 trench between the waveguides is continuous ... ", end="")
cell = layout.create_cell("directionalCoupler4", "NIST_LithoToolbox", {"layer": pya.LayerInfo(1, 0)})
trench = pya.Region(cell.begin_shapes_rec(layout.layer(1, 0)))
# Default: gap of 0.2 um, coupling length of 20 um; the joints are at x = +-10 um
missing = pya.Region(pya.DBox(-10.1, -0.1, 10.1, 0.1).to_itype(layout.dbu)) - trench
if missing.is_empty():
    print("PASSED")
    passed += 1
else:
    print(f"FAILED: {missing.count()} interruption(s)")
    failed += 1

for name in ["Grating_Coupler", "Grating_Coupler_With_Waveguide"]:
    print(f"{name} explains incompatible parameters ... ", end="")
    # The default indices and wavelength allow periods from 0.3614 to 1.0992 um
    message = ""
    try:
        check_cell(layout.create_cell(name, "NIST_LithoToolbox", {"grating_period": 2.0}))
    except RuntimeError as e:
        message = str(e)
    if "Incompatible" in message and "at most 1.0992 um" in message:
        print("PASSED")
        passed += 1
    else:
        print(f"FAILED: got '{message}'")
        failed += 1

for name in ["Grating_Coupler", "Grating_Coupler_With_Waveguide"]:
    print(f"{name} has the requested period ... ", end="")
    cell = layout.create_cell(name, "NIST_LithoToolbox", {"grating_period": 0.8, "layer": pya.LayerInfo(1, 0)})
    # Teeth along the axis
    axis = pya.Region(pya.Box(0, -1, 1000000, 1))
    teeth = pya.Region(cell.begin_shapes_rec(layout.layer(1, 0))).merged() & axis
    left = sorted(p.bbox().left * layout.dbu for p in teeth.each())
    steps = [b - a for a, b in zip(left, left[1:])]
    if len(left) == 25 and all(abs(step - 0.8) < 0.0025 for step in steps):
        print("PASSED")
        passed += 1
    else:
        print(f"FAILED: {len(left)} teeth, steps from {min(steps):.3f} to {max(steps):.3f} um")
        failed += 1

print("Grating_Coupler_With_Waveguide has a single waveguide ... ", end="")
cell = layout.create_cell("Grating_Coupler_With_Waveguide", "NIST_LithoToolbox", {"wg_layer": pya.LayerInfo(2, 0)})
n_shapes = pya.Region(cell.begin_shapes_rec(layout.layer(2, 0))).count()
if n_shapes == 1:
    print("PASSED")
    passed += 1
else:
    print(f"FAILED: {n_shapes} shapes")
    failed += 1

print("Labels are visible and apart from each other ... ", end="")
problems = []
# Label of layer 2, cut out of the filled area at (-51, 140) um
cell = layout.create_cell("alignVernLb1", "NIST_LithoToolbox", {"layer2": pya.LayerInfo(2, 0)})
window = pya.Region(pya.DBox(-51.0, 140.0, -27.0, 168.0).to_itype(layout.dbu))
if (window - pya.Region(cell.begin_shapes_rec(layout.layer(2, 0)))).is_empty():
    problems.append("alignVernLb1: label of layer 2 is not visible")
# One pattern at a time, to measure its label: it must leave a gap to the next one
for style, w in [(style, w) for style in ("LSA", "RSA") for w in (0.1, 0.4, 0.9)]:
    cell = layout.create_cell("resoPatternLSA", "NIST_LithoToolbox",
                              {"style": style, "start_w": w, "end_w": w, "layer": pya.LayerInfo(1, 0)})
    # Default height of 20 um, 5 lines and space of 2 um
    y, pitch = (30.0, 22.0) if style == "LSA" else (50.0, 10.0 * w + 2.0)
    label = pya.Region(cell.begin_shapes_rec(layout.layer(1, 0))) & pya.Region(pya.DBox(0.0, y, 1000.0, 1000.0).to_itype(layout.dbu))
    right = label.bbox().right * layout.dbu
    if label.is_empty() or right > 0.71 * pitch:
        problems.append(f"resoPatternLSA {style}: label of {w} um is {right:.2f} um wide, but the pitch is {pitch:g} um")
if not problems:
    print("PASSED")
    passed += 1
else:
    print("FAILED: " + "; ".join(problems))
    failed += 1

print("Grating_Coupler_With_Waveguide has vertical waveguide ends ... ", end="")
problems = []
for wg_inv in [False, True]:
    cell = layout.create_cell("Grating_Coupler_With_Waveguide", "NIST_LithoToolbox", {"wg_inv": wg_inv, "wg_layer": pya.LayerInfo(2, 0)})
    box = pya.Region(cell.begin_shapes_rec(layout.layer(2, 0))).bbox().to_dtype(layout.dbu)
    # Default length of 50 um: a tilted end would exceed it
    if abs(box.left + 50.0) > 1e-6 or abs(box.right) > 1e-6:
        problems.append(f"from {box.left:.3f} to {box.right:.3f} um with wg_inv = {wg_inv}")
if not problems:
    print("PASSED")
    passed += 1
else:
    print("FAILED: " + "; ".join(problems))
    failed += 1

print(f"\nVerification finished: {passed} passed, {failed} failed.")
if failed > 0:
    sys.exit(1)
else:
    sys.exit(0)
