"""Design rule check, with the functions that KLayout's own DRC uses.

KLayout runs its DRC scripts with Ruby, which the app does not have. The rules are kept in a
script all the same, so that KLayout gives the same results on a computer; the app only
understands scripts made of the checks below.
"""
import math
import re

import pya
from klayout.lay import Marker
from klayout.rdb import ReportDatabase

# Kind of check: uses a second layer, unit of the value or None
CHECKS = {
    "width": (False, "µm"),
    "space": (False, "µm"),
    "separation": (True, "µm"),
    "enclosing": (True, "µm"),
    "overlap": (True, "µm"),
    "with_area": (False, "µm²"),
    "ongrid": (False, "µm"),
    "not": (True, None),
    "and": (True, None),
}
_NAMES = {
    "width": "Width of {0} < {2}", "space": "Space in {0} < {2}", "separation": "Space {0} to {1} < {2}",
    "enclosing": "{0} around {1} < {2}", "overlap": "Overlap of {0} and {1} < {2}", "with_area": "Area of {0} < {2}",
    "ongrid": "{0} not on grid {2}", "not": "{0} outside {1}", "and": "{0} over {1}",
}
MAX_LISTED = 10000  # of each rule, to go through them one by one. All are counted and exported.
MAX_MARKERS = 2000


def _plain(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


# -- Rules

def _layer(text):
    info = pya.LayerInfo.from_string(str(text).strip())
    if info.layer < 0 and not info.name:
        raise ValueError(f"Layer: invalid value '{text}'")
    return f"{info.layer}/{info.datatype}" if info.layer >= 0 else info.name


def check_rule(rule):
    """The rule with only what it needs, or ValueError."""
    kind = rule.get("check")
    if kind not in CHECKS:
        raise ValueError(f"Unknown check '{kind}'")
    second, unit = CHECKS[kind]
    result = {"name": str(rule.get("name") or "").strip(), "check": kind, "layer": _layer(rule.get("layer", "")),
              "other": _layer(rule.get("other", "")) if second else "", "value": ""}
    if second and result["layer"] == result["other"]:
        raise ValueError("The two layers must be different")
    if unit:
        try:
            value = float(str(rule.get("value", "")).replace(",", "."))
        except ValueError:
            value = math.nan
        if not (math.isfinite(value) and value > 0):
            raise ValueError(f"Value: must be a positive number, not '{rule.get('value', '')}'")
        result["value"] = _plain(value)
        if float(result["value"]) <= 0:
            raise ValueError("Value: too small")
    if not result["name"]:
        result["name"] = _NAMES[kind].format(result["layer"], result["other"], f"{result['value']} {unit}")
    return result


# -- Scripts

def _quote(text):
    return '"' + re.sub(r'(["\\#])', r"\\\1", text).replace("\n", " ") + '"'


def _input(layer):
    numbers = re.fullmatch(r"(\d+)/(\d+)", layer)
    return f"input({numbers[1]}, {numbers[2]})" if numbers else f"input({_quote(layer)})"


def script(rules):
    lines = ["# Design rules of Litho Toolbox. In KLayout, run them as a DRC script.",
             "# The app can read one rule per line, with these functions only.",
             'report("Litho Toolbox")', ""]
    for rule in rules:
        second, unit = CHECKS[rule["check"]]
        value = float(rule["value"]) if unit else 0
        number = f"{value:.6f}".rstrip("0")
        number += "0" if number.endswith(".") else ""  # an integer would be in database units
        arguments = [_input(rule["other"])] if second else []
        if rule["check"] == "with_area":
            arguments.append("0.0")
        if unit:
            arguments.append(number)
        lines.append(f"{_input(rule['layer'])}.{rule['check']}({', '.join(arguments)}).output({_quote(rule['name'])})")
    return "\n".join(lines) + "\n"


_STRING = r'(?:"(?:[^"\\]|\\.)*"|\'[^\']*\')'
_SOURCE = rf"(?:(?:input|polygons)\s*\(\s*(?:\d+\s*(?:,\s*\d+\s*)?|{_STRING})\s*\)|[a-z_]\w*)"
_RULE = re.compile(
    rf"({_SOURCE})\s*\.\s*(\w+)\s*\(\s*(?:({_SOURCE})\s*,?\s*)?((?:0(?:\.0*)?\s*,\s*)?)([\d.]+\s*(?:\.\s*(?:um|nm|um2))?)?\s*\)"
    rf"\s*\.\s*output\s*\(\s*({_STRING})\s*(?:,\s*({_STRING})\s*)?\)")
_ASSIGNMENT = re.compile(rf"([a-z_]\w*)\s*=\s*({_SOURCE})")
_LAYER = re.compile(rf"\w+\s*\(\s*(?:(\d+)\s*(?:,\s*(\d+)\s*)?|({_STRING}))\s*\)")


def _unquote(text):
    return text[1:-1] if text[0] == "'" else re.sub(r"\\(.)", r"\1", text[1:-1])


def _without_comment(line):
    return re.sub(rf"({_STRING})|#.*", lambda m: m[1] or "", line).strip()


def _length(text):
    number, unit = re.fullmatch(r"([\d.]+?)\s*(?:\.\s*(um|nm|um2))?", text).groups()
    if unit is None and "." not in number:
        raise ValueError(f"write {number}.0 for µm")
    return str(float(number) * (1e-3 if unit == "nm" else 1))


def parse(text):
    """Rules of a script. Raises ValueError at the first line that is not understood, so that no rule is ignored."""
    rules, names = [], {}

    def layer(source):
        found = _LAYER.fullmatch(source)
        if found is None:
            if source not in names:
                raise ValueError(f"unknown name '{source}'")
            return names[source]
        return _unquote(found[3]) if found[3] else f"{found[1]}/{found[2] or 0}"

    for number, line in enumerate(text.splitlines(), 1):
        line = _without_comment(line)
        if not line or re.fullmatch(rf"report\s*\(?\s*{_STRING}\s*\)?", line):
            continue
        try:
            assignment, rule = _ASSIGNMENT.fullmatch(line), _RULE.fullmatch(line)
            if assignment:
                names[assignment[1]] = layer(assignment[2])
                continue
            if rule is None or rule[2] not in CHECKS:
                raise ValueError("not supported by the app")
            source, kind, other, zero, value, name, _ = rule.groups()
            second, unit = CHECKS[kind]
            if second != (other is not None) or bool(unit) != (value is not None) or (kind == "with_area") != bool(zero):
                raise ValueError("wrong arguments")
            rules.append(check_rule({"check": kind, "layer": layer(source), "other": layer(other) if other else "",
                                     "value": _length(value.strip()) if value else "", "name": _unquote(name)}))
        except ValueError as e:
            raise ValueError(f"Line {number}: {e}: {line[:80]}") from None
    return rules


# -- Checks

def region(cell, layer):
    """The polygons of a layer in a cell and in those under it, or None if the layout has no such layer."""
    layout, wanted = cell.layout(), pya.LayerInfo.from_string(layer)
    result = None
    for index in layout.layer_indexes():
        if layout.get_info(index).is_equivalent(wanted):
            if result is None:
                result = pya.Region()
            result.insert(cell.begin_shapes_rec(index))
    return result


def violations(rule, cell):
    """EdgePairs or Region, in database units."""
    dbu = cell.layout().dbu
    kind = rule["check"]
    a, b = (region(cell, layer) if layer else None for layer in (rule["layer"], rule["other"]))
    a, b = (pya.Region() if r is None else r for r in (a, b))
    if kind == "not":
        return a - b
    if kind == "and":
        return a & b
    if kind == "with_area":
        return a.with_area(0, round(float(rule["value"]) / dbu ** 2), False)
    value = round(float(rule["value"]) / dbu)
    if value < 1:
        raise ValueError(f"{rule['name']}: the value is smaller than the database unit, {_plain(dbu)} µm")
    if kind == "ongrid":
        return a.grid_check(value, value)
    if kind in ("width", "space"):
        return getattr(a, kind + "_check")(value)
    return getattr(a, kind + "_check")(b, value)


class Checker:
    """The rules, the errors found and their marks in the view."""

    def __init__(self, view):
        self.view = view
        self.rules = []
        self.clear()

    def clear(self):
        for marker in getattr(self, "markers", []):
            marker.destroy()
        self.markers = []
        self.current = None  # marker of the error being shown
        self.results = None  # of each rule: the rule, all violations, those listed, what is missing
        self.position = None
        self.pending = None  # results so far while the rules are being checked

    def set_rules(self, rules):
        self.rules = rules
        self.clear()

    def set_rule(self, index, rule):
        rule = check_rule(rule)
        if any(r["name"] == rule["name"] for i, r in enumerate(self.rules) if i != index):
            raise ValueError(f"There is already a rule named '{rule['name']}'")
        if index < 0:
            self.rules.append(rule)
        else:
            self.rules[index] = rule
        self.clear()

    def delete_rule(self, index):
        del self.rules[index]
        self.clear()

    def start(self):
        if not self.rules:
            raise ValueError("There are no rules")
        self.clear()
        self.pending = []

    def step(self, cell):
        """Checks one rule, so that the user can stop between them. True if there are more."""
        rule = self.rules[len(self.pending)]
        found = violations(rule, cell)
        missing = [layer for layer in (rule["layer"], rule["other"]) if layer and region(cell, layer) is None]
        self.pending.append((rule, found, self._listed(rule, found, cell.layout().dbu), missing))
        if len(self.pending) < len(self.rules):
            return True
        self._show(self.pending)
        return False

    def _show(self, results):
        self.clear()
        self.results = results
        for _, _, listed, _ in results:
            for shape, _ in listed[:MAX_MARKERS - len(self.markers)]:
                self.markers.append(self._marker(shape, 1))

    def show(self, results, dbu):
        """For other tools that find places in the layout. results: pairs of name and region."""
        rules = [({"name": name, "check": ""}, found) for name, found in results]
        self._show([(rule, found, self._listed(rule, found, dbu), []) for rule, found in rules])

    @staticmethod
    def _listed(rule, found, dbu):
        """Pairs of polygon, in µm, and text."""
        result = []
        for item in found.each():
            if len(result) == MAX_LISTED:
                break
            if isinstance(item, pya.EdgePair):
                pair = item.to_dtype(dbu)
                box = pair.bbox()
                if rule["check"] == "ongrid":
                    result.append((pya.DPolygon(box.enlarged(2 * dbu, 2 * dbu)), f"{_plain(box.center().x)}, {_plain(box.center().y)} µm"))
                else:
                    # Edges that touch have no area: the mark needs some
                    shape = pair.polygon(0)
                    result.append((shape if shape.area() > 0 else pya.DPolygon(box.enlarged(dbu, dbu)), f"{_plain(pair.distance())} µm"))
            else:
                area = _plain(item.area() * dbu * dbu)
                result.append((item.to_dtype(dbu), f"{area} µm²"))
        return result

    def _marker(self, shape, width):
        marker = Marker(self.view)
        marker.set(shape)
        marker.color = marker.frame_color = 0xFFFF3030 if width == 1 else 0xFFFFFF00
        marker.line_width = width
        marker.dither_pattern = 1 if width > 1 else 5
        marker.vertex_size = 0
        return marker

    def select(self, rule, index):
        shape, _ = self.results[rule][2][index]
        if self.current is not None:
            self.current.destroy()
        self.current = self._marker(shape, 3)
        self.position = (rule, index)
        return shape.bbox()

    def state(self):
        """None in "rules" if the check was not run."""
        state = {"check": True, "rules": None, "rule": -1, "index": -1, "text": ""}
        if self.results is not None:
            state["check"] = any(rule["check"] for rule, _, _, _ in self.results)
            state["rules"] = [{"name": rule["name"], "count": found.count(), "listed": len(listed), "missing": missing}
                              for rule, found, listed, missing in self.results]
        if self.position:
            state["rule"], state["index"] = self.position
            state["text"] = self.results[self.position[0]][2][self.position[1]][1]
        return state

    def export(self, path, cell):
        """For the marker browser of KLayout."""
        if self.results is None:
            raise ValueError("Run the check first")
        base = ReportDatabase("Litho Toolbox")
        base.top_cell_name = cell.name
        place = base.create_cell(cell.name)
        trans = pya.CplxTrans(cell.layout().dbu)
        for rule, found, _, _ in self.results:
            category = base.create_category(rule["name"])
            base.create_items(place.rdb_id(), category.rdb_id(), trans, found)
        base.save(path)
