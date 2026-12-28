"""Bridge between the Android app and the KLayout PCell libraries.

The app draws nothing by itself: geometry always comes from the same modules used by
KLayout on Linux (register_library and cnst_extended*). This file only depends on the
"klayout" package, so that it can be tested without Android (see test_app_bridge.py).
"""
import array
import json
import re

import pya
import register_library  # noqa: F401 - registers the libraries

LIBRARIES = ("NIST_LithoToolbox", "NIST_MEMS_NEMS")

_D = pya.PCellParameterDeclaration
_TYPES = {
    _D.TypeInt: "int",
    _D.TypeDouble: "double",
    _D.TypeString: "string",
    _D.TypeBoolean: "bool",
    _D.TypeLayer: "layer",
}


def _declaration(library, name):
    lib = pya.Library.library_by_name(library)
    decl = lib.layout().pcell_declaration(name) if lib is not None else None
    if decl is None:
        raise ValueError(f"PCell '{name}' not found in library '{library}'")
    return decl


def catalog():
    """JSON list of {library, name}, in alphabetical order."""
    items = [{"library": lib, "name": name}
             for lib in LIBRARIES
             for name in pya.Library.library_by_name(lib).layout().pcell_names()]
    items.sort(key=lambda i: (i["name"].lower(), i["library"]))
    return json.dumps(items)


def parameters(library, name):
    """JSON list with the parameters to be shown for a PCell."""
    result = []
    for p in _declaration(library, name).get_parameters():
        if p.hidden or p.type not in _TYPES:
            continue
        default = p.default
        if isinstance(default, pya.LayerInfo):
            default = f"{default.layer}/{default.datatype}"
        result.append({
            "name": p.name,
            "description": p.description or p.name,
            "type": _TYPES[p.type],
            "unit": p.unit or "",
            "readonly": bool(p.readonly),
            "default": default,
            "choices": [[str(d), v] for d, v in zip(p.choice_descriptions(), p.choice_values())],
        })
    return json.dumps(result)


def _convert(p, text):
    """Converts the text typed in the app to the type of the parameter."""
    kind = _TYPES.get(p.type)
    try:
        if kind == "bool":
            if str(text).lower() not in ("true", "false"):
                raise ValueError
            return str(text).lower() == "true"
        if kind == "int":
            return int(text)
        if kind == "double":
            value = float(str(text).replace(",", "."))
            if value != value or value in (float("inf"), float("-inf")):
                raise ValueError
            return value
        if kind == "layer":
            layer, _, datatype = str(text).partition("/")
            layer, datatype = int(layer), int(datatype or 0)
            if layer < 0 or datatype < 0:
                raise ValueError
            return pya.LayerInfo(layer, datatype)
    except ValueError:
        raise ValueError(f"{p.description or p.name}: invalid value '{text}'") from None
    return str(text)


def _readable(error):
    """Removes the exception name and the traceback that KLayout adds to a message."""
    error = re.sub(r" in PCellDeclaration\.\w+(\n.*)?$", "", error, flags=re.DOTALL)
    return re.sub(r"^\w*(Error|Exception): ", "", error)


def _build(library, name, values_json):
    """Layout with the PCell, and the list of errors that the PCell reported."""
    declared = {p.name: p for p in _declaration(library, name).get_parameters()}
    values = {}
    for key, text in json.loads(values_json or "{}").items():
        if key not in declared:
            raise ValueError(f"PCell '{name}' has no parameter '{key}'")
        values[key] = _convert(declared[key], text)

    layout = pya.Layout()
    cell = layout.create_cell(name, library, values)
    if cell is None:
        raise RuntimeError(f"PCell '{name}' could not be created")

    # Errors in produce_impl are not raised: KLayout writes them on the error layer
    errors = []
    it = cell.begin_shapes_rec(layout.error_layer())
    while not it.at_end():
        errors.append(_readable(it.shape().text_string) if it.shape().is_text() else str(it.shape()))
        it.next()
    return layout, cell, errors


def render(library, name, values_json="{}"):
    """Returns (JSON header, bytes) with the geometry to be drawn.

    The bytes are little-endian int32, in database units. Each layer has a list of
    polygons: number of contours, then for each contour the number of points and x, y.
    The first contour is the hull, the others are holes. "count" is in int32 units.
    """
    layout, cell, errors = _build(library, name, values_json)
    data = array.array("i")
    layers = []
    for li in layout.layer_indexes():
        start, polygons = len(data), 0
        for poly in pya.Region(cell.begin_shapes_rec(li)).each():
            polygons += 1
            data.append(1 + poly.holes())
            for contour in range(1 + poly.holes()):
                points = list(poly.each_point_hull() if contour == 0 else poly.each_point_hole(contour - 1))
                data.append(len(points))
                for pt in points:
                    data.append(pt.x)
                    data.append(pt.y)
        if polygons:
            info = layout.get_info(li)
            layers.append({"layer": info.layer, "datatype": info.datatype, "polygons": polygons,
                           "start": start, "count": len(data) - start})
    layers.sort(key=lambda v: (v["layer"], v["datatype"]))
    box = pya.Box()
    for li in layout.layer_indexes():
        box += cell.bbox(li)
    header = {"dbu": layout.dbu, "errors": errors, "layers": layers,
              "bbox": None if box.empty() else [box.left, box.bottom, box.right, box.top]}
    return json.dumps(header), data.tobytes()


def export(library, name, values_json, path):
    """Writes a GDS or OASIS file, by the extension of the path (.gds or .oas)."""
    layout, cell, errors = _build(library, name, values_json)
    if errors:
        raise RuntimeError("; ".join(errors))
    layout.convert_cell_to_static(cell.cell_index())
    options = pya.SaveLayoutOptions()
    options.set_format_from_filename(path)
    # Without this, KLayout stores the PCell parameters, which need the library to be read
    options.write_context_info = False
    static = [c for c in layout.top_cells() if not c.is_proxy()]
    options.clear_cells()
    options.add_cell(static[0].cell_index())
    layout.write(path, options)
