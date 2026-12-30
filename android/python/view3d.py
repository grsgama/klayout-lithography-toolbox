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


def _closed(polygon):
    """Triangles of the polygon, clockwise, and the edges around them, in database units.

    KLayout may add points at the boundary: the edges come from the triangles, or the solid would
    not be closed. The mesh of the screen does not need that, and has fewer triangles.
    """
    triangles = [[(p.x, p.y) for p in t.each_point_hull()] for t in polygon.delaunay(0.0, 0.0).each()]
    around = {}
    for a, b, c in triangles:
        for start, end in ((a, b), (b, c), (c, a)):
            if around.get((end, start)):
                around[end, start] -= 1
            else:
                around[start, end] = around.get((start, end), 0) + 1
    return triangles, [edge for edge, count in around.items() for _ in range(count)]


def stl(view, cell, heights, scale, zoom_z, box=None):
    """Binary STL with one closed solid for each polygon of the layers in heights (base and
    thickness in µm, by name). The corner of the area and the lowest base are at 0.

    scale: units of the file for each µm (programs take them as mm). zoom_z: enlarges the heights.
    """
    if not (0 < scale < math.inf and 0 < zoom_z < math.inf):
        raise ValueError("The value must be positive")
    dbu = cell.layout().dbu
    area = cell.bbox()
    if box is not None:
        area &= box.to_itype(dbu)
    layers = [(index, *heights[name]) for name, index, _color in used_layers(view, cell) if name in heights]
    if area.empty() or not layers:
        raise ValueError("There is nothing to show")
    lowest = min(base for _, base, _ in layers)
    records = []

    def add(normal, a, b, c):
        records.append(struct.pack("<12fH", *normal, *a, *b, *c, 0))

    for index, base, thickness in layers:
        region = pya.Region(cell.begin_shapes_rec_touching(index, area))
        if box is not None:
            region &= pya.Region(area)
        region.min_coherence = True  # parts that touch only at a corner are separate solids
        bottom, top = ((z - lowest) * scale * zoom_z for z in (base, base + thickness))

        def at(point, z):
            return (point[0] - area.left) * dbu * scale, (point[1] - area.bottom) * dbu * scale, z

        for polygon in region.merged().each():
            triangles, edges = _closed(polygon)
            if len(records) + 2 * (len(triangles) + len(edges)) > MAX_TRIANGLES:
                raise ValueError("Too much detail for the 3D view. Zoom in, then show only the visible area"
                                 if box is None else "Too much detail for the 3D view: zoom in further")
            for a, b, c in triangles:
                add((0, 0, 1), at(a, top), at(c, top), at(b, top))
                add((0, 0, -1), at(a, bottom), at(b, bottom), at(c, bottom))
            for a, b in edges:  # the inside is on the right
                length = math.dist(a, b)
                normal = ((a[1] - b[1]) / length, (b[0] - a[0]) / length, 0)
                add(normal, at(a, bottom), at(b, top), at(b, bottom))
                add(normal, at(a, bottom), at(a, top), at(b, top))
    if not records:
        raise ValueError("There is nothing to show")
    # It cannot start with "solid", which is for the text format
    return b"Litho Toolbox".ljust(80, b"\0") + struct.pack("<I", len(records)) + b"".join(records)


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
