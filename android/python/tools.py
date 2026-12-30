"""Tools that KLayout and LayoutEditor have in their menus, for the app.

Each tool says in which menu it goes and which values it needs; the app makes the window from
that. A tool gets the editor and its values, and may return a text to be shown.
"""
import contextlib
import ctypes
import io
import json
import math
import re
import struct
import threading
import traceback
import zlib

import pya
from klayout.lay import Annotation, CellView, Image, LayoutView

import barcodes
import dxf
import gerber

CATEGORIES = [
    ("shapes", "Draw shapes", "Desenhar formas"),
    ("selection", "Selection", "Seleção"),
    ("layers", "Layers", "Camadas"),
    ("cells", "Cells", "Células"),
    ("analysis", "Measure and analyse", "Medir e analisar"),
    ("view", "View", "Exibição"),
    ("files", "Files and images", "Arquivos e imagens"),
    ("scripts", "Python scripts", "Scripts em Python"),
]
TOOLS = {}
MAX_COPIES = 100000
SCRIPT_SECONDS = 60
language = "en"


def _(english, portuguese):
    return portuguese if language == "pt" else english


class Field:
    """kind: double, int, string, bool, layer, cell or code. default may be a function of the editor."""

    def __init__(self, name, kind, english, portuguese, default="", choices=None):
        self.name, self.kind, self.titles, self.default, self.choices = name, kind, (english, portuguese), default, choices

    def json(self, editor):
        default = self.default(editor) if callable(self.default) else self.default
        choices = self.choices(editor) if callable(self.choices) else [[_(*c[1:]), c[0]] for c in self.choices or []]
        kind = self.kind
        if kind == "layer":
            choices = [[n, n] for n in _layers(editor)]
            default = default or _current_layer(editor)
        elif kind == "cell":
            choices = [[c.name, c.name] for c in sorted(editor.layout.each_cell(), key=lambda c: c.name)]
            default = default or editor.cell.name
        if choices and default not in [c[1] for c in choices]:
            default = choices[0][1]
        if kind in ("layer", "cell"):
            kind = "string"
        return {"name": self.name, "description": _(*self.titles), "type": kind, "unit": "", "readonly": False,
                "default": default, "choices": choices}

    def convert(self, value):
        title = _(*self.titles)
        if self.kind in ("double", "int"):
            try:
                number = float(str(value).replace(",", "."))
                if not math.isfinite(number) or self.kind == "int" and number != int(number):
                    raise ValueError
            except ValueError:
                raise ValueError(_(f"{title}: invalid value '{value}'", f"{title}: valor inválido '{value}'")) from None
            return int(number) if self.kind == "int" else number
        if self.kind == "bool":
            return str(value).lower() == "true"
        return str(value)


def tool(name, category, english, portuguese, *fields, edits=True, file=None, file_name=""):
    """file: open, save, open_image or save_image. The path is then given as the value "path"."""
    def add(function):
        TOOLS[name] = {"category": category, "titles": (english, portuguese), "fields": fields, "edits": edits,
                       "file": file, "file_name": file_name, "run": function}
        return function
    return add


def catalog():
    return {
        "categories": [{"id": i, "title": _(en, pt)} for i, en, pt in CATEGORIES],
        "tools": [{"id": i, "category": t["category"], "title": _(*t["titles"]), "file": t["file"], "file_name": t["file_name"],
                   "fields": bool(t["fields"])} for i, t in TOOLS.items()],
    }


def fields(editor, name):
    return [f.json(editor) for f in TOOLS[name]["fields"]]


def values(name, given):
    result = {f.name: f.convert(given.get(f.name, "")) for f in TOOLS[name]["fields"]}
    if "path" in given:
        result["path"] = given["path"]
    return result


# -- Helpers

def _number(value, digits=6):
    text = f"{value:.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _positive(field_title, value, zero=False):
    if value < 0 or value == 0 and not zero:
        raise ValueError(_(f"{field_title}: must be positive", f"{field_title}: deve ser positivo"))


def _need(condition, english, portuguese):
    if not condition:
        raise ValueError(_(english, portuguese))


def _layers(editor):
    return [i.to_s() for i in editor.layout.layer_infos()]


def _current_layer(editor):
    with contextlib.suppress(ValueError):
        return editor.layout.get_info(editor._current_layer_index()).to_s()
    return ""


def _layer_index(editor, text, create=False):
    info = pya.LayerInfo.from_string(text.strip())
    _need(info.layer >= 0 or info.name, f"Layer: invalid value '{text}'", f"Camada: valor inválido '{text}'")
    index = editor.layout.find_layer(info)
    if index is None:
        _need(create, f"There is no layer {text}", f"Não há a camada {text}")
        index = editor.layout.insert_layer(info)
    return index


def _units(editor, value):
    return round(value / editor.layout.dbu)


def _grid_center(axis):
    def default(editor):
        grid = float(editor.view.get_config("edit-grid") or 0) or editor.layout.dbu
        center = editor.view.box().center()
        return _number(round((center.x if axis == "x" else center.y) / grid) * grid)
    return default


X = Field("x", "double", "Center X (µm)", "Centro X (µm)", _grid_center("x"))
Y = Field("y", "double", "Center Y (µm)", "Centro Y (µm)", _grid_center("y"))
POINTS = Field("n", "int", "Points per turn", "Pontos por volta", 128)


def _draw(editor, *shapes):
    """Adds shapes, in µm, to the current layer and selects them."""
    editor._check_visible_layer()
    layer = editor._current_layer_index()
    editor.set_mode("select")
    editor._select([(layer, editor.cell.shapes(layer).insert(s)) for s in shapes])


def _arc(x, y, rx, ry, start, stop, n):
    _need(3 <= n <= 10000, "Points: from 3 to 10000", "Pontos: de 3 a 10000")
    steps = max(1, math.ceil(n * abs(stop - start) / 360 - 1e-9))
    angles = (math.radians(start + (stop - start) * i / steps) for i in range(steps + 1))
    return [pya.DPoint(x + rx * math.cos(a), y + ry * math.sin(a)) for a in angles]


def _ellipse(x, y, rx, ry, n):
    return _arc(x, y, rx, ry, 0, 360, n)[:-1]


# -- Draw shapes

@tool("circle", "shapes", "Circle", "Círculo", X, Y, Field("r", "double", "Radius (µm)", "Raio (µm)", 10), POINTS)
def _circle(e, v):
    _positive(_("Radius", "Raio"), v["r"])
    _draw(e, pya.DPolygon(_ellipse(v["x"], v["y"], v["r"], v["r"], v["n"])))


@tool("ellipse", "shapes", "Ellipse", "Elipse", X, Y, Field("rx", "double", "Radius in X (µm)", "Raio em X (µm)", 20),
      Field("ry", "double", "Radius in Y (µm)", "Raio em Y (µm)", 10), POINTS)
def _ellipse_tool(e, v):
    _positive(_("Radius", "Raio"), min(v["rx"], v["ry"]))
    _draw(e, pya.DPolygon(_ellipse(v["x"], v["y"], v["rx"], v["ry"], v["n"])))


@tool("ring", "shapes", "Ring", "Anel", X, Y, Field("ro", "double", "Outer radius (µm)", "Raio externo (µm)", 10),
      Field("ri", "double", "Inner radius (µm)", "Raio interno (µm)", 8), POINTS)
def _ring(e, v):
    _need(0 < v["ri"] < v["ro"], "The inner radius must be smaller than the outer one", "O raio interno deve ser menor que o externo")
    shape = pya.DPolygon(_ellipse(v["x"], v["y"], v["ro"], v["ro"], v["n"]))
    shape.insert_hole(_ellipse(v["x"], v["y"], v["ri"], v["ri"], v["n"]))
    _draw(e, shape)


@tool("sector", "shapes", "Arc or sector", "Arco ou setor", X, Y, Field("ro", "double", "Outer radius (µm)", "Raio externo (µm)", 10),
      Field("ri", "double", "Inner radius (µm), 0 for a sector", "Raio interno (µm), 0 para um setor", 8),
      Field("a0", "double", "Start angle (°)", "Ângulo inicial (°)", 0), Field("a1", "double", "End angle (°)", "Ângulo final (°)", 90), POINTS)
def _sector(e, v):
    _need(0 <= v["ri"] < v["ro"], "The inner radius must be smaller than the outer one", "O raio interno deve ser menor que o externo")
    _need(0 < v["a1"] - v["a0"] < 360, "The end angle must be up to 360° after the start", "O ângulo final deve estar até 360° depois do inicial")
    outer = _arc(v["x"], v["y"], v["ro"], v["ro"], v["a0"], v["a1"], v["n"])
    inner = _arc(v["x"], v["y"], v["ri"], v["ri"], v["a1"], v["a0"], v["n"]) if v["ri"] else [pya.DPoint(v["x"], v["y"])]
    _draw(e, pya.DPolygon(outer + inner))


@tool("regular_polygon", "shapes", "Regular polygon", "Polígono regular", X, Y, Field("r", "double", "Radius to the corners (µm)", "Raio até os vértices (µm)", 10),
      Field("n", "int", "Sides", "Lados", 6), Field("a", "double", "Rotation (°)", "Rotação (°)", 0))
def _regular_polygon(e, v):
    _positive(_("Radius", "Raio"), v["r"])
    _need(3 <= v["n"] <= 10000, "Sides: from 3 to 10000", "Lados: de 3 a 10000")
    _draw(e, pya.DPolygon(_arc(v["x"], v["y"], v["r"], v["r"], v["a"], v["a"] + 360, v["n"])[:-1]))


WIDTH = Field("w", "double", "Width (µm)", "Largura (µm)", 20)
HEIGHT = Field("h", "double", "Height (µm)", "Altura (µm)", 10)


@tool("rounded_box", "shapes", "Box by size, with round corners", "Caixa por tamanho, com cantos redondos", X, Y, WIDTH, HEIGHT,
      Field("r", "double", "Corner radius (µm), 0 for none", "Raio dos cantos (µm), 0 para nenhum", 2), POINTS)
def _rounded_box(e, v):
    _positive(_("Size", "Tamanho"), min(v["w"], v["h"]))
    _positive(_("Corner radius", "Raio dos cantos"), v["r"], zero=True)
    _need(2 * v["r"] <= min(v["w"], v["h"]), "The corner radius is too large", "O raio dos cantos é grande demais")
    x, y, r = v["x"], v["y"], v["r"]
    if not r:
        _draw(e, pya.DBox(x - v["w"] / 2, y - v["h"] / 2, x + v["w"] / 2, y + v["h"] / 2))
        return
    dx, dy = v["w"] / 2 - r, v["h"] / 2 - r
    corners = [(dx, dy, 0), (-dx, dy, 90), (-dx, -dy, 180), (dx, -dy, 270)]
    _draw(e, pya.DPolygon([p for cx, cy, a in corners for p in _arc(x + cx, y + cy, r, r, a, a + 90, v["n"])]))


@tool("cross", "shapes", "Cross", "Cruz", X, Y, WIDTH, HEIGHT, Field("l", "double", "Line width (µm)", "Largura da linha (µm)", 2))
def _cross(e, v):
    _need(0 < v["l"] < min(v["w"], v["h"]), "The line must be narrower than the cross", "A linha deve ser mais estreita que a cruz")
    w, h, t = v["w"] / 2, v["h"] / 2, v["l"] / 2
    points = [(-w, -t), (-w, t), (-t, t), (-t, h), (t, h), (t, t), (w, t), (w, -t), (t, -t), (t, -h), (-t, -h), (-t, -t)]
    _draw(e, pya.DPolygon([pya.DPoint(v["x"] + a, v["y"] + b) for a, b in points]))


@tool("spiral", "shapes", "Spiral", "Espiral", X, Y, Field("r", "double", "Start radius (µm)", "Raio inicial (µm)", 5),
      Field("p", "double", "Pitch (µm)", "Passo (µm)", 4), Field("t", "double", "Turns", "Voltas", 3),
      Field("w", "double", "Line width (µm)", "Largura da linha (µm)", 1), POINTS)
def _spiral(e, v):
    _positive(_("Line width", "Largura da linha"), v["w"])
    _positive(_("Turns", "Voltas"), v["t"])
    _positive(_("Start radius", "Raio inicial"), v["r"], zero=True)
    _need(3 <= v["n"] and v["n"] * v["t"] <= MAX_COPIES, "Too many points, or too few", "Pontos demais, ou de menos")
    steps = max(2, math.ceil(v["n"] * v["t"]))
    points = []
    for i in range(steps + 1):
        turn = v["t"] * i / steps
        radius, angle = v["r"] + v["p"] * turn, 2 * math.pi * turn
        points.append(pya.DPoint(v["x"] + radius * math.cos(angle), v["y"] + radius * math.sin(angle)))
    _draw(e, pya.DPath(points, v["w"]))


def _points(text):
    points = []
    for item in filter(None, (t.strip() for t in text.split(";"))):
        try:
            x, y = (float(c) for c in item.split(","))
        except ValueError:
            raise ValueError(_(f"Points: invalid value '{item}'", f"Pontos: valor inválido '{item}'")) from None
        points.append(pya.DPoint(x, y))
    return points


@tool("bezier", "shapes", "Bézier curve", "Curva de Bézier",
      Field("points", "string", "Control points (x,y; x,y …)", "Pontos de controle (x,y; x,y …)", "0,0; 10,0; 10,10; 20,10"),
      Field("w", "double", "Line width (µm)", "Largura da linha (µm)", 1), Field("n", "int", "Points", "Pontos", 64))
def _bezier(e, v):
    _positive(_("Line width", "Largura da linha"), v["w"])
    _need(2 <= v["n"] <= 10000, "Points: from 2 to 10000", "Pontos: de 2 a 10000")
    control = _points(v["points"])
    _need(2 <= len(control) <= 50, "From 2 to 50 control points", "De 2 a 50 pontos de controle")
    curve = []
    for i in range(v["n"] + 1):
        t, row = i / v["n"], control
        while len(row) > 1:
            row = [a + (b - a) * t for a, b in zip(row, row[1:])]
        curve.append(row[0])
    _draw(e, pya.DPath(curve, v["w"]))


@tool("text_polygons", "shapes", "Text as polygons", "Texto em polígonos", Field("text", "string", "Text", "Texto", "ABC"), X, Y,
      Field("h", "double", "Height of the capitals (µm)", "Altura das maiúsculas (µm)", 10))
def _text_polygons(e, v):
    _positive(_("Height", "Altura"), v["h"])
    generator = pya.TextGenerator.default_generator()
    capital = generator.text("H", 0.001).bbox().height() * 0.001
    region = generator.text(v["text"], e.layout.dbu, v["h"] / capital)
    _need(not region.is_empty(), "There is nothing to draw", "Não há nada a desenhar")
    box = region.bbox()
    region.move(_units(e, v["x"]) - box.center().x, _units(e, v["y"]) - box.center().y)
    _draw(e, *(p.to_dtype(e.layout.dbu) for p in region.each()))


BARCODE = [
    Field("kind", "string", "Kind", "Tipo", "datamatrix",
          [("datamatrix", "Data Matrix", "Data Matrix"), ("qr", "QR", "QR"), ("code128", "Code 128 (bars)", "Code 128 (barras)")]),
    Field("m", "double", "Width of the smallest square or bar (µm)", "Largura do menor quadrado ou barra (µm)", 5),
    Field("h", "double", "Height of the bars, for Code 128 (µm)", "Altura das barras, no Code 128 (µm)", 100),
    Field("label", "bool", "Text below the code", "Texto embaixo do código", True),
    Field("invert", "bool", "Inverted: draw the background", "Invertido: desenhar o fundo", False),
]


def _barcode_region(e, v, text):
    """The code around 0,0, the box with the clear border that readers need, and the numbers of squares."""
    _need(text.strip(), "There is no text", "Falta o texto")
    encode, border = barcodes.KINDS[v["kind"]]
    try:
        rows = encode(text)
    except ValueError as error:
        if not text.isascii():
            _need(False, str(error), "Este tipo só aceita letras sem acento, números e sinais. Use o QR")
        _need(False, "The text is too long for this kind of code", "O texto é longo demais para este tipo de código")
    module = _units(e, v["m"])
    _need(module > 0, "The smallest square is too small", "O menor quadrado é pequeno demais")
    high = _units(e, v["h"]) if v["kind"] == "code128" else module
    _need(high > 0, "Height: must be positive", "Altura: deve ser positiva")
    columns = len(rows[0])
    left, top = -(columns * module) // 2, (len(rows) * high) // 2
    region = pya.Region()
    for y, row in enumerate(rows):
        start = None
        for x, dark in enumerate([*row, 0]):
            if dark and start is None:
                start = x
            elif not dark and start is not None:
                region.insert(pya.Box(left + start * module, top - (y + 1) * high, left + x * module, top - y * high))
                start = None
    region.merge()
    box = pya.Box(left, top - len(rows) * high, left + columns * module, top).enlarged(border * module, border * module)
    if v["label"]:
        generator = pya.TextGenerator.default_generator()
        for char in text:
            _need(char == " " or not generator.text(char, 0.001).is_empty(), f"The text below cannot have '{char}': turn it off",
                  f"O texto embaixo não aceita '{char}': desligue-o")
        size = generator.text(text, 0.001).bbox()
        # As wide as the code, but not higher than a fifth of it
        scale = min(columns * module / size.width(), max(4 * module, box.width() / 5) / size.height())
        label = generator.text(text, e.layout.dbu, scale * e.layout.dbu / 0.001)
        size = label.bbox()
        label.move(-size.center().x, box.bottom - size.top)
        region += label
        box = pya.Box(box.left, box.bottom - size.height() - border * module, box.right, box.top)
    if v["invert"]:
        region = pya.Region(box) - region
    return region, box, (columns, len(rows))


def _place_barcodes(e, v, items):
    """items: text and position in µm. Each code is a cell: it can be selected and moved as one thing."""
    e._check_visible_layer()
    layer = e._current_layer_index()
    done = []
    for text, x, y in items:
        region, box, count = _barcode_region(e, v, text)
        if len(done) == 0:
            size = box, count
        cell = e.layout.create_cell("CODE_" + re.sub("[^A-Za-z0-9_-]", "_", text)[:24])
        cell.shapes(layer).insert(region)
        done.append(e.cell.insert(pya.DCellInstArray(cell.cell_index(), pya.DTrans(x, y))))
    e.set_mode("select")
    e._select(instances=done)
    return size


@tool("barcode", "shapes", "Bar code, QR or Data Matrix", "Código de barras, QR ou Data Matrix",
      Field("text", "string", "Text", "Texto", "CHIP-001"), X, Y, *BARCODE)
def _barcode(e, v):
    box, (columns, rows) = _place_barcodes(e, v, [(v["text"], v["x"], v["y"])])
    size = f"{_number(box.width() * e.layout.dbu)} × {_number(box.height() * e.layout.dbu)} µm"
    squares = "" if v["kind"] == "code128" else f"{columns} × {rows}. "
    return squares + _("Keep this area free of other shapes: ", "Deixe esta área livre de outras formas: ") + size


@tool("barcode_series", "shapes", "Numbered series of codes", "Série numerada de códigos",
      Field("text", "string", "Text (### becomes the number)", "Texto (### vira o número)", "CHIP-###"),
      Field("start", "int", "First number", "Primeiro número", 1),
      Field("nx", "int", "Columns", "Colunas", 3), Field("ny", "int", "Rows", "Linhas", 3),
      Field("dx", "double", "Distance between columns (µm)", "Distância entre colunas (µm)", 1000),
      Field("dy", "double", "Distance between rows (µm)", "Distância entre linhas (µm)", 1000),
      Field("x", "double", "Center X of the first, at the top left (µm)", "Centro X do primeiro, em cima à esquerda (µm)", 0),
      Field("y", "double", "Center Y of the first (µm)", "Centro Y do primeiro (µm)", 0), *BARCODE)
def _barcode_series(e, v):
    _need("#" in v["text"], "The text needs # where the number goes", "O texto precisa de # no lugar do número")
    _need(v["nx"] > 0 and v["ny"] > 0 and v["nx"] * v["ny"] <= 2000, "From 1 to 2000 codes", "De 1 a 2000 códigos")
    _need(v["start"] >= 0, "The first number cannot be negative", "O primeiro número não pode ser negativo")
    items = [(re.sub("#+", lambda m, n=v["start"] + row * v["nx"] + column: str(n).zfill(len(m[0])), v["text"]),
              v["x"] + column * v["dx"], v["y"] - row * v["dy"]) for row in range(v["ny"]) for column in range(v["nx"])]
    # The last one has the most digits
    box = _barcode_region(e, v, items[-1][0])[1]
    wide, high = box.width() * e.layout.dbu, box.height() * e.layout.dbu
    _need((v["nx"] == 1 or v["dx"] >= wide) and (v["ny"] == 1 or v["dy"] >= high),
          f"The codes would touch: each one needs {_number(wide)} × {_number(high)} µm",
          f"Os códigos ficariam encostados: cada um precisa de {_number(wide)} × {_number(high)} µm")
    _place_barcodes(e, v, items)
    return _(f"{len(items)} codes, from {items[0][0]} to {items[-1][0]}, by rows",
             f"{len(items)} códigos, de {items[0][0]} a {items[-1][0]}, por linhas")


# -- Selection

def _transform(e, trans, copy=False):
    """trans: DCplxTrans or DTrans in µm."""
    shapes, instances = e._split()
    e.view.clear_object_selection()
    if copy:
        shapes = [(layer, e.cell.shapes(layer).insert(shape)) for layer, shape in shapes]
        instances = [e.cell.insert(i) for i in instances]
    for _layer, item in [*shapes, *((None, i) for i in instances)]:
        item.transform(trans)
    e._select(shapes, instances)


DX = Field("dx", "double", "Distance in X (µm)", "Distância em X (µm)", 0)
DY = Field("dy", "double", "Distance in Y (µm)", "Distância em Y (µm)", 0)
COPY = Field("copy", "bool", "Keep the original", "Manter o original", False)


@tool("move_by", "selection", "Move by a distance", "Mover por uma distância", DX, DY, COPY)
def _move_by(e, v):
    _transform(e, pya.DTrans(v["dx"], v["dy"]), v["copy"])


@tool("move_to", "selection", "Move to a position", "Mover para uma posição", Field("x", "double", "X (µm)", "X (µm)", 0), Field("y", "double", "Y (µm)", "Y (µm)", 0),
      Field("ref", "string", "Point of the selection", "Ponto da seleção", "center", [("center", "Center", "Centro"), ("corner", "Lower left corner", "Canto inferior esquerdo")]))
def _move_to(e, v):
    e._selected()
    box = e.view.selection_bbox()
    _transform(e, pya.DTrans(pya.DPoint(v["x"], v["y"]) - (box.center() if v["ref"] == "center" else box.p1)))


def _around(e, trans):
    e._selected()
    center = e.view.selection_bbox().center()
    center = pya.DVector(*(round(c / e.layout.dbu) * e.layout.dbu for c in (center.x, center.y)))
    return pya.DCplxTrans(center) * trans * pya.DCplxTrans(-center)


@tool("rotate_by", "selection", "Rotate by an angle", "Girar por um ângulo", Field("a", "double", "Angle (°), counterclockwise", "Ângulo (°), anti-horário", 45), COPY)
def _rotate_by(e, v):
    _transform(e, _around(e, pya.DCplxTrans(1, v["a"], False, 0, 0)), v["copy"])


@tool("scale", "selection", "Scale", "Mudar a escala", Field("f", "double", "Factor", "Fator", 2), COPY)
def _scale(e, v):
    _positive(_("Factor", "Fator"), v["f"])
    _transform(e, _around(e, pya.DCplxTrans(v["f"])), v["copy"])


@tool("array", "selection", "Make an array", "Criar uma matriz", Field("nx", "int", "Columns", "Colunas", 3), Field("ny", "int", "Rows", "Linhas", 3),
      Field("px", "double", "Column pitch (µm)", "Distância entre colunas (µm)", lambda e: _pitch(e, "x")),
      Field("py", "double", "Row pitch (µm)", "Distância entre linhas (µm)", lambda e: _pitch(e, "y")))
def _array(e, v):
    shapes, instances = e._split()
    _need(v["nx"] > 0 and v["ny"] > 0, "At least one column and one row", "Pelo menos uma coluna e uma linha")
    _need(v["nx"] * v["ny"] * (len(shapes) + len(instances)) <= MAX_COPIES, "Too many copies", "Cópias demais")
    e.view.clear_object_selection()
    a, b = pya.Vector(_units(e, v["px"]), 0), pya.Vector(0, _units(e, v["py"]))
    moves = [pya.Trans(a * i + b * j) for i in range(v["nx"]) for j in range(v["ny"]) if i or j]
    done, placed = list(shapes), []
    for layer, shape in shapes:
        done += [(layer, e.cell.shapes(layer).insert(shape, m)) for m in moves]
    for instance in instances:
        if instance.is_regular_array():
            array = instance.cell_inst
            placed.append(instance)
            placed += [e.cell.insert(e._moved(array, m)) for m in moves]
        else:  # one array instead of many copies, as KLayout does
            instance.a, instance.b, instance.na, instance.nb = a, b, v["nx"], v["ny"]
            placed.append(instance)
    e._select(done, placed)


def _pitch(e, axis):
    if e.view.selection_size() == 0:
        return "10"
    box = e.view.selection_bbox()
    return _number(box.width() if axis == "x" else box.height())


@tool("polar_array", "selection", "Copies around a point", "Cópias em torno de um ponto", X, Y, Field("n", "int", "Number, with the original", "Quantidade, com o original", 6),
      Field("a", "double", "Angle between them (°)", "Ângulo entre elas (°)", 60))
def _polar_array(e, v):
    shapes, instances = e._split()
    _need(0 < v["n"] and v["n"] * (len(shapes) + len(instances)) <= MAX_COPIES, "Number: too large or too small", "Quantidade: grande ou pequena demais")
    e.view.clear_object_selection()
    center = pya.DVector(v["x"], v["y"])
    done, placed = list(shapes), list(instances)
    for i in range(1, v["n"]):
        turn = pya.DCplxTrans(center) * pya.DCplxTrans(1, v["a"] * i, False, 0, 0) * pya.DCplxTrans(-center)
        for layer, shape in shapes:
            copy = e.cell.shapes(layer).insert(shape)
            copy.transform(turn)
            done.append((layer, copy))
        for instance in instances:
            copy = e.cell.insert(instance)
            copy.transform(turn)
            placed.append(copy)
    e._select(done, placed)


def _items(e):
    """The selected shapes and instances, with functions to move them."""
    shapes, instances = e._split()
    return shapes, instances, [s for _layer, s in shapes] + instances


@tool("align", "selection", "Align", "Alinhar", Field("to", "string", "Align by", "Alinhar por", "left", [
    ("left", "Left", "Esquerda"), ("center", "Center, horizontally", "Centro, na horizontal"), ("right", "Right", "Direita"),
    ("top", "Top", "Topo"), ("middle", "Center, vertically", "Centro, na vertical"), ("bottom", "Bottom", "Base")]))
def _align(e, v):
    shapes, instances, items = _items(e)
    _need(len(items) > 1, "Select two or more objects", "Selecione dois ou mais objetos")
    boxes = [i.bbox() for i in items]
    total = sum(boxes, pya.Box())
    place = {"left": lambda b: (b.left, 0), "right": lambda b: (b.right, 0), "center": lambda b: (b.center().x, 0),
             "top": lambda b: (0, b.top), "bottom": lambda b: (0, b.bottom), "middle": lambda b: (0, b.center().y)}[v["to"]]
    e.view.clear_object_selection()
    for item, box in zip(items, boxes):
        (tx, ty), (x, y) = place(total), place(box)
        item.transform(pya.Trans(tx - x, ty - y))
    e._select(shapes, instances)


@tool("distribute", "selection", "Distribute with equal spaces", "Distribuir com espaços iguais",
      Field("dir", "string", "Direction", "Direção", "x", [("x", "Horizontal", "Horizontal"), ("y", "Vertical", "Vertical")]),
      Field("gap", "string", "Space (µm), empty to keep the ends", "Espaço (µm), vazio para manter os extremos", ""))
def _distribute(e, v):
    shapes, instances, items = _items(e)
    _need(len(items) > (1 if v["gap"].strip() else 2), "Select more objects", "Selecione mais objetos")
    low, high = (lambda b: b.left, lambda b: b.right) if v["dir"] == "x" else (lambda b: b.bottom, lambda b: b.top)
    items = sorted(items, key=lambda i: low(i.bbox()))
    boxes = [i.bbox() for i in items]
    start = low(boxes[0])
    if v["gap"].strip():
        gap = Field("gap", "double", "Space", "Espaço").convert(v["gap"]) / e.layout.dbu
    else:
        gap = (max(map(high, boxes)) - start - sum(high(b) - low(b) for b in boxes)) / (len(boxes) - 1)
    e.view.clear_object_selection()
    position = start
    for item, box in zip(items, boxes):
        move = round(position) - low(box)
        item.transform(pya.Trans(move, 0) if v["dir"] == "x" else pya.Trans(0, move))
        position += high(box) - low(box) + gap
    e._select(shapes, instances)


def _each_region(e, function):
    e._merge({layer: function(r.merged()) for layer, r in e._regions().items()})


@tool("size_xy", "selection", "Size in X and Y", "Expandir em X e Y", DX, DY)
def _size_xy(e, v):
    _each_region(e, lambda r: r.sized(_units(e, v["dx"]), _units(e, v["dy"]), 2))


@tool("chamfer", "selection", "Chamfer corners", "Chanfrar cantos", Field("d", "double", "Length (µm)", "Comprimento (µm)", 1))
def _chamfer(e, v):
    _positive(_("Length", "Comprimento"), v["d"])
    size = v["d"] / e.layout.dbu

    def cut(points):
        points, result = list(points), []
        for i, p in enumerate(points):
            for q in (points[i - 1], points[(i + 1) % len(points)]):
                side = q - p
                part = min(size / side.length(), 0.5)
                result.append(pya.Point(round(p.x + side.x * part), round(p.y + side.y * part)))
        return result

    def polygons(region):
        result = pya.Region()
        for p in region.each():
            new = pya.Polygon(cut(p.each_point_hull()))
            for hole in range(p.holes()):
                new.insert_hole(cut(p.each_point_hole(hole)))
            result.insert(new)
        return result
    _each_region(e, polygons)


@tool("outline", "selection", "Turn into an outline", "Transformar em contorno", Field("w", "double", "Line width (µm)", "Largura da linha (µm)", 1),
      Field("side", "string", "Line", "Linha", "in", [("in", "Inside", "Por dentro"), ("out", "Outside", "Por fora")]))
def _outline(e, v):
    _positive(_("Line width", "Largura da linha"), v["w"])
    size = _units(e, v["w"])
    _each_region(e, lambda r: r - r.sized(-size) if v["side"] == "in" else r.sized(size) - r)


@tool("fill_holes", "selection", "Fill holes", "Preencher furos")
def _fill_holes(e, v):
    _each_region(e, lambda r: r.hulls())


@tool("bounding_box", "selection", "Replace by the bounding boxes", "Trocar pelas caixas envolventes")
def _bounding_box(e, v):
    _each_region(e, lambda r: r.extents())


@tool("simplify", "selection", "Remove small edges", "Remover arestas pequenas", Field("d", "double", "Tolerance (µm)", "Tolerância (µm)", 0.01))
def _simplify(e, v):
    _positive(_("Tolerance", "Tolerância"), v["d"])
    before = sum(r.merged().edges().count() for r in e._regions().values())
    _each_region(e, lambda r: r.smoothed(_units(e, v["d"])))
    after = sum(r.merged().edges().count() for r in e._regions().values())
    return _(f"Edges: from {before} to {after}", f"Arestas: de {before} para {after}")


@tool("snap", "selection", "Snap vertices to a grid", "Ajustar vértices à grade", Field("g", "double", "Grid (µm)", "Grade (µm)", lambda e: e.view.get_config("edit-grid")))
def _snap(e, v):
    size = _units(e, v["g"])
    _positive(_("Grid", "Grade"), size)
    _each_region(e, lambda r: r.snapped(size, size))


@tool("trapezoids", "selection", "Split into trapezoids", "Dividir em trapézios")
def _trapezoids(e, v):
    _each_region(e, lambda r: r.decompose_trapezoids_to_region())


@tool("cut_at", "selection", "Cut at a line", "Cortar em uma linha",
      Field("dir", "string", "Line", "Linha", "x", [("x", "Vertical, at X", "Vertical, em X"), ("y", "Horizontal, at Y", "Horizontal, em Y")]),
      Field("at", "double", "Position (µm)", "Posição (µm)", _grid_center("x")))
def _cut_at(e, v):
    at = _units(e, v["at"])
    result = {}
    for layer, region in e._regions().items():
        half = region.bbox()
        if v["dir"] == "x":
            half.right = max(half.left, min(at, half.right))
        else:
            half.top = max(half.bottom, min(at, half.top))
        half = pya.Region(half)
        region = region.merged()
        result[layer] = region & half
        result[layer].insert(region - half)
    e._merge(result)


@tool("xor_selection", "selection", "Largest XOR the others", "XOR do maior com os outros")
def _xor_selection(e, v):
    layer, first, rest = e._first_and_rest()
    e._merge({layer: first ^ rest})


@tool("separate", "selection", "Split the largest along the others", "Separar o maior pelos outros")
def _separate(e, v):
    layer, first, rest = e._first_and_rest()
    result = first & rest
    result.insert(first - rest)
    e._merge({layer: result})


@tool("change_layer", "selection", "Move or copy to a layer", "Mover ou copiar para uma camada", Field("layer", "layer", "Layer", "Camada"), COPY)
def _change_layer(e, v):
    shapes, _instances = e._split()
    _need(shapes, "Select shapes", "Selecione formas")
    target = _layer_index(e, v["layer"])
    e.view.clear_object_selection()
    done = []
    for layer, shape in shapes:
        if layer == target and not v["copy"]:
            done.append((layer, shape))
            continue
        done.append((target, e.cell.shapes(target).insert(shape)))
        if not v["copy"]:
            shape.delete()
    e._select(done)


@tool("resolve_arrays", "selection", "Resolve arrays into instances", "Desfazer matrizes em instâncias")
def _resolve_arrays(e, v):
    shapes, instances = e._split()
    arrays = [i for i in instances if i.is_regular_array()]
    _need(arrays, "Select arrays", "Selecione matrizes")
    _need(sum(i.na * i.nb for i in arrays) <= MAX_COPIES, "Too many copies", "Cópias demais")
    e.view.clear_object_selection()
    done = [i for i in instances if not i.is_regular_array()]
    for instance in arrays:
        for i in range(max(1, instance.na)):
            for j in range(max(1, instance.nb)):
                single = pya.CellInstArray(instance.cell_index, instance.cplx_trans)
                single.transform(pya.Trans(instance.a * i + instance.b * j))
                done.append(e.cell.insert(single))
        instance.delete()
    e._select(shapes, done)


@tool("move_up", "selection", "Take out of the cell, one level", "Tirar da célula, um nível")
def _move_up(e, v):
    _shapes, instances = e._split()
    _need(instances, "Select instances", "Selecione instâncias")
    e.view.clear_object_selection()
    for instance in instances:
        instance.flatten(1)


@tool("to_static", "selection", "PCells to static cells", "PCells em células comuns")
def _to_static(e, v):
    _shapes, instances = e._split()
    instances = [i for i in instances if i.cell.is_proxy()]
    _need(instances, "Select PCells", "Selecione PCells")
    e.view.clear_object_selection()
    new = {}
    for instance in instances:
        index = instance.cell_index
        if index not in new:
            new[index] = e.layout.convert_cell_to_static(index)
        instance.cell_index = new[index]
    e._select(instances=instances)


# -- Layers

RESULT = Field("result", "string", "Layer of the result", "Camada do resultado", lambda e: _free_layer(e))


def _free_layer(e):
    used = {i.layer for i in e.layout.layer_infos()}
    return f"{next(n for n in range(1, 100000) if n not in used)}/0"


def _region(e, text):
    return pya.Region(e.cell.begin_shapes_rec(_layer_index(e, text)))


def _put(e, text, region):
    index = _layer_index(e, text, create=True)
    e.cell.shapes(index).insert(region)
    count, area = region.count(), region.area() * e.layout.dbu ** 2
    return _(f"{text}: polygons: {count}, {_number(area, 3)} µm²", f"{text}: polígonos: {count}, {_number(area, 3)} µm²")


@tool("layer_boolean", "layers", "Boolean operation between layers", "Operação booleana entre camadas", Field("a", "layer", "Layer A", "Camada A"),
      Field("op", "string", "Operation", "Operação", "and", [("and", "A and B", "A e B"), ("not", "A without B", "A menos B"), ("xor", "A xor B", "A xor B"), ("or", "A or B", "A ou B")]),
      Field("b", "layer", "Layer B", "Camada B"), RESULT)
def _layer_boolean(e, v):
    a, b = _region(e, v["a"]), _region(e, v["b"])
    return _put(e, v["result"], {"and": a & b, "not": a - b, "xor": a ^ b, "or": a | b}[v["op"]])


LAYER = Field("layer", "layer", "Layer", "Camada")


@tool("layer_merge", "layers", "Merge a layer", "Unir as formas de uma camada", LAYER, RESULT)
def _layer_merge(e, v):
    return _put(e, v["result"], _region(e, v["layer"]).merged())


@tool("layer_size", "layers", "Size a layer", "Expandir ou encolher uma camada", LAYER, Field("d", "double", "By (µm, negative to shrink)", "Quanto (µm; negativo encolhe)", 1), RESULT)
def _layer_size(e, v):
    return _put(e, v["result"], _region(e, v["layer"]).merged().sized(_units(e, v["d"])).merged())


@tool("layer_copy", "layers", "Copy a layer", "Copiar uma camada", LAYER, RESULT)
def _layer_copy(e, v):
    source, target = _layer_index(e, v["layer"]), _layer_index(e, v["result"], create=True)
    _need(source != target, "The layers must be different", "As camadas devem ser diferentes")
    for cell in e.layout.each_cell():
        if not cell.is_proxy():
            cell.shapes(target).insert(cell.shapes(source))


ALL_CELLS = Field("all", "bool", "In all cells", "Em todas as células", False)


@tool("layer_clear", "layers", "Clear a layer", "Esvaziar uma camada", LAYER, ALL_CELLS)
def _layer_clear(e, v):
    index = _layer_index(e, v["layer"])
    e.view.clear_object_selection()
    for cell in list(e.layout.each_cell()) if v["all"] else [e.cell]:
        if not cell.is_proxy():
            cell.shapes(index).clear()


@tool("layer_edit", "layers", "Change number or name", "Mudar número ou nome", LAYER, Field("new", "string", "New layer/datatype, or name (layer/datatype)", "Nova camada/tipo, ou nome (camada/tipo)", _current_layer))
def _layer_edit(e, v):
    index, info = _layer_index(e, v["layer"]), pya.LayerInfo.from_string(v["new"].strip())
    _need(info.layer >= 0 or info.name, f"Layer: invalid value '{v['new']}'", f"Camada: valor inválido '{v['new']}'")
    other = e.layout.find_layer(info)
    _need(other in (None, index), "This layer already exists", "Essa camada já existe")
    for it in e.view.each_layer():
        if it.layer_index() == index:
            it.source = f"{info.name} {info.layer}/{info.datatype}@1" if info.name and info.layer >= 0 else info.to_s() + "@1"
    e.layout.set_info(index, info)


@tool("layers_unused", "layers", "Delete empty layers", "Apagar camadas vazias")
def _layers_unused(e, v):
    e.view.clear_object_selection()
    empty = [i for i in e.layout.layer_indexes() if all(c.shapes(i).is_empty() for c in e.layout.each_cell())]
    position = 0
    while True:
        it = e.view.begin_layers()
        it.to_sibling(position)
        if it.at_end():
            break
        if it.current().layer_index() in empty:
            e.view.delete_layer(it)
        else:
            position += 1
    for index in empty:
        e.layout.delete_layer(index)
    return _(f"Layers deleted: {len(empty)}", f"Camadas apagadas: {len(empty)}")


@tool("fill", "layers", "Fill with a pattern", "Preencher com um padrão", Field("area", "layer", "Layer to fill", "Camada a preencher"),
      Field("w", "double", "Width of the box (µm)", "Largura da caixa (µm)", 1), Field("h", "double", "Height of the box (µm)", "Altura da caixa (µm)", 1),
      Field("s", "double", "Space between boxes (µm)", "Espaço entre caixas (µm)", 1), Field("m", "double", "Margin to the border (µm)", "Margem até a borda (µm)", 1),
      Field("avoid", "string", "Layer to avoid (optional)", "Camada a evitar (opcional)", ""), RESULT)
def _fill(e, v):
    _positive(_("Size", "Tamanho"), min(v["w"], v["h"]))
    _positive(_("Space", "Espaço"), v["s"], zero=True)
    _positive(_("Margin", "Margem"), v["m"], zero=True)
    margin = _units(e, v["m"])
    region = _region(e, v["area"]).merged().sized(-margin)
    if v["avoid"].strip():
        region -= _region(e, v["avoid"]).merged().sized(margin)
    w, h, s = (_units(e, v[k]) for k in ("w", "h", "s"))
    _need(min(w, h) > 0, "The box is too small", "A caixa é pequena demais")
    target = _layer_index(e, v["result"], create=True)
    # KLayout places tiles of a box and the space after it. With half the space around the area, a box
    # may touch the border; gaps that this closes are taken out again
    half = s // 2
    region.merge()
    wide = region.sized(half)
    region = wide - (wide.sized(-half) - region)
    cell = e.layout.create_cell("FILL")
    cell.shapes(target).insert(pya.Box(half, half, half + w, half + h))
    before = _placed(e, cell)
    e.cell.fill_region(region, cell.cell_index(), pya.Box(0, 0, w + s, h + s), None)
    count = _placed(e, cell) - before
    if count == 0:
        e.layout.delete_cell(cell.cell_index())
    _need(count, "The boxes do not fit", "As caixas não cabem")
    return _(f"Boxes placed: {count}", f"Caixas inseridas: {count}")


def _placed(e, cell):
    return sum(max(1, i.na) * max(1, i.nb) for i in e.cell.each_inst() if i.cell_index == cell.cell_index())


# -- Cells

CELL = Field("cell", "cell", "Cell", "Célula")


def _cell(e, name):
    cell = e.layout.cell(name)
    _need(cell is not None, f"There is no cell '{name}'", f"Não há a célula '{name}'")
    return cell


def _new_name(e, name):
    name = name.strip()
    _need(name, "The cell needs a name", "A célula precisa de um nome")
    _need(not e.layout.has_cell(name), f"Cell '{name}' already exists", f"A célula '{name}' já existe")
    return name


def _own(cell):
    _need(not cell.is_proxy(), "Cells of a library cannot be changed", "Células de uma biblioteca não podem ser alteradas")
    return cell


@tool("cell_copy", "cells", "Copy a cell", "Copiar uma célula", CELL, Field("name", "string", "Name of the copy", "Nome da cópia", lambda e: e.layout.unique_cell_name(e.cell.name)))
def _cell_copy(e, v):
    source, name = _cell(e, v["cell"]), _new_name(e, v["name"])
    copy = e.layout.create_cell(name)
    copy.copy_shapes(source)
    copy.copy_instances(source)


@tool("cell_replace", "cells", "Replace a cell by another", "Trocar uma célula por outra", CELL, Field("by", "cell", "By", "Por"))
def _cell_replace(e, v):
    old, new = _cell(e, v["cell"]).cell_index(), _cell(e, v["by"])
    _need(old != new.cell_index(), "The cells must be different", "As células devem ser diferentes")
    inside = new.called_cells()
    e.view.clear_object_selection()
    count = 0
    for cell in list(e.layout.each_cell()):
        if cell.is_proxy():
            continue
        for instance in list(cell.each_inst()):
            if instance.cell_index == old:
                _need(cell.cell_index() != new.cell_index() and cell.cell_index() not in inside,
                      "A cell cannot be placed inside itself", "Uma célula não pode ficar dentro dela mesma")
                instance.cell_index = new.cell_index()
                count += 1
    return _(f"Instances changed: {count}", f"Instâncias trocadas: {count}")


@tool("cell_flatten", "cells", "Flatten a cell", "Achatar uma célula", CELL, Field("levels", "int", "Levels, -1 for all", "Níveis, -1 para todos", -1))
def _cell_flatten(e, v):
    cell = _own(_cell(e, v["cell"]))
    _need(v["levels"] == -1 or v["levels"] > 0, "Levels: 1 or more, or -1", "Níveis: 1 ou mais, ou -1")
    e.view.clear_object_selection()
    cell.flatten(v["levels"], False)


@tool("cell_clear", "cells", "Clear a cell", "Esvaziar uma célula", CELL)
def _cell_clear(e, v):
    cell = _own(_cell(e, v["cell"]))
    e.view.clear_object_selection()
    cell.clear()


@tool("cell_origin", "cells", "Move the origin of the cell shown", "Mudar a origem da célula mostrada",
      Field("to", "string", "New origin", "Nova origem", "corner", [("corner", "Lower left corner", "Canto inferior esquerdo"), ("center", "Center", "Centro")]))
def _cell_origin(e, v):
    box = e.cell.bbox()
    _need(not box.empty(), "The cell is empty", "A célula está vazia")
    point = box.p1 if v["to"] == "corner" else box.center()
    index = e.cell.cell_index()
    e.view.clear_object_selection()
    e.cell.transform(pya.Trans(-point.x, -point.y))
    # The places where it is used move the other way, so that nothing changes there
    for cell in list(e.layout.each_cell()):
        if not cell.is_proxy():
            for instance in list(cell.each_inst()):
                if instance.cell_index == index:
                    instance.transform(instance.cplx_trans * pya.ICplxTrans(point - pya.Point()) * instance.cplx_trans.inverted())


@tool("cell_transform", "cells", "Rotate, flip, scale or move all of the cell", "Girar, espelhar, escalar ou mover a célula toda",
      Field("a", "double", "Angle (°)", "Ângulo (°)", 0), Field("m", "bool", "Flip vertically first", "Espelhar na vertical antes", False), Field("f", "double", "Scale", "Escala", 1), DX, DY)
def _cell_transform(e, v):
    _positive(_("Scale", "Escala"), v["f"])
    e.view.clear_object_selection()
    e.cell.transform(pya.DCplxTrans(v["f"], v["a"], v["m"], v["dx"], v["dy"]))


@tool("cell_clip", "cells", "Clip an area to a new cell", "Recortar uma área em uma nova célula", Field("name", "string", "Name of the new cell", "Nome da nova célula", lambda e: e.layout.unique_cell_name("CLIP")),
      Field("x1", "double", "Left (µm)", "Esquerda (µm)", lambda e: _box_default(e, "left")), Field("y1", "double", "Bottom (µm)", "Base (µm)", lambda e: _box_default(e, "bottom")),
      Field("x2", "double", "Right (µm)", "Direita (µm)", lambda e: _box_default(e, "right")), Field("y2", "double", "Top (µm)", "Topo (µm)", lambda e: _box_default(e, "top")))
def _cell_clip(e, v):
    _need(v["x1"] < v["x2"] and v["y1"] < v["y2"], "The area is empty", "A área está vazia")
    name = _new_name(e, v["name"])
    index = e.layout.clip(e.cell.cell_index(), pya.DBox(v["x1"], v["y1"], v["x2"], v["y2"]).to_itype(e.layout.dbu))
    e.layout.rename_cell(index, name)


def _box_default(e, side):
    box = e.view.selection_bbox() if e.view.selection_size() else e.view.box()
    return _number(getattr(box, side), 3)


@tool("cells_unused", "cells", "Delete cells that are not used here", "Apagar células que não são usadas aqui")
def _cells_unused(e, v):
    e.view.clear_object_selection()
    keep = {e.cell.cell_index(), *e.cell.called_cells()}
    unused = [c.cell_index() for c in e.layout.each_cell() if c.cell_index() not in keep]
    e.layout.delete_cells(unused)
    return _(f"Cells deleted: {len(unused)}", f"Células apagadas: {len(unused)}")


@tool("cells_static", "cells", "All PCells to static cells", "Todas as PCells em células comuns")
def _cells_static(e, v):
    e.view.clear_object_selection()
    count = 0
    for proxy in [c.cell_index() for c in e.layout.each_cell() if c.is_proxy()]:
        if not e.layout.is_valid_cell_index(proxy):
            continue
        parents = [e.layout.cell(p) for p in e.layout.cell(proxy).caller_cells()]
        parents = [p for p in parents if not p.is_proxy()]
        if not parents:
            continue
        static = e.layout.convert_cell_to_static(proxy)
        for parent in parents:
            for instance in list(parent.each_inst()):
                if instance.cell_index == proxy:
                    instance.cell_index = static
        count += 1
    e.layout.cleanup([c.cell_index() for c in e.layout.each_cell() if not c.is_proxy()])
    return _(f"PCells converted: {count}", f"PCells convertidas: {count}")


# -- Measure and analyse

@tool("stats", "analysis", "Layout statistics", "Estatísticas do layout", edits=False)
def _stats(e, v):
    layout, box = e.layout, e.cell.dbbox()
    cells = list(layout.each_cell())
    lines = [
        _("Database unit", "Unidade do banco de dados") + f": {_number(layout.dbu)} µm",
        _("Cells", "Células") + f": {len(cells)} (PCells: {sum(c.is_pcell_variant() for c in cells)})",
        _("Cell shown", "Célula mostrada") + f": {e.cell.name}",
        _("Size", "Tamanho") + f": {_number(box.width(), 3)} × {_number(box.height(), 3)} µm",
        _("Hierarchy levels", "Níveis de hierarquia") + f": {e.cell.hierarchy_levels()}", "",
    ]
    for index in layout.layer_indexes():
        shapes = sum(c.shapes(index).size() for c in cells)
        lines.append(f"{layout.get_info(index).to_s()}: " + _(f"shapes: {shapes}", f"formas: {shapes}"))
    return "\n".join(lines)


def _area_lines(e, regions):
    dbu, lines = e.layout.dbu, []
    for index, region in regions:
        lines.append(f"{e.layout.get_info(index).to_s()}: " + _(
            f"polygons: {region.count()}, area {_number(region.area() * dbu * dbu, 3)} µm², perimeter {_number(region.perimeter() * dbu, 3)} µm",
            f"polígonos: {region.count()}, área {_number(region.area() * dbu * dbu, 3)} µm², perímetro {_number(region.perimeter() * dbu, 3)} µm"))
    return "\n".join(lines) or _("Nothing", "Nada")


@tool("area_selection", "analysis", "Area and perimeter of the selection", "Área e perímetro da seleção", edits=False)
def _area_selection(e, v):
    box = e.view.selection_bbox()
    text = _area_lines(e, [(i, r.merged()) for i, r in e._regions().items()])
    return text + "\n" + _("Size", "Tamanho") + f": {_number(box.width())} × {_number(box.height())} µm"


@tool("area_layers", "analysis", "Area of each layer", "Área de cada camada", edits=False)
def _area_layers(e, v):
    regions = [(i, pya.Region(e.cell.begin_shapes_rec(i)).merged()) for i in e.layout.layer_indexes()]
    return _area_lines(e, [(i, r) for i, r in regions if not r.is_empty()])


@tool("density", "analysis", "Density map", "Mapa de densidade", LAYER, Field("w", "double", "Window (µm)", "Janela (µm)", 50), edits=False)
def _density(e, v):
    region = _region(e, v["layer"]).merged()
    size, box = _units(e, v["w"]), e.cell.bbox()
    _positive(_("Window", "Janela"), size)
    _need(not box.empty(), "The cell is empty", "A célula está vazia")
    nx, ny = (max(1, math.ceil(n / size)) for n in (box.width(), box.height()))
    _need(nx * ny <= MAX_COPIES, "The window is too small", "A janela é pequena demais")
    rows = region.rasterize(box.p1, pya.Vector(size, size), nx, ny)
    # The windows at the end may be partly outside
    found = sorted((area / (min(size, box.right - box.left - i * size) * min(size, box.top - box.bottom - j * size)), i, j)
                   for j, row in enumerate(rows) for i, area in enumerate(row)
                   if box.width() > i * size and box.height() > j * size)
    total = region.area() / (box.width() * box.height())

    def show(item):
        density, i, j = item
        return f"{density:.1%} (X {_number((box.left + i * size) * e.layout.dbu, 3)}, Y {_number((box.bottom + j * size) * e.layout.dbu, 3)} µm)"
    return "\n".join([_("Whole cell", "Célula toda") + f": {total:.1%}", _("Windows", "Janelas") + f": {len(found)}",
                      _("Lowest", "Menor") + ": " + show(found[0]), _("Highest", "Maior") + ": " + show(found[-1])])


@tool("search", "analysis", "Search shapes", "Buscar formas", LAYER, Field("by", "string", "By", "Por", "area", [
    ("area", "Area (µm²)", "Área (µm²)"), ("perimeter", "Perimeter (µm)", "Perímetro (µm)"), ("bbox_width", "Width (µm)", "Largura (µm)"),
    ("bbox_height", "Height (µm)", "Altura (µm)"), ("holes", "Number of holes", "Número de furos")]),
      Field("min", "string", "From (empty for any)", "De (vazio para qualquer)", ""), Field("max", "string", "To (empty for any)", "Até (vazio para qualquer)", ""), edits=False)
def _search(e, v):
    region = _region(e, v["layer"]).merged()
    scale = {"area": e.layout.dbu ** 2, "holes": 1}.get(v["by"], e.layout.dbu)
    low, high = (Field("", "double", *t).convert(v[k]) / scale if v[k].strip() else None for k, t in (("min", ("From", "De")), ("max", ("To", "Até"))))
    low, high = (None if n is None else round(n) for n in (low, high))
    # The upper limit is not included by KLayout
    found = getattr(region, "with_" + v["by"])(low, None if high is None else high + 1, False)
    e._show_results([(_("Found in ", "Encontrados em ") + v["layer"], found)])


@tool("search_text", "analysis", "Search texts", "Buscar textos", Field("text", "string", "Text (* and ? allowed)", "Texto (aceita * e ?)", "*"), edits=False)
def _search_text(e, v):
    results = []
    for index in e.layout.layer_indexes():
        found = pya.Region()
        for text in pya.Texts(e.cell.begin_shapes_rec(index)).with_match(v["text"], False).each():
            found.insert(text.bbox().enlarged(50, 50))
        if found.count():
            found.merged_semantics = False
            results.append((e.layout.get_info(index).to_s(), found))
    e._show_results(results or [(_("Texts", "Textos"), pya.Region())])


@tool("trace_net", "analysis", "Trace a net from the selection", "Seguir a conexão da seleção",
      Field("stack", "string", "Layers, each touching the next (1/0, 2/0, 3/0)", "Camadas, cada uma ligada à seguinte (1/0, 2/0, 3/0)", lambda e: ", ".join(i.to_s() for i in e.layout.layer_infos() if i.layer >= 0)), edits=False)
def _trace_net(e, v):
    shapes = [(layer, s) for layer, s in e._split()[0] if not s.is_text()]
    _need(shapes, "Select a shape of the net", "Selecione uma forma da conexão")
    stack = [_layer_index(e, t) for t in v["stack"].split(",") if t.strip()]
    _need(len(set(stack)) == len(stack), "Each layer once only", "Cada camada uma só vez")
    regions = [pya.Region(e.cell.begin_shapes_rec(i)).merged() for i in stack]
    found = [pya.Region() for _i in stack]
    new = [pya.Region([s.polygon for layer, s in shapes if layer == index]) for index in stack]
    _need(any(not r.is_empty() for r in new), "The layer of the selection is not in the list", "A camada da seleção não está na lista")
    while any(not r.is_empty() for r in new):
        following = []
        for i, region in enumerate(regions):
            touching = new[i] + sum((new[j] for j in (i - 1, i + 1) if 0 <= j < len(stack)), pya.Region())
            following.append(region.interacting(touching).not_in(found[i]) if touching.count() else pya.Region())
        found = [f + n for f, n in zip(found, following)]
        new = following
    e._show_results([(e.layout.get_info(i).to_s(), r) for i, r in zip(stack, found)])


@tool("clear_results", "analysis", "Clear the marks", "Limpar as marcas", edits=False)
def _clear_results(e, v):
    e.drc.clear()


# -- View

@tool("goto", "view", "Go to a position", "Ir para uma posição", Field("x", "double", "X (µm)", "X (µm)", 0), Field("y", "double", "Y (µm)", "Y (µm)", 0),
      Field("w", "double", "Width of the view (µm)", "Largura da vista (µm)", lambda e: _number(e.view.box().width(), 3)), edits=False)
def _goto(e, v):
    _positive(_("Width", "Largura"), v["w"])
    e.view.zoom_box(pya.DBox(v["w"], v["w"] * e.size[1] / e.size[0]).moved(v["x"], v["y"]))


@tool("zoom_in", "view", "Zoom in", "Ampliar", edits=False)
def _zoom_in(e, v):
    e.transform_view(0, 0, 2.0, e.size[0] / 2, e.size[1] / 2)


@tool("zoom_out", "view", "Zoom out", "Reduzir", edits=False)
def _zoom_out(e, v):
    e.transform_view(0, 0, 0.5, e.size[0] / 2, e.size[1] / 2)


@tool("levels", "view", "Hierarchy levels shown", "Níveis de hierarquia mostrados", Field("n", "string", "Levels", "Níveis", lambda e: str(min(e.view.max_hier_levels, 1000)), [
    ("1000", "All", "Todos"), ("0", "Only the frame", "Só a moldura"), ("1", "1", "1"), ("2", "2", "2"), ("3", "3", "3"), ("5", "5", "5")]), edits=False)
def _levels(e, v):
    e.view.max_hier_levels = int(v["n"])


RULERS = {
    "ruler": ("Ruler", "Régua", "$D", "StyleRuler", "OutlineDiag"),
    "cross": ("Cross with coordinates", "Cruz com coordenadas", "$U,$V", "StyleCrossBoth", "OutlineDiag"),
    "measure": ("Width and height", "Largura e altura", "$X × $Y", "StyleRuler", "OutlineXY"),
    "box": ("Box", "Caixa", "W=$(abs(X)) H=$(abs(Y))", "StyleLine", "OutlineBox"),
    "ellipse": ("Ellipse", "Elipse", "W=$(abs(X)) H=$(abs(Y))", "StyleLine", "OutlineEllipse"),
    "arrow": ("Arrow", "Seta", "", "StyleArrowEnd", "OutlineDiag"),
}


@tool("ruler_style", "view", "Kind of ruler", "Tipo de régua", Field("kind", "string", "Kind", "Tipo", "ruler", [(k, r[0], r[1]) for k, r in RULERS.items()]), edits=False)
def _ruler_style(e, v):
    _english, _portuguese, label, style, outline = RULERS[v["kind"]]
    ruler = Annotation()
    ruler.fmt, ruler.fmt_x, ruler.fmt_y = label, "$X", "$Y"
    ruler.style, ruler.outline = getattr(Annotation, style), getattr(Annotation, outline)
    ruler.category = "app"
    e.view.unregister_annotation_templates("app")
    e.view.register_annotation_template(ruler, "app", Annotation.RulerModeNormal)
    last = len(e.view.annotation_templates()) - 1
    e.view.set_config("current-ruler-template", str(last))
    e.set_mode("ruler")


def _toggle(name, english, portuguese, key):
    @tool(name, "view", english, portuguese, edits=False)
    def run(e, v):
        shown = e.view.get_config(key) == "true"
        e.view.set_config(key, "false" if shown else "true")


_toggle("show_texts", "Show or hide texts", "Mostrar ou ocultar textos", "text-visible")
_toggle("show_grid", "Show or hide the grid", "Mostrar ou ocultar a grade", "grid-visible")
_toggle("show_frames", "Show or hide cell frames", "Mostrar ou ocultar molduras de células", "inst-visible")
_toggle("no_stipple", "Show layers with or without fill", "Mostrar camadas com ou sem preenchimento", "no-stipple")


@tool("bookmark", "view", "Bookmark this view (until the app is closed)", "Guardar esta vista (até fechar o app)", Field("name", "string", "Name", "Nome", lambda e: _("View", "Vista") + f" {len(e.bookmarks) + 1}"), edits=False)
def _bookmark(e, v):
    _need(v["name"].strip(), "The view needs a name", "A vista precisa de um nome")
    e.bookmarks[v["name"].strip()] = (e.cell.name, e.view.box())


@tool("bookmark_goto", "view", "Go to a bookmark", "Ir para uma vista guardada", Field("name", "string", "View", "Vista", "", lambda e: [[n, n] for n in e.bookmarks]), edits=False)
def _bookmark_goto(e, v):
    _need(v["name"] in e.bookmarks, "There are no bookmarks", "Não há vistas guardadas")
    cell, box = e.bookmarks[v["name"]]
    if cell != e.cell.name:
        e.show_cell(_cell(e, cell).cell_index())
    e.view.zoom_box(box)


# -- Files and images

@tool("import_cell", "files", "Import a file as a cell", "Importar um arquivo como célula", X, Y,
      Field("unit", "string", "Unit, for DXF only", "Unidade, só para DXF", "1.0", [(str(size), n, n) for n, size, _code in dxf.UNITS]), file="open")
def _import_cell(e, v):
    other = pya.Layout()
    with (gerber if gerber.is_gerber(v["path"]) else dxf).readable(v["path"]) as source:
        other.read(source, dxf.load_options({"unit": v["unit"]}))
    tops = other.top_cells()
    _need(tops, "The file is empty", "O arquivo está vazio")
    # In the unit of this layout before the copy
    done = []
    for top in tops:
        cell = e.layout.create_cell(top.name)
        cell.copy_tree(top)
        done.append(e.cell.insert(pya.DCellInstArray(cell.cell_index(), pya.DTrans(v["x"], v["y"]))))
    e.set_mode("select")
    e._select(instances=done)
    return _("Cells placed: ", "Células inseridas: ") + ", ".join(i.cell.name for i in done)


def _differences(e, layout, cell, tolerance):
    """Of the cell being shown to a cell of another layout: name of the layer, what is only here, only there."""
    infos = {}
    for info in [*e.layout.layer_infos(), *layout.layer_infos()]:
        # The same layer may have a name in only one of them
        infos.setdefault(info.name if info.is_named() else (info.layer, info.datatype), info)
    result = []
    for info in sorted(infos.values(), key=lambda i: (i.layer, i.datatype, i.name)):
        a, b = (one.find_layer(info) for one in (e.layout, layout))
        a = pya.Region() if a is None else pya.Region(e.cell.begin_shapes_rec(a))
        b = pya.Region() if b is None else pya.Region(cell.begin_shapes_rec(b), pya.ICplxTrans(layout.dbu / e.layout.dbu))
        if a.is_empty() and b.is_empty():
            continue
        size = _units(e, tolerance / 2) if tolerance > 0 else 0
        result.append((info.to_s(), *((d.sized(-size).sized(size) if size else d) for d in (a - b, b - a))))
    return result


@tool("compare", "files", "Compare with a file (XOR)", "Comparar com um arquivo (XOR)", Field("t", "double", "Tolerance (µm)", "Tolerância (µm)", 0), edits=False, file="open")
def _compare(e, v):
    other = pya.Layout()
    with (gerber if gerber.is_gerber(v["path"]) else dxf).readable(v["path"]) as source:
        other.read(source, dxf.load_options({}))
    tops = [c for c in other.top_cells() if c.name == e.cell.name] or other.top_cells()
    _need(len(tops) == 1, "The file must have one top cell", "O arquivo deve ter uma só célula de topo")
    results = [(name, (here + there).merged()) for name, here, there in _differences(e, other, tops[0], v["t"])]
    e._show_results(results or [("XOR", pya.Region())])


def _other_layouts(e):
    others = e.others()
    _need(others, "Open the other layout first, in another tab", "Abra antes o outro layout, em outra aba")
    names = [name for _number, name, _editor in others]
    return [[name if names.count(name) == 1 else f"{name} ({names[:i + 1].count(name)})", str(number)]
            for i, (number, name, _editor) in enumerate(others)]


@tool("compare_open", "files", "Compare with another open layout (XOR)", "Comparar com outro layout aberto (XOR)",
      Field("other", "string", "Layout (the cell shown in it)", "Layout (a célula mostrada nele)", choices=_other_layouts),
      Field("t", "double", "Tolerance (µm)", "Tolerância (µm)", 0), edits=False)
def _compare_open(e, v):
    found = [(name, editor) for number, name, editor in e.others() if str(number) == v["other"]]
    _need(found, "This layout is not open any more", "Este layout não está mais aberto")
    title, other = found[0]
    results = []
    for name, here, there in _differences(e, other.layout, other.cell, v["t"]):
        if here.is_empty() and there.is_empty():
            results.append((name, here))
        if not here.is_empty():
            results.append((_(f"{name}: only here", f"{name}: só neste"), here))
        if not there.is_empty():
            results.append((_(f"{name}: only in {title}", f"{name}: só em {title}"), there))
    e._show_results(results or [("XOR", pya.Region())])
    if all(region.is_empty() for _name, region in results):
        return _(f"No differences between {e.cell.name} and {other.cell.name} ({title}). Labels are not compared.",
                 f"Nenhuma diferença entre {e.cell.name} e {other.cell.name} ({title}). Os rótulos não são comparados.")


@tool("save_cell", "files", "Save one cell as GDS", "Salvar uma célula em GDS", CELL, edits=False, file="save", file_name="cell.gds")
def _save_cell(e, v):
    options = pya.SaveLayoutOptions()
    options.format = "GDS2"
    options.add_cell(_cell(e, v["cell"]).cell_index())
    e.layout.write(v["path"], options)


@tool("lyp_save", "files", "Save layer colors (.lyp)", "Salvar cores das camadas (.lyp)", edits=False, file="save", file_name="layers.lyp")
def _lyp_save(e, v):
    e.view.save_layer_props(v["path"])


@tool("lyp_load", "files", "Open layer colors (.lyp)", "Abrir cores das camadas (.lyp)", edits=False, file="open")
def _lyp_load(e, v):
    e.view.load_layer_props(v["path"], True)
    e._update_layers()


@tool("screenshot", "files", "Save the view as an image (.png)", "Salvar a vista como imagem (.png)", Field("w", "int", "Width (pixels)", "Largura (pixels)", 1920), edits=False, file="save_image", file_name="layout.png")
def _screenshot(e, v):
    _need(16 <= v["w"] <= 8000, "Width: from 16 to 8000", "Largura: de 16 a 8000")
    height = max(1, round(v["w"] * e.size[1] / e.size[0]))
    with open(v["path"], "wb") as f:
        f.write(_png(e.view.get_pixels(v["w"], height)))


def _png(pixels):
    """The KLayout of the app is built without libpng."""
    width, height, data = pixels.width(), pixels.height(), pixels.to_bytes()[8:]
    rgb = bytearray(3 * width * height)
    for i in range(3):  # from BGRA
        rgb[i::3] = data[2 - i::4]
    rows = b"".join(b"\0" + rgb[3 * width * y:3 * width * (y + 1)] for y in range(height))

    def chunk(name, content):
        return struct.pack(">I", len(content)) + name + content + struct.pack(">I", zlib.crc32(name + content))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


@tool("image", "files", "Add a background image", "Inserir imagem de fundo", X, Y, Field("w", "double", "Width (µm)", "Largura (µm)", 100), edits=False, file="open_image")
def _image(e, v):
    """The app gives the image as width and height, then ARGB pixels: little-endian int32."""
    _positive(_("Width", "Largura"), v["w"])
    with open(v["path"], "rb") as f:
        width, height = struct.unpack("<II", f.read(8))
        data = f.read()
    # KLayout's rows go from the bottom to the top
    rows = [data[4 * width * y:4 * width * (y + 1)] for y in reversed(range(height))]
    data = b"".join(rows)
    channels = [[float(b) for b in data[channel::4]] for channel in (2, 1, 0)]
    image = Image(width, height, *channels)
    image.pixel_width = image.pixel_height = v["w"] / width
    image.min_value, image.max_value = 0.0, 255.0
    image.trans = pya.DCplxTrans(1, 0, False, v["x"] - v["w"] / 2, v["y"] - v["w"] * height / width / 2)
    e.view.insert_image(image)


@tool("images_clear", "files", "Remove the images", "Remover as imagens", edits=False)
def _images_clear(e, v):
    e.view.clear_images()


# -- Scripts

EXAMPLE = """# view, layout and cell are the ones shown
layer = layout.layer(1, 0)
for i in range(5):
    cell.shapes(layer).insert(pya.DBox(i * 10, 0, i * 10 + 5, 20))
print("Shapes:", cell.shapes(layer).size())
"""


class _Current:
    """What macros use to reach the layout: pya.Application.instance().main_window().current_view()."""

    def __init__(self, view):
        self.view = view

    def instance(self):
        return self

    main_window = instance

    def current_view(self):
        return self.view


def _run(e, code, name):
    output = io.StringIO()
    current = _Current(e.view)
    # As in KLayout, for macros made for it
    pya.Application = pya.MainWindow = current
    for owner, attribute, value in ((LayoutView, "current", lambda: e.view), (CellView, "active", lambda: e.view.active_cellview())):
        with contextlib.suppress(AttributeError, TypeError):
            setattr(owner, attribute, staticmethod(value))
    for kind in (LayoutView, CellView, Annotation, Image):
        if not hasattr(pya, kind.__name__):
            setattr(pya, kind.__name__, kind)
    thread = threading.get_ident()
    timer = threading.Timer(SCRIPT_SECONDS, lambda: ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread), ctypes.py_object(TimeoutError)))
    space = {"__name__": "__main__", "pya": pya, "view": e.view, "layout": e.layout, "cell": e.cell}
    e.view.clear_object_selection()
    timer.start()
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            exec(compile(code, name, "exec"), space)
    except TimeoutError:
        raise RuntimeError(_(f"Stopped after {SCRIPT_SECONDS} s", f"Interrompido após {SCRIPT_SECONDS} s")) from None
    except (Exception, SystemExit) as error:
        if not isinstance(error, SystemExit):
            lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == name]
            line = getattr(error, "lineno", None) or (lines[-1] if lines else 0)
            raise RuntimeError(_("Line", "Linha") + f" {line}: {type(error).__name__}: {error}") from None
    finally:
        timer.cancel()
    return output.getvalue().strip() or _("Done", "Concluído")


@tool("script", "scripts", "Write and run", "Escrever e executar", Field("code", "code", "Script", "Script", lambda e: e.script or EXAMPLE))
def _script(e, v):
    e.script = v["code"]
    return _run(e, v["code"], "script")


@tool("script_file", "scripts", "Run a file (.py)", "Executar um arquivo (.py)", file="open")
def _script_file(e, v):
    with open(v["path"], encoding="utf-8-sig") as f:
        return _run(e, f.read(), "script")


def catalog_json():
    return json.dumps(catalog())
