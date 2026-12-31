"""Bar codes, QR and Data Matrix, for the menu of KLayout (litho_menu.py) and the Android app.

QR and Data Matrix come from the packages segno and ppf.datamatrix (see install_packages.py).
In all functions, values is a dictionary with the fields below, and say chooses between the
English and the Portuguese text.
"""
import re

import pya

# Of Code 128: widths of bar, space, bar, space, bar, space, for each value
CODE128 = """212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222
123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121
111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331
231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421
141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212
124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131
311141 411131""".split()
START_B, START_C, STOP = "211214", "211232", "2331112"


def datamatrix(text):
    from ppf.datamatrix import DataMatrix
    if not text.isascii():
        raise ValueError("Data Matrix: only letters without accents, digits and signs")
    return DataMatrix(text).matrix


def qr(text):
    import segno
    return [list(row) for row in segno.make_qr(text, error="m").matrix]


def code128(text):
    if not all(" " <= c <= "~" for c in text):
        raise ValueError("Code 128: only letters without accents, digits and signs")
    if text.isdigit() and len(text) % 2 == 0:  # two digits in each symbol
        start, pattern, values = 105, START_C, [int(text[i:i + 2]) for i in range(0, len(text), 2)]
    else:
        start, pattern, values = 104, START_B, [ord(c) - 32 for c in text]
    check = (start + sum(i * v for i, v in enumerate(values, 1))) % 103
    widths = pattern + "".join(CODE128[v] for v in [*values, check]) + STOP
    return [[bit for i, width in enumerate(widths) for bit in [1 - i % 2] * int(width)]]


# Name: (function, clear modules that readers need around the code)
KINDS = {"datamatrix": (datamatrix, 1), "qr": (qr, 4), "code128": (code128, 10)}

# Name, kind, English, Portuguese, default, and the choices: value, English, Portuguese
SINGLE_TITLE = ("Bar code, QR or Data Matrix", "Código de barras, QR ou Data Matrix")
SINGLE = [("text", "string", "Text", "Texto", "CHIP-001")]
SERIES_TITLE = ("Numbered series of codes", "Série numerada de códigos")
SERIES = [
    ("text", "string", "Text (### becomes the number)", "Texto (### vira o número)", "CHIP-###"),
    ("start", "int", "First number", "Primeiro número", 1),
    ("nx", "int", "Columns", "Colunas", 3), ("ny", "int", "Rows", "Linhas", 3),
    ("dx", "double", "Distance between columns (µm)", "Distância entre colunas (µm)", 1000),
    ("dy", "double", "Distance between rows (µm)", "Distância entre linhas (µm)", 1000),
    ("x", "double", "Center X of the first, at the top left (µm)", "Centro X do primeiro, em cima à esquerda (µm)", 0),
    ("y", "double", "Center Y of the first (µm)", "Centro Y do primeiro (µm)", 0),
]
COMMON = [
    ("kind", "string", "Kind", "Tipo", "datamatrix",
     [("datamatrix", "Data Matrix", "Data Matrix"), ("qr", "QR", "QR"), ("code128", "Code 128 (bars)", "Code 128 (barras)")]),
    ("m", "double", "Width of the smallest square or bar (µm)", "Largura do menor quadrado ou barra (µm)", 5),
    ("h", "double", "Height of the bars, for Code 128 (µm)", "Altura das barras, no Code 128 (µm)", 100),
    ("label", "bool", "Text below the code", "Texto embaixo do código", True),
    ("invert", "bool", "Inverted: draw the background", "Invertido: desenhar o fundo", False),
]


def _need(condition, text):
    if not condition:
        raise ValueError(text)


def _number(value):
    text = f"{value:.6f}"
    return text.rstrip("0").rstrip(".")


def region(layout, values, text, say):
    """The code around 0,0, the box with the clear border that readers need, and the numbers of squares."""
    _need(text.strip(), say("There is no text", "Falta o texto"))
    encode, border = KINDS[values["kind"]]
    try:
        rows = encode(text)
    except ValueError as error:
        if not text.isascii():
            _need(False, say(str(error), "Este tipo só aceita letras sem acento, números e sinais. Use o QR"))
        _need(False, say("The text is too long for this kind of code", "O texto é longo demais para este tipo de código"))
    module = round(values["m"] / layout.dbu)
    _need(module > 0, say("The smallest square is too small", "O menor quadrado é pequeno demais"))
    high = round(values["h"] / layout.dbu) if values["kind"] == "code128" else module
    _need(high > 0, say("Height: must be positive", "Altura: deve ser positiva"))
    columns = len(rows[0])
    left, top = -(columns * module) // 2, (len(rows) * high) // 2
    shapes = pya.Region()
    for y, row in enumerate(rows):
        start = None
        for x, dark in enumerate([*row, 0]):
            if dark and start is None:
                start = x
            elif not dark and start is not None:
                shapes.insert(pya.Box(left + start * module, top - (y + 1) * high, left + x * module, top - y * high))
                start = None
    shapes.merge()
    box = pya.Box(left, top - len(rows) * high, left + columns * module, top).enlarged(border * module, border * module)
    if values["label"]:
        generator = pya.TextGenerator.default_generator()
        for char in text:
            _need(char == " " or not generator.text(char, 0.001).is_empty(),
                  say(f"The text below cannot have '{char}': turn it off", f"O texto embaixo não aceita '{char}': desligue-o"))
        size = generator.text(text, 0.001).bbox()
        # As wide as the code, but not higher than a fifth of it
        scale = min(columns * module / size.width(), max(4 * module, box.width() / 5) / size.height())
        label = generator.text(text, layout.dbu, scale * layout.dbu / 0.001)
        size = label.bbox()
        label.move(-size.center().x, box.bottom - size.top)
        shapes += label
        box = pya.Box(box.left, box.bottom - size.height() - border * module, box.right, box.top)
    if values["invert"]:
        shapes = pya.Region(box) - shapes
    return shapes, box, (columns, len(rows))


def place(layout, cell, layer, values, items, say):
    """items: text and position in µm. Each code is a cell: it can be selected and moved as one thing.
    Returns the instances, and box and numbers of squares of the first code."""
    # All before anything is drawn: an error leaves the layout as it was
    codes = [region(layout, values, text, say) for text, _x, _y in items]
    done = []
    for (text, x, y), (shapes, _box, _count) in zip(items, codes):
        code = layout.create_cell("CODE_" + re.sub("[^A-Za-z0-9_-]", "_", text)[:24])
        code.shapes(layer).insert(shapes)
        done.append(cell.insert(pya.DCellInstArray(code.cell_index(), pya.DTrans(x, y))))
    return done, codes[0][1], codes[0][2]


def series(layout, values, say):
    """The items for place."""
    text, nx, ny, start = (values[n] for n in ("text", "nx", "ny", "start"))
    _need("#" in text, say("The text needs # where the number goes", "O texto precisa de # no lugar do número"))
    _need(nx > 0 and ny > 0 and nx * ny <= 2000, say("From 1 to 2000 codes", "De 1 a 2000 códigos"))
    _need(start >= 0, say("The first number cannot be negative", "O primeiro número não pode ser negativo"))
    items = [(re.sub("#+", lambda m, n=start + row * nx + column: str(n).zfill(len(m[0])), text),
              values["x"] + column * values["dx"], values["y"] - row * values["dy"]) for row in range(ny) for column in range(nx)]
    # The last one has the most digits
    box = region(layout, values, items[-1][0], say)[1]
    wide, high = box.width() * layout.dbu, box.height() * layout.dbu
    _need((nx == 1 or values["dx"] >= wide) and (ny == 1 or values["dy"] >= high),
          say(f"The codes would touch: each one needs {_number(wide)} × {_number(high)} µm",
              f"Os códigos ficariam encostados: cada um precisa de {_number(wide)} × {_number(high)} µm"))
    return items


def summary(layout, values, box, count, say):
    squares = "" if values["kind"] == "code128" else f"{count[0]} × {count[1]}. "
    size = f"{_number(box.width() * layout.dbu)} × {_number(box.height() * layout.dbu)} µm"
    return squares + say("Keep this area free of other shapes: ", "Deixe esta área livre de outras formas: ") + size


def series_summary(items, say):
    return say(f"{len(items)} codes, from {items[0][0]} to {items[-1][0]}, by rows",
               f"{len(items)} códigos, de {items[0][0]} a {items[-1][0]}, por linhas")
