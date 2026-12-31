"""Gerber (RS-274X) and drill files (Excellon), alone or in a ZIP: one file for each layer.

KLayout reads them through a project file, which is made here. It cannot write them.
Up to 0.30.14 at least, it draws arcs with 32 sides for a full turn and ignores round holes in rectangles
and polygons. The Android app has a corrected KLayout; for the others, see corrected().
"""
import contextlib
import math
import os
import re
import shutil
import sys
import tempfile
import zipfile
from xml.sax.saxutils import escape

import pya

CIRCLE_POINTS = 128
CORRECTED_KLAYOUT = sys.platform == "android"  # see android/klayout/android.patch
MAX_FILES = 200
MAX_SIZE = 200 << 20  # of all files of a ZIP, which may be much smaller than what is in it
_GERBER = re.compile(rb"%FS[LTD]?[AI]|%ADD\d+|%MO(?:IN|MM)\*%")
_DRILL = re.compile(rb"\A\s*(?:;[^\n]*\n\s*)*(?:%\s*)?M48\b")
_HOLE = re.compile(rb"^[XY][+-]?[\d.]", re.MULTILINE)
_ARC_OR_HOLE = re.compile(rb"G0*[23](?!\d)|ADD\d+[RP],")
_WORD = re.compile(r"\s*([A-Z])\s*([+-]?[\d.]*)")
_LAYER = re.compile(rb"^G04 Layer (\d+)/(\d+) ?([^*\r\n]*)\*", re.MULTILINE)


def _beginning(path):
    with open(path, "rb") as f:
        return f.read(1 << 16)


def _is_single(data):
    return _GERBER.search(data) is not None or _DRILL.match(data) is not None


def is_gerber(path):
    return zipfile.is_zipfile(path) or _is_single(_beginning(path))


def _unpack(path, folder):
    """Copies the Gerber and drill files to the folder, with names made here. Pairs of file and original name."""
    found = []
    left = MAX_SIZE
    try:
        with zipfile.ZipFile(path) as source:
            for item in sorted(source.infolist(), key=lambda i: i.filename.lower()):
                if item.is_dir() or item.filename.startswith("__MACOSX/"):
                    continue
                with source.open(item) as f:
                    data = f.read(1 << 16)
                    if not _is_single(data):
                        continue
                    data += f.read(max(0, left - len(data)) + 1)
                left -= len(data)
                if left < 0 or len(found) == MAX_FILES:
                    raise ValueError("The ZIP is too large")
                name = f"{len(found)}.gbr"
                with open(os.path.join(folder, name), "wb") as f:
                    f.write(data)
                found.append((name, os.path.splitext(os.path.basename(item.filename))[0]))
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zipfile.zlib.error):
        raise ValueError("The ZIP cannot be read") from None
    if not found:
        raise ValueError("There are no Gerber files in the ZIP")
    return found


def _layers(folder, files):
    """The layer kept by this app in the file, or else the next free one with the name of the file."""
    kept = []
    for name, _ in files:
        found = _LAYER.search(_beginning(os.path.join(folder, name)))
        kept.append(pya.LayerInfo(int(found[1]), int(found[2]), found[3].decode("utf-8", "replace").strip()) if found else None)
    used = set()
    for i, info in enumerate(kept):
        if info is not None and (info.layer, info.datatype) in used:
            kept[i] = None
        elif info is not None:
            used.add((info.layer, info.datatype))
    number = 1
    for i, (_, title) in enumerate(files):
        if kept[i] is None:
            while (number, 0) in used:
                number += 1
            used.add((number, 0))
            # KLayout puts names with other signs between quotes
            kept[i] = pya.LayerInfo(number, 0, re.sub(r"\W+", "_", title).strip("_"))
    return kept


def _project(folder, files, layers):
    """The file that tells KLayout what to read."""
    path = os.path.join(folder, "project.pcb")
    with open(path, "w", encoding="utf-8") as f:
        f.write("<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<pcb-project>\n<free-layer-mapping>true</free-layer-mapping>\n<layout-layers>")
        f.write("".join(f"<layout-layer>{escape(info.to_s())}</layout-layer>" for info in layers))
        f.write("</layout-layers>\n<free-files>")
        for i, (name, _) in enumerate(files):
            f.write(f"<free-file><filename>{name}</filename><layout-layers><index>{i}</index></layout-layers></free-file>")
        f.write(f"</free-files>\n<num-circle-points>{CIRCLE_POINTS}</num-circle-points><merge-flag>true</merge-flag>"
                "<dbu>0.001</dbu><cell-name>TOP</cell-name>\n</pcb-project>\n")
    return path


def _center(x0, y0, x1, y1, i, j, turn, any_angle):
    """Center and angles of an arc, or None. turn is 1 for counterclockwise and -1 for clockwise."""
    radius = math.hypot(i, j)
    best = None
    # In the old mode of one quadrant, I and J have no sign
    for cx, cy in [(x0 + i, y0 + j)] if any_angle else [(x0 + a * i, y0 + b * j) for b in (1, -1) for a in (1, -1)]:
        start = math.atan2(turn * (y0 - cy), x0 - cx)
        stop = math.atan2(turn * (y1 - cy), x1 - cx)
        while stop < start + (1e-12 if any_angle else -1e-12):
            stop += 2 * math.pi
        if any_angle:
            return cx, cy, start, stop
        error = abs(math.hypot(x1 - cx, y1 - cy) - radius)
        if stop - start - 1e-6 < math.pi / 2 and (best is None or error < best[0]):
            best = error, (cx, cy, start, stop)
    return best and best[1]


def corrected(data):
    """The same Gerber file with short lines instead of arcs, and macros instead of rectangles and polygons with a
    round hole. It follows how KLayout reads: what it does not know stays as it is."""
    if _ARC_OR_HOLE.search(data) is None:
        return data
    text = data.decode("latin-1")
    out = []
    x = y = 0.0  # in µm, as the unit may change
    unit, before, after, leading, relative = 1000.0, None, None, True, False
    mode, operation, inside, any_angle = -1, -1, False, False

    def length(word):
        digits = word.lstrip("+-")
        if "." in digits:
            value = float(digits)
        elif not digits:
            value = 0.0
        elif leading:
            value = int(digits) / 10 ** after
        else:
            value = int(digits) / 10.0 ** (len(digits) - before)
        return (-value if word.startswith("-") else value) * unit

    def place(px, py):
        return f"X{px / unit:.9f}Y{py / unit:.9f}"

    def parameter(block):
        nonlocal unit, before, after, leading, relative
        kind = block[:2]
        if kind == "MO":
            unit = {"IN": 25400.0, "MM": 1000.0}.get(block[2:], unit)
        elif kind == "FS":
            found = re.fullmatch(r"FS([LTD]?)([AI]?)(.*?X(\d)(\d)Y.*)", block, re.DOTALL)
            if found is not None:
                leading, relative = found[1] != "T", found[2] == "I"
                before, after = int(found[4]), int(found[5])
                block = f"FS{found[1]}A{found[3]}"  # all coordinates are written as absolute ones
        elif kind == "AD":
            found = re.fullmatch(r"ADD(\d+)([RP]),([^,]*)", block)
            sizes = [v.strip() for v in found[3].split("X")] if found is not None else []
            sides = 2 if found is not None and found[2] == "R" else 3
            try:
                hole = len(sizes) > sides and float(sizes[sides]) > 0 and not any(float(v) for v in sizes[sides + 1:])
            except ValueError:
                hole = False
            if hole:
                name = f"LITHOTOOLBOX{len(out)}"
                shape = f"21,1,{sizes[0]},{sizes[1]},0,0,0" if sides == 2 else f"5,1,{sizes[1]},0,0,{sizes[0]},{sizes[2]}"
                out.append(f"%AM{name}*{shape}*1,0,{sizes[sides]},0,0*%")
                block = f"ADD{found[1]}{name}"
        out.append(f"%{block}*%")

    def command(block):
        nonlocal x, y, unit, mode, operation, inside, any_angle
        words, position = [], 0
        while position < len(block.rstrip()):
            found = _WORD.match(block, position)
            if found is None or found[1] not in "MNGXYIJD":
                out.append(block + "*")  # KLayout will tell what is wrong
                return
            if found[1] == "G" and found[2].isdigit() and int(found[2]) == 4:
                break
            words.append(found.groups())
            position = found.end()
        comment = block[position:]
        x0, y0, i, j, kept = x, y, 0.0, 0.0, ""
        draws = False
        for letter, value in words:
            if letter in "XYIJ":
                if after is None and "." not in value:
                    raise ValueError("The Gerber file has no number format")
                size = length(value)
                if letter == "X":
                    x = x + size if relative else size
                elif letter == "Y":
                    y = y + size if relative else size
                elif letter == "I":
                    i = size
                else:
                    j = size
                draws = draws or letter in "XY"
                continue
            number = int(value) if value.isdigit() else -1
            if letter == "G":
                if number in (2, 3):
                    mode = number
                    continue
                if number in (0, 1, 10, 11, 12):
                    mode = min(number, 1)
                elif number in (36, 37, 54):
                    inside = {36: True, 37: False}.get(number, inside)
                    mode, operation = 1 if number == 36 else -1, -1
                elif number in (70, 71):
                    unit = 25400.0 if number == 70 else 1000.0
                elif number in (74, 75):
                    any_angle = number == 75
            elif letter == "D" and 0 <= number <= 3:
                operation = number
                draws = draws or number == 3
                continue
            kept += letter + value
        if not draws:
            if kept:
                out.append(kept + "*")
        elif operation in (2, 3) or mode not in (2, 3):
            out.append(f"{kept}{place(x, y)}D{operation if operation in (2, 3) else 1:02}*")
        else:
            if kept:
                out.append(kept + "*")
            radius = math.hypot(i, j)
            turn = 1 if mode == 3 else -1
            arc = _center(x0, y0, x, y, i, j, turn, any_angle) if radius > 1e-12 else None
            if arc is not None:
                cx, cy, start, stop = arc
                n = max(1, math.ceil((stop - start) / (2 * math.pi / CIRCLE_POINTS) - 1e-4))
                for k in range(1, n):
                    angle = start + (stop - start) * k / n
                    out.append(f"G01{place(cx + radius * math.cos(angle), cy + turn * radius * math.sin(angle))}D01*")
                out.append(f"G01{place(x, y)}D01*")
            elif not inside:
                out.append(f"{place(x, y)}D02*")
        if comment:
            out.append(comment.strip() + "*")

    position, end = 0, len(text)
    while position < end:
        if text[position].isspace():
            position += 1
        elif text[position] == "%":
            position += 1
            while position < end and text[position] != "%":
                if text[position].isspace():
                    position += 1
                elif text.startswith("AM", position):  # up to the end, with all its blocks
                    stop = text.find("%", position)
                    stop = end if stop < 0 else stop
                    out.append(f"%{text[position:stop]}%")
                    position = stop
                else:
                    stop = text.find("*", position)
                    if stop < 0:
                        raise ValueError("The Gerber file is cut")
                    parameter(text[position:stop].strip())
                    position = stop + 1
            position += 1
        else:
            stop = text.find("*", position)
            stop = end if stop < 0 else stop
            command(text[position:stop])
            position = stop + 1
    return "\n".join(out + [""]).encode("latin-1")


def _check_drills(folder, files):
    """KLayout only writes to its log when a drill file has no unit or number format, and leaves the layer empty."""
    for name, title in files:
        with open(os.path.join(folder, name), "rb") as f:
            data = f.read()
        if _DRILL.match(data) is None or _HOLE.search(data) is None:
            continue
        layout = pya.Layout()
        layout.read(_project(folder, [(name, title)], [pya.LayerInfo(1, 0)]))
        if all(cell.bbox().empty() for cell in layout.top_cells()):
            raise ValueError(f"The drill file has no unit or number format: {title or 'M48'}")


def _correct(folder, files):
    for name, _ in files:
        path = os.path.join(folder, name)
        with open(path, "rb") as f:
            data = f.read()
        if _DRILL.match(data) is None:
            new = corrected(data)
            if new is not data:
                with open(path, "wb") as f:
                    f.write(new)


@contextlib.contextmanager
def readable(path):
    """The project file for KLayout. The layer of a file that is not in a ZIP has no name."""
    with _readable([path], os.path.dirname(os.path.abspath(path)), False) as project:
        yield project


def readable_files(paths):
    """The same, for files chosen by the user: they give the names of the layers."""
    return _readable(paths, None, True)


@contextlib.contextmanager
def _readable(paths, parent, named):
    folder = tempfile.mkdtemp(dir=parent)
    try:
        files = []
        for path in paths:
            if zipfile.is_zipfile(path):
                part = f"{len(files)}"
                os.mkdir(os.path.join(folder, part))
                files += [(f"{part}/{name}", title) for name, title in _unpack(path, os.path.join(folder, part))]
            else:
                title = os.path.splitext(os.path.basename(path))[0] if named else ""
                if named and not is_gerber(path):
                    raise ValueError(f"This is not a Gerber file: {os.path.basename(path)}")
                name = f"{len(files)}.gbr"
                shutil.copyfile(path, os.path.join(folder, name))
                files.append((name, title))
        _check_drills(folder, files)
        if not CORRECTED_KLAYOUT:
            _correct(folder, files)
        yield _project(folder, files, _layers(folder, files))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def text(region, dbu, info):
    """The polygons as one Gerber file, in mm with 6 decimals: exact for a database unit of 1 nm."""
    region = region.dup()
    region.min_coherence = True  # an outline cannot touch itself
    region.merge()
    # Holes are cleared after their polygon is drawn. What is inside of a hole has a smaller box, and comes later
    polygons = sorted(region.each(), key=lambda p: -p.bbox().width() * p.bbox().height())
    scale = dbu * 1000
    if any(abs(v) * scale >= 1e10 for v in (lambda b: (b.left, b.bottom, b.right, b.top))(region.bbox())):
        raise ValueError("The layout is too large for Gerber")
    lines = ["%TF.GenerationSoftware,LithoToolbox*%", "%TF.FilePolarity,Positive*%",
             f"G04 Layer {info.layer}/{info.datatype} {re.sub(r'[*%]|[^ -~]', '_', info.name)}*", "%FSLAX46Y46*%", "%MOMM*%", "G01*", "%LPD*%"]
    dark = True

    def outline(points):
        points = [f"X{round(p.x * scale)}Y{round(p.y * scale)}" for p in points]
        lines.extend(("G36*", points[0] + "D02*"))
        lines.extend(p + "D01*" for p in points[1:] + points[:1])
        lines.append("G37*")

    for polygon in polygons:
        if not dark:
            lines.append("%LPD*%")
            dark = True
        outline(list(polygon.each_point_hull()))
        for hole in range(polygon.holes()):
            if dark:
                lines.append("%LPC*%")
                dark = False
            outline(list(polygon.each_point_hole(hole)))
    lines.append("M02*\n")
    return "\n".join(lines)


def write(layout, cell, path):
    """A ZIP with one file for each layer with shapes of the cell. Labels are not shapes."""
    done = set()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for index in layout.layer_indexes():
            region = pya.Region(cell.begin_shapes_rec(index)).merged()
            if region.is_empty():
                continue
            info = layout.get_info(index)
            if info.is_named():  # from DXF: it has no number
                info = pya.LayerInfo(0, 0, info.name)
            name = "-".join(p for p in (re.sub(r"[^A-Za-z0-9_.+-]+", "_", info.name).strip("_"), f"{info.layer}_{info.datatype}") if p)
            while name.lower() in done:
                name += "_"
            done.add(name.lower())
            target.writestr(name + ".gbr", text(region, layout.dbu, info))
        if not done:
            raise ValueError("There is nothing to save")
