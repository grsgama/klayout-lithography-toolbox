"""Gerber (RS-274X) and drill files (Excellon), alone or in a ZIP: one file for each layer.

KLayout reads them through a project file, which is made here. It cannot write them.
"""
import contextlib
import os
import re
import shutil
import tempfile
import zipfile
from xml.sax.saxutils import escape

import pya

CIRCLE_POINTS = 128
MAX_FILES = 200
MAX_SIZE = 200 << 20  # of all files of a ZIP, which may be much smaller than what is in it
_GERBER = re.compile(rb"%FS[LTD]?[AI]|%ADD\d+|%MO(?:IN|MM)\*%")
_DRILL = re.compile(rb"\A\s*(?:;[^\n]*\n\s*)*(?:%\s*)?M48\b")
_HOLE = re.compile(rb"^[XY][+-]?[\d.]", re.MULTILINE)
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


@contextlib.contextmanager
def readable(path):
    """The project file for KLayout."""
    folder = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(path)))
    try:
        if zipfile.is_zipfile(path):
            files = _unpack(path, folder)
        else:
            files = [("0.gbr", "")]
            shutil.copyfile(path, os.path.join(folder, "0.gbr"))
        _check_drills(folder, files)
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
