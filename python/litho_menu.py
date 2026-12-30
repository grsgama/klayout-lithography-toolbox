"""The menu "Litho Toolbox" of the KLayout program (pymacros/litho_menu.lym).

It has what the Android app can do and KLayout cannot: bar codes and saving as Gerber.
"""
import importlib
import locale
import math
import os
import sys

import pya

import litho_barcodes
import litho_gerber

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, "vendor")  # see install_packages.py
MENU = "litho_toolbox_menu"
_actions = []  # KLayout does not keep them
_last = {}  # title: the values typed the last time

GERBER_PORTUGUESE = {
    "There is nothing to save": "Não há nada a salvar",
    "The layout is too large for Gerber": "O layout é grande demais para Gerber",
}


def _is_portuguese():
    try:
        name = pya.QLocale.system().name()
    except AttributeError:
        name = locale.getlocale()[0] or ""
    return str(name).lower().startswith("pt")


PORTUGUESE = _is_portuguese()


def say(english, portuguese):
    return portuguese if PORTUGUESE else english


# -- The layout being shown

def _current():
    view = pya.LayoutView.current()
    cellview = view.active_cellview() if view is not None else None
    if cellview is None or not cellview.is_valid() or cellview.cell is None:
        raise ValueError(say("Open a layout first", "Abra um layout antes"))
    return view, cellview


def _editable():
    view, cellview = _current()
    if not cellview.layout().is_editable():
        raise ValueError(say("KLayout is in viewer mode: start it with 'klayout -e'",
                             "O KLayout está no modo de visualização: abra com 'klayout -e'"))
    if cellview.cell.is_proxy():
        raise ValueError(say("The cell being shown belongs to a library", "A célula mostrada é de uma biblioteca"))
    return view, cellview


def _layer(view, layout):
    """The index of the layer chosen in the list, which is added to the layout if it is not there."""
    it = view.current_layer
    node = None if it.is_null() else it.current()
    if node is None or node.has_children() or (node.source_layer < 0 and not node.source_name):
        raise ValueError(say("Choose a layer in the list first", "Escolha antes uma camada na lista"))
    if not node.visible:
        raise ValueError(say("The chosen layer is hidden", "A camada escolhida está oculta"))
    if node.source_layer < 0:
        info = pya.LayerInfo(node.source_name)
    else:
        info = pya.LayerInfo(node.source_layer, max(0, node.source_datatype), node.source_name or "")
    index = layout.find_layer(info)
    return layout.layer(info) if index is None else index


# -- Dialogs

def _convert(field, value):
    title, kind = say(*field[2:4]), field[1]
    if kind not in ("double", "int"):
        return value
    try:
        number = float(str(value).replace(",", "."))
        if not math.isfinite(number) or kind == "int" and number != int(number):
            raise ValueError
    except ValueError:
        raise ValueError(say(f"{title}: invalid value '{value}'", f"{title}: valor inválido '{value}'")) from None
    return int(number) if kind == "int" else number


class Form(pya.QDialog):
    """Asks for the fields. Stays open if run fails, so that nothing has to be typed again."""

    def __init__(self, title, fields, defaults, run):
        super().__init__(pya.Application.instance().main_window())
        self.fields, self.run, self.message = fields, run, None
        self.setWindowTitle(title)
        self.widgets = {}
        form = pya.QFormLayout(self)
        for field in fields:
            name, kind, default = field[0], field[1], defaults.get(field[0], field[4])
            if len(field) > 5:
                widget = pya.QComboBox(self)
                for value, *texts in field[5]:
                    widget.addItem(say(*texts))
                widget.setCurrentIndex([c[0] for c in field[5]].index(default))
            elif kind == "bool":
                widget = pya.QCheckBox(self)
                widget.setChecked(bool(default))
            else:
                widget = pya.QLineEdit(f"{default:.10g}" if isinstance(default, float) else str(default), self)
            self.widgets[name] = widget
            form.addRow(say(*field[2:4]), widget)
        self.error = pya.QLabel("", self)
        self.error.setWordWrap(True)
        self.error.setStyleSheet("color: #c00000")
        form.addRow(self.error)
        # A layout alone would not be placed in the form
        self.buttons = pya.QWidget(self)
        buttons = pya.QHBoxLayout(self.buttons)
        self.ok = pya.QPushButton("OK", self.buttons)
        self.ok.setDefault(True)
        cancel = pya.QPushButton(say("Cancel", "Cancelar"), self.buttons)
        self.ok.clicked = self.accept_values
        cancel.clicked = lambda *_: self.reject()
        buttons.addStretch(1)
        buttons.addWidget(self.ok)
        buttons.addWidget(cancel)
        form.addRow(self.buttons)

    def values(self):
        result = {}
        for field in self.fields:
            widget = self.widgets[field[0]]
            if len(field) > 5:
                value = field[5][widget.currentIndex][0]
            elif field[1] == "bool":
                value = widget.isChecked()
            else:
                value = widget.text
            result[field[0]] = _convert(field, value)
        return result

    def accept_values(self, *_):
        try:
            values = self.values()
            self.message = self.run(values)
        except ValueError as error:
            self.error.setText(str(error))
            return
        _last[self.windowTitle] = values
        self.accept()


def _ask(title, fields, run, **defaults):
    form = Form(title, fields, {**defaults, **_last.get(title, {})}, run)
    form.exec_()
    message = form.message
    form._destroy()
    return message


def _guarded(function):
    def run(*_):
        try:
            text = function()
        except (ValueError, OSError) as error:
            pya.MessageBox.warning("Litho Toolbox", str(error), pya.MessageBox.Ok)
        else:
            if text:
                pya.MessageBox.info("Litho Toolbox", text, pya.MessageBox.Ok)
    return run


# -- Bar codes

def _need_packages(kind):
    """QR and Data Matrix come from other packages, which install.sh gets."""
    module = {"qr": "segno", "datamatrix": "ppf.datamatrix"}.get(kind)
    if module is None:
        return
    try:
        importlib.import_module(module)
        return
    except ImportError:
        pass
    question = say("QR and Data Matrix need two small packages from pypi.org (segno and ppf.datamatrix). Download them now?",
                   "QR e Data Matrix precisam de dois pacotes pequenos do pypi.org (segno e ppf.datamatrix). Baixar agora?")
    if pya.MessageBox.question("Litho Toolbox", question, pya.MessageBox.Yes + pya.MessageBox.No) != pya.MessageBox.Yes:
        raise ValueError(say("Without the packages, only Code 128 can be used", "Sem os pacotes, só o Code 128 pode ser usado"))
    import install_packages
    try:
        install_packages.install(VENDOR)
    except OSError as error:
        raise ValueError(say(f"The packages could not be downloaded: {error}", f"Não foi possível baixar os pacotes: {error}")) from None
    importlib.invalidate_caches()
    sys.modules.pop("ppf", None)
    importlib.import_module(module)


def _draw(view, cellview, values, items):
    layout, cell = cellview.layout(), cellview.cell
    view.transaction(say("Bar codes", "Códigos de barras"))
    try:
        done, box, count = litho_barcodes.place(layout, cell, _layer(view, layout), values, items, say)
        view.add_missing_layers()
    finally:
        view.commit()
    paths = []
    for instance in done:
        path = pya.ObjectInstPath()
        path.cv_index = cellview.index()
        path.top = cell.cell_index()
        path.append_path(pya.InstElement(instance))
        paths.append(path)
    view.object_selection = paths
    # The codes are cells: with one level, only their frames would be seen
    view.max_hier_levels = max(view.max_hier_levels, 2)
    if not view.box().overlaps(view.selection_bbox()):
        view.zoom_fit_sel()
    return box, count


def barcode():
    view, cellview = _editable()
    layout = cellview.layout()
    _layer_is_chosen(view)
    center = view.box().center()
    place = [("x", "double", "Center X (µm)", "Centro X (µm)", 0), ("y", "double", "Center Y (µm)", "Centro Y (µm)", 0)]

    def run(values):
        _need_packages(values["kind"])
        box, count = _draw(view, cellview, values, [(values["text"], values["x"], values["y"])])
        return litho_barcodes.summary(layout, values, box, count, say)
    title = say(*litho_barcodes.SINGLE_TITLE)
    _last.get(title, {}).pop("x", None), _last.get(title, {}).pop("y", None)
    return _ask(title, litho_barcodes.SINGLE + place + litho_barcodes.COMMON, run, x=float(round(center.x)), y=float(round(center.y)))


def barcode_series():
    view, cellview = _editable()
    _layer_is_chosen(view)

    def run(values):
        _need_packages(values["kind"])
        items = litho_barcodes.series(cellview.layout(), values, say)
        _draw(view, cellview, values, items)
        return litho_barcodes.series_summary(items, say)
    return _ask(say(*litho_barcodes.SERIES_TITLE), litho_barcodes.SERIES + litho_barcodes.COMMON, run)


def _layer_is_chosen(view):
    """Before the window opens: it does not let the user choose one."""
    it = view.current_layer
    if it.is_null() or it.current().has_children():
        raise ValueError(say("Choose a layer in the list first", "Escolha antes uma camada na lista"))


# -- Gerber

def save_gerber():
    _view, cellview = _current()
    name = os.path.splitext(cellview.filename() or "layout")[0] + "-gerber.zip"
    path = pya.FileDialog.ask_save_file_name(say("Save the cell being shown as Gerber", "Salvar a célula mostrada como Gerber"), name, "Gerber (*.zip)")
    if not path:
        return None
    if not path.lower().endswith(".zip"):
        path += ".zip"
        # The window has only asked about the name without the extension
        if os.path.exists(path) and pya.MessageBox.question(
                "Litho Toolbox", say(f"Replace {path}?", f"Substituir {path}?"), pya.MessageBox.Yes + pya.MessageBox.No) != pya.MessageBox.Yes:
            return None
    write_gerber(cellview.layout(), cellview.cell, path)
    return say("Saved. Labels are not included, and PCells become plain shapes: also save as GDS or OASIS.",
               "Salvo. Os rótulos não são incluídos, e as PCells viram formas comuns: salve também em GDS ou OASIS.")


def write_gerber(layout, cell, path):
    """If it fails, a file that was already there stays as it was."""
    temporary = path + ".new"
    try:
        litho_gerber.write(layout, cell, temporary)
        os.replace(temporary, path)
    except ValueError as error:
        raise ValueError(say(str(error), GERBER_PORTUGUESE.get(str(error), str(error)))) from None
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


# -- Menu

def install():
    if VENDOR not in sys.path:
        sys.path.append(VENDOR)
    window = pya.Application.instance().main_window()
    if window is None:  # klayout -b
        return
    menu = window.menu()
    if menu.is_valid(MENU):
        menu.delete_item(MENU)
    _actions.clear()
    menu.insert_menu("help_menu", MENU, "Litho Toolbox")
    for name, title, function in (
            ("barcode", say(*litho_barcodes.SINGLE_TITLE), barcode),
            ("barcode_series", say(*litho_barcodes.SERIES_TITLE), barcode_series),
            ("save_gerber", say("Save as Gerber (.zip)", "Salvar como Gerber (.zip)"), save_gerber)):
        action = pya.Action()
        action.title = title + "..."
        action.on_triggered = _guarded(function)
        menu.insert_item(MENU + ".end", name, action)
        _actions.append(action)
