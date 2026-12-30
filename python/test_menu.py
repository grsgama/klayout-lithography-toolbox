"""Tests the menu "Litho Toolbox" inside the KLayout program, after install.sh:

    klayout -e -rm python/test_menu.py

Not with -z: Qt would quit when the first window closes. Without a screen, set QT_QPA_PLATFORM=offscreen. With LITHO_TEST_OUT=FOLDER, keeps there the
layout and pictures.
"""
import os
import shutil
import sys
import tempfile
import traceback
import types
import zipfile

import pya

failures = []
said = []
answer = [pya.MessageBox.No]


def check(name, value, expected=True):
    if value != expected:
        failures.append(name)
        print(f"FAILED {name}: {value!r}, expected {expected!r}")


class Messages:
    """In place of the message boxes, which would wait for somebody."""
    Ok, Yes, No = pya.MessageBox.Ok, pya.MessageBox.Yes, pya.MessageBox.No
    info = staticmethod(lambda _title, text, _buttons: said.append(("info", text)))
    warning = staticmethod(lambda _title, text, _buttons: said.append(("warning", text)))

    @staticmethod
    def question(_title, text, _buttons):
        said.append(("question", text))
        return answer[0]


def tests(folder):
    import litho_menu as m
    app = pya.Application.instance()
    window = app.main_window()
    menu = window.menu()
    m.PORTUGUESE = False
    fake = types.ModuleType("pya")
    fake.__dict__.update(pya.__dict__)
    fake.MessageBox = Messages
    m.pya = fake
    check("items", [i.split(".")[-1] for i in menu.items(m.MENU)], ["barcode", "barcode_series", "open_gerber", "save_gerber"])

    def choose(name, *steps):
        """Triggers the item. The steps are called with its window, one at a time."""
        steps = list(steps)
        timer = pya.QTimer(window)

        def tick():
            form = pya.QApplication.activeModalWidget()
            if form is None:
                return
            try:
                if not steps:
                    check(f"{name}: window closed", False)
                    form.reject()
                else:
                    steps.pop(0)(form)
            except Exception:
                check(f"{name}: {traceback.format_exc()}", False)
                form.reject()
        timer.timeout = tick
        timer.start(100)
        said.clear()
        menu.action(f"{m.MENU}.{name}").trigger()
        timer.stop()
        check(f"{name}: all steps", len(steps), 0)
        return list(said)

    check("no layout", choose("barcode"), [("warning", "Open a layout first")])
    window.create_layout(1)
    view = window.current_view()
    cellview = view.active_cellview()
    layout = cellview.layout()
    cellview.cell = layout.create_cell("TOP")
    cell = cellview.cell
    check("no layer", choose("barcode"), [("warning", "Choose a layer in the list first")])
    layer = layout.layer(5, 0)
    view.add_missing_layers()
    app.process_events()
    view.current_layer = view.begin_layers()
    view.zoom_box(pya.DBox(-500, -500, 500, 500))

    def invalid(form):
        form.widgets["m"].setText("x")
        form.ok.click()
        check("error in the window", form.error.text, "Width of the smallest square or bar (µm): invalid value 'x'")

    def valid(form):
        form.grab().save(os.path.join(folder, "window.png"))
        form.widgets["m"].setText("5")
        form.widgets["x"].setText("10,5")
        form.ok.click()
    check("one code", choose("barcode", invalid, valid), [("info", "14 × 14. Keep this area free of other shapes: 80 × 95.426 µm")])
    check("place", str(cell.dbbox()), "(-24.5,-50.426;45.5,35)")
    check("selected", view.selection_size(), 1)
    check("shapes are shown, not only the frame", view.max_hier_levels >= 2)

    def remembered(form):
        check("remembered", (form.widgets["m"].text, form.widgets["x"].text), ("5", str(round(view.box().center().x))))
        form.reject()
    check("canceled", choose("barcode", remembered), [])

    def touching(form):
        form.widgets["dx"].setText("50")
        form.ok.click()
        check("error of the series", "would touch" in form.error.text)
        check("nothing drawn", cell.child_instances(), 1)

    def series(form):
        form.widgets["dx"].setText("300")
        form.widgets["dy"].setText("300")
        form.widgets["y"].setText("-300")
        form.widgets["kind"].setCurrentIndex(1)
        form.ok.click()
    check("series", choose("barcode_series", touching, series), [("info", "9 codes, from CHIP-001 to CHIP-009, by rows")])
    check("codes", (cell.child_instances(), view.selection_size()), (10, 9))
    layout.write(os.path.join(folder, "codes.gds"))
    view.zoom_fit()
    view.save_image(os.path.join(folder, "codes.png"), 900, 600)

    codes_box = pya.Region(cell.begin_shapes_rec(layer)).bbox()
    target = os.path.join(folder, "codes-gerber")
    if os.path.exists(target + ".zip"):  # of an earlier test
        os.remove(target + ".zip")
    fake.FileDialog = types.SimpleNamespace(ask_save_file_name=lambda *_: target)
    check("saved", [k for k, _ in choose("save_gerber")], ["info"])
    with zipfile.ZipFile(target + ".zip") as saved:
        check("files", saved.namelist(), ["5_0.gbr"])
    check("asks before replacing", [k for k, _ in choose("save_gerber")], ["question"])

    m.install()
    check("installed again", ([i for i in menu.items("") if "litho" in i], len(menu.items(m.MENU))), ([m.MENU], 4))
    window.cm_undo()
    check("undo", cell.child_instances(), 1)
    window.cm_undo()
    check("undo all", (cell.child_instances(), [c.name for c in layout.each_cell()], layout.find_layer(5, 0) == layer), (0, ["TOP"], True))

    node = view.begin_layers().current().dup()
    node.visible = False
    view.set_layer_properties(view.begin_layers(), node)
    app.process_events()
    view.current_layer = view.begin_layers()

    def hidden(form):
        form.ok.click()
        check("hidden layer", form.error.text, "The chosen layer is hidden")
        form.reject()
    check("hidden layer, no message", choose("barcode", hidden), [])
    check("nothing drawn in it", cell.child_instances(), 0)

    with open(target + ".zip", "rb") as f:
        before = f.read()
    cellview.cell = layout.create_cell("EMPTY")
    answer[0] = Messages.Yes
    check("nothing to save", choose("save_gerber")[1:], [("warning", "There is nothing to save")])
    with open(target + ".zip", "rb") as f:
        check("old file kept", f.read() == before)
    check("no other files", [n for n in os.listdir(folder) if n.endswith(".new")], [])


    # Opened again in a new tab, which leaves the first one as it was
    region = pya.Region(cell.begin_shapes_rec(layer))
    fake.FileDialog = types.SimpleNamespace(ask_open_file_names=lambda *_: [target + ".zip"])
    views = window.views()
    check("opened", choose("open_gerber"), [])
    check("one more tab", window.views(), views + 1)
    opened = window.current_view().active_cellview()
    check("title", opened.name, "codes-gerber")
    check("layers", [i.to_s() for i in opened.layout().layer_infos()], ["5/0"])
    found = pya.Region(opened.cell.begin_shapes_rec(opened.layout().find_layer(5, 0)))
    check("the ten codes", (found.is_empty(), found.bbox()), (False, codes_box))
    check("first tab not changed", (region.is_empty(), sorted(c.name for c in layout.each_cell())), (True, ["EMPTY", "TOP"]))
    head = "%FSLAX24Y24*%\n%MOMM*%\n%ADD10R,1X1X0.4*%\n"
    files = {"top.gbr": head + "D10*\nX0Y0D03*\nM02*\n", "round.gbr": head + "G75*\nG36*\nX20000Y0D02*\nG03X20000Y0I-10000J0D01*\nG37*\nM02*\n"}
    for name, text in files.items():
        with open(os.path.join(folder, name), "w") as f:
            f.write(text)
    fake.FileDialog = types.SimpleNamespace(ask_open_file_names=lambda *_: [os.path.join(folder, n) for n in files])
    check("two files", choose("open_gerber"), [])
    opened = window.current_view().active_cellview()
    areas = {i.name: pya.Region(opened.cell.begin_shapes_rec(opened.layout().find_layer(i))).area() / 1e12 for i in opened.layout().layer_infos()}
    check("names of the layers", sorted(areas), ["round", "top"])
    check("arc and round hole", (abs(areas["round"] / 3.14159265 - 1) < 1e-3, abs(areas["top"] / (1 - 0.12566371) - 1) < 1e-3), (True, True))
    views = window.views()
    with open(os.path.join(folder, "notes.txt"), "w") as f:
        f.write("nothing")
    fake.FileDialog = types.SimpleNamespace(ask_open_file_names=lambda *_: [os.path.join(folder, "notes.txt")])
    check("other file", choose("open_gerber"), [("warning", "This is not a Gerber file: notes.txt")])
    with open(os.path.join(folder, "bad.gbr"), "w") as f:
        f.write(head + "D99*\nX0Y0D03*\nM02*\n")
    fake.FileDialog = types.SimpleNamespace(ask_open_file_names=lambda *_: [os.path.join(folder, "bad.gbr")])
    said_now = choose("open_gerber")
    check("bad file", len(said_now) == 1 and "D99" in said_now[0][1] or said_now)
    fake.FileDialog = types.SimpleNamespace(ask_open_file_names=lambda *_: None)
    check("canceled opening", choose("open_gerber"), [])
    check("no tab for the errors", window.views(), views)


def main():
    start.stop()
    tip = pya.QApplication.activeModalWidget()
    if tip is not None:  # KLayout shows one in new installations, and waits until this returns
        tip.reject()
        start.start(500)
        return
    kept = os.environ.get("LITHO_TEST_OUT")
    folder = kept or tempfile.mkdtemp()
    try:
        tests(folder)
    except Exception:
        check(traceback.format_exc(), False)
    finally:
        if not kept:
            shutil.rmtree(folder)
    print("Failures:", len(failures))
    sys.stdout.flush()
    pya.Application.instance().exit(1 if failures else 0)


# After the macros that run when the program starts
start = pya.QTimer(pya.Application.instance().main_window())
start.timeout = main
start.start(1500)
