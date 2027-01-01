"""Tests editor.py with the touches and actions used by the app.

    python3 android/python/test_editor.py      (needs the "klayout" package)
    python3 android/python/test_editor.py tools   only the tests with names that start so
"""
import ast
import json
import math
import os
import pathlib
import struct
import sys
import tempfile
import time
import traceback
import zipfile
import zlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent / "python")]

import pya  # noqa: E402

import app_bridge  # noqa: E402
import cnst_extended as ex  # noqa: E402
import documents  # noqa: E402
import drc  # noqa: E402
import litho_gerber as gerber  # noqa: E402
import messages  # noqa: E402
import tools  # noqa: E402
import view3d  # noqa: E402
import editor  # noqa: E402
from editor import Editor  # noqa: E402
from klayout.lay import PixelBuffer  # noqa: E402
from klayout.rdb import ReportDatabase  # noqa: E402

failures = 0


def check(name, actual, expected=True):
    global failures
    if actual != expected:
        failures += 1
        print(f"FAILED {name}: {actual!r}, expected {expected!r}")


def raises(name, text, function, *args, **values):
    try:
        function(*args, **values)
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


def test_pcell_fields_without_effect():
    listed = {f["name"]: f for f in json.loads(app_bridge.parameters("NIST_LithoToolbox", "Spirals"))}
    check("hidden for some styles", (listed["b"]["hidden_for"], listed["turns"]["hidden_for"]), ({"style": ["Archimedean", "Fermat"]}, {}))
    names = [f["name"] for f in json.loads(app_bridge.parameters("NIST_MEMS_NEMS", "cantileverL"))]
    check("never used", ("endL" in names, "startL" in names), (False, True))

    # A layout from before, with values that the form does not show or list
    e = fresh()
    for name, library, values in (("cantileverL", "NIST_MEMS_NEMS", {"endL": 77.0}), ("Photonic_Crystal", "NIST_LithoToolbox", {"lattice": "hexagonal"})):
        e.cell.insert(pya.CellInstArray(e.layout.create_cell(name, library, values).cell_index(), pya.Trans()))
        e.set_mode("select")
        e.action("select_all")
        shown = fields(e)
        check(name + " hidden field", "p.endL" in shown, False)
        field = "p.numElements" if name == "cantileverL" else "p.nx"
        e.set_properties(json.dumps({**{k: str(v) for k, v in shown.items()}, field: "4"}))
        instance = next(e.cell.each_inst())
        if name == "cantileverL":
            check("hidden value kept", instance.pcell_parameter("endL"), 77)
            check("and the other changed", instance.pcell_parameter("numElements"), 4)
        else:
            check("text out of the list kept", instance.pcell_parameter("lattice"), "hexagonal")
        rules = [f["hidden_for"] for f in e._instance_fields(instance) if f.get("hidden_for")]
        check("no rules here", rules, [])
        instance.delete()
    e.cell.insert(pya.CellInstArray(e.layout.create_cell("Spirals", "NIST_LithoToolbox", {}).cell_index(), pya.Trans()))
    rules = {f["name"]: f["hidden_for"] for f in e._instance_fields(next(e.cell.each_inst())) if f.get("hidden_for")}
    check("rules of an instance", rules["p.a"], {"p.style": ["Archimedean"]})


def test_pen():
    def corner(e, dx, dy):
        p = e.view.viewport_trans() * pya.DPoint(10, 10)
        return p.x + dx, e.size[1] - 1 - p.y - dy

    def draw(pen, snap, d=5):
        e = fresh()
        box(e, 0, 0, 10, 10)
        e.set_mode("box")
        e.pointer(pen, snap)
        e.tap(*corner(e, d, d))
        e.tap(*corner(e, 150, 150))
        return shapes(e)[-1]

    check("finger: on the grid", draw(False, False), "box (10500,10500;25000,25000)")
    check("pen: on the corner", draw(True, True), "box (10000,10000;25000,25000)")
    check("pen: too far", draw(True, True, 8), "box (10800,10800;25000,25000)")
    check("pen without snap", draw(True, False), "box (10500,10500;25000,25000)")
    for pen, found in ((False, 1), (True, 0)):
        e = fresh()
        box(e, 0, 0, 10, 10)
        e.set_mode("select")
        e.pointer(pen)
        e.tap(*corner(e, -50, 10))
        check(f"selection next to an edge, pen {pen}", state(e)["selected"], found)

    # Over the screen, it only shows
    for mode in ("select", "partial", "move", "box", "polygon", "path", "text", "ruler", "instance"):
        e = fresh()
        box(e, 0, 0, 10, 10)
        e.set_mode("select")
        if mode == "instance":
            e.choose_pcell("NIST_LithoToolbox", "Spirals")
        else:
            e.set_mode(mode)
        before = (shapes(e), e.cell.child_instances(), e.changes, state(e)["undo"])
        e.pointer(True, True)
        image, place = e.frame(), state(e)["position"]
        e.hover(600, 200)
        check(mode + " position", state(e)["position"] != place, True)
        check(mode + " cursor", e.frame() != image, mode not in ("select", "partial", "move"))
        e.hover_end()
        e.hover_end()
        check(mode + " cursor gone", e.frame() == image)
        check(mode + " position back", state(e)["position"], place)
        check(mode + " nothing done", (shapes(e), e.cell.child_instances(), e.changes, state(e)["undo"]), before)

    # While drawing: the shape follows the pen, and does not get a point from it
    results = []
    for over in (False, True):
        for mode in ("polygon", "path", "box"):
            e = fresh()
            e.pointer(True, True)
            e.set_mode(mode)
            for x, y in ((300, 300), (500, 300), (500, 450))[:3 if mode != "box" else 1]:
                e.tap(x, y)
            if over:
                image = e.frame()
                e.hover(700, 100)
                check(mode + " follows the pen", e.frame() != image)
                e.hover_end()
                check(mode + " goes back", e.frame() == image)
                e.hover(650, 120)
            if mode == "box":
                e.tap(500, 450)
            else:
                e.finish()
            results.append(shapes(e))
    check("same shapes", results[3:], results[:3])
    # The button of the pen
    def two():
        e = fresh()
        box(e, 0, 0, 10, 10)
        box(e, 20, 0, 30, 10)
        e.pointer(True, True)
        return e
    for mode in ("select", "partial", "move", "box", "polygon", "path", "text", "ruler"):
        e = two()
        e.set_mode(mode)
        before = (shapes(e), e.changes)
        check(mode + " button on a shape", (e.button_tap(*corner(e, -20, -20)), e.mode, state(e)["selected"]), (True, "select", 1))
        check(mode + " button again", (e.button_tap(*corner(e, -20, -20)), state(e)["selected"]), (True, 1))
        e.set_mode(mode)
        check(mode + " button on nothing", (e.button_tap(*corner(e, -20, 30)), state(e)["selected"]), (False, 0))
        e.set_mode("select")
        e.action("select_all")
        check("with two selected", (state(e)["selected"], e.button_tap(*corner(e, -20, -20)), state(e)["selected"]), (2, True, 1))
        # Also from inside a selected shape: it does not move
        e.button_tap(*corner(e, -20, -20))
        if mode != "select":
            e.set_mode(mode)
        for start in ((-200, -200), (-20, -20)) if mode == "select" else ((-200, -200),):
            e.view.clear_object_selection()
            if start == (-20, -20):
                e.tap(*corner(e, -20, -20))
            e.area_start(*corner(e, *start))
            e.drag_move(*corner(e, 100, 30))
            e.drag_end(*corner(e, 400, 60))
            check(f"{mode} area from {start}", (e.mode, state(e)["selected"]), ("select", 2 if start == (-200, -200) else 0))
        check(mode + " button changes nothing", (shapes(e), e.changes), before)
    for mode in ("polygon", "path"):
        results = []
        for end in ("finish", "button"):
            e = fresh()
            e.set_mode(mode)
            for x, y in ((300, 300), (500, 300), (500, 450)):
                e.tap(x, y)
            check(mode + " ended", e.finish() if end == "finish" else e.button_tap(700, 200), None if end == "finish" else False)
            results.append((shapes(e), e.mode, state(e)["drawing"]))
        check(mode + " ended with the button", results[1], results[0])
    e = fresh()
    e.set_mode("box")
    e.tap(300, 300)
    e.area_start(400, 400)
    e.drag_end(500, 450)
    e.set_mode("box")
    e.tap(300, 300)
    e.button_tap(500, 450)
    check("the button does not stop a box", len(shapes(e)), 2)
    # The frame is where the PCell will be
    e = fresh()
    e.choose_pcell("NIST_LithoToolbox", "Spirals")
    e.pointer(True, True)
    e.hover(333, 217)
    image = e.frame()
    e.tap(333, 217)
    instance = next(e.cell.each_inst())
    expected = e.placed_box.moved(instance.dtrans.disp)
    e.hover(333, 217)
    moved = e.placed_box.moved(*(round(v, 1) for v in (instance.dtrans.disp.x, instance.dtrans.disp.y)))
    check("frame of the PCell", (instance.dbbox() == expected, moved == expected, e.ghost is not None, image != e.frame()), (True,) * 4)
    e.close()


def test_unused_pcell_variants():
    def listed(e):
        return sorted(c["name"].split(".")[-1].split("(")[0] for c in e._cells()["all"])

    e = fresh()
    e.choose_pcell("NIST_LithoToolbox", "Spirals")
    e.tap(500, 400)
    e.tap(700, 400)
    e.set_mode("select")
    instances = list(e.cell.each_inst())
    check("two pieces of one variant", (len(instances), listed(e)), (2, ["Spiral", "TOP"]))

    def edit(style):
        e._select(instances=[next(i for i in e.cell.each_inst() if i.pcell_parameter("style") != style)])
        e.set_properties(json.dumps({**{k: str(v) for k, v in fields(e).items()}, "p.style": style}))

    def styles():
        return sorted(i.pcell_parameter("style") for i in e.cell.each_inst())

    drawn = [drawing(e)]
    edit("Fermat")
    check("the old one is still used", (styles(), listed(e)), (["Archimedean", "Fermat"], ["Spiral", "Spiral", "TOP"]))
    drawn.append(drawing(e))
    edit("Fermat")
    check("the old one is gone", (styles(), listed(e)), (["Fermat"] * 2, ["Spiral", "TOP"]))
    drawn.append(drawing(e))
    e.action("select_all")
    e.action("delete")
    check("gone with the last piece", listed(e), ["TOP"])
    for wanted in reversed(drawn):
        e.action("undo")
        check("undo", drawing(e), wanted)
    check("undone", (styles(), listed(e)), (["Archimedean"] * 2, ["Spiral", "TOP"]))
    for wanted in drawn[1:]:
        e.action("redo")
        check("redo", drawing(e), wanted)
    check("redone", (styles(), listed(e)), (["Fermat"] * 2, ["Spiral", "TOP"]))

    # What was already on top is not a leftover of the edit
    e.layout.create_cell("Fractals", "NIST_LithoToolbox", {})
    before = len(e.layout.top_cells())
    e.action("select_all")
    e.action("delete")
    check("library cell on top kept", (before, len(e.layout.top_cells())), (2, 2))


def drawing(e):
    return {e.layout.get_info(i).to_s(): sorted(str(p) for p in pya.Region(e.cell.begin_shapes_rec(i)).merged().each())
            for i in e.layout.layer_indexes()}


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


def _documents():
    d = documents.Documents()
    d.resize(1000, 1000)
    d.view.zoom_box(pya.DBox(-50, -50, 50, 50))
    return d


def test_documents():
    d = _documents()
    first = state(d)["document"]
    d.set_mode("box")
    drag(d, (500, 499), (600, 399))
    d.set_option("grid", "0.5")
    d.set_option("background", "#ffffff")
    d.drc_set_rule(-1, json.dumps({"name": "w", "check": "width", "layer": "1/0", "other": "", "value": "1"}))
    d.stack_set("1/0", "3", "4")
    d.new()
    now = state(d)
    second = now["document"]
    check("two layouts", now["documents"], [{"id": first, "name": "layout.gds", "changed": True},
                                            {"id": second, "name": "layout-2.gds", "changed": False}])
    check("the new one is empty", (shapes(d), now["undo"], "layers" in now, "cells" in now), ([], None, True, True))
    check("choices go along", (now["grid"], now["background"], len(d.drc.rules), d.stack.heights["1/0"]), ("0.5", "#ffffff", 1, (3, 4)))
    check("size of the view", struct.unpack("<II", d.frame()[:8]), (1000, 1000))
    d.set_mode("polygon")
    d.tap(300, 300)
    d.drc_delete_rule(0)
    d.show(first)
    now = state(d)
    check("shown again", (shapes(d), now["mode"], now["drawing"], len(d.drc.rules)), (["box (0,0;10000,10000)"], "select", False, 0))
    d.action("undo")
    check("own undo", shapes(d), [])
    d.show(second)
    check("shape given up", (state(d)["drawing"], state(d)["mode"]), (False, "select"))
    raises("unknown layout", "not open", d.show, 99)

    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.gds")
        source = drawn((0, 0, 5, 5))
        source.save(path)
        d = _documents()
        d.open(path, "{}", "a.gds")
        check("instead of the empty one", [i["name"] for i in state(d)["documents"]], ["a.gds"])
        d.open(path, "{}", "b.gds")
        check("side by side", [i["name"] for i in state(d)["documents"]], ["a.gds", "b.gds"])
        before = state(d)["documents"]
        bad = os.path.join(folder, "bad.gds")
        pathlib.Path(bad).write_text("nothing")
        raises("bad file", "", d.open, bad, "{}", "bad.gds")
        check("bad file changes nothing", state(d)["documents"], before)
        # Saving works by number: the layout may not be the one being shown any more
        a, b = (i["id"] for i in before)
        d.action("new_cell", "X")
        d.show(a)
        d.save_document(path, b)
        d.document_saved(b, "c.oas")
        check("saved", state(d)["documents"], [{"id": a, "name": "a.gds", "changed": False}, {"id": b, "name": "c.oas", "changed": False}])
        layout = pya.Layout()
        layout.read(path)
        check("the right one", layout.has_cell("X"))
        d.close(a)
        check("closed", (state(d)["document"], shapes(d)), (b, ["box (0,0;5000,5000)"]))
        d.close(b)
        check("never without a layout", ([i["name"] for i in state(d)["documents"]], shapes(d)), (["layout.gds"], []))
        last = state(d)["document"]
        d.close(last)
        check("nothing to close", state(d)["document"], last)
        for _ in range(documents.MAX_DOCUMENTS - 1):
            d.new()
        raises("too many", "close one first", d.new)
        d.action("new_cell", "Y")
        raises("too many files", "close one first", d.open, path)
        d.close(state(d)["document"])
        d.action("new_cell", "Y")
        d.open(path)
        check("in the place of the closed one", len(state(d)["documents"]), documents.MAX_DOCUMENTS)
        while len(state(d)["documents"]) > 1:
            d.close(state(d)["documents"][0]["id"])
            d.frame()
        for _ in range(30):  # closed editors leave nothing that breaks the others
            d.new()
            d.frame()
            d.close(state(d)["documents"][0]["id"])
        check("many times", len(state(d)["documents"]), 1)


def test_fit_stays():
    d = _documents()
    d.fit()
    d.resize(800, 500)
    check("empty layout", d.view.box().height(), 100.0)
    d.cell.shapes(0).insert(pya.DBox(0, 0, 300, 200))

    def whole():
        return d.cell.dbbox().inside(d.view.box())

    d.fit()
    d.resize(800, 400)  # the tabs appear
    check("still whole", whole())
    d.resize(300, 900)  # the tablet is turned
    check("whole after turning", whole())
    d.new()
    d.resize(300, 850)
    d.show(state(d)["documents"][0]["id"])
    check("whole in the other tab", whole())
    # A zoom that the user has chosen is kept
    d.transform_view(0, 0, 3.0, 100, 100)
    scale = d.view.box().width() / 300
    d.resize(600, 800)
    near("scale kept", d.view.box().width() / 600, scale, 1e-6)
    # What is drawn after that does not make it jump
    d.fit()
    d.action("new_cell", "A")
    scale = d.view.box().width() / 600
    d.resize(500, 700)
    near("scale kept after a change", d.view.box().width() / 500, scale, 1e-6)


def test_compare_open():
    d = _documents()
    raises("only one", "another tab", d.tool_fields, "compare_open")
    d.cell.shapes(0).insert(pya.DBox(0, 0, 10, 10))
    d.cell.shapes(d.layout.layer(5, 0)).insert(pya.DBox(0, 0, 1, 1))
    first = state(d)["document"]
    d.new()
    d.layout.dbu = 0.005
    d.cell.shapes(d.layout.layer(1, 0)).insert(pya.DBox(0, 0, 10, 10))
    d.cell.shapes(d.layout.layer(5, 0, "metal")).insert(pya.DBox(0, 0, 1, 1))
    field = json.loads(d.tool_fields("compare_open"))[0]
    check("choices", (field["choices"], field["default"]), ([["layout.gds", str(first)]], str(first)))

    def compare(tolerance="0"):
        text = d.run_tool("compare_open", json.dumps({"other": field["default"], "t": tolerance}))
        return text, [(r["name"], r["count"]) for r in state(d)["drc"]["rules"]]

    used.add("compare_open")
    text, rows = compare()
    check("equal, with another unit and a named layer", ("No differences" in text, rows), (True, [("1/0", 0), ("metal (5/0)", 0)]))
    d.cell.shapes(0).insert(pya.DBox(20, 0, 21, 1))
    d.cell.shapes(d.layout.layer(5, 0)).clear()
    d.cell.shapes(d.layout.layer(7, 0)).insert(pya.DBox(0, 0, 10.02, 10))
    text, rows = compare()
    check("both sides", (text, rows), ("", [("1/0: only here", 1), ("metal (5/0): only in layout.gds", 1), ("7/0: only here", 1)]))
    d.drc_go(1, 0)
    check("goes to the place", pya.DBox(0, 0, 1, 1).inside(d.view.box()))
    check("nothing to save or undo", (state(d)["changed"], state(d)["undo"]), (False, None))
    second = state(d)["document"]
    d.show(first)
    d.cell.shapes(d.layout.layer(7, 0)).insert(pya.DBox(0, 0, 10, 10))
    d.show(second)
    check("small difference", compare()[1][-1], ("7/0: only here", 1))
    check("tolerance", compare("0.05")[1][-1], ("7/0", 0))
    d.new()
    d.document_saved(state(d)["document"], "layout.gds")
    d.show(second)
    check("same names", [c[0] for c in json.loads(d.tool_fields("compare_open"))[0]["choices"]], ["layout.gds (1)", "layout.gds (2)"])
    d.close(first)
    raises("closed", "not open", compare)


def test_paste_between():
    d = _documents()
    first = state(d)["document"]
    d.choose_pcell("NIST_LithoToolbox", "Ring_Disk", json.dumps({}))
    d.tap(500, 499)
    d.set_mode("select")
    d.action("select_all")
    d.action("make_cell", "PART")
    d.set_mode("box")
    drag(d, (500, 499), (600, 399))
    d.action("new_layer", "7/3")
    d.cell.shapes(d.layout.layer(7, 3)).insert(pya.Text("label", pya.Trans(1000, 2000)))
    d.set_mode("select")
    d.action("select_all")
    check("selected", state(d)["selected"], 3)
    d.action("copy")
    source = {i.to_s(): pya.Region(d.cell.begin_shapes_rec(d.layout.layer(i))) for i in d.layout.layer_infos()}

    def same(name):
        for layer, region in source.items():
            index = d.layout.find_layer(pya.LayerInfo.from_string(layer))
            there = pya.Region(d.cell.begin_shapes_rec(index)) if index is not None else pya.Region()
            scaled = there.sized(0) if d.layout.dbu == 0.001 else there.transformed(pya.ICplxTrans(d.layout.dbu / 0.001))
            check(f"{name} {layer}", (scaled ^ region).area(), 0)

    d.new()
    second = state(d)["document"]
    check("can be pasted", state(d)["clipboard"])
    d.layout.create_cell("PART").shapes(0).insert(pya.Box(0, 0, 1, 1))  # another cell with the same name
    d.action("paste")
    same("pasted")
    now = state(d)
    check("selected and changed", (now["selected"], now["changed"]), (3, True))
    check("label", [s.text_string for s in d.cell.shapes(d.layout.layer(7, 3)).each()], ["label"])
    check("cells", sorted(c.name for c in d.layout.each_cell()), ["PART", "PART$1", "Ring_Disk", "TOP"])
    part = d.layout.cell("PART$1")
    ring = next(part.each_inst())
    check("still a PCell", (ring.is_pcell(), ring.cell.library().name()), (True, "NIST_LithoToolbox"))
    d.action("paste")
    check("still one cell", sum(c.name.startswith("PART") for c in d.layout.each_cell()), 2)
    d.action("undo")
    d.action("undo")
    check("undone", (d.cell.dbbox().empty(), d.layout.has_cell("PART$1")), (True, False))
    d.action("paste")
    same("after the undo")
    d.action("undo")
    d.action("redo")
    same("after the redo")

    e = fresh()
    e.action("new_layer", "9/9")
    e.action("undo")
    check("one undo for a new layer", (state(e)["undo"], e.layout.find_layer(9, 9)), (None, None))

    # The PCell can be changed, without a change in the other layout
    d.show_cell(d.layout.cell("PART$1").cell_index())
    d.action("select_all")
    values = {p["name"]: p["default"] for p in json.loads(d.properties())}
    name = next(n for n in values if n.startswith("p.") and "outer" in n.lower() or n.startswith("p.r"))
    values[name] = "20"
    d.set_properties(json.dumps(values))
    check("changed here", d.cell.dbbox().width() > 30)
    d.show(first)
    same("not there")

    # The layout that it came from may be closed, and the other one may have another unit
    d.new()
    d.close(first)
    d.close(second)
    d.layout.dbu = 0.005
    d.view.zoom_box(pya.DBox(1000, 1000, 1010, 1010))
    d.action("paste")
    for layer, region in source.items():
        index = d.layout.find_layer(pya.LayerInfo.from_string(layer))
        there = pya.Region(d.cell.begin_shapes_rec(index))
        if not region.is_empty():
            near("other unit " + layer, there.area() * 25, region.area(), 1e-3)
            check("other unit, place " + layer, there.bbox().to_dtype(0.005).to_s(), region.bbox().to_dtype(0.001).to_s())
    check("comes into view", d.cell.dbbox().inside(d.view.box()))

    # An array keeps its pitch, and all PCells stay the same
    d = _documents()
    d.action("new_cell", "A")
    d.layout.cell("A").shapes(0).insert(pya.Box(0, 0, 1000, 1000))
    d.cell.insert(pya.CellInstArray(d.layout.cell("A").cell_index(), pya.ICplxTrans(2, 30, True, 5000, 0),
                                    pya.Vector(3000, 0), pya.Vector(0, 4000), 3, 2))
    d.action("select_all")
    d.action("cut")
    d.action("undo")
    before = pya.Region(d.cell.begin_shapes_rec(0))
    d.new()
    d.action("paste")
    check("array", ((pya.Region(d.cell.begin_shapes_rec(0)) ^ before).area(), next(d.cell.each_inst()).na), (0, 3))
    d.action("duplicate")
    d.new()
    d.action("paste")
    check("duplicate does not change what was copied", len(list(d.cell.each_inst())), 1)
    for library in app_bridge.LIBRARIES:
        for name in pya.Library.library_by_name(library).layout().pcell_names():
            one, two = pya.Layout(), pya.Layout()
            cell = one.create_cell(name, library, {})
            copy = two.cell(editor.copy_cell(cell, two, {}))
            check(name, (copy.is_pcell_variant(), copy.library().name(), copy.pcell_parameters() == cell.pcell_parameters(),
                         copy.dbbox() == cell.dbbox()), (True, library, True, True))


def test_session():
    with tempfile.TemporaryDirectory() as root:
        folder, old = os.path.join(root, "session"), os.path.join(root, "session.oas")

        def started(name="old.gds"):
            d = _documents()
            d.restore(folder, old, name)
            return d

        def names(d):
            return [(i["name"], i["changed"]) for i in state(d)["documents"]]

        # The one kept by version 0.11 must not be lost
        drawn((0, 0, 9, 9)).save(old)
        d = started()
        check("old session", (names(d), shapes(d)), ([("old.gds", True)], ["box (0,0;9000,9000)"]))
        check("has to be kept", state(d)["unkept"])
        check("still there", os.path.exists(old))
        d.keep()
        check("kept", (state(d)["unkept"], os.path.exists(old)), (False, False))
        d.new()
        check("an empty one is not kept", state(d)["unkept"])
        d.keep()
        d.set_mode("box")
        drag(d, (500, 499), (600, 399))
        check("changes", state(d)["unkept"])
        d.keep()
        d.new()
        d.action("new_cell", "Z")
        d.keep()
        d.show(state(d)["documents"][1]["id"])
        d.keep()
        check("up to date", state(d)["unkept"], False)

        d = started()
        check("all come back", names(d), [("old.gds", True), ("layout.gds", True), ("layout-2.gds", True)])
        check("the one that was shown", shapes(d), ["box (0,0;10000,10000)"])
        check("nothing new to keep", state(d)["unkept"], False)
        ids = [i["id"] for i in state(d)["documents"]]
        path = os.path.join(root, "x.gds")
        d.save_document(path, ids[1])
        d.document_saved(ids[1], "x.gds")
        d.close(ids[0])
        check("saved and closed", state(d)["unkept"])
        d.keep()
        check("files", sorted(os.listdir(folder)), sorted([f"{ids[2]}.oas", "index.json"]))
        d = started()
        check("only with changes", (names(d), d.layout.has_cell("Z")), ([("layout-2.gds", True)], True))
        # New layouts do not take the file of another one
        d.new()
        d.action("new_cell", "W")
        d.keep()
        file = os.path.join(folder, f"{state(d)['document']}.oas")
        pathlib.Path(file).write_text("cut")
        d = started()
        check("damaged file", names(d), [("layout-2.gds", True)])
        pathlib.Path(folder, "index.json").write_text("{")
        d = started()
        check("damaged index", names(d), [("layout.gds", False)])
        d.keep()
        check("starts again", state(d)["unkept"], False)


def test_gerber():
    head = "%FSLAX24Y24*%\n%MOIN*%\n%ADD10C,0.04*%\n%ADD11R,0.1X0.05*%\n%ADD12R,0.1X0.1X0.04*%\n%ADD13P,0.1X4X0X0.04*%\n%ADD14R,0.1X0.1X0.04X0.02*%\n"
    circle = "G75*\nG36*\nX20000Y0D02*\nG03*\nX20000Y0I5000J0D01*\nG37*\nG01*\n"
    drill = "M48\nMETRIC,TZ\nT1C0.500\n%\nT1\nX1.0Y2.0\nX4.0Y2.0\nM30\n"
    round_hole = math.pi * 0.02 ** 2
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "open.bin")

        def area(body):
            """In square inches."""
            pathlib.Path(path).write_text(head + body + "M02*\n")
            e = fresh()
            check("nothing to ask", e.import_fields(path), "[]")
            e.open(path)
            check("nothing left behind", os.listdir(folder), ["open.bin"])
            return pya.Region(e.cell.begin_shapes_rec(e.layout.layer_indexes()[0])).merged().area() / 25.4e6 ** 2

        near("flash", area("D11*\nX0Y0D03*\n"), 0.005, 1e-4)
        near("line", area("D10*\nX0Y0D02*\nX10000Y0D01*\n"), 0.04 + round_hole, 1e-3)
        near("clear", area("D11*\nX0Y0D03*\n%LPC*%\nD10*\nX0Y0D03*\n"), 0.005 - round_hole, 1e-3)
        near("hole of four sides", area("D14*\nX0Y0D03*\n"), 0.01 - 0.0008, 1e-3)
        # KLayout does not do these well. Corrected in android.patch for Android, and in the file for the others
        near("arc", area(circle), math.pi / 4, 1e-3)
        near("round hole of a rectangle", area("D12*\nX0Y0D03*\n"), 0.01 - round_hole, 1e-3)
        near("round hole of a polygon", area("D13*\nX0Y0D03*\n"), 0.005 - round_hole, 1e-3)
        near("quarter of a circle", area("G74*\nG36*\nX20000Y0D02*\nG03X10000Y10000I10000J0D01*\nG01X10000Y0D01*\nG37*\n"), math.pi / 4, 1e-3)
        ring = math.pi * (0.52 ** 2 - 0.48 ** 2)
        near("ring drawn by an arc", area("G75*\nD10*\nX20000Y0D02*\nG02X20000Y0I-5000J0D01*\n"), ring, 1e-3)

        pathlib.Path(path).write_text(drill)
        e = fresh()
        e.open(path)
        check("drill", str(e.cell.dbbox()), "(750,1750;4250,2250)")
        pathlib.Path(path).write_text(drill.replace("METRIC,TZ\n", "").replace(".0", "0000"))
        raises("drill without unit", "no unit", e.open, path)
        pathlib.Path(path).write_text("M48\nINCH,TZ\nT1C0.0200\n%\nT1\nX10000Y20000\nM30\n")
        e.open(path)
        check("drill in inches", str(e.cell.dbbox()), "(25146,50546;25654,51054)")
        pathlib.Path(path).write_text("M48\nMETRIC,TZ\n%\nM30\n")
        e.open(path)
        check("no holes", e.cell.dbbox().empty())

        def pack(**files):
            with zipfile.ZipFile(path, "w") as f:
                for name, data in files.items():
                    f.writestr(name.replace("__", "/"), data)

        flash = head + "D11*\nX0Y0D03*\nM02*\n"
        pack(**{"b__Cu &<top>.gbr": flash, "b__drill.drl": drill, "notes.txt": "nothing", "a.gbr": flash, "..__..__evil.gbr": flash})
        e = fresh()
        e.open(path)
        check("layers of the ZIP", sorted(i.to_s() for i in e.layout.layer_infos()), ["Cu_top (3/0)", "a (2/0)", "drill (4/0)", "evil (1/0)"])
        check("not changed", state(e)["changed"], False)
        check("nothing outside of the folder", os.listdir(folder), ["open.bin"])
        width = e.cell.dbbox().width()
        pack(**{"notes.txt": "nothing"})
        raises("no Gerber", "no Gerber files", e.open, path)
        pathlib.Path(path).write_bytes(b"PK\x03\x04 cut")
        raises("bad ZIP", "", e.open, path)
        pack(a=flash)
        limit, gerber.MAX_SIZE = gerber.MAX_SIZE, 50
        raises("large ZIP", "too large", e.open, path)
        gerber.MAX_SIZE = limit
        pathlib.Path(path).write_text(head + "D99*\nX0Y0D03*\nM02*\n")
        raises("unknown aperture", "", e.open, path)
        check("layout kept", e.cell.dbbox().width(), width)

        # Written and read again: nothing may change
        target = os.path.join(folder, "a.zip")

        def same(name, layout, cell):
            other = fresh()
            other.open(target)
            count = 0
            for index in layout.layer_indexes():
                region = pya.Region(cell.begin_shapes_rec(index)).merged()
                if region.is_empty():
                    continue
                count += 1
                found = other.layout.find_layer(layout.get_info(index))
                check(name + " layer", found is not None)
                if found is not None:
                    check(name, (region ^ pya.Region(other.cell.begin_shapes_rec(found))).area(), 0)
            check(name + " layers", len(other.layout.layer_indexes()), count)

        e = drawn((0, 0, 10, 10), (10, 10, 20, 20), (-5000, -7000, -4990.001, -6999))
        nested = pya.Region(pya.Box(0, 0, 1000, 1000))
        for size, dark in ((100, False), (200, True), (300, False)):
            box = pya.Region(pya.Box(size, size, 1000 - size, 1000 - size))
            nested = nested + box if dark else nested - box
        e.cell.shapes(e.layout.layer(12, 3, "metal*%é")).insert(nested)
        e.cell.shapes(e.layout.layer(14, 0)).insert(pya.Text("only a label", pya.Trans()))
        e.save(target)
        with zipfile.ZipFile(target) as f:
            check("names", sorted(f.namelist()), ["1_0.gbr", "metal-12_3.gbr"])
        same("islands in holes", e.layout, e.cell)
        raises("empty", "nothing to save", fresh().save, target)
        huge = drawn((0, 0, 1, 1))
        huge.layout.dbu = 100
        huge.cell.shapes(0).insert(pya.Box(0, 0, 200000, 1))
        raises("too large to write", "too large for Gerber", huge.save, target)
        done = 0
        for library in app_bridge.LIBRARIES:
            for name in pya.Library.library_by_name(library).layout().pcell_names():
                layout = pya.Layout()
                cell = layout.create_cell(name, library, {})
                if sum(pya.Region(cell.begin_shapes_rec(i)).count() for i in layout.layer_indexes()) > 2000:
                    continue
                gerber.write(layout, cell, target)
                same(name, layout, cell)
                done += 1
        check("PCells in Gerber", done > 100)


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


def run(e, tool, **values):
    """As the app: the fields that are not given keep their defaults."""
    given = {f["name"]: str(f["default"]) for f in json.loads(e.tool_fields(tool))}
    used.add(tool)
    given.update({k: str(v) for k, v in values.items()})
    return e.run_tool(tool, json.dumps(given))


def area(e, layer=1):
    index = e.layout.find_layer(layer, 0)
    return pya.Region(e.cell.begin_shapes_rec(index)).merged().area() / 1e6


def drawn(*boxes, layer=0):
    e = fresh()
    index = e.layout.layer_indexes()[layer]
    for box in boxes:
        e.cell.shapes(index).insert(pya.DBox(*box))
    e.action("select_all")
    return e


def near(name, value, expected, tolerance=0.01):
    check(name, abs(value - expected) <= tolerance * max(1, abs(expected)) or value)


used = set()


def test_tools_shapes():
    pi = 3.14159265
    for tool, values, expected in (
            ("circle", {"r": 10}, pi * 100), ("ellipse", {"rx": 20, "ry": 10}, pi * 200), ("ring", {}, pi * 36),
            ("sector", {}, pi * 9), ("sector", {"ri": 0}, pi * 25), ("regular_polygon", {"n": 4}, 200),
            ("rounded_box", {}, 200 - (4 - pi) * 4), ("rounded_box", {"r": 0}, 200), ("rounded_box", {"r": 5}, 200 - (4 - pi) * 25),
            ("cross", {}, 56), ("spiral", {"t": 1, "r": 10, "p": 0, "w": 2}, 40 * pi),
            ("bezier", {"points": "0,0; 5,0; 10,0", "w": 2}, 20)):
        e = fresh()
        run(e, tool, **values)
        near(tool, area(e), expected)
        check(tool + " selected", state(e)["selected"], 1)
        e.action("undo")
        check(tool + " undone", shapes(e), [])
    e = fresh()
    run(e, "text_polygons", text="AB", h=20, x=5, y=5)
    box = e.cell.dbbox()
    check("text size", (round(box.height(), 1), (box.center() - pya.DPoint(5, 5)).abs() < 0.001), (20.0, True))
    drawn = []
    for text in ("A\u00e7\u00e3o 45\u00b0 50 \u03a9 \u65e5", "Acao 45deg 50 ohm ?"):
        e = fresh()
        run(e, "text_polygons", text=text, h=20)
        drawn.append(drawing(e))
    check("text with accents", drawn[0], drawn[1])
    run(fresh(), "circle", r="2,5")
    raises("bad number", "invalid value 'x'", run, fresh(), "circle", r="x")
    raises("negative", "positive", run, fresh(), "circle", r=-1)
    raises("bad point", "invalid value '1'", run, fresh(), "bezier", points="0,0; 1")


def scan(e, invert=False):
    """What an independent reader (zxing-cpp, only on Linux) finds in layer 1."""
    import numpy
    import zxingcpp
    region = pya.Region(e.cell.begin_shapes_rec(0)).merged()
    box = region.bbox().enlarged(0 if invert else 60000, 0 if invert else 60000)
    size = 1000
    pixels = numpy.full((box.height() // size, box.width() // size), 255, numpy.uint8)
    for part in region.decompose_trapezoids_to_region(pya.Polygon.TD_htrapezoids).each():
        b = part.bbox()  # boxes, except in the letters
        pixels[(box.top - b.top) // size:(box.top - b.bottom) // size, (b.left - box.left) // size:(b.right - box.left) // size] = 0
    return sorted((str(r.format), r.text) for r in zxingcpp.read_barcodes(255 - pixels if invert else pixels, try_invert=False))


def test_tools_barcodes():
    try:
        import zxingcpp  # noqa: F401
        reader = True
    except ImportError:
        reader = False
        print("Without zxing-cpp: the codes are not read back")
    for kind, name in (("datamatrix", "DataMatrix"), ("qr", "QRCode"), ("code128", "Code128")):
        for text in ("CHIP-001", "20261229", "123", "".join(map(chr, range(32, 79))), "".join(map(chr, range(79, 127)))):
            for invert in (False, True):
                e = fresh()
                run(e, "barcode", kind=kind, text=text, m=5, invert=invert, label="`" not in text)
                check("one cell", (state(e)["selected"], e.cell.child_instances()), (1, 1))
                if reader:
                    found = scan(e, invert)
                    check(f"{kind} {text} {invert}", [(f.replace(" ", ""), t) for f, t in found], [(name, text)])
    e = fresh()
    text = run(e, "barcode", kind="datamatrix", text="CHIP-001", label=False, m=2, x=100, y=50)
    check("size", text, "14 × 14. Keep this area free of other shapes: 32 × 32 µm")
    check("place", str(e.cell.dbbox()), "(86,36;114,64)")
    e.action("undo")
    check("undone", (e.cell.child_instances(), len(list(e.layout.each_cell()))), (0, 1))
    run(e, "barcode", kind="datamatrix", text="CHIP-001", label=False, m=2, invert=True, x=0, y=0)
    check("background", str(e.cell.dbbox()), "(-16,-16;16,16)")
    e = fresh()
    check("series", run(e, "barcode_series", text="W1-##", start=8, nx=2, ny=2, dx=200, dy=300),
          "4 codes, from W1-08 to W1-11, by rows")
    found = sorted((i.cell.name, i.dtrans.disp.x, i.dtrans.disp.y) for i in e.cell.each_inst())
    check("positions", found, [("CODE_W1-08", 0, 0), ("CODE_W1-09", 200, 0), ("CODE_W1-10", 0, -300), ("CODE_W1-11", 200, -300)])
    if reader:
        check("series read", [t for _, t in scan(e)], ["W1-08", "W1-09", "W1-10", "W1-11"])
    raises("too close", "would touch", run, fresh(), "barcode_series", dx=50)
    raises("no number", "needs #", lambda: run(fresh(), "barcode_series", text="A"))
    raises("accents", "accents", lambda: run(fresh(), "barcode", text="ação"))
    raises("too long", "too long", lambda: run(fresh(), "barcode", text="A" * 4000))
    raises("empty", "no text", lambda: run(fresh(), "barcode", text=" "))
    raises("letter", "turn it off", lambda: run(fresh(), "barcode", kind="qr", text="日本"))
    run(fresh(), "barcode", kind="qr", text="日本", label=False)


def test_tools_selection():
    e = drawn((0, 0, 10, 5))
    run(e, "move_by", dx=1, dy=2)
    check("move by", shapes(e), ["box (1000,2000;11000,7000)"])
    run(e, "move_by", dx=20, copy=True)
    check("copy by", len(shapes(e)), 2)
    e = drawn((0, 0, 10, 5))
    run(e, "move_to", x=0, y=0)
    check("move to center", shapes(e), ["box (-5000,-2500;5000,2500)"])
    run(e, "move_to", x=1, y=1, ref="corner")
    check("move to corner", shapes(e), ["box (1000,1000;11000,6000)"])
    run(e, "rotate_by", a=45)
    near("rotate area", area(e), 50)
    check("rotate center", e.cell.dbbox().center().to_s(), "6,3.5")
    run(e, "scale", f=2)
    near("scale", area(e), 200)

    e = drawn((0, 0, 1, 1))
    run(e, "array", nx=3, ny=2, px=5, py=4)
    check("array", (len(shapes(e)), e.cell.dbbox().to_s()), (6, "(0,0;11,5)"))
    e = drawn((0, 0, 1, 1))
    e.action("make_cell", "A")
    run(e, "array", nx=3, ny=2, px=5, py=4)
    check("array of a cell", ([i.is_regular_array() for i in e.cell.each_inst()], e.cell.dbbox().to_s()), ([True], "(0,0;11,5)"))
    run(e, "resolve_arrays")
    check("resolved", ([i.is_regular_array() for i in e.cell.each_inst()], e.cell.dbbox().to_s()), ([False] * 6, "(0,0;11,5)"))
    check("resolved selected", state(e)["selected"], 6)
    run(e, "move_up")
    check("move up", (len(shapes(e)), area(e)), (6, 6.0))
    e = drawn((10, -1, 12, 1))
    run(e, "polar_array", x=0, y=0, n=4, a=90)
    check("polar", (len(shapes(e)), e.cell.dbbox().to_s()), (4, "(-12,-12;12,12)"))

    boxes = ((0, 0, 2, 2), (5, 3, 6, 9), (20, 1, 24, 2))
    for to, get in (("left", lambda b: b.left), ("right", lambda b: b.right), ("top", lambda b: b.top), ("bottom", lambda b: b.bottom),
                    ("center", lambda b: b.center().x), ("middle", lambda b: b.center().y)):
        e = drawn(*boxes)
        run(e, "align", to=to)
        check("align " + to, len({get(s.dbbox()) for s in e.cell.shapes(0).each()}), 1)
    e = drawn(*boxes)
    run(e, "distribute")
    spread = sorted((s.dbbox() for s in e.cell.shapes(0).each()), key=lambda b: b.left)
    check("distribute", [(b.left, b.right) for b in spread], [(0, 2), (10.5, 11.5), (20, 24)])
    run(e, "distribute", gap=1)
    spread = sorted((s.dbbox() for s in e.cell.shapes(0).each()), key=lambda b: b.left)
    check("distribute by gap", [b.left for b in spread], [0, 3, 5])

    for tool, values, expected in (
            ("size_xy", {"dx": 1, "dy": 0}, 60), ("chamfer", {"d": 1}, 48), ("outline", {"w": 1}, 26),
            ("outline", {"w": 1, "side": "out"}, 34), ("bounding_box", {}, 50), ("snap", {"g": 4}, 48),
            ("simplify", {}, 50), ("fill_holes", {}, 50), ("trapezoids", {}, 50), ("cut_at", {"at": 3}, 50)):
        e = drawn((0, 0, 10, 5))
        run(e, tool, **values)
        near(tool, area(e), expected)
    check("cut", shapes(e), ["box (0,0;3000,5000)", "box (3000,0;10000,5000)"])
    e = fresh()
    run(e, "ring")
    run(e, "fill_holes")
    near("holes filled", area(e), 314.16)
    e = drawn((0, 0, 10, 10), (5, 5, 14, 14))
    run(e, "xor_selection")
    check("xor", area(e), 131.0)
    e = drawn((0, 0, 10, 10), (5, 5, 14, 14))
    run(e, "separate")
    check("separate", (area(e), len(shapes(e))), (100.0, 2))
    e = drawn((0, 0, 1, 1))
    run(e, "change_layer", layer="2/0", copy=True)
    check("copy to layer", (len(shapes(e)), len(shapes(e, 2))), (1, 1))
    run(e, "change_layer", layer="3/0")
    check("to layer", (len(shapes(e, 2)), len(shapes(e, 3))), (0, 1))
    raises("nothing selected", "Nothing is selected", run, fresh(), "move_by", dx=1)
    raises("one to align", "two or more", run, drawn((0, 0, 1, 1)), "align")

    e = fresh()
    e.choose_pcell("NIST_LithoToolbox", "Ring_Disk")
    e.tap(500, 500)
    e.set_mode("select")
    e.action("select_all")
    run(e, "to_static")
    check("static", [i.cell.is_proxy() for i in e.cell.each_inst()], [False])
    e.action("undo")
    check("static undone", [i.cell.is_proxy() for i in e.cell.each_inst()], [True])


def test_tools_layers():
    e = drawn((0, 0, 10, 10))
    e.cell.shapes(e.layout.find_layer(2, 0)).insert(pya.DBox(5, 0, 15, 10))
    for op, expected in (("and", 50), ("not", 50), ("xor", 100), ("or", 150)):
        text = run(e, "layer_boolean", a="1/0", b="2/0", op=op, result="9/0")
        check("boolean " + op, area(e, 9), float(expected))
        check("boolean text", str(expected) in text)
        e.action("undo")
        check("boolean undone", e.layout.find_layer(9, 0) is None or shapes(e, 9) == [])
    run(e, "layer_size", layer="1/0", d=1, result="9/0")
    check("layer size", area(e, 9), 144.0)
    run(e, "layer_copy", layer="9/0", result="10/0")
    check("layer copy", area(e, 10), 144.0)
    run(e, "layer_merge", layer="9/0", result="11/0")
    check("layer merge", area(e, 11), 144.0)
    run(e, "layer_clear", layer="9/0")
    check("layer clear", shapes(e, 9), [])
    run(e, "layer_edit", layer="10/0", new="metal (20/5)")
    state(e)
    check("layer edit", "metal 20/5" in [node.source.split("@")[0] for node in e.view.each_layer()], True)
    raises("existing layer", "already exists", run, e, "layer_edit", layer="1/0", new="2/0")
    check("empty layers", run(e, "layers_unused"), "Layers deleted: 2")
    check("layers left", [i.layer for i in e.layout.layer_infos()], [1, 2, 20, 11])
    check("listed layers", len(e._layers()), 4)
    e.action("undo")

    e = drawn((0, 0, 21, 11))
    check("fill", run(e, "fill", area="1/0", w=1, h=1, s=1, m=1, result="5/0"), "Boxes placed: 50")
    check("fill area", area(e, 5), 50.0)
    check("fill margin", e.cell.dbbox(e.layout.find_layer(5, 0)).inside(pya.DBox(1, 1, 20, 10)))
    raises("fill too large", "do not fit", run, e, "fill", area="1/0", w=100, h=100, result="6/0")


def test_tools_cells():
    e = drawn((0, 0, 10, 10))
    e.action("make_cell", "A")
    run(e, "cell_copy", cell="A", name="B")
    check("copy", e.layout.cell("B").dbbox().to_s(), "(0,0;10,10)")
    e.layout.cell("B").shapes(0).insert(pya.DBox(0, 0, 20, 20))
    check("replace", run(e, "cell_replace", cell="A", by="B"), "Instances changed: 1")
    check("replaced", e.cell.dbbox().to_s(), "(0,0;20,20)")
    raises("recursive", "inside itself", run, e, "cell_replace", cell="B", by="TOP")
    check("not changed", e.cell.dbbox().to_s(), "(0,0;20,20)")
    check("unused", run(e, "cells_unused"), "Cells deleted: 1")
    e.action("undo")
    e.show_cell(e.layout.cell("B").cell_index())
    run(e, "cell_origin", to="center")
    check("origin", (e.cell.dbbox().to_s(), e.layout.cell("TOP").dbbox().to_s()), ("(-10,-10;10,10)", "(0,0;20,20)"))
    run(e, "cell_transform", a=90, dx=5)
    check("transform", e.cell.dbbox().to_s(), "(-5,-10;15,10)")
    e.show_cell(e.layout.cell("TOP").cell_index())
    run(e, "cell_clip", name="C", x1=0, y1=0, x2=10, y2=5)
    check("clip", e.layout.cell("C").dbbox().to_s(), "(5,0;10,5)")
    run(e, "cell_flatten", cell="TOP")
    check("flatten", (len(list(e.cell.each_inst())), len(shapes(e))), (0, 2))
    run(e, "cell_clear", cell="TOP")
    check("clear", e.cell.is_empty())

    e = fresh()
    e.choose_pcell("NIST_LithoToolbox", "Ring_Disk")
    e.tap(500, 500)
    before = e.cell.dbbox().to_s()
    check("all static", run(e, "cells_static"), "PCells converted: 1")
    check("no proxies", (any(c.is_proxy() for c in e.layout.each_cell()), e.cell.dbbox().to_s()), (False, before))


def test_tools_analysis():
    e = drawn((0, 0, 10, 5), (20, 0, 21, 1))
    e.cell.shapes(0).insert(pya.DText("label", 1, 1))
    check("stats", "1/0: shapes: 3" in run(e, "stats"))
    text = run(e, "area_selection")
    check("area", "polygons: 2, area 51 µm², perimeter 34 µm" in text or text)
    check("area of layers", "area 51 µm²" in run(e, "area_layers"))
    text = run(e, "density", layer="1/0", w=10)
    check("density", "Highest: 100.0%" in text and "Whole cell: 48.6%" in text or text)
    run(e, "search", layer="1/0", by="area", min=1, max=1)
    result = state(e)["drc"]
    check("search", (result["check"], result["rules"][0]["count"]), (False, 1))
    e.drc_go(0, 0)
    check("search shown", state(e)["drc"]["text"], "1 µm²")
    run(e, "search_text", text="lab*")
    check("text", state(e)["drc"]["rules"][0]["count"], 1)
    run(e, "clear_results")
    check("cleared", state(e)["drc"]["rules"], None)

    e = drawn((0, 0, 10, 1), (0, 5, 10, 6))
    e.cell.shapes(e.layout.find_layer(2, 0)).insert(pya.DBox(9, 0, 10, 1))
    e.cell.shapes(e.layout.find_layer(3, 0)).insert(pya.DBox(9, 0, 10, 20))
    e.view.clear_selection()
    e.set_mode("select")
    e.tap(510, 495)
    check("net picked", state(e)["selected"], 1)
    run(e, "trace_net", stack="1/0, 2/0, 3/0")
    check("net", [r["count"] for r in state(e)["drc"]["rules"]], [1, 1, 1])


def test_tools_view():
    e = drawn((0, 0, 10, 5))
    run(e, "goto", x=5, y=2, w=10)
    check("goto", (round(e.view.box().width(), 6), e.view.box().center().to_s()), (10.0, "5,2"))
    run(e, "bookmark", name="here")
    run(e, "zoom_in")
    check("zoom in", round(e.view.box().width(), 6), 5.0)
    run(e, "zoom_out")
    e.fit()
    run(e, "bookmark_goto", name="here")
    check("bookmark", round(e.view.box().width(), 6), 10.0)
    run(e, "levels", n="1")
    check("levels", e.view.max_hier_levels, 1)
    run(e, "levels", n="1000")
    for tool in ("show_texts", "show_grid", "show_frames", "no_stipple"):
        first = e.frame()
        run(e, tool)
        run(e, tool)
        check(tool, e.frame() == first)
    run(e, "no_stipple")
    check("stipple changes the image", e.frame() != first)
    for kind in ("box", "ellipse", "cross", "arrow", "measure", "ruler"):
        run(e, "ruler_style", kind=kind)
        e.action("clear_rulers")
        drag(e, (100, 100), (200, 300))
        found = list(e.view.each_annotation())
        check("ruler " + kind, len(found), 1)
        check("ruler style " + kind, (found[0].fmt, found[0].outline) == (tools.RULERS[kind][2], getattr(tools.Annotation, tools.RULERS[kind][4])))


def test_tools_files():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.gds")
        other = pya.Layout()
        other.dbu = 0.005
        cell = other.create_cell("TOP")
        cell.shapes(other.layer(1, 0)).insert(pya.DBox(0, 0, 10, 10))
        other.write(path)
        e = drawn((0, 0, 10, 10))
        run(e, "compare", path=path)
        check("equal", sum(r["count"] for r in state(e)["drc"]["rules"]), 0)
        e.cell.shapes(0).insert(pya.DBox(20, 0, 21, 1))
        run(e, "compare", path=path)
        check("different", sum(r["count"] for r in state(e)["drc"]["rules"]), 1)
        packed = os.path.join(folder, "a.zip")
        e.save(packed)
        run(e, "compare", path=packed)
        check("equal to a Gerber", sum(r["count"] for r in state(e)["drc"]["rules"]), 0)
        run(e, "import_cell", path=packed, x=100, y=0)
        check("import of a Gerber", e.cell.dbbox().to_s(), "(0,0;121,10)")
        e.action("undo")
        run(e, "import_cell", path=path, x=100, y=0)
        check("import", (e.cell.dbbox().to_s(), state(e)["selected"]), ("(0,0;110,10)", 1))
        e.action("undo")
        check("import undone", e.cell.dbbox().to_s(), "(0,0;21,10)")
        run(e, "save_cell", path=os.path.join(folder, "cell.gds"), cell="TOP")
        saved = pya.Layout()
        saved.read(os.path.join(folder, "cell.gds"))
        check("save cell", saved.top_cell().dbbox().to_s(), "(0,0;21,10)")
        path = os.path.join(folder, "a.lyp")
        e.set_layer_color(0, 0x123456)
        run(e, "lyp_save", path=path)
        e.set_layer_color(0, 0xFFFFFF)
        run(e, "lyp_load", path=path)
        check("lyp", next(e.view.each_layer()).fill_color & 0xFFFFFF, 0x123456)
        path = os.path.join(folder, "a.png")
        run(e, "screenshot", path=path, w=400)
        with open(path, "rb") as f:
            header = f.read(24)
        check("png", (header[:4], struct.unpack(">II", header[16:])), (b"\x89PNG", (400, 400)))
        path = os.path.join(folder, "image")
        with open(path, "wb") as f:  # red over green
            f.write(struct.pack("<II", 1, 2) + struct.pack("<II", 0xFFFF0000, 0xFF00FF00))
        e = fresh()
        e.view.set_config("grid-visible", "false")
        run(e, "image", path=path, x=0, y=0, w=20)
        frame = e.frame()
        pixel = [hex(struct.unpack_from("<I", frame, 8 + 4 * (1000 * y + 500))[0]) for y in (450, 550)]
        check("image", pixel, ["0xfe0000", "0xfe00"])  # the app makes them opaque
        path = os.path.join(folder, "b.png")
        run(e, "screenshot", path=path, w=100)
        with open(path, "rb") as f:
            png = f.read()
        start = png.index(b"IDAT") + 4
        rows = zlib.decompress(png[start:start + struct.unpack(">I", png[start - 8:start - 4])[0]])
        check("image saved", [rows[301 * y + 1 + 150:][:3].hex() for y in (45, 55)], ["fe0000", "00fe00"])
        try:
            read = PixelBuffer.from_png_data(png)
        except RuntimeError:  # built without PNG, as in the app
            read = None
        check("png is valid", read is None or (read.width(), hex(read.pixel(50, 45) & 0xFFFFFF)) == (100, "0xfe0000"))
        run(e, "images_clear")
        check("no image", len(list(e.view.each_image())), 0)


def test_tools_scripts():
    e = fresh()
    check("example", run(e, "script"), "Shapes: 5")
    check("shapes", len(shapes(e)), 5)
    e.action("undo")
    check("undone", shapes(e), [])
    raises("line", "Line 3: ZeroDivisionError", run, e, "script", code="cell.shapes(0).insert(pya.DBox(0, 0, 1, 1))\n\n1 / 0")
    check("nothing left", shapes(e), [])
    raises("syntax", "Line 2: SyntaxError", run, e, "script", code="a = 1\nif:")
    check("macro", run(e, "script", code="view = pya.Application.instance().main_window().current_view()\nprint(view.active_cellview().cell.name)"), "TOP")
    check("macro view", run(e, "script", code="print(pya.LayoutView.current().active_cellview().layout().dbu, pya.CellView.active().cell.name)"), "0.001 TOP")
    limit, tools.SCRIPT_SECONDS = tools.SCRIPT_SECONDS, 0.5
    raises("endless", "Stopped after", run, e, "script", code="while True:\n    pass")
    tools.SCRIPT_SECONDS = limit
    run(e, "script", code="cell.delete()")
    check("cell deleted", state(e)["cells"]["top"] != [])
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write("print('µ')")
        check("file", run(e, "script_file", path=path), "µ")


def test_tools_failure():
    """A tool that fails after changing something leaves nothing behind, and undoes only itself."""
    e = drawn((0, 0, 1, 1))
    bad = "cell.shapes(0).insert(pya.DBox(5, 5, 6, 6))\nraise ValueError('x')"
    run(e, "script", code="cell.shapes(0).insert(pya.DBox(2, 2, 3, 3))")
    for _ in range(2):
        raises("fails", "ValueError: x", run, e, "script", code=bad)
        raises("fails early", "ValueError: y", run, e, "script", code="raise ValueError('y')")
    check("kept", len(shapes(e)), 2)
    e.set_language("pt-BR")
    titles = [t["title"] for t in json.loads(e.tools())["tools"]]
    check("portuguese", "Círculo" in titles)
    e.set_language("en-US")
    check("english", "Circle" in [t["title"] for t in json.loads(e.tools())["tools"]])
    # Every tool can at least describe its fields, even with nothing in the layout
    e = fresh()
    e.action("select_all")
    e.others = lambda: [(1, "other", fresh())]
    for name in tools.TOOLS:
        json.loads(e.tool_fields(name))
    missing = sorted(set(tools.TOOLS) - used)
    check("all tools tested", missing, [])


def solids(data):
    """Size of the scene, and volume and area of the top of each layer, for a thickness of 1 µm."""
    width, height, layers = struct.unpack_from("<ffi", data)
    at, result = 12, []
    for _ in range(layers):
        points, = struct.unpack_from("<i", data, at)
        at += 4
        volume = top = 0
        for i in range(0, points, 3):
            t = [struct.unpack_from("<6f", data, at + 24 * (i + j)) for j in range(3)]
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (p[:3] for p in t)
            volume += (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)) / 6
            nx = (by - ay) * (cz - az) - (bz - az) * (cy - ay)
            ny = (bz - az) * (cx - ax) - (bx - ax) * (cz - az)
            nz = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            if nx * t[0][3] + ny * t[0][4] + nz * t[0][5] <= 0:
                raise ValueError("a normal points inwards")
            top += nz / 2 if t[0][5] == 1 else 0
        result.append((volume, top))
        at += 24 * points
    check("mesh length", at, len(data))
    return (width, height), result


def test_3d():
    e = drawn((0, 0, 10, 10), (5, 5, 20, 10))
    ring = pya.DPolygon([pya.DPoint(30, 0), pya.DPoint(30, 10), pya.DPoint(40, 10), pya.DPoint(40, 0)])
    ring.insert_hole([pya.DPoint(33, 3), pya.DPoint(33, 7), pya.DPoint(37, 7), pya.DPoint(37, 3)])
    e.cell.shapes(e.layout.find_layer(3, 0)).insert(ring)
    layers = json.loads(e.stack_layers())
    check("layers with shapes", [(l["name"], l["base"], l["height"]) for l in layers], [("1/0", 0.0, 1.0), ("3/0", 1.0, 1.0)])
    size, found = solids(e.mesh(False))
    check("size", size, (40.0, 10.0))
    for (volume, top), expected in zip(found, (150, 84)):
        near("volume", volume, expected, 1e-5)
        near("top", top, expected, 1e-5)
    e.view.zoom_box(pya.DBox(0, 0, 5, 5))
    size, found = solids(e.mesh(True))
    check("visible size", size, (5.0, 5.0))
    near("visible volume", found[0][0], 25, 1e-5)
    check("nothing of the other layer", found[1], (0, 0))
    e.stack_set("3/0", "-0,5", "0.25")
    raises("thickness", "positive", e.stack_set, "3/0", "0", "0")
    raises("base", "invalid value", e.stack_set, "3/0", "x", "1")
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "stack.json")
        e.stack_save(path)
        other = drawn((0, 0, 1, 1), layer=2)
        other.stack_load(path)
        check("heights kept", [json.loads(other.stack_layers())[0][k] for k in ("base", "height")], [-0.5, 0.25])
    raises("empty", "nothing to show", fresh().mesh, False)

    # Curves and slanted lines, against the area of KLayout
    for library, name in (("LithoToolbox", "Ring_Disk"), ("LithoToolbox", "Grating_Coupler"), ("MEMS_NEMS", "Bolometer")):
        e = fresh()
        e.choose_pcell("NIST_" + library, name)
        e.tap(500, 500)
        _, found = solids(e.mesh(False))
        for (volume, top), (_, index, _) in zip(found, view3d.used_layers(e.view, e.cell)):
            expected = pya.Region(e.cell.begin_shapes_rec(index)).merged().area() * 1e-6
            near(name + " volume", volume, expected, 1e-4)
            near(name + " top", top, expected, 1e-4)
        # The cross section, against the parts of the line that KLayout finds inside of each layer
        for x1, y1, x2, y2 in ((-300, 0, 300, 0), (-300, -211, 300, 173), (3, 300, 0, -300)):
            line = pya.DEdge(x1, y1, x2, y2)
            length, layers = view3d.section(e.view, e.cell, line.p1, line.p2)
            near("length", length, line.length(), 1e-4)
            for _, index, _ in view3d.used_layers(e.view, e.cell):
                region = pya.Region(e.cell.begin_shapes_rec(index)).merged()
                inside = pya.Edges(line.to_itype(0.001)).inside_part(region).length() * 1e-3
                spans = layers.pop(0)[2]
                check(name + " cut", abs(sum(b - a for a, b in spans) - inside) < 0.002 * (1 + len(spans)))
                check(name + " in order", all(a < b for a, b in spans) and all(s[1] < t[0] for s, t in zip(spans, spans[1:])))
    limit, view3d.MAX_TRIANGLES = view3d.MAX_TRIANGLES, 100
    raises("too much", "visible area", e.mesh, False)
    view3d.MAX_TRIANGLES = limit


def read_stl(path):
    """Triangles of a binary STL. Fails if a solid is open, inside out or has a wrong normal."""
    with open(path, "rb") as f:
        data = f.read()
    count, = struct.unpack_from("<I", data, 80)
    check("size of the file", len(data), 84 + 50 * count)
    check("binary", not data.startswith(b"solid"))
    edges, triangles, volume, wrong = {}, [], 0.0, 0
    for i in range(count):
        v = struct.unpack_from("<12f", data, 84 + 50 * i)
        normal, a, b, c = v[:3], v[3:6], v[6:9], v[9:]
        for edge in ((a, b), (b, c), (c, a)):
            edges[edge] = edges.get(edge, 0) + 1
        u, w = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        cross = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        wrong += sum(p * q for p, q in zip(cross, normal)) < 0
        volume += sum(p * q for p, q in zip(cross, a)) / 6
        triangles.append((a, b, c))
    check("open edges", sum(n != edges.get((b, a), 0) for (a, b), n in edges.items()), 0)
    check("wrong normals", wrong, 0)
    return triangles, volume


def test_stl():
    def save(e, layers, scale="1", zoom_z="1", visible_only=False):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.stl")
            e.stl_save(path, json.dumps({"layers": layers, "scale": scale, "zoom_z": zoom_z, "visible_only": visible_only}))
            return read_stl(path)
    e = drawn((0, 0, 10, 10), (5, 5, 20, 10))
    e.cell.shapes(e.layout.find_layer(3, 0)).insert(pya.DBox(-10, 0, -5, 5))
    e.stack_layers()
    e.stack_set("1/0", "2", "0.5")
    e.stack_set("3/0", "-1", "3")
    near("volume", save(e, ["1/0", "3/0"])[1], 150 * 0.5 + 25 * 3, 1e-5)
    triangles, volume = save(e, ["1/0"], "0,001", "10")
    near("scale", volume, 150 * 0.5 * 10 * 1e-9, 1e-5)
    points = [p for t in triangles for p in t]
    for axis, (low, high) in enumerate(((0.010, 0.030), (0, 0.010), (0, 0.005))):
        near("low", min(p[axis] for p in points), low, 1e-5)
        near("high", max(p[axis] for p in points), high, 1e-5)
    e.view.zoom_box(pya.DBox(0, 0, 5, 5))
    near("visible", save(e, ["1/0"], visible_only=True)[1], 25 * 0.5, 1e-5)
    raises("nothing", "nothing to show", save, e, [])
    raises("scale 0", "positive", save, e, ["1/0"], "0")
    raises("scale text", "Scale: invalid value", save, e, ["1/0"], "x")
    raises("heights", "positive", save, e, ["1/0"], "1", "-1")
    # Parts that touch at a corner
    near("corner", save(drawn_with_stack((0, 0, 1, 1), (1, 1, 2, 2)), ["1/0"])[1], 2, 1e-5)
    limit, view3d.MAX_TRIANGLES = view3d.MAX_TRIANGLES, 10
    raises("too much", "visible area", save, e, ["1/0"])
    view3d.MAX_TRIANGLES = limit
    # All PCells that are not too large, against the area of KLayout
    done = 0
    for library in app_bridge.LIBRARIES:
        for name in pya.Library.library_by_name(library).layout().pcell_names():
            e = fresh()
            e.choose_pcell(library, name)
            e.tap(500, 500)
            layers = view3d.used_layers(e.view, e.cell)
            regions = [pya.Region(e.cell.begin_shapes_rec(index)).merged() for _, index, _ in layers]
            if not layers or sum(r.edges().count() for r in regions) > 5000:
                continue
            e.stack_layers()
            for layer, _, _ in layers:
                e.stack_set(layer, "0", "1")
            # Rounding of the points that KLayout adds at the boundary: less than 1 nm along it
            expected, perimeter = sum(r.area() for r in regions) * 1e-6, sum(r.perimeter() for r in regions) * 1e-3
            check(name + " volume", abs(save(e, [layer for layer, _, _ in layers])[1] - expected) < 1e-3 * perimeter + 1e-4 * expected)
            done += 1
    check("PCells in STL", done > 100)


def drawn_with_stack(*boxes):
    e = drawn(*boxes)
    e.stack_layers()
    return e


def test_section():
    e = drawn((0, 0, 10, 10), (10, 0, 15, 10), (30, 0, 40, 10))
    e.cell.shapes(e.layout.find_layer(2, 0)).insert(pya.DBox(-20, 2, 0, 8))

    def spans():
        result = json.loads(e.section())
        return round(result["length"], 6), [[[round(v, 6) for v in s] for s in layer["spans"]] for layer in result["layers"]]
    check("no section", state(e)["section"], None)
    e.section_start()
    check("waits", (state(e)["mode"], state(e)["section"]), ("ruler", "drawing"))
    e.tap(400, 450)
    check("one end", state(e)["section"], "drawing")
    e.tap(850, 450)  # from -10, 5 to 35, 5
    check("ready", state(e)["section"], "ready")
    check("spans", spans(), (45.0, [[[10, 25], [40, 45]], [[0, 10]]]))
    check("done", state(e)["section"], None)
    e.section_start()
    drag(e, (850, 450), (600, 450), (400, 450))
    check("backwards", (state(e)["section"], spans()), ("ready", (45.0, [[[0, 5], [20, 35]], [[35, 45]]])))
    e.section_start()
    e.set_mode("select")
    check("given up", state(e)["section"], None)
    # Along the border, and through a corner only
    top = e.cell
    check("border", [len(s[2]) <= 1 for s in view3d.section(e.view, top, pya.DPoint(0, 10), pya.DPoint(15, 10))[1]], [True, True])
    check("corner", view3d.section(e.view, top, pya.DPoint(-5, 5), pya.DPoint(5, -5))[1][0][2], [])
    diagonal = view3d.section(e.view, top, pya.DPoint(0, 0), pya.DPoint(10, 10))[1][0][2]
    check("diagonal", [[round(v, 3) for v in s] for s in diagonal], [[0, 14.142]])
    raises("short", "too short", view3d.section, e.view, top, pya.DPoint(1, 1), pya.DPoint(1, 1))


def test_messages():
    """Every message that the code raises has a translation."""
    def templates(node):
        if isinstance(node, ast.IfExp):
            return templates(node.body) + templates(node.orelse)
        if isinstance(node, ast.BinOp):  # invalid + "expected ..."
            return templates(node.right)
        if isinstance(node, ast.JoinedStr):
            return ["".join(p.value if isinstance(p, ast.Constant) else "{}" for p in node.values)]
        return [node.value] if isinstance(node, ast.Constant) else []
    root = HERE.parent.parent
    files = [HERE / f"{n}.py" for n in ("editor", "drc", "view3d", "app_bridge", "dxf", "documents")] + [root / "python" / f"{n}.py" for n in ("cnst_extended", "litho_gerber")]
    found = [t for f in files for n in ast.walk(ast.parse(f.read_text(encoding="utf-8")))
             if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) for a in n.exc.args for t in templates(a)]
    check("messages found", len(found) > 60)
    check("not translated", sorted({t for t in found if messages.portuguese(t.replace("{}", "7")) == t.replace("{}", "7")}), [])
    for english, portuguese in messages.PORTUGUESE.items():
        check("parts of " + english, english.count("{}"), portuguese.count("{}"))
    e = fresh()
    check("english kept", e.translate("Nothing is selected"), "Nothing is selected")
    e.set_language("pt")
    try:
        for english, expected in (
                ("Radius: invalid value 'x'", "Raio: valor inválido 'x'"),
                ("Line 3: not supported by the app: a.b(1)", "Linha 3: o app não aceita: a.b(1)"),
                ("Line 3: Layer: invalid value 'x': a.b(1)", "Linha 3: Camada: valor inválido 'x': a.b(1)"),
                ("Invalid value 'a' for parameter 'b': expected an integer", "Valor inválido 'a' para o parâmetro 'b': deve ser um número inteiro"),
                ("something else", "something else")):
            check("translated", e.translate(english), expected)
        for period in (0.1, 5):
            try:
                ex.grating_coupling_angle(1.55, 2.85, 1.44, period)
            except RuntimeError as error:
                text = e.translate(str(error))
                check("grating", "incompatíveis" in text and "use um período de no mínimo" in text and "at " not in text or text)
            else:
                check("grating fails", False)
    finally:
        e.set_language("en")


def test_complete_frame():
    e = fresh()
    shapes = e.cell.shapes(e.layout.find_layer(1, 0))
    for i in range(200):
        for j in range(300):
            shapes.insert(pya.Polygon.ellipse(pya.Box(i * 1000, j * 1000, i * 1000 + 700, j * 1000 + 700), 16))
    e.view.zoom_fit()
    first = e.frame()
    time.sleep(1)
    check("all shapes in the first frame", first == e.frame())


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
    if name.startswith("test_" + "".join(sys.argv[1:])):
        try:
            test()
        except Exception as e:
            traceback.print_exc()
            check(name, repr(e), "")
print("Failures:", failures)
sys.exit(1 if failures else 0)
