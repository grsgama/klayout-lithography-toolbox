"""Tests editor.py with the touches and actions used by the app.

    python3 android/python/test_editor.py      (needs the "klayout" package)
"""
import json
import os
import pathlib
import struct
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "python")]

import pya  # noqa: E402

import app_bridge  # noqa: E402
import drc  # noqa: E402
from editor import Editor  # noqa: E402
from klayout.rdb import ReportDatabase  # noqa: E402

failures = 0


def check(name, actual, expected=True):
    global failures
    if actual != expected:
        failures += 1
        print(f"FAILED {name}: {actual!r}, expected {expected!r}")


def raises(name, text, function, *args):
    try:
        function(*args)
    except Exception as e:
        check(name, text in str(e) and "\n" not in str(e) or str(e))
    else:
        check(name, "no error")


def fresh():
    e = Editor()
    e.resize(1000, 1000)
    e.view.zoom_box(pya.DBox(-50, -50, 50, 50))  # 1 pixel = 0.1 um, 500, 500 is the origin
    return e


def shapes(e, layer=1):
    index = e.layout.find_layer(layer, 0)
    return sorted(str(s) for s in e.cell.shapes(index).each()) if index is not None else []


def drag(e, *points):
    e.drag_start(*points[0])
    for p in points[1:]:
        e.drag_move(*p)
    e.drag_end(*points[-1])


def state(e):
    return json.loads(e.state())


def test_drawing():
    e = fresh()
    check("nothing to undo", state(e)["undo"], None)
    e.set_mode("box")
    drag(e, (500, 499), (550, 450), (600, 399))
    check("box by dragging", shapes(e), ["box (0,0;10000,10000)"])
    e.tap(300, 299)
    check("box started", state(e)["drawing"])
    e.tap(400, 199)
    check("box by two touches", len(shapes(e)), 2)
    check("box ended", state(e)["drawing"], False)
    check("changed", state(e)["changed"])
    e.action("undo")
    e.action("undo")
    check("undo", shapes(e), [])
    e.action("redo")
    check("redo", shapes(e), ["box (0,0;10000,10000)"])

    e = fresh()
    e.set_mode("polygon")
    for p in ((500, 499), (600, 499), (600, 399)):
        e.tap(*p)
    e.finish()
    check("polygon", shapes(e), ["polygon (0,0;10000,10000;10000,0)"])
    e.action("undo")
    e.set_mode("path")
    e.set_option("path_width", "2,5")
    e.tap(500, 499)
    drag(e, (520, 490), (600, 499))
    e.finish()
    check("path", shapes(e), ["path (0,0;10000,0) w=2500 bx=0 ex=0 r=false"])
    e.tap(100, 100)
    e.drag_start(200, 200)
    e.drag_abort()
    check("points kept", state(e)["drawing"])
    e.cancel()
    check("cancelled path", (len(shapes(e)), state(e)["drawing"]), (1, False))
    e.set_mode("text")
    e.set_option("text", "Olá 1")
    e.tap(500, 499)
    check("text", [s.text_string for s in e.cell.shapes(0).each() if s.is_text()], ["Olá 1"])
    e.set_mode("ruler")
    drag(e, (500, 499), (600, 499))
    check("ruler", [round(a.p2.x - a.p1.x, 3) for a in e.view.each_annotation()], [10])

    e.set_mode("box")
    e.set_layer_visible(0, False)
    raises("hidden layer", "hidden", e.tap, 10, 10)


def box(e, x0, y0, x1, y1):
    e.set_mode("box")
    drag(e, (500 + 10 * x0, 499 - 10 * y0), (500 + 10 * x1, 499 - 10 * y1))


def test_selection():
    e = fresh()
    box(e, 0, 0, 10, 10)
    box(e, 20, 0, 30, 10)
    e.set_mode("select")
    e.tap(550, 450)
    check("select one", state(e)["selected"], 1)
    e.tap(750, 450, True)
    check("add to selection", state(e)["selected"], 2)
    e.tap(100, 100)
    check("select nothing", state(e)["selected"], 0)
    drag(e, (450, 550), (600, 450), (850, 350))
    check("select area", state(e)["selected"], 2)
    drag(e, (550, 450), (560, 430), (570, 410))
    check("move by dragging", shapes(e), ["box (2000,4000;12000,14000)", "box (22000,4000;32000,14000)"])
    check("still selected", (state(e)["selected"], state(e)["mode"]), (2, "select"))
    e.action("delete")
    check("delete", shapes(e), [])
    raises("nothing selected", "Nothing is selected", e.action, "delete")
    e.action("undo")
    check("undo delete", len(shapes(e)), 2)
    e.action("undo")
    check("undo move", shapes(e), ["box (0,0;10000,10000)", "box (20000,0;30000,10000)"])

    e.action("select_all")
    e.action("copy")
    e.action("paste")
    check("paste", (len(shapes(e)), state(e)["selected"]), (4, 2))
    e.action("undo")
    check("undo paste", len(shapes(e)), 2)
    e.tap(550, 450)
    e.select_layer(1)
    e.action("to_layer")
    check("to layer", (shapes(e), shapes(e, 2)), (["box (20000,0;30000,10000)"], ["box (0,0;10000,10000)"]))


def test_operations():
    def two(action, *args):
        e = fresh()
        box(e, 0, 0, 20, 10)
        box(e, 10, 0, 30, 5)
        e.set_mode("select")
        e.action("select_all")
        e.action(action, *args)
        region = pya.Region(e.cell.begin_shapes_rec(e.layout.find_layer(1, 0)))
        check(action + " selects", state(e)["selected"] > 0)
        result = region.merged().area() / 1e6, region.count()
        e.action("undo")
        check(action + " undo", shapes(e), ["box (0,0;20000,10000)", "box (10000,0;30000,5000)"])
        return result

    check("union", two("union"), (250, 1))
    check("subtract", two("subtract"), (150, 1))
    check("intersect", two("intersect"), (50, 1))
    check("size", two("size", "1")[0], 32 * 7 + 22 * 5)
    check("round corners", 240 < two("round_corners", "1")[0] < 250)
    check("flip", two("transform", "flip_x"), (250, 2))

    e = fresh()
    box(e, 0, 0, 20, 10)
    e.set_mode("select")
    e.tap(600, 450)
    e.action("transform", "rotate_left")
    check("rotate", shapes(e), ["box (5000,-5000;15000,15000)"])
    for _ in range(3):
        e.action("transform", "rotate_left")
    check("four turns", shapes(e), ["box (0,0;20000,10000)"])
    raises("invalid size", "invalid value", e.action, "size", "abc")
    check("not changed by an error", shapes(e), ["box (0,0;20000,10000)"])


def fields(e):
    return {f["name"]: f["default"] for f in json.loads(e.properties())}


def test_properties():
    e = fresh()
    box(e, 0, 0, 20, 10)
    e.set_mode("select")
    e.tap(600, 450)
    values = fields(e)
    check("box fields", values, {"layer": "1/0", "x": "0", "y": "0", "w": "20", "h": "10"})
    e.set_properties(json.dumps({**values, "w": "7,5", "layer": "4/0"}))
    check("changed box", shapes(e, 4), ["box (0,0;7500,10000)"])
    check("same selection", fields(e)["w"], "7.5")
    check("new layer in the list", [layer["source"] for layer in state(e)["layers"]], ["1/0", "2/0", "3/0", "4/0"])
    raises("negative width", "positive", e.set_properties, json.dumps({**values, "w": "-1"}))
    check("box kept", shapes(e, 4), ["box (0,0;7500,10000)"])


def test_pcells():
    count = 0
    for item in json.loads(app_bridge.catalog()):
        library, name = item["library"], item["name"]
        direct = pya.Layout()
        cell = direct.create_cell(name, library, {})
        e = fresh()
        e.choose_pcell(library, name)
        e.tap(500, 499)
        placed = [i for i in e.cell.each_inst()]
        ok = len(placed) == 1 and placed[0].is_pcell()
        for li in direct.layer_indexes():
            other = e.layout.find_layer(direct.get_info(li))
            one = pya.Region(cell.begin_shapes_rec(li)).merged()
            two = (pya.Region(e.cell.begin_shapes_rec(other)).merged()
                   if other is not None else pya.Region())
            ok = ok and (one ^ two).is_empty()
        check(f"{library}.{name} placed", ok)
        count += 1
    print(f"{count} PCells placed")

    e = fresh()
    raises("wrong PCell value", "invalid value", e.choose_pcell, "NIST_LithoToolbox", "Ring_Disk", '{"r_outer": "x"}')
    e.choose_pcell("NIST_LithoToolbox", "Ring_Disk", '{"r_outer": "5", "r_inner": "3"}')
    e.tap(500, 499)
    check("PCell parameters", str(e.cell.dbbox()), "(-5,-5;5,5)")
    e.set_mode("select")
    e.tap(500 + 40, 499)
    values = fields(e)
    check("PCell fields", (values["p.r_outer"], values["p.r_inner"], values["p.layer"]), (5, 3, "1/0"))
    values = {k: str(v) for k, v in values.items()}
    e.set_properties(json.dumps({**values, "p.r_outer": "8", "na": "3", "ax": "20"}))
    check("PCell changed and arrayed", str(e.cell.dbbox()), "(-8,-8;48,8)")
    check("PCell still selected", fields(e)["p.r_outer"], 8)
    e.action("undo")
    check("undo PCell change", str(e.cell.dbbox()), "(-5,-5;5,5)")
    e.set_mode("select")
    e.tap(540, 499)
    e.action("flatten")
    check("flatten", (e.cell.child_instances(), len(shapes(e))), (0, 1))
    image = e.preview("NIST_LithoToolbox", "Ring_Disk", "{}", 200, 100)
    check("preview", (struct.unpack("<II", image[:8]), len(image), len(set(image)) > 3), ((200, 100), 80008, True))


def test_cells_and_layers():
    e = fresh()
    box(e, 0, 0, 10, 10)
    e.set_mode("select")
    e.tap(550, 450)
    e.action("make_cell", "PART")
    check("make cell", (shapes(e), e.cell.child_instances()), ([], 1))
    cells = state(e)["cells"]
    names = {c["name"]: c["index"] for c in cells["all"]}
    check("cells", (sorted(names), cells["top"]), (["PART", "TOP"], [names["TOP"]]))
    check("only sent once", "cells" in state(e), False)
    raises("same name", "already exists", e.action, "new_cell", "PART")
    e.choose_cell(names["PART"])
    e.tap(700, 499)
    check("cell placed", e.cell.child_instances(), 2)
    e.show_cell(names["PART"])
    check("other cell", len(shapes(e)), 1)
    raises("inside itself", "itself", e.choose_cell, names["TOP"])
    raises("delete shown", "cannot be deleted", e.action, "delete_cell", names["PART"])
    e.show_cell(names["TOP"])
    e.action("delete_cell", names["PART"])
    check("delete cell", e.cell.child_instances(), 0)
    e.action("undo")
    check("undo delete cell", e.cell.child_instances(), 2)

    e.action("new_layer", "10/5")
    check("new layer", "10/5" in [layer["source"] for layer in state(e)["layers"]])
    raises("bad layer", "Layer", e.action, "new_layer", "x")
    raises("repeated layer", "already exists", e.action, "new_layer", "10/5")
    e.action("delete_layer", 0)
    check("delete layer", "1/0" not in [layer["source"] for layer in state(e)["layers"]])
    e.action("undo")
    check("undo delete layer", [layer["source"] for layer in state(e)["layers"]][0], "1/0")


def test_files():
    with tempfile.TemporaryDirectory() as folder:
        for extension in ("gds", "oas"):
            path = os.path.join(folder, "a." + extension)
            e = fresh()
            box(e, 0, 0, 10, 10)
            e.choose_pcell("NIST_LithoToolbox", "Ring_Disk")
            e.tap(700, 499)
            e.save(path)
            e.mark_saved()
            check("saved", state(e)["changed"], False)
            bbox = str(e.cell.dbbox())
            other = fresh()
            other.open(path)
            check(extension + " read", (str(other.cell.dbbox()), state(other)["undo"]), (bbox, None))
            check(extension + " keeps the PCell", [i.is_pcell() for i in other.cell.each_inst()], [True])
        bad = os.path.join(folder, "bad.gds")
        pathlib.Path(bad).write_text("not a layout")
        raises("bad file", "", other.open, bad)
        check("layout kept", str(other.cell.dbbox()), bbox)
        raises("unknown format", "Unknown format", other.save, os.path.join(folder, "a.xyz"))


def _dxf(*entities, header=((0, "SECTION"), (2, "HEADER"), (0, "ENDSEC"))):
    pairs = [*header, (0, "SECTION"), (2, "ENTITIES"), *(p for e in entities for p in e), (0, "ENDSEC"), (0, "EOF")]
    return "".join(f"{code}\n{value}\n" for code, value in pairs)


def _polyline(layer, *points):
    return [(0, "LWPOLYLINE"), (8, layer), (90, len(points)), (70, 1), *(v for x, y in points for v in ((10, x), (20, y)))]


def _line(layer, x1, y1, x2, y2):
    return [(0, "LINE"), (8, layer), (10, x1), (20, y1), (11, x2), (21, y2)]


def _region(layout, layer):
    index = layout.find_layer(layer)
    return pya.Region() if index is None else pya.Region(layout.top_cell().begin_shapes_rec(index))


def test_dxf_import():
    square = _polyline("7", (0, 0), (10, 0), (10, 10), (0, 10))
    outline = [_line("cut", 20, 0, 30, 0), _line("cut", 30, 0, 30, 5), _line("cut", 30, 5, 20, 0), _line("cut", 0, 50, 9, 50)]
    millimeters = ((0, "SECTION"), (2, "HEADER"), (9, "$INSUNITS"), (70, 4), (0, "ENDSEC"))
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "open.bin")  # the app does not keep the name

        def write(text):
            pathlib.Path(path).write_bytes(text.encode())

        def questions(e):
            return {f["name"]: f for f in json.loads(e.import_fields(path))}

        e = fresh()
        write(_dxf(square, header=millimeters))
        fields = questions(e)
        check("unit of the file", fields["unit"]["default"], 1000.0)
        check("size in each unit", [t for t, v in fields["unit"]["choices"] if v in (1.0, 1000.0)],
              ["µm  (10 µm × 10 µm)", "mm  (10 mm × 10 mm)"])
        e.open(path, json.dumps({"unit": "1000.0", "join": "false"}))
        check("mm", (e.cell.dbbox().width(), state(e)["changed"]), (10000, False))
        e.open(path, json.dumps({"unit": "1.0"}))
        check("µm", str(_region(e.layout, pya.LayerInfo(7, 0))), "(0,0;0,10000;10000,10000;10000,0)")

        write(_dxf(square, *outline))
        check("no unit in the file", questions(e)["unit"]["default"], 1.0)
        cut = pya.LayerInfo("cut")
        e.open(path, json.dumps({"unit": "1.0", "join": "false"}))
        check("lines", _region(e.layout, cut).area(), 0)
        e.open(path, json.dumps({"unit": "1.0", "join": "true"}))
        check("joined lines", _region(e.layout, cut).area(), 25 * 10**6)
        shapes = e.cell.shapes(e.layout.find_layer(cut))
        check("open line kept", sorted(s.is_path() for s in shapes.each()), [False, True])

        for name, text in (("no header", _dxf(square, header=())), ("comment", "999\nmade by x\n" + _dxf(square, header=())),
                           ("CRLF", _dxf(square, header=millimeters).replace("\n", "\r\n"))):
            write(text)
            check(name, list(questions(e)), ["unit", "join"])
            e.open(path, json.dumps({"unit": "1.0"}))
            check(name + " read", e.cell.dbbox().width(), 10)
            check(name + " leaves nothing behind", os.listdir(folder), ["open.bin"])
        write(_dxf(_line("cut", 0, 0, 1e7, 0)))
        check("too large in µm", questions(e)["unit"]["choices"][1][0], "µm")
        raises("too large", "overflow", e.open, path, json.dumps({"unit": "1.0"}))
        check("layout kept", e.cell.dbbox().width(), 10)
        write(_dxf(square)[:60])
        raises("cut DXF", "", e.open, path)


def test_exchange_formats():
    """Every PCell must have the same shapes after DXF and CIF, but for the rounding of 1 nm."""
    count = 0
    with tempfile.TemporaryDirectory() as folder:
        for extension in ("dxf", "cif"):
            path = os.path.join(folder, "a." + extension)
            e = fresh()
            box(e, 0, 0, 10, 10)
            e.save(path)
            check(extension + " needs questions", e.import_fields(path) != "[]", extension == "dxf")
            other = fresh()
            other.open(path)
            check(extension + " read", str(_region(other.layout, pya.LayerInfo(1, 0)) ^ _region(e.layout, pya.LayerInfo(1, 0))), "")
            for item in json.loads(app_bridge.catalog()):
                layout = pya.Layout()
                cell = layout.create_cell(item["name"], item["library"], {})
                layout.create_cell("TOP").insert(pya.CellInstArray(cell.cell_index(), pya.Trans(1, False, 1003, 507)))
                layout.write(path)
                read = pya.Layout()
                read.read(path)
                for info in layout.layer_infos():
                    a, b = _region(layout, info), _region(read, info)
                    count += not a.is_empty()
                    different = (a ^ b).sized(-1)
                    check(f"{extension} {item['name']} {info}", different.area(), 0)
    check("shapes compared", count > 300, True)
    print(count, "layers compared after DXF and CIF")


def _run(e, *rules):
    e.drc.set_rules([])
    for check_name, layer, other, value in rules:
        e.drc_set_rule(-1, json.dumps({"check": check_name, "layer": layer, "other": other, "value": value}))
    e.drc_start()
    for _ in rules:
        e.drc_step()
    return [r["count"] for r in state(e)["drc"]["rules"]]


def test_drc():
    e = fresh()
    metal, via = (e.cell.shapes(e.layout.layer(n, 0)) for n in (1, 2))
    metal.insert(pya.DBox(0, 0, 0.4, 10))
    metal.insert(pya.DBox(0.7, 0, 5, 10))
    via.insert(pya.DBox(1, 1, 2, 2))
    via.insert(pya.DBox(4, 4, 6, 6.0005))
    e.cell.shapes(e.layout.layer(3, 0)).insert(pya.DBox(5.5, 0, 6, 1))
    for rule, count in ((("width", "1/0", "", "0.5"), 1), (("width", "1/0", "", "0,4"), 0), (("space", "1/0", "", "0.31"), 1),
                        (("space", "1/0", "", "0.3"), 0), (("separation", "3/0", "1/0", "1"), 1), (("separation", "3/0", "1/0", "0.5"), 0), (("enclosing", "1/0", "2/0", "0.31"), 1),
                        (("overlap", "2/0", "1/0", "1.1"), 1), (("with_area", "1/0", "", "4.1"), 1), (("ongrid", "2/0", "", "0.005"), 2),
                        (("not", "2/0", "1/0", ""), 1), (("and", "1/0", "2/0", ""), 2), (("width", "9/0", "", "1"), 0)):
        check(f"DRC {rule}", _run(e, rule), [count])
    check("missing layer", state(fresh())["drc"]["rules"], None)
    check("missing layer", e.drc.state()["rules"][0]["missing"], ["9/0"])

    clean = e.frame()
    _run(e, ("width", "1/0", "", "0.5"), ("with_area", "1/0", "", "4.1"))
    check("marks", e.frame() != clean)
    e.drc_go(0, 0)
    result = state(e)["drc"]
    check("error shown", (result["rule"], result["index"], result["text"], result["outdated"]), (0, 0, "0.4 µm", False))
    check("zoom to the error", e.view.box().contains(pya.DPoint(0.2, 5)) and e.view.box().width() < 200)
    e.drc_go(1, 0)
    check("area", state(e)["drc"]["text"], "4 µm²")
    check("not an edit", (state(e)["undo"], state(e)["changed"]), (None, False))
    e.action("new_layer", "7/0")
    check("outdated", state(e)["drc"]["outdated"])

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "r")
        e.drc_export(path)
        base = ReportDatabase("")
        base.load(path)
        check("report", sorted(c.name() for c in base.each_category()), ["Area of 1/0 < 4.1 µm²", "Width of 1/0 < 0.5 µm"])
        check("report items", base.num_items(), 2)
        rules = e.drc_rules()
        e.drc_save(path)
        other = fresh()
        other.drc_load(path)
        check("rules read", other.drc_rules(), rules)
        pathlib.Path(path).write_text("flat\n")
        raises("bad rules", "Line 1: not supported", other.drc_load, path)
        check("rules kept", other.drc_rules(), rules)

    e.drc_start()
    e.drc_step()
    e.drc_clear()
    check("given up", (state(e)["drc"]["rules"], e.drc.markers), (None, []))
    e.drc_delete_rule(0)
    check("rule deleted", len(json.loads(e.drc_rules())), 1)
    raises("repeated name", "already a rule", e.drc_set_rule, -1, json.dumps({"check": "width", "layer": "1", "value": 1, "name": "Area of 1/0 < 4.1 µm²"}))
    raises("same layer", "different", e.drc_set_rule, -1, json.dumps({"check": "and", "layer": "1/0", "other": "1"}))
    raises("value", "positive", e.drc_set_rule, -1, json.dumps({"check": "width", "layer": "1/0", "value": "-1"}))
    raises("no rules", "no rules", fresh().drc_start)


def test_drc_script():
    text = """# comment
report("My rules")
m1 = input(1, 0)
via = polygons("VIA") # the "via"
m1.width(0.5).output("a # \\"b\\"", "Description")
m1.space(500.nm).output('c')
input(3).enclosing(via, 0.2.um).output("d")
m1.with_area(0, 2.5).output("e")
(m1).width(1.0).output("f")
"""
    raises("unknown line", "Line 9", drc.parse, text)
    rules = drc.parse("\n".join(text.splitlines()[:8]))
    check("script", [tuple(r.values()) for r in rules], [
        ('a # "b"', "width", "1/0", "", "0.5"), ("c", "space", "1/0", "", "0.5"),
        ("d", "enclosing", "3/0", "VIA", "0.2"), ("e", "with_area", "1/0", "", "2.5")])
    check("written and read", drc.parse(drc.script(rules)), rules)
    raises("integer", "write 2.0", drc.parse, 'input(1).width(2).output("x")')
    raises("option", "not supported", drc.parse, 'input(1).width(2.0, projection).output("x")')
    raises("no name", "unknown name 'm2'", drc.parse, 'm2.width(2.0).output("x")')
    odd = [drc.check_rule({"check": "width", "layer": "1/0", "value": "1000", "name": "#{exit} \\ \"q\" µ\u00e7"})]
    check("quotes", drc.parse(drc.script(odd)), odd)
    check("quoted", "\\#{exit}" in drc.script(odd))


def test_view():
    e = fresh()
    before = e._micron_point(300, 200)
    e.transform_view(0, 0, 2.0, 300, 200)
    after = e._micron_point(300, 200)
    check("zoom around the fingers", (after - before).abs() < 0.1)
    check("scale", round(e.view.box().width(), 3), 50)
    e.transform_view(100, 50, 1.0, 0, 0)
    check("pan", (e._micron_point(400, 250) - before).abs() < 0.1)
    e.resize(500, 800)
    header = struct.unpack("<II", e.frame()[:8])
    check("frame", header, (500, 800))
    check("scale kept", round(e.view.box().width(), 3), 25)
    e.set_mode("instance")


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
print("Failures:", failures)
sys.exit(1 if failures else 0)
