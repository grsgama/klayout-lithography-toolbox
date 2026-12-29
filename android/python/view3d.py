"""Solids of the layers, for the 3D view of the app, and their cross section.

Each layer is raised from its base by its thickness. The mesh only says if a point is at the
bottom or at the top: the app applies the heights, so that changing them needs no new mesh.
"""
import array
import json
import math
import struct

import pya

MAX_TRIANGLES = 300000


class Stack:
    """Base and thickness in µm of each layer, by its name in the layer list."""

    def __init__(self):
        self.heights = {}

    def load(self, path):
        with open(path, encoding="utf-8") as f:
            heights = json.load(f)
        self.heights = {str(k): (float(base), float(height)) for k, (base, height) in heights.items()}

    def save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.heights, f)

    def set(self, name, base, height):
        if not (math.isfinite(base) and math.isfinite(height)):
            raise ValueError("Invalid height")
        if height <= 0:
            raise ValueError("The thickness must be positive")
        self.heights[name] = (base, height)

    def complete(self, names):
        """New layers go on top of the others, with a thickness of 1 µm."""
        for name in names:
            if name not in self.heights:
                top = max((sum(self.heights[n]) for n in names if n in self.heights), default=0.0)
                self.heights[name] = (top, 1.0)


def used_layers(view, cell):
    """Name, index and color of the layers with shapes, in the order of the layer list."""
    result, seen = [], set()
    for node in view.each_layer():
        index = node.layer_index()
        if index < 0 or index in seen or cell.dbbox(index).empty():
            continue
        seen.add(index)
        result.append((node.source.split("@")[0], index, node.eff_fill_color() & 0xFFFFFF))
    return result


def _solid(region, center, dbu):
    """Triangles as x, y in µm from the center, 0 or 1 for bottom or top, and the normal."""
    data = array.array("f")
    cx, cy = center.x, center.y
    for polygon in region.decompose_trapezoids_to_region().each():
        points = [((p.x - cx) * dbu, (p.y - cy) * dbu) for p in polygon.each_point_hull()]  # clockwise
        (ax, ay) = points[0]
        for (bx, by), (dx, dy) in zip(points[1:], points[2:]):
            data.extend((ax, ay, 1, 0, 0, 1, dx, dy, 1, 0, 0, 1, bx, by, 1, 0, 0, 1,
                         ax, ay, 0, 0, 0, -1, bx, by, 0, 0, 0, -1, dx, dy, 0, 0, 0, -1))
    for edge in region.edges().each():  # the inside is on the right
        ax, ay, bx, by = (edge.x1 - cx) * dbu, (edge.y1 - cy) * dbu, (edge.x2 - cx) * dbu, (edge.y2 - cy) * dbu
        length = math.hypot(bx - ax, by - ay)
        nx, ny = (ay - by) / length, (bx - ax) / length
        data.extend((ax, ay, 0, nx, ny, 0, bx, by, 1, nx, ny, 0, bx, by, 0, nx, ny, 0,
                     ax, ay, 0, nx, ny, 0, ax, ay, 1, nx, ny, 0, bx, by, 1, nx, ny, 0))
    return data


def mesh(view, cell, box=None):
    """Width and height in µm (float32) and number of layers (int32); then for each layer of
    used_layers the number of points (int32) and 6 float32 for each point. Little-endian.

    box: only what is inside it, in µm.
    """
    dbu = cell.layout().dbu
    area = cell.bbox()
    if box is not None:
        area &= box.to_itype(dbu)
    if area.empty():
        raise ValueError("There is nothing to show")
    regions = []
    count = 0
    for _name, index, _color in used_layers(view, cell):
        region = pya.Region(cell.begin_shapes_rec_touching(index, area))
        if box is not None:
            region &= pya.Region(area)
        region.merge()
        count += 2 * region.edges().count() + 4 * region.decompose_trapezoids_to_region().count()
        if count > MAX_TRIANGLES:
            raise ValueError("Too much detail for the 3D view. Zoom in, then show only the visible area"
                             if box is None else "Too much detail for the 3D view: zoom in further")
        regions.append(region)
    parts = [struct.pack("<ffi", area.width() * dbu, area.height() * dbu, len(regions))]
    for region in regions:
        data = _solid(region, area.center(), dbu)
        parts += [struct.pack("<i", len(data) // 6), data.tobytes()]
    return b"".join(parts)


def section(view, cell, start, end):
    """What a line from start to end, in µm, cuts of each layer: name, color and pairs of
    distances from the start."""
    dbu = cell.layout().dbu
    p, q = start.to_itype(dbu), end.to_itype(dbu)
    dx, dy = q.x - p.x, q.y - p.y
    square = dx * dx + dy * dy
    if not square:
        raise ValueError("The line is too short")
    length = math.sqrt(square) * dbu
    layers = []
    for name, index, color in used_layers(view, cell):
        region = pya.Region(cell.begin_shapes_rec_touching(index, pya.Box(p, q).enlarged(1, 1))).merged()
        cuts = []
        for edge in region.edges().each():
            # The side of the line where each end is. Whole numbers: a corner is never counted twice
            a = dx * (edge.y1 - p.y) - dy * (edge.x1 - p.x)
            b = dx * (edge.y2 - p.y) - dy * (edge.x2 - p.x)
            if (a > 0) != (b > 0):
                along = [(x - p.x) * dx + (y - p.y) * dy for x, y in ((edge.x1, edge.y1), (edge.x2, edge.y2))]
                cuts.append((along[0] + (along[1] - along[0]) * a / (a - b)) / square)
        cuts.sort()
        spans = []
        for first, last in zip(cuts[::2], cuts[1::2]):
            first, last = max(0.0, first) * length, min(1.0, last) * length
            if last - first < dbu / 2:
                continue
            if spans and first - spans[-1][1] < dbu / 2:
                spans[-1][1] = last
            else:
                spans.append([first, last])
        layers.append((name, color, spans))
    return length, layers
