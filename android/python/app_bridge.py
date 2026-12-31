"""The PCell libraries and their parameters, for the Android app (see editor.py).

The geometry comes from the same modules used by KLayout on Linux (register_library and
cnst_extended*).
"""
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
    return json.dumps(fields(_declaration(library, name)))


def fields(declaration):
    """hidden_for: {selector: values, as text, for which the field has no effect}."""
    result, hidden_for = [], getattr(declaration, "hidden_for", {})
    for p in declaration.get_parameters():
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
            "hidden_for": {s: [str(v) for v in values] for s, values in hidden_for.get(p.name, {}).items()},
        })
    return result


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
