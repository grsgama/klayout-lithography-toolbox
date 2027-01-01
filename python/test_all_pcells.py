import pya
import sys
import os
import random
import tempfile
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
    for given, row in (({"regular": False}, 17.321), ({}, 8.660), ({"regular": True}, 8.660)):
        cell = layout.create_cell("Hexagonal_Array", "NIST_LithoToolbox", {"nx": 3, "ny": 3, **target, **given})
        boxes = [i.dbbox() for i in cell.each_inst()] or [s.dbbox() for s in cell.each_shape(layout.layer(1, 0))]
        centers = [(b.center().x, b.center().y) for b in boxes]
        middle = min(centers, key=lambda c: abs(c[0] - 15) + abs(c[1] - row))  # of the second row
        near = sorted(((c[0] - middle[0]) ** 2 + (c[1] - middle[1]) ** 2) ** 0.5 for c in centers)[1:7]
        rows = sorted({round(c[1], 2) for c in centers})
        if len(centers) != 9 or abs(rows[1] - rows[0] - row) > 0.011 or (max(near) - 10 < 0.002) != given.get("regular", True):
            wrong.append((target, given, rows, near))
if wrong:
    print(f"FAILED ({wrong})")
    failed += 1
else:
    print("PASSED")
    passed += 1

print("Hexagonal_Array saved with the distant rows keeps them ... ", end="")
wrong = []
with tempfile.TemporaryDirectory() as folder:
    for suffix in ("gds", "oas"):
        old = pya.Layout()
        top = old.create_cell("TOP")
        top.insert(pya.CellInstArray(old.create_cell("Hexagonal_Array", "NIST_LithoToolbox", {"ny": 3, "regular": False}).cell_index(), pya.Trans()))
        # Without the option in the parameters of the target
        top.insert(pya.CellInstArray(old.create_cell("Rectangular_Array", "NIST_LithoToolbox", {
            "cell_name": "Hexagonal_Array", "cell_params": "ny=3", "nx": 1, "ny": 1}).cell_index(), pya.Trans(100000, 0)))
        old.write(os.path.join(folder, "old." + suffix))
        read = pya.Layout()
        read.read(os.path.join(folder, "old." + suffix))
        for i in read.cell("TOP").each_inst():
            if abs(i.dbbox().height() - 2 * 17.3205 - 1) > 0.01:
                wrong.append((suffix, i.cell.name, i.dbbox().to_s()))
if wrong:
    print(f"FAILED ({wrong})")
    failed += 1
else:
    print("PASSED")
    passed += 1

print("MAR2 and MAT2 have the Back layer around all of the Front layer ... ", end="")
wrong = []
for name in ("MAR2", "MAT2"):
    for given in ({}, {"numElements": 1, "LB": 7.0, "W1a": 12.0, "W2a": 20.0, "W2b": 9.0, "space": 4.4, "lengthSide": 50.0}):
        cell = layout.create_cell(name, "NIST_MEMS_NEMS", given)
        front, back = [pya.Region(cell.begin_shapes_rec(layout.layer(n, 0))).bbox() for n in (1, 2)]
        LB = round(given.get("LB", 50.0) * 1000)
        if abs(front.left - back.left - LB) > 2 or abs(back.right - front.right - LB) > 2:
            wrong.append((name, given, front.to_s(), back.to_s()))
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

print("The PCells of the review of docs/revisao-pcells.md keep their dimensions ... ", end="")
wrong = []


def layers(name, **given):
    library = "NIST_MEMS_NEMS" if name in pya.Library.library_by_name("NIST_MEMS_NEMS").layout().pcell_names() else "NIST_LithoToolbox"
    cell = layout.create_cell(name, library, given)
    return {n: pya.Region(cell.begin_shapes_rec(layout.layer(n, 0))).merged() for n in range(1, 7)}


def cut(region, at, vertical=False):
    """Where a line crosses the region: list of (start, end)."""
    far = 10**7
    line = pya.Box(at - 1, -far, at + 1, far) if vertical else pya.Box(-far, at - 1, far, at + 1)
    boxes = [p.bbox() for p in (region & pya.Region(line)).merged().each()]
    return sorted((b.bottom, b.top) if vertical else (b.left, b.right) for b in boxes)


def gaps(spans):
    return [b[0] - a[1] for a, b in zip(spans, spans[1:])]


def expect(what, found, wanted, tolerance=0):
    if len(found) != len(wanted) or any(abs(a - b) > tolerance for a, b in zip(found, wanted)):
        wrong.append((what, found, wanted))


for w, g, overlap in ((2.0, 2.0, 5.0), (1.0, 3.5, 12.0)):
    comb = layers("Comb_Drive", finger_w=w, finger_g=g, overlap=overlap)[1]
    expect("Comb_Drive pieces", [comb.count()], [2])
    expect("Comb_Drive gaps", gaps(cut(comb, round((20 - overlap / 2) * 1000), True)), [g * 1000] * 19)
    pieces = sorted((p.bbox() for p in comb.each()), key=lambda b: b.left)
    expect("Comb_Drive overlap", [pieces[0].right - pieces[-1].left], [overlap * 1000])
for name in ("linearDriveL1", "linearDriveV1"):
    for g, length2 in ((2.0, 20.0), (3.5, 30.0)):
        drive = layers(name, gap=g, length2=length2)
        above = min(p.bbox().bottom for p in drive[1].each() if p.bbox().bottom > 0)
        below = max(p.bbox().top for p in drive[1].each() if p.bbox().top < 0)
        expect(name, [above - drive[2].bbox().top, drive[2].bbox().bottom - below], [g * 1000] * 2)
for given in ({}, {"width": 4.0}, {"length2": 45.0}, {"length2": 95.0}):
    spring = layers("foldedSpring2D", **given)
    expect("foldedSpring2D", [spring[1].count(), spring[2].count(), (spring[2] - spring[1]).area()], [1, 2, 0])
for w, top, h in ((5.0, 3.0, 1.0), (5.0, 3.0, 0.5), (5.0, 4.5, 1.0), (10.0, 30.0, 2.0), (20.0, 6.0, 2.0)):
    paddle = layers("cantileverHPaddle", width=w, widthTop=top, hollowW=h)[1]
    expect("cantileverHPaddle pieces", [paddle.count()], [1])
    if paddle.width_check(round(min(h, abs(w - top) / 2 + h) * 1000) - 10).count():
        wrong.append(("cantileverHPaddle walls", w, top, h))
for w, top, h in ((5.0, 3.0, 1.0), (10.0, 4.0, 1.0), (4.0, 9.0, 0.5)):
    hollow, solid = (layers(name, width=w, widthTop=top, hollowW=h)[1] for name in ("cantileverHTrap", "cantileverSTrap"))
    if not (hollow - solid).is_empty():
        wrong.append(("cantileverHTrap outline", w, top, h))
    expect("cantileverHTrap walls", [b - a for a, b in cut(hollow, 60000)], [h * 1000] * 2, 8)
for given in ({}, {"length1": 70.0, "length2": 55.0, "width1": 3.0}):
    flexure = layers("flexure2B", **given)[1]
    expect("flexure2B", [(flexure ^ flexure.transformed(pya.Trans(pya.Trans.M0))).sized(-2).area()], [0])
for given in ({}, {"gap": 9.0, "width1": 3.0, "length3": 41.0}):
    beam = layers("dcBeamT2", **given)[1]
    center = beam.bbox().center()
    turned = beam.moved(-center.x, -center.y).transformed(pya.Trans(pya.Trans.R180))
    expect("dcBeamT2", [(turned ^ beam.moved(-center.x, -center.y)).area(), len(cut(beam, center.y))], [0, 3])
for given, lengths in (({}, [50, 60, 70, 80, 90, 100, 110, 120, 130, 140]), ({"variance": 40.0}, [50, 90, 130] + [150] * 7),
                       ({"startL": 150.0, "endL": 50.0}, [150, 140, 130, 120, 110, 100, 90, 80, 70, 60])):
    array = layers("cantileverCustom", **given)[1]
    expect("cantileverCustom", [cut(array, 17500 + 15000 * i, True)[0][1] - 20000 for i in range(10)], [n * 1000 for n in lengths])
for w, separation in ((1.0, 2.0), (0.5, 3.0)):
    line = layers("Spiral_Delay_Line", width=w, separation=separation, resolution=128)[1]
    expect("Spiral_Delay_Line", [line.count(), sum(p.holes() for p in line.each())], [1, 0])
    outside = [span for span in cut(line, 0) if span[0] > 2 * (w + separation) * 1000]
    expect("Spiral_Delay_Line separation", gaps(outside), [separation * 1000] * (len(outside) - 1), 25)
    for sleeve in (3.0, 0.5):
        inverse = layers("Inverse_Spiral_Delay_Line", width=w, separation=separation, sleeveWidth=sleeve, resolution=128)[1]
        expect("Inverse_Spiral_Delay_Line", [(inverse & line).sized(-2).area(), inverse.count()], [0, 2])
for w in (0.5, 1.0, 2.0):
    for separation in (0.5, 2.0, 5.0):
        for resolution in (16, 64, 100):  # 64 by default
            given = {"width": w, "separation": separation, "resolution": resolution}
            line = layers("Spiral_Delay_Line", **given)[1]
            inverse = layers("Inverse_Spiral_Delay_Line", **given)[1]
            holes = [pya.Region(pya.Polygon(list(p.each_point_hole(n)))) for p in inverse.each() for n in range(p.holes())]
            expect("Spiral_Delay_Line holes", [sum(p.holes() for p in line.each())], [0])
            if any(h.sized(-2).is_empty() for h in holes) or any(p.area() < 1000 for p in inverse.each()):
                wrong.append(("Inverse_Spiral_Delay_Line slits", given))
for name in ("foldedSpring2H", "foldedSpring2J"):
    for length2 in (45.0, 80.0, 95.0):
        spring = layers(name, length1=80.0, length2=length2)
        expect(name, [spring[1].count(), spring[2].count(), (spring[2] - spring[1]).area()], [1, 2, 0])
        pads = sorted((p.bbox() for p in spring[2].each()), key=lambda b: b.left)
        expect(name + " legs", [pads[1].bottom - pads[0].bottom], [(80 - length2) * 1000])
# Usable as inserted: pieces, anchors and holes with the default values
for name, pieces, anchors, holes in (("flexure2D", 1, 2, 2), ("cantileverPB3", 1, 3, 0), ("cantileverUCC", 1, 2, 0), ("cantileverUCP", 1, 2, 0),
                                     ("cantileverSCF", 1, 1, 0), ("cantileverHCF", 1, 1, 1), ("straightSpringE", 5, 5, 18), ("circularSpringE", 5, 5, 18),
                                     ("spiralDelayLineFermat", 1, 0, 0), ("spiralDelayLineFermatInv", 2, 0, 4)):
    cell = layout.create_cell(name, "NIST_MEMS_NEMS" if anchors else "NIST_LithoToolbox", {})
    number = (4, 7) if "SpringE" in name else (1, 2)
    body, anchor = (pya.Region(cell.begin_shapes_rec(layout.layer(n, 0))).merged() for n in number)
    found = [body.count(), anchor.count(), sum(p.holes() for p in body.each()), (anchor - body).area(), body.not_interacting(anchor).count() if anchors else 0]
    expect(name + " defaults", found, [pieces, anchors, holes, 0, 0])
if wrong:
    print(f"FAILED ({wrong})")
    failed += 1
else:
    print("PASSED")
    passed += 1

print("As in the NIST examples: barcode, middle beam, alignment marks and bolometer frame ... ", end="")
wrong = []
# ASML barcode: read back from the widths of the bars, from top to bottom
import cnst_extended as ex
if len(ex.CODE_39) != 44 or len(set(ex.CODE_39.values())) != 44 or any(len(v) != 9 or v.count("1") != 3 for v in ex.CODE_39.values()):
    wrong.append("table of Code 39")
for text, bar_w in (("123456", 200.0), ("0789ABCXYZ", 100.0), ("a-b.c $/+%", 200.0)):
    frame = layers("Reticle_Barcode_Frame", barcode_text=text, bar_w=bar_w)[1]
    bars = [p.bbox() for p in frame.merged().each() if p.bbox().left > 66000000 and 5000000 < p.bbox().bottom and p.bbox().top < 55000000]
    bars.sort(key=lambda b: -b.top)
    widths = []
    for n, b in enumerate(bars):
        widths += [b.height()] + ([b.bottom - bars[n + 1].top] if n + 1 < len(bars) else [])
    bits = "".join("1" if w > 1.5 * bar_w * 1000 else "0" for w in widths)
    read = "".join({v: k for k, v in ex.CODE_39.items()}.get(bits[n:n + 9], "?") for n in range(0, len(bits), 10))
    if read != "*" + text.upper() + "*":
        wrong.append(("barcode", text, read))
    both = pya.Box()
    for b in bars:
        both += b
    expect("barcode place", [both.center().x, both.center().y, both.width()], [69000000, 29150000, 5000000])
for text, message in (("A*B", "cannot write *"), ("A_B", "cannot write _"), ("1234567890123", "more than 12"), ("", "the text is empty"), ("AB ", "with a space"), (" AB", "with a space")):
    cell = layout.create_cell("Reticle_Barcode_Frame", "NIST_LithoToolbox", {"barcode_text": text})
    found = [s.text_string for s in cell.shapes(layout.error_layer()).each() if s.is_text()]
    if len(found) != 1 or message not in found[0] or any(p.bbox().bottom > 5000000 and p.bbox().top < 55000000 for p in pya.Region(cell.begin_shapes_rec(layout.layer(1, 0))).each()):
        wrong.append(("barcode refused", text, found))
plain, label = (layers("Reticle_Barcode_Frame", draw_label=draw)[1] for draw in (False, True))
extra = (label - plain).bbox()
expect("ASML label", [(plain - label).area(), extra.left > -69000000, extra.right < -66000000, extra.top > 36000000], [0, True, True, True])
# Middle beam: its ends, above the base. Base of 20 um and extent of 15 um; top beam of 60 um, so the middle is at x = 45
def middle(name, **given):
    line = layers(name, **given)[1] & pya.Region(pya.Box(44999, 20001, 45001, 1000000))
    return [line.bbox().bottom - 20000, line.bbox().top - 20000]
expect("cantileverUCC down", middle("cantileverUCC", length2=30.0), [70000, 100000])
expect("cantileverUCC up", middle("cantileverUCC", length2=-30.0), [95000, 130000])  # from the lower side of the top beam
expect("cantileverUCP", middle("cantileverUCP", length2=30.0), [67500, 127500])
expect("cantileverUCP up", middle("cantileverUCP", length2=30.0, length2_up=10.0), [67500, 107500])
for name, sizes in (("alignFFFB1", ((120, 1), (160, 3))), ("alignFFFB2", ((120, 1), (160, 6))), ("align3Level", ((300, 4), (2000, 1), (600, 5))), ("alignVern", ((1600, 68), (1800, 71)))):
    mark = layers(name, vern_reso=0.2)
    expect(name, [v for n in range(len(sizes)) for v in (mark[n + 1].bbox().width(), mark[n + 1].count())], [v for w, c in sizes for v in (w * 1000, c)])
# The cross along the x axis: cut out of a filled box, or drawn
for name, sizes in (("alignVernLb1", (204, 200)), ("alignVernLb2", (200, 204))):
    mark = layers(name)
    for n, size in enumerate(sizes):
        box = pya.Region(pya.Box(-110000, -110000, 110000, 110000))
        cross = (box & mark[1]) if (name, n) == ("alignVernLb2", 0) else box - mark[n + 1]
        expect(name, [cross.bbox().width(), cross.bbox().height()], [size * 1000, size * 1000])
for kind in ("L-shape", "U-shape"):
    frame = layers("Bolometer", type=kind, ri=4.0)[4].merged()
    corner = frame.bbox().p2
    wrong += [("Bolometer corner", kind)] * (not (frame & pya.Region(pya.Box(corner.x - 500, corner.y - 500, corner.x, corner.y))).is_empty())
cell = layout.create_cell("Apodized_Grating", "NIST_LithoToolbox", {"p1": 4.3e-7})
if not any("more than" in s.text_string for s in cell.shapes(layout.error_layer()).each() if s.is_text()):
    wrong.append("Apodized_Grating limit")
if wrong:
    print(f"FAILED ({wrong})")
    failed += 1
else:
    print("PASSED")
    passed += 1

print("Fields without effect are out of the form, and never change the drawing ... ", end="")
wrong = []
random.seed(1)


def drawing(name, library, values):
    target = pya.Layout()
    cell = target.create_cell(name, library, values)
    if not cell.bbox_per_layer(target.error_layer()).empty():
        return "error"
    found = {}
    for li in target.layer_indexes():
        region = pya.Region(cell.begin_shapes_rec(li)).merged()
        if not region.is_empty():
            found[target.get_info(li).to_s()] = sorted(str(p) for p in region.each())
    return found


def changed(p, value):
    if p.choice_values():
        return random.choice(p.choice_values())
    return {p.TypeLayer: pya.LayerInfo(77, 0), p.TypeBoolean: not value, p.TypeInt: value + 3 if p.type == p.TypeInt else 0,
            p.TypeDouble: value * random.uniform(0.3, 2.5) + 0.7 if p.type == p.TypeDouble else 0}.get(p.type, str(value) + "7")


with_hidden = 0
for library in libs:
    for name in pya.Library.library_by_name(library).layout().pcell_names():
        decl = pya.Library.library_by_name(library).layout().pcell_declaration(name)
        parameters = {p.name: p for p in decl.get_parameters()}
        default = {n: p.default for n, p in parameters.items()}
        never = {n for n, p in parameters.items() if p.hidden}
        rules = getattr(decl, "hidden_for", {})
        with_hidden += bool(never or rules)
        if set(rules) - set(parameters) or set(getattr(decl, "never_used", ())) != never:
            wrong.append((name, "unknown parameters"))
        cases = [({}, never)] if never else []
        for selector in {s for rule in rules.values() for s in rule}:
            for value in {v for rule in rules.values() for v in rule.get(selector, ())}:
                cases.append(({selector: value}, {n for n, rule in rules.items() if value in rule.get(selector, ())}))
        for chosen, without_effect in cases:
            for _ in range(3):
                base = {**default, **chosen}
                for n, p in parameters.items():
                    if n not in chosen and p.type == p.TypeDouble and _:
                        base[n] = p.default * random.uniform(0.7, 1.4)
                other = {**base, **{n: changed(parameters[n], base[n]) for n in without_effect}}
                if drawing(name, library, base) != drawing(name, library, other):
                    wrong.append((name, chosen, "changes the drawing"))
if with_hidden != 79:
    wrong.append((with_hidden, "PCells with hidden fields"))

# A text out of the list, saved when it was typed, keeps its drawing and becomes the equivalent choice
for name, field, text, choice in (("Photonic_Crystal", "lattice", "hexagonal", "Hexagonal"), ("Photonic_Crystal", "lattice", "square", "Hexagonal"),
                                  ("Photonic_Crystal", "lattice", "Square", "Square"), ("Grayscale", "output_mode", "layers", "Datatypes"),
                                  ("Grayscale", "style", "x", "None"), ("Spirals", "style", "x", "None"), ("Fractals", "style", "", "None"),
                                  ("Reticle_Barcode_Frame", "tool", "x", "None"), ("Spirals", "style", "Fermat", "Fermat")):
    # As the form of KLayout does before it applies the parameters
    decl = pya.Library.library_by_name("NIST_LithoToolbox").layout().pcell_declaration(name)
    names = [p.name for p in decl.get_parameters()]
    coerced = decl.coerce_parameters(layout, [text if p.name == field else p.default for p in decl.get_parameters()])
    if coerced[names.index(field)] != choice or drawing(name, "NIST_LithoToolbox", {field: text}) != drawing(name, "NIST_LithoToolbox", {field: choice}):
        wrong.append((name, text, coerced[names.index(field)]))
    if choice == "None" and drawing(name, "NIST_LithoToolbox", {field: text}) != {}:
        wrong.append((name, text, "draws something"))
array = {"cell_name": "Photonic_Crystal", "cell_params": "lattice=hexagonal"}
if drawing("Rectangular_Array", "NIST_LithoToolbox", array) != drawing("Rectangular_Array", "NIST_LithoToolbox", {**array, "cell_params": "lattice=Hexagonal"}):
    wrong.append("array of hexagonal")

# The labels, off by default
for name, option, field, layers_, area in (("Vernier_With_Labels", "draw_labels", "label1", ("1/0",), pya.Box(-20000, 20000, 20000, 27500)),
                                           ("Reticle_Barcode_Frame", "draw_label", "label_text", ("1/0",), pya.Box(-10000000, -59000000, 10000000, -57000000))):
    chosen = {"tool": "Contact 5-Inch"} if name.startswith("Reticle") else {}
    texts = [drawing(name, "NIST_LithoToolbox", {**chosen, option: on, field: text}) for on in (False, True) for text in ("A1", "B2", "A long label, with 40 characters or more")]
    if texts[0] != texts[1] or len({str(t) for t in texts[1:]}) != 4 or "error" in texts:
        wrong.append((name, "labels"))
    cell = layout.create_cell(name, "NIST_LithoToolbox", {**chosen, option: True, field: "A1"})
    label = pya.Region(cell.begin_shapes_rec_touching(layout.layer(1, 0), area)).merged()
    if label.count() < 2 or not (label - pya.Region(area)).is_empty() or abs(label.bbox().center().x) > 1:
        wrong.append((name, "label position", str(label.bbox())))
    # The font has no accents: no letter may disappear
    for text, plain in (("A\u00e7\u00e3o 5 \u00b5m", "Acao 5 um"), ("45\u00b0", "45deg"), ("50 \u03a9", "50 ohm"), ("50 \u2126", "50 ohm"), ("25 \u2103", "25 degC"),
                        ("\u00c9 \u65e5", "E ?"), ("a\u0303", "a")):
        if drawing(name, "NIST_LithoToolbox", {**chosen, option: True, field: text}) != drawing(name, "NIST_LithoToolbox", {**chosen, option: True, field: plain}):
            wrong.append((name, "accents", text))
    empty = layout.create_cell(name, "NIST_LithoToolbox", {**chosen, option: True, field: ""})
    if not empty.bbox_per_layer(layout.error_layer()).empty():
        wrong.append((name, "empty label"))
names = [layout.create_cell("Reticle_Barcode_Frame", "NIST_LithoToolbox", {"tool": t, "label_text": "ABC"}).display_title() for t in ("ASML", "Contact 5-Inch")]
if ["ABC" in n for n in names] != [False, True]:
    wrong.append(names)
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
