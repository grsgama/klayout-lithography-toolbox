"""Checks app_bridge on all PCells: python android/python/test_app_bridge.py"""
import array
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "..", "python")]

import app_bridge  # noqa: E402
import pya  # noqa: E402

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAILED:", message)


def regions(header, data):
    """Region of each layer, read back from the bytes as the app does."""
    ints = array.array("i")
    ints.frombytes(data)
    result = {}
    for layer in header["layers"]:
        region, i = pya.Region(), layer["start"]
        for _ in range(layer["polygons"]):
            contours, i = ints[i], i + 1
            poly = None
            for c in range(contours):
                n, i = ints[i], i + 1
                pts = [pya.Point(ints[i + 2 * k], ints[i + 2 * k + 1]) for k in range(n)]
                i += 2 * n
                # The app fills with the winding rule: holes must run against the hull
                area2 = sum(p.x * q.y - q.x * p.y for p, q in zip(pts, pts[1:] + pts[:1]))
                check((area2 < 0) == (c == 0), f"layer {layer} has a contour in the wrong direction")
                if c == 0:
                    poly = pya.Polygon(pts, True)
                else:
                    poly.insert_hole(pts)
            region.insert(poly)
        check(i == layer["start"] + layer["count"], f"layer {layer} has a wrong length")
        result[(layer["layer"], layer["datatype"])] = region
    return result


def plain_options(path):
    """Without the PCell parameters, from which KLayout would build the PCell again on reading."""
    options = pya.SaveLayoutOptions()
    options.set_format_from_filename(path)
    options.write_context_info = False
    return options


def file_regions(path):
    layout = pya.Layout()
    layout.read(path)
    check(len(layout.top_cells()) == 1, f"{path}: {len(layout.top_cells())} top cells")
    check(abs(layout.dbu - 0.001) < 1e-12, f"{path}: database unit of {layout.dbu} um")
    result = {}
    for li in layout.layer_indexes():
        # merged() copies the shapes: a plain Region would be lost with the layout
        region = pya.Region(layout.top_cell().begin_shapes_rec(li)).merged()
        if not region.is_empty():
            result[(layout.get_info(li).layer, layout.get_info(li).datatype)] = region
    return result


def raises(function, *args):
    try:
        function(*args)
    except (ValueError, RuntimeError):
        return True
    return False


items = json.loads(app_bridge.catalog())
check(len(items) == 166, f"{len(items)} PCells in the catalog, expected 166")
slowest, largest = (0, ""), (0, "")
with tempfile.TemporaryDirectory() as tmp:
    for item in items:
        lib, name = item["library"], item["name"]
        params = json.loads(app_bridge.parameters(lib, name))
        # The app sends back every value as text
        values = json.dumps({p["name"]: str(p["default"]) for p in params})
        t0 = time.time()
        header, data = app_bridge.render(lib, name, values)
        slowest = max(slowest, (time.time() - t0, name))
        largest = max(largest, (len(data), name))
        header = json.loads(header)
        check(not header["errors"], f"{name}: {header['errors']}")
        drawn = regions(header, data)

        # Reference: the PCell as KLayout creates it, with its own defaults
        layout = pya.Layout()
        cell = layout.create_cell(name, lib, {})
        expected = {}
        for li in layout.layer_indexes():
            region = pya.Region(cell.begin_shapes_rec(li))
            if not region.is_empty():
                expected[(layout.get_info(li).layer, layout.get_info(li).datatype)] = region
        # Files have no holes: KLayout cuts these polygons open, which can move an edge by
        # 1 nm. So they must be equal to the ones KLayout writes, and within 1 nm of the PCell
        for ext in ("gds", "oas"):
            path, native = os.path.join(tmp, "app." + ext), os.path.join(tmp, "native." + ext)
            app_bridge.export(lib, name, values, path)
            layout.write(native, plain_options(native))
            saved = [file_regions(f) for f in (path, native)]
            check(saved[0].keys() == saved[1].keys() == expected.keys()
                  and all((saved[0][k] ^ saved[1][k]).is_empty() for k in expected),
                  f"{name}: the {ext} file differs from the one of KLayout")
            check(all((saved[0][k] ^ expected[k]).sized(-1).is_empty() for k in expected if k in saved[0]),
                  f"{name}: the {ext} file is more than 1 nm away from the PCell")
        check(drawn.keys() == expected.keys() and all((drawn[k] ^ expected[k]).is_empty() for k in expected),
              f"{name}: the drawing differs from KLayout")

L = "NIST_LithoToolbox"
check(raises(app_bridge.render, L, "missing"), "unknown PCell is accepted")
check(raises(app_bridge.render, L, "Ring_Disk", '{"missing": "1"}'), "unknown parameter is accepted")
check(raises(app_bridge.render, L, "Ring_Disk", '{"r_outer": "abc"}'), "invalid number is accepted")
check(raises(app_bridge.render, L, "Ring_Disk", '{"layer": "x"}'), "invalid layer is accepted")
check(json.loads(app_bridge.render(L, "Ring_Disk", '{"layer": "7/3"}')[0])["layers"][0]["layer"] == 7, "layer is ignored")
check(app_bridge.render(L, "Ring_Disk", '{"r_outer": "3,5", "r_inner": "2"}') ==
      app_bridge.render(L, "Ring_Disk", '{"r_outer": "3.5", "r_inner": "2"}'), "decimal comma is not accepted")
bad = '{"grating_period": "5"}'
errors = json.loads(app_bridge.render(L, "Grating_Coupler", bad)[0])["errors"]
check(len(errors) == 1 and errors[0].startswith("Incompatible Design Wavelength") and errors[0].endswith("1.0992 um."),
      f"PCell errors are not reported clearly: {errors}")
check(raises(app_bridge.export, L, "Grating_Coupler", bad, "unused.gds"), "a PCell with an error is exported")

print(f"{len(items)} PCells, {len(failures)} failures; slowest {slowest[1]} ({slowest[0]:.2f} s), "
      f"largest {largest[1]} ({largest[0] / 1e6:.2f} MB)")
sys.exit(1 if failures else 0)
