"""What KLayout leaves to the user when it reads DXF: the unit, and files without a header."""
import contextlib
import os
import re

import pya

# Micrometers in each unit, and its number in the variable $INSUNITS of the file
UNITS = [("nm", 1e-3, 12), ("µm", 1.0, 13), ("mil", 25.4, 9), ("mm", 1e3, 4), ("cm", 1e4, 5), ("inch", 25400.0, 1), ("m", 1e6, 6)]
_BINARY = b"AutoCAD Binary DXF"
_START = re.compile(rb"\A(?:\s*999[^\n]*\n[^\n]*\n)*\s*0\s*\n\s*SECTION\s*\n\s*2\s*\n\s*(\w+)")


def _beginning(path):
    with open(path, "rb") as f:
        return f.read(1 << 20)


def is_dxf(path):
    data = _beginning(path)
    return data.startswith(_BINARY) or _START.match(data) is not None


def unit(path):
    """Micrometers per unit of the drawing. Without a known unit in the file, it is taken as µm, like KLayout does."""
    found = re.search(rb"\$INSUNITS\s+70\s+(\d+)", _beginning(path))
    code = int(found[1]) if found else None
    return next((size for _, size, number in UNITS if number == code), 1.0)


@contextlib.contextmanager
def readable(path):
    """KLayout only takes as DXF a file that starts with the section HEADER, which is optional."""
    start = _START.match(_beginning(path))
    if start is None or start[1] == b"HEADER":
        yield path
        return
    copy = path + ".header"
    try:
        with open(path, "rb") as source, open(copy, "wb") as target:
            target.write(b"0\nSECTION\n2\nHEADER\n0\nENDSEC\n")
            while block := source.read(1 << 20):
                target.write(block)
        yield copy
    finally:
        os.remove(copy)


def load_options(values):
    options = pya.LoadLayoutOptions()
    options.dxf_unit = float(values.get("unit", 1.0))
    if str(values.get("join", False)).lower() == "true":
        options.dxf_polyline_mode = 3  # closed outlines become polygons; the other lines stay
    return options


def unit_choices(path):
    """Pairs of text and value. The size of the drawing in each unit tells which one is right."""
    layout = pya.Layout()
    try:
        with readable(path) as source:
            layout.read(source, load_options({}))
    except RuntimeError:  # may only be too large in µm: if it is a bad file, opening it will say so
        layout.clear()
    box = pya.DBox()
    for cell in layout.top_cells():
        box += cell.dbbox()
    if box.empty():
        return [[name, size] for name, size, _ in UNITS]
    return [[f"{name}  ({_length(box.width() * size)} × {_length(box.height() * size)})", size] for name, size, _ in UNITS]


def _length(value):
    for name, size in (("m", 1e6), ("mm", 1e3), ("µm", 1.0)):
        if value >= size:
            return f"{value / size:.4g} {name}"
    return f"{value * 1e3:.4g} nm"
