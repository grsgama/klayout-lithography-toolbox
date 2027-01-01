"""Layout editor of the Android app: KLayout's own view, controlled by touches.

Drawing, selection, editing tools, rulers and undo are those of klayout.lay.LayoutView. This
file translates fingers into the mouse events of KLayout and adds the actions that KLayout
itself does with Qt windows. It runs on Linux too (see test_editor.py).

Positions are in pixels of the view, from the top left corner.
"""
import base64
import contextlib
import json
import math
import os

import pya
from klayout.lay import ButtonState, LayoutView, Marker, ObjectInstPath

import app_bridge
import drc
import messages
import dxf
import litho_gerber as gerber
import tools
import view3d

LEFT = ButtonState.LeftButton
SHIFT = ButtonState.ShiftKey
# The tools that are finished by a second click, and those that take any number of points
TWO_POINTS = ("box", "ruler")
MANY_POINTS = ("polygon", "path")

CONFIG = {
    "background-color": "#000000",
    "edit-top-level-selection": "true",
    "edit-grid": "0.1",
    "edit-connect-angle-mode": "any",
    "edit-move-angle-mode": "any",
    "edit-path-width": "1",
    "edit-text-string": "ABC",
    "edit-inst-place-origin": "true",
    "sel-transient-mode": "false",
    "search-range": "16",
    "search-range-box": "16",
    "ruler-snap-range": "16",
}


RANGES = ("search-range", "search-range-box", "ruler-snap-range")
PEN_RANGE = "6"  # also in EditorCanvas.kt


def _micron(value):
    return f"{value:.6f}".rstrip("0").rstrip(".") if value else "0"


def _number(label, text):
    try:
        value = float(str(text).replace(",", "."))
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f"{label}: invalid value '{text}'")
    return value


def _field(name, description, kind, value, choices=(), readonly=False):
    """In the format of app_bridge.parameters."""
    return {"name": name, "description": description, "type": kind, "unit": "", "readonly": readonly,
            "default": value, "choices": [[c, c] for c in choices]}


def _parse_layer(text):
    """1/0, or a name with 1/0, as in the layer list of KLayout."""
    info = pya.LayerInfo.from_string(str(text).strip())
    if info.is_named() or info.layer < 0 or info.datatype < 0:
        raise ValueError(f"Layer: invalid value '{text}'")
    return info


def copy_cell(cell, target, done):
    """Copies a cell with all those inside it to another layout. PCells stay PCells, and sizes in µm stay the
    same. done has the cells already copied: index in the source, index in the target. Returns the new index."""
    index = cell.cell_index()
    if index in done:
        return done[index]
    library = cell.library() if cell.is_library_cell() else None
    if library is not None and cell.is_pcell_variant():
        done[index] = target.add_pcell_variant(library, cell.pcell_id(), cell.pcell_parameters())
    elif library is not None:
        done[index] = target.add_lib_cell(library, cell.library_cell_index())
    else:
        source = cell.layout()
        children = {i: copy_cell(source.cell(i), target, done) for i in cell.each_child_cell()}
        new = target.create_cell(cell.basic_name() if cell.is_proxy() else cell.name)
        new.copy_shapes(cell)
        for instance in cell.each_inst():
            array = instance.dcell_inst
            array.cell_index = children[instance.cell_index]
            new.insert(array)
        done[index] = new.cell_index()
    return done[index]


class Clipboard:
    """Has its own copy of the cells: the layout they came from may be closed before they are pasted."""

    def __init__(self, editor, layout, top, instances):
        self.source = editor.opened
        self.layout = layout
        self.top = top
        self.cells = {}  # index in the source: index in the copy
        for instance in instances:
            copy_cell(instance.cell, layout, self.cells)
        self.instances = [(i.cell_index, i.cell.name, i.dcell_inst.dup()) for i in instances]


class Editor:
    count = 0

    def __init__(self):
        self.manager = pya.Manager()
        self.view = LayoutView(True, self.manager)
        for key, value in CONFIG.items():
            self.view.set_config(key, value)
        # Without another thread: frame would not wait for it, and show only part of the shapes
        self.view.set_config("drawing-workers", "0")
        self.size = (800, 600)
        self.mode = "select"
        self.drag = None
        self.points = 0  # clicks of the shape being drawn
        self.last = (0, 0)
        self.pointed = None  # where a pen is over the screen, without touching it
        self.pointer_used = None
        self.ghost = None  # frame of the PCell that the pen would place
        self.placed_box = pya.DBox()
        self.start = None
        self.clipboard = None
        self.pasted = None  # clipboard, {cell in it: (cell here, its name)}
        self.opened = 0
        self.pcell = None  # (library, name, values) of the instance tool
        self.others = lambda: []  # the other open layouts: number, name and editor, from documents.py
        self.fitted = None  # box that shows everything, and self.changes when it was made
        self.saved = 0
        self.changes = 0
        self.sent = {}
        self.drc = drc.Checker(self.view)
        self.stack = view3d.Stack()
        self.cutting = None  # rulers there were, while the line of the cross section is drawn
        self.cut = None  # its ends
        self.bookmarks = {}  # name: cell, box
        self.script = ""
        self.drc_changes = 0  # self.changes when the rules were checked
        self.new()

    # -- Files

    @property
    def layout(self):
        return self.view.active_cellview().layout()

    @property
    def cell(self):
        return self.view.active_cellview().cell

    def close(self):
        """The editor cannot be used after this."""
        self._clear_pointed()
        self.drc.clear()
        self.view.cancel()
        self.view._destroy()
        self.manager._destroy()

    def _reset(self):
        # Different for each layout, also after an editor is closed and another one takes its place in memory
        Editor.count += 1
        self.opened = Editor.count
        self.pasted = None
        self.drc.clear()
        self.bookmarks = {}
        self.set_mode("select")
        self.view.max_hier_levels = 1000
        self._update_layers()
        self.view.clear_transactions()
        self.changes = self.saved = 0
        self.sent = {}

    def new(self):
        self.view.clear_annotations()
        self.view.clear_layers()
        self.view.create_layout(False)
        layout = self.layout
        layout.dbu = 0.001
        for layer in (1, 2, 3):
            layout.layer(layer, 0)
        self.view.active_cellview().cell = layout.create_cell("TOP")
        self._reset()
        self.view.resize(*self.size)
        self.view.zoom_box(pya.DBox(-50, -50, 50, 50))

    def import_fields(self, path):
        """JSON list of what has to be asked before opening a file: only DXF needs it."""
        if not dxf.is_dxf(path):
            return "[]"
        choices = dxf.unit_choices(path)
        unit = _field("unit", "Unit of the drawing", "double", dxf.unit(path))
        return json.dumps([dict(unit, choices=choices), _field("join", "Join loose lines into polygons", "bool", False)])

    def open(self, path, options_json="{}"):
        """Any format KLayout knows, found by the content. The options are those of import_fields."""
        with (gerber if gerber.is_gerber(path) else dxf).readable(path) as source:
            options = dxf.load_options(json.loads(options_json))
            # Read apart, so that a bad file does not take the place of the layout being edited
            pya.Layout().read(source, options)
            self.view.clear_annotations()
            self.view.clear_layers()
            self.view.load_layout(source, options, "", False)
        tops = self.layout.top_cells()
        if not tops:
            self.view.active_cellview().cell = self.layout.create_cell("TOP")
        elif self.cell is None:
            self.view.active_cellview().cell = tops[0]
        self._reset()
        self.fit()

    def save(self, path):
        """The format is given by the extension. GDS and OASIS keep the PCells; the others only their
        shapes. A ZIP has the cell being shown in Gerber."""
        if path.lower().endswith(".zip"):
            gerber.write(self.layout, self.cell, path)
            return
        options = pya.SaveLayoutOptions()
        if os.path.splitext(path)[1].lower() not in (".gds", ".oas", ".dxf", ".cif"):
            raise ValueError(f"Unknown format: {os.path.basename(path)}")
        options.set_format_from_filename(path)
        self.layout.write(path, options)

    def mark_saved(self):
        self.saved = self.changes

    def mark_changed(self):
        """For a layout recovered after the app was closed, which has not been saved by the user."""
        self.saved = -1

    # -- What the app shows

    def state(self):
        """Layers and cells are only included if they are not the same as in the last call."""
        view = self.view
        undo, redo = self.manager.has_undo(), self.manager.has_redo()
        result = {
            "mode": self.mode,
            "undo": self.manager.transaction_for_undo() if undo else None,
            "redo": self.manager.transaction_for_redo() if redo else None,
            "changed": self.changes != self.saved,
            "changes": self.changes,
            "selected": view.selection_size(),
            "drawing": self.points > 0,
            "clipboard": self.clipboard is not None,
            "grid": view.get_config("edit-grid"),
            "angle": view.get_config("edit-connect-angle-mode"),
            "background": view.get_config("background-color"),
            "pcell": self.pcell[1] if self.pcell else None,
            "position": self._position(),
            "section": self._section_state(),
        }
        for name, value in (("layers", self._layers()), ("cells", self._cells()), ("drc", self._drc_state())):
            if self.sent.get(name) != value:
                self.sent[name] = result[name] = value
        return json.dumps(result)

    def _drc_state(self):
        return dict(self.drc.state(), outdated=self.drc_changes != self.changes)

    def _position(self):
        p = self._micron_point(*(self.pointed or self.last))
        text = f"{p.x:.3f}, {p.y:.3f} µm"
        if self.start is not None:
            d = p - self.start
            text += f"   Δ {d.x:.3f}, {d.y:.3f}   L {d.abs():.3f}"
        return text

    def _layers(self):
        view, result = self.view, []
        current = view.current_layer
        for i, node in enumerate(view.each_layer()):
            it = self._layer(i)
            icon = view.icon_for_layer(it, 48, 32, 1.0).to_bytes()
            result.append({
                "source": node.source.split("@")[0], "visible": node.visible,
                "current": not current.is_null() and current == it,
                "icon": base64.b64encode(icon).decode(),
            })
        return result

    def _cells(self):
        layout, shown = self.layout, self.cell
        return {
            "current": shown.cell_index() if shown is not None else -1,
            "top": [c.cell_index() for c in layout.top_cells()],
            "all": [{"index": c.cell_index(), "name": c.display_title(), "library": c.is_library_cell(),
                     "children": list(c.each_child_cell())} for c in layout.each_cell()],
        }

    def resize(self, width, height):
        """Keeps the center and the scale, or everything in the view if that is what it shows."""
        box, old = self.view.box(), self.size
        fitted = self.fitted == (box, self.changes)
        self.size = (max(1, width), max(1, height))
        self.view.resize(*self.size)
        if fitted:
            self.fit()
            return
        center = box.center()
        w = box.width() / 2 * self.size[0] / old[0]
        h = box.width() / 2 * self.size[1] / old[0]
        self.view.zoom_box(pya.DBox(center.x - w, center.y - h, center.x + w, center.y + h))

    def frame(self):
        """Width and height, then ARGB pixels: little-endian int32."""
        return self.view.get_screenshot_pixels().to_bytes()

    # -- Zoom

    def _micron_point(self, x, y):
        return self.view.viewport_trans().inverted() * pya.DPoint(x, self.size[1] - 1 - y)

    def transform_view(self, dx, dy, zoom, x, y):
        """Moves the drawing by dx, dy and enlarges it around x, y."""
        box = self.view.box()
        scale = box.width() / self.size[0]
        width = box.width() / zoom
        if not 1e-4 < width < 1e7:
            zoom, width = 1.0, box.width()
        height = width * self.size[1] / self.size[0]
        px, py = box.left + (x - dx) * scale, box.top - (y - dy) * scale
        left, top = px - x * scale / zoom, py + y * scale / zoom
        self.view.zoom_box(pya.DBox(left, top - height, left + width, top))

    def fit(self):
        if self.cell.dbbox().empty():
            self.view.zoom_box(pya.DBox(-50, -50, 50, 50))
        else:
            self.view.zoom_fit()
        self.fitted = (self.view.box(), self.changes)

    def fit_selection(self):
        self.view.zoom_fit_sel()

    # -- Touches

    def _event(self, name, x, y, buttons):
        getattr(self.view, f"send_mouse_{name}_event")(pya.Point(int(x), int(y)), buttons)

    def _click(self, x, y, keys=0):
        # KLayout sees no click if the mouse has not moved to the point
        self._event("move", x, y, keys)
        self._event("press", x, y, LEFT | keys)
        self._event("release", x, y, LEFT | keys)

    def set_mode(self, mode):
        self._clear_pointed()
        self.view.cancel()
        self.points, self.start, self.drag = 0, None, None
        if mode != self.mode:
            self.cutting = None
        self.mode = mode
        self.view.switch_mode(mode)

    def _guard(self, action, edits=True):
        """Runs what may change the layout. On an error, the tool starts again."""
        try:
            action()
            if edits:
                self.changes += 1
        except Exception as e:
            self.view.cancel()
            if self.view.is_transacting():
                self.view.commit()
            self.points, self.start, self.drag = 0, None, None
            raise RuntimeError(app_bridge._readable(str(e).split(" in LayoutViewBase.")[0])) from None
        finally:
            if edits:
                self._update_layers()
            # The cursor of the tool would stay where the finger was
            busy = bool(self.points or self.drag)
            self.view.set_config("tracking-cursor-enabled", "true" if busy else "false")

    @contextlib.contextmanager
    def _without_leftovers(self):
        """Takes out the PCell variants that an edit leaves unused, as KLayout does. For use in a transaction, so that undo
        brings them back. The cell being shown and the library cells that were already on top stay."""
        keep = {c.cell_index() for c in self.layout.top_cells() if c.is_proxy()} | {self.cell.cell_index()}
        yield
        self.layout.cleanup(list(keep))

    def _update_layers(self):
        """Shows the layers that an edit has added to the layout."""
        self.view.add_missing_layers()
        if self.view.current_layer.is_null() and not self.view.begin_layers().at_end():
            self.view.current_layer = self.view.begin_layers()

    def _check_layer(self):
        if self.mode in ("box", "polygon", "path", "text"):
            self._check_visible_layer()

    def _check_visible_layer(self):
        it = self.view.current_layer
        if it.is_null():
            raise ValueError("Choose a layer first")
        if not it.current().visible:
            raise ValueError("The current layer is hidden")

    def pointer(self, pen, snap=False):
        """A pen is more precise than a finger. It can also show, before the touch, to which corner or edge it will snap."""
        if self.pointer_used == (pen, snap):
            return
        self.pointer_used = (pen, snap)
        for key in RANGES:
            self.view.set_config(key, PEN_RANGE if pen else CONFIG[key])
        self.view.set_config("edit-snap-to-objects", "true" if snap else "false")

    def hover(self, x, y):
        """A pen over the screen: the cursor, and the shape being drawn, go there."""
        self.pointed = (x, y)
        if self.mode == "instance":
            # KLayout would already add the cell to the layout
            self._show_ghost(self._micron_point(int(x), int(y)))
            return
        self.view.set_config("tracking-cursor-enabled", "true")
        self._event("move", x, y, 0)

    def _show_ghost(self, place):
        self._clear_pointed(keep=True)
        grid = float(self.view.get_config("edit-grid"))
        box = self.placed_box.moved(*(math.floor(v / grid + 0.5) * grid for v in (place.x, place.y)))
        self.ghost = Marker(self.view)
        self.ghost.set(pya.DPolygon(box))
        self.ghost.line_width = 1
        self.ghost.dither_pattern = 1
        self.ghost.vertex_size = 0

    def _clear_pointed(self, keep=False):
        if self.ghost is not None:
            self.ghost.destroy()
            self.ghost = None
        if not keep:
            self.pointed = None

    def hover_end(self):
        if self.pointed is None:
            return
        self._clear_pointed()
        if self.mode == "instance":
            return
        self.view.set_config("tracking-cursor-enabled", "true" if self.points or self.drag else "false")
        if self.points:
            self._event("move", *self.last, 0)
        else:
            self.view.send_leave_event()
            if self.mode == "text":
                self.view.cancel()  # takes away the text at the pen

    def tap(self, x, y, add=False):
        self.last = (x, y)
        self._clear_pointed()

        def action():
            self._check_layer()
            if self.mode in TWO_POINTS:
                self._click(x, y)
                self.points = (self.points + 1) % 2
            elif self.mode in MANY_POINTS:
                self._click(x, y)
                self.points += 1
            else:
                self._click(x, y, SHIFT if add and self.mode in ("select", "partial") else 0)
            self.start = self._micron_point(x, y) if self.points else None
        self._guard(action, edits=self.mode not in ("select", "ruler"))

    def finish(self):
        """Ends a polygon or a path."""
        x, y = self.last

        def action():
            if self.points:
                self._event("double_clicked", x, y, LEFT)
            self.points, self.start = 0, None
        self._guard(action)

    def drag_start(self, x, y):
        self.last = (x, y)
        self._clear_pointed()

        def action():
            self._check_layer()
            if self.mode == "select" and self._on_selection(x, y):
                self.view.switch_mode("move")
                self._click(x, y)
                self.drag = "move"
            elif self.mode in ("select", "partial") and not (self.mode == "partial" and self._on_selection(x, y)):
                self._event("move", x, y, 0)
                self._event("press", x, y, LEFT)
                self.drag = "area"
            elif self.mode in ("move", "partial"):
                self._click(x, y)
                self.drag = "move"
            elif self.mode in TWO_POINTS and not self.points:
                self._click(x, y)
                self.points = 1
                self.drag = "shape"
            else:
                self.drag = "point"
            if self.start is None:
                self.start = self._micron_point(x, y)
        self._guard(action, edits=False)

    def button_tap(self, x, y):
        """A touch with the button of the pen: ends a polygon or a path, or selects what is there. True to show its properties."""
        if self.points and self.mode in MANY_POINTS:
            self.finish()
            return False
        if self.points:
            self.tap(x, y)
            return False
        if self.mode != "select":
            self.set_mode("select")
        if self.view.selection_size() != 1 or not self._on_selection(x, y):
            self.tap(x, y)
        return self.view.selection_size() == 1

    def area_start(self, x, y):
        """A drag with the button of the pen: selects an area with any tool, also over what is selected."""
        if self.points:
            self.drag_start(x, y)
            return
        if self.mode != "select":
            self.set_mode("select")
        self.last = (x, y)
        self._clear_pointed()

        def action():
            self._event("move", x, y, 0)
            self._event("press", x, y, LEFT)
            self.drag = "area"
            self.start = self._micron_point(x, y)
        self._guard(action, edits=False)

    def drag_move(self, x, y):
        self.last = (x, y)
        if self.drag:
            self._event("move", x, y, LEFT if self.drag == "area" else 0)

    def drag_end(self, x, y):
        kind, self.drag = self.drag, None
        if kind is None:
            return
        if kind == "point":
            self.tap(x, y)
            return
        self.last = (x, y)

        def action():
            if kind == "area":
                self._event("move", x, y, LEFT)
                self._event("release", x, y, LEFT)
            else:
                self._click(x, y)
            self.points, self.start = 0, None
            if kind == "move" and self.mode == "select":
                self.view.switch_mode("select")
        self._guard(action, edits=kind != "area" and self.mode != "ruler")

    def cancel(self):
        self.set_mode(self.mode)

    def drag_abort(self):
        """A second finger has touched the screen: it was not a drag. Keeps the points already drawn."""
        kind, self.drag = self.drag, None
        if kind == "point":
            if not self.points:
                self.start = None
        elif kind:
            self.set_mode(self.mode)

    def _on_selection(self, x, y):
        if self.view.selection_size() == 0:
            return False
        box = self.view.selection_bbox()
        margin = (5 if self.pointer_used and self.pointer_used[0] else 12) * self.view.box().width() / self.size[0]
        return box.enlarged(margin, margin).contains(self._micron_point(x, y))

    # -- Actions on the selection

    def action(self, name, *args):
        method = getattr(self, "do_" + name)
        if name in ("undo", "redo", "select_all", "clear_selection", "clear_rulers", "copy"):
            if name in ("undo", "redo"):
                self.set_mode(self.mode)
                self.view.clear_selection()
            method(*args)
            if name in ("undo", "redo"):
                self.changes += 1
                self._update_layers()
            return

        def run():
            self.view.transaction(name.replace("_", " ").capitalize())
            try:
                with self._without_leftovers():
                    method(*args)
                # Now, so that one undo takes back the layout and the list of layers
                self._update_layers()
            finally:
                self.view.commit()
        self._guard(run)

    def do_undo(self):
        self.manager.undo()

    def do_redo(self):
        self.manager.redo()

    def do_select_all(self):
        self.view.select_all()

    def do_clear_selection(self):
        self.view.clear_selection()

    def do_clear_rulers(self):
        self.view.clear_annotations()

    def _selected(self):
        paths = list(self.view.object_selection)
        if not paths:
            raise ValueError("Nothing is selected")
        return paths

    def _path(self, layer, shape=None, instance=None):
        """The selection of a shape or an instance of the cell being edited."""
        path = ObjectInstPath()
        path.cv_index = self.view.active_cellview_index
        path.top = self.cell.cell_index()
        if shape is not None:
            path.layer = layer
            path.shape = shape
        else:
            path.append_path(pya.InstElement(instance))
        return path

    def _select(self, shapes=(), instances=()):
        self.view.object_selection = (
            [self._path(layer, shape=s) for layer, s in shapes] + [self._path(None, instance=i) for i in instances])

    def _split(self):
        """The selected shapes, with their layers, and instances."""
        paths = self._selected()
        return ([(p.layer, p.shape) for p in paths if not p.is_cell_inst()],
                [p.inst() for p in paths if p.is_cell_inst()])

    def do_delete(self):
        rulers = [a for a in self.view.each_annotation_selected()]
        if not rulers or self.view.has_object_selection():
            shapes, instances = self._split()
            self.view.clear_object_selection()
            for _, shape in shapes:
                shape.delete()
            for instance in instances:
                instance.delete()
        for ruler in rulers:
            self.view.erase_annotation(ruler.id())
        self.view.clear_selection()

    def do_copy(self):
        shapes, instances = self._split()
        clip = pya.Layout()
        clip.dbu = self.layout.dbu
        top = clip.create_cell("$CLIPBOARD$")
        for layer, shape in shapes:
            top.shapes(clip.layer(self.layout.get_info(layer))).insert(shape)
        self.clipboard = Clipboard(self, clip, top, instances)

    def do_cut(self):
        self.do_copy()
        self.do_delete()

    def do_paste(self):
        """Selected. In the same layout, moved a little so that it can be seen; in another one, at the same place."""
        clip = self.clipboard
        if clip is None:
            raise ValueError("Nothing was copied")
        here = clip.source == self.opened
        move = pya.Vector()
        if here:
            grid = float(self.view.get_config("edit-grid") or 0) or self.layout.dbu
            step = max(grid, math.ceil(24 * self.view.box().width() / self.size[0] / grid) * grid)
            move = pya.Vector(round(step / self.layout.dbu), -round(step / self.layout.dbu))
        scale = clip.layout.dbu / self.layout.dbu
        same = abs(scale - 1) < 1e-9
        trans = pya.Trans(move) if same else pya.ICplxTrans(scale, 0, False, move)
        cells = []
        for index, name, array in clip.instances:
            if here:
                if not self.layout.is_valid_cell_index(index) or self.layout.cell(index).name != name:
                    raise ValueError(f"Cell '{name}' is not in this layout")
                if index == self.cell.cell_index() or self.cell.cell_index() in self.layout.cell(index).called_cells():
                    raise ValueError(f"Cell '{name}' cannot be placed inside itself")
            else:
                index = self._pasted_cell(clip, clip.cells[index])
            cells.append((index, array))
        shapes, instances = [], []
        for li in clip.layout.layer_indexes():
            layer = None
            for shape in clip.top.shapes(li).each():
                if layer is None:
                    layer = self.layout.layer(clip.layout.get_info(li))
                shapes.append((layer, self.cell.shapes(layer).insert(shape, trans)))
        for index, array in cells:
            array = array.dup()
            array.cell_index = index
            array.transform(pya.DTrans(move.to_dtype(self.layout.dbu)))
            instances.append(self.cell.insert(array))
        self._select(shapes, instances)
        if not here and not self.view.box().overlaps(self.view.selection_bbox()):
            self.view.zoom_fit_sel()

    def _pasted_cell(self, clip, index):
        """The copy in this layout of a cell of the clipboard. Pasted twice, it is still one cell."""
        if self.pasted is None or self.pasted[0] is not clip:
            self.pasted = (clip, {})
        done = self.pasted[1]
        if index in done:
            old, name = done[index]
            # An undo may have removed it
            if (self.layout.is_valid_cell_index(old) and self.layout.cell(old).name == name
                    and old != self.cell.cell_index() and self.cell.cell_index() not in self.layout.cell(old).called_cells()):
                return old
        new = copy_cell(clip.layout.cell(index), self.layout, {})
        done[index] = (new, self.layout.cell(new).name)
        return new

    def do_duplicate(self):
        """What was copied before stays in the clipboard."""
        before = self.clipboard
        try:
            self.do_copy()
            self.do_paste()
        finally:
            self.clipboard = before

    def do_transform(self, kind):
        shapes, instances = self._split()
        center = self.view.selection_bbox().center()
        dbu = self.layout.dbu
        # On the grid of the database, or the shapes would be moved by half a unit
        cx, cy = round(center.x / dbu), round(center.y / dbu)
        turn = {"rotate_left": pya.Trans.R90, "rotate_right": pya.Trans.R270,
                "flip_x": pya.Trans.M90, "flip_y": pya.Trans.M0}[kind]
        to = pya.Trans(pya.Vector(cx, cy)) * pya.Trans(turn, 0, 0) * pya.Trans(pya.Vector(-cx, -cy))
        self.view.clear_object_selection()
        for _, shape in shapes:
            shape.transform(to)
        for instance in instances:
            instance.transform(to)
        self._select(shapes, instances)

    def _merge(self, new):
        """Puts regions {layer: Region} in place of the selected polygons."""
        shapes, _ = self._split()
        self.view.clear_object_selection()
        for _, shape in shapes:
            if not shape.is_text():
                shape.delete()
        done = []
        for layer, region in new.items():
            for polygon in region.each():
                polygon = polygon.to_simple_polygon() if polygon.holes() == 0 else polygon
                done.append((layer, self.cell.shapes(layer).insert(
                    polygon.bbox() if polygon.is_box() else polygon)))
        self._select(done)

    def _regions(self):
        """The selected polygons by layer, in the order of the selection."""
        result = {}
        for layer, shape in self._split()[0]:
            if not shape.is_text():
                result.setdefault(layer, pya.Region()).insert(shape.polygon)
        if not result:
            raise ValueError("Select polygons, boxes or paths")
        return result

    def do_union(self):
        self._merge({layer: r.merged() for layer, r in self._regions().items()})

    def _first_and_rest(self):
        """For boolean operations: the largest polygon and all others, whatever their layers."""
        items = [(layer, shape.polygon) for layer, shape in self._split()[0] if not shape.is_text()]
        if len(items) < 2:
            raise ValueError("Select two or more polygons, boxes or paths")
        items.sort(key=lambda i: -i[1].area())
        return items[0][0], pya.Region(items[0][1]), pya.Region([p for _, p in items[1:]])

    def do_subtract(self):
        layer, first, rest = self._first_and_rest()
        self._merge({layer: first - rest})

    def do_intersect(self):
        layer, first, rest = self._first_and_rest()
        self._merge({layer: first & rest})

    def do_size(self, text):
        value = _number("Size", text)
        self._merge({layer: r.merged().sized(round(value / self.layout.dbu)) for layer, r in self._regions().items()})

    def do_round_corners(self, text):
        value = _number("Radius", text) / self.layout.dbu
        if value <= 0:
            raise ValueError(f"Radius: invalid value '{text}'")
        self._merge({layer: r.merged().rounded_corners(value, value, 64) for layer, r in self._regions().items()})

    def do_to_layer(self):
        """Moves the selected shapes to the current layer."""
        shapes, _ = self._split()
        if not shapes:
            raise ValueError("Select shapes")
        target = self._current_layer_index()
        self.view.clear_object_selection()
        done = []
        for layer, shape in shapes:
            if layer != target:
                copy = self.cell.shapes(target).insert(shape)
                shape.delete()
                shape = copy
            done.append((target, shape))
        self._select(done)

    def do_make_cell(self, name):
        """Moves the selection to a new cell, placed where the selection was."""
        shapes, instances = self._split()
        cell = self._create_cell(name)
        self.view.clear_object_selection()
        for layer, shape in shapes:
            cell.shapes(layer).insert(shape)
            shape.delete()
        for instance in instances:
            cell.insert(instance)
            instance.delete()
        self._select(instances=[self.cell.insert(pya.CellInstArray(cell.cell_index(), pya.Trans()))])

    def do_flatten(self):
        """Puts the content of the selected instances in the cell being edited."""
        _, instances = self._split()
        if not instances:
            raise ValueError("Select instances")
        self.view.clear_object_selection()
        for instance in instances:
            instance.flatten()

    # -- Properties of the selection, and options of the tools

    def properties(self):
        """JSON list of fields, for one selected object."""
        paths = list(self.view.object_selection)
        if len(paths) != 1:
            return "[]"
        dbu, path = self.layout.dbu, paths[0]
        if path.is_cell_inst():
            return json.dumps(self._instance_fields(path.inst()))
        shape = path.shape
        fields = [_field("layer", "Layer", "layer", self.layout.get_info(path.layer).to_s())]
        if shape.is_box():
            box = shape.box
            fields += [_field(n, d, "double", _micron(v * dbu)) for n, d, v in (
                ("x", "Left (µm)", box.left), ("y", "Bottom (µm)", box.bottom),
                ("w", "Width (µm)", box.width()), ("h", "Height (µm)", box.height()))]
        elif shape.is_path():
            fields.append(_field("w", "Width (µm)", "double", _micron(shape.path_width * dbu)))
            fields.append(_field("points", "Points (x,y; x,y)", "string", self._points(shape.path.each_point())))
        elif shape.is_text():
            fields.append(_field("text", "Text", "string", shape.text_string))
            fields.append(_field("x", "X (µm)", "double", _micron(shape.text.x * dbu)))
            fields.append(_field("y", "Y (µm)", "double", _micron(shape.text.y * dbu)))
        elif shape.is_polygon():
            polygon = shape.polygon
            fields.append(_field("points", "Points (x,y; x,y)", "string", self._points(polygon.each_point_hull()),
                                 readonly=polygon.holes() > 0))
            fields.append(_field("area", "Area (µm²)", "string", _micron(polygon.area() * dbu * dbu), readonly=True))
        return json.dumps(fields)

    def _points(self, points):
        return "; ".join(f"{_micron(p.x * self.layout.dbu)},{_micron(p.y * self.layout.dbu)}" for p in points)

    def _parse_points(self, text, least):
        points = []
        for item in filter(None, (t.strip() for t in text.split(";"))):
            parts = item.split(",")
            if len(parts) != 2:
                raise ValueError(f"Points: invalid value '{item}'")
            points.append(pya.Point(*(round(_number("Points", v) / self.layout.dbu) for v in parts)))
        if len(points) < least:
            raise ValueError(f"At least {least} points are needed")
        return points

    def _instance_fields(self, instance):
        dbu, trans = self.layout.dbu, instance.cplx_trans
        cell = instance.cell
        fields = [
            _field("cell", "Cell", "string", cell.display_title(), readonly=True),
            _field("x", "X (µm)", "double", _micron(trans.disp.x * dbu)),
            _field("y", "Y (µm)", "double", _micron(trans.disp.y * dbu)),
            _field("angle", "Rotation (°)", "double", _micron(trans.angle)),
            _field("mirror", "Mirrored", "bool", trans.is_mirror()),
            _field("na", "Columns", "int", max(1, instance.na)),
            _field("nb", "Rows", "int", max(1, instance.nb)),
            _field("ax", "Column pitch (µm)", "double", _micron(instance.a.x * dbu)),
            _field("by", "Row pitch (µm)", "double", _micron(instance.b.y * dbu)),
        ]
        if instance.is_pcell():
            own, values = [], instance.pcell_parameters_by_name()
            for field in self._pcell_fields(instance.pcell_declaration()):
                value = values.get(field["name"][2:])
                field["default"] = value.to_s() if isinstance(value, pya.LayerInfo) else value
                own.append(field)
            fields[1:1] = own  # first, what is most often changed
        return fields

    @staticmethod
    def _pcell_fields(declaration):
        fields = app_bridge.fields(declaration)
        for field in fields:
            field["name"] = "p." + field["name"]
            field["hidden_for"] = {"p." + s: values for s, values in field["hidden_for"].items()}
        return fields

    def set_properties(self, values_json):
        values = json.loads(values_json)
        self.action("set_values", values)

    def do_set_values(self, values):
        paths = self._selected()
        if len(paths) != 1:
            raise ValueError("Select only one object")
        path = paths[0]
        if path.is_cell_inst():
            self._change_instance(path.inst(), values)
            return
        dbu, shape = self.layout.dbu, path.shape

        def units(name, label):
            return round(_number(label, values[name]) / dbu)

        if shape.is_box():
            x, y, w, h = (units(n, d) for n, d in (("x", "Left"), ("y", "Bottom"), ("w", "Width"), ("h", "Height")))
            if w <= 0 or h <= 0:
                raise ValueError("Width and height must be positive")
            new = pya.Box(x, y, x + w, y + h)
        elif shape.is_path():
            new, width = shape.path, units("w", "Width")
            if width <= 0:
                raise ValueError("Width must be positive")
            new.points = self._parse_points(values["points"], 1)
            new.width = width
        elif shape.is_text():
            new = shape.text
            new.string = values["text"]
            new.x, new.y = units("x", "X"), units("y", "Y")
        elif shape.is_polygon() and shape.polygon.holes() == 0:
            new = pya.Polygon(self._parse_points(values["points"], 3))
        else:
            new = shape.polygon
        target = self.layout.layer(_parse_layer(values["layer"]))
        self.view.clear_object_selection()
        copy = self.cell.shapes(target).insert(new)
        shape.delete()
        self._select([(target, copy)])

    def _change_instance(self, instance, values):
        dbu = self.layout.dbu
        if instance.is_pcell():
            # From the current values: the parameters that are not in the form keep theirs
            new = self._convert(instance.pcell_declaration(), {k[2:]: v for k, v in values.items() if k[:2] == "p."},
                                instance.pcell_parameters_by_name())
        x, y, ax, by = (round(_number(d, values[n]) / dbu) for n, d in (
            ("x", "X"), ("y", "Y"), ("ax", "Column pitch"), ("by", "Row pitch")))
        na, nb = (int(_number(d, values[n])) for n, d in (("na", "Columns"), ("nb", "Rows")))
        if na < 1 or nb < 1:
            raise ValueError("Columns and rows must be 1 or more")
        old = instance.cplx_trans
        trans = pya.ICplxTrans(old.mag, _number("Rotation", values["angle"]), str(values["mirror"]).lower() == "true", x, y)
        a, b = pya.Vector(ax, instance.a.y), pya.Vector(instance.b.x, by)
        self.view.clear_object_selection()
        if na * nb > 1:
            instance.cell_inst = pya.CellInstArray(instance.cell_index, trans, a, b, na, nb)
        else:
            instance.cell_inst = pya.CellInstArray(instance.cell_index, trans)
        if instance.is_pcell():
            instance.change_pcell_parameters(new)
            self._check_pcell(instance.cell)
        self._select(instances=[instance])

    @staticmethod
    def _convert(declaration, values, current=None):
        """All parameters of a PCell: the current or the default ones, changed by the typed values."""
        declared = {p.name: p for p in declaration.get_parameters()}
        result = {name: p.default for name, p in declared.items()} | (current or {})
        for name, text in values.items():
            result[name] = app_bridge._convert(declared[name], text)
        return result

    @staticmethod
    def _check_pcell(cell):
        it = cell.begin_shapes_rec(cell.layout().error_layer())
        if not it.at_end() and it.shape().is_text():
            raise ValueError(app_bridge._readable(it.shape().text_string))

    # -- PCells and cells

    def choose_pcell(self, library, name, values_json="{}"):
        """The next touches place this PCell."""
        declaration = app_bridge._declaration(library, name)
        values = self._convert(declaration, json.loads(values_json))
        _source, cell = self._check_preview(library, name, values)  # the cell needs its layout
        self._choose(library, name, values, cell.dbbox())

    def choose_cell(self, index):
        cell = self.layout.cell(index)
        if index == self.cell.cell_index() or self.cell.cell_index() in cell.called_cells():
            raise ValueError(f"Cell '{cell.name}' cannot be placed inside itself")
        self._choose("", cell.name, {}, cell.dbbox())

    def _choose(self, library, name, values, box):
        self.placed_box = box
        view = self.view
        view.set_config("edit-inst-lib-name", library)
        view.set_config("edit-inst-cell-name", name)
        view.set_config("edit-inst-pcell-parameters", _parameter_string(values))
        self.pcell = (library, name, values)
        self.set_mode("instance")

    @staticmethod
    def _check_preview(library, name, values):
        layout = pya.Layout()
        cell = layout.create_cell(name, library, values)
        Editor._check_pcell(cell)
        return layout, cell

    def preview(self, library, name, values_json, width, height):
        """An image, as in frame, of a PCell before it is placed."""
        values = self._convert(app_bridge._declaration(library, name), json.loads(values_json))
        source, cell = self._check_preview(library, name, values)
        view = LayoutView(True)
        view.set_config("background-color", self.view.get_config("background-color"))
        index = view.create_layout(False)
        layout = view.cellview(index).layout()
        layout.dbu = source.dbu
        target = layout.create_cell("PREVIEW")
        target.copy_tree(cell)
        view.active_cellview().cell = target
        view.max_hier_levels = 1000
        view.add_missing_layers()
        view.resize(width, height)
        view.zoom_fit()
        return view.get_pixels(width, height).to_bytes()

    def show_cell(self, index):
        self.set_mode("select")
        self.view.clear_selection()
        self.drc.clear()
        self.view.active_cellview().cell = self.layout.cell(index)
        self.fit()

    def _create_cell(self, name):
        name = name.strip()
        if not name:
            raise ValueError("The cell needs a name")
        if self.layout.has_cell(name):
            raise ValueError(f"Cell '{name}' already exists")
        return self.layout.create_cell(name)

    def do_new_cell(self, name):
        self._create_cell(name)

    def do_rename_cell(self, index, name):
        cell, name = self.layout.cell(index), name.strip()
        if cell.is_proxy():
            raise ValueError("Cells of a library cannot be renamed")
        if not name or (self.layout.has_cell(name) and self.layout.cell(name).cell_index() != index):
            raise ValueError(f"Cell '{name}' already exists" if name else "The cell needs a name")
        cell.name = name

    def do_delete_cell(self, index):
        if index == self.cell.cell_index():
            raise ValueError("The cell being shown cannot be deleted")
        self.view.clear_object_selection()
        self.layout.prune_cell(index, -1)

    # -- Layers

    def _layer(self, position):
        it = self.view.begin_layers()
        it.to_sibling(position)
        return it

    def _current_layer_index(self):
        it = self.view.current_layer
        if it.is_null():
            raise ValueError("Choose a layer first")
        index = it.current().layer_index()
        return index if index >= 0 else self.layout.layer(pya.LayerInfo.from_string(it.current().source.split("@")[0]))

    def select_layer(self, position):
        self.view.current_layer = self._layer(position)

    def set_layer_visible(self, position, visible):
        self._layer(position).current().visible = visible

    def set_all_visible(self, visible, except_current=False):
        for position in range(sum(1 for _ in self.view.each_layer())):
            it = self._layer(position)
            it.current().visible = visible or (except_current and it == self.view.current_layer)

    def set_layer_color(self, position, color):
        node = self._layer(position).current()
        node.fill_color = node.frame_color = color | 0xFF000000

    def set_layer_pattern(self, position, pattern):
        self._layer(position).current().dither_pattern = pattern

    def do_new_layer(self, text):
        info = _parse_layer(text)
        if self.layout.find_layer(info) is not None:
            raise ValueError(f"Layer {info.to_s()} already exists")
        self.layout.insert_layer(info)

    def do_delete_layer(self, position):
        it = self._layer(position)
        index = it.current().layer_index()
        self.view.clear_object_selection()
        if index >= 0:
            self.layout.delete_layer(index)
        self.view.delete_layer(it)

    # -- Design rules

    def drc_rules(self):
        return json.dumps(self.drc.rules)

    def drc_set_rule(self, index, rule_json):
        """Changes a rule, or adds it if the index is -1."""
        self.drc.set_rule(index, json.loads(rule_json))

    def drc_delete_rule(self, index):
        self.drc.delete_rule(index)

    def drc_load(self, path):
        with open(path, encoding="utf-8-sig") as f:
            self.drc.set_rules(drc.parse(f.read()))

    def drc_save(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(drc.script(self.drc.rules))

    def drc_start(self):
        """Then drc_step has to be called for each rule, or drc_clear to give up."""
        self.view.clear_selection()
        self.drc.start()
        self.drc_changes = self.changes

    def drc_step(self):
        self.drc.step(self.cell)

    def drc_clear(self):
        self.drc.clear()

    def drc_go(self, rule, index):
        """Shows one of the errors."""
        box = self.drc.select(rule, index)
        size = max(box.width(), box.height(), 10 * self.layout.dbu)
        self.view.zoom_box(box.enlarged(3 * size, 3 * size))

    def drc_export(self, path):
        self.drc.export(path, self.cell)

    # -- 3D view

    def stack_layers(self):
        """The layers of the mesh, from view3d.py, with their heights."""
        layers = view3d.used_layers(self.view, self.cell)
        self.stack.complete([name for name, _, _ in layers])
        return json.dumps([{"name": name, "color": color, "base": self.stack.heights[name][0],
                            "height": self.stack.heights[name][1]} for name, _, color in layers])

    def stack_set(self, name, base, height):
        self.stack.set(name, _number("Base", base), _number("Thickness", height))

    def stack_load(self, path):
        self.stack.load(path)

    def stack_save(self, path):
        self.stack.save(path)

    def section_start(self):
        """The next ruler is the line of the cross section."""
        self.set_mode("ruler")
        self.cutting = {a.id() for a in self.view.each_annotation()}

    def _section_state(self):
        """None, "drawing" or "ready". Then the app calls section."""
        if self.cutting is None:
            return None
        if self.points == 0 and self.drag is None:
            for ruler in self.view.each_annotation():
                if ruler.id() not in self.cutting:
                    self.cut = (ruler.p1, ruler.p2)
                    return "ready"
        return "drawing"

    def section(self):
        self.cutting = None
        length, layers = view3d.section(self.view, self.cell, *self.cut)
        self.stack.complete([name for name, _, _ in layers])
        return json.dumps({"length": length, "layers": [
            {"name": name, "color": color, "base": self.stack.heights[name][0], "height": self.stack.heights[name][1],
             "spans": spans} for name, color, spans in layers]})

    def stl_save(self, path, options):
        """options: "layers" to include, "scale" in mm for each µm, "zoom_z" and "visible_only"."""
        options = json.loads(options)
        heights = {name: self.stack.heights[name] for name in options["layers"]}
        data = view3d.stl(self.view, self.cell, heights, _number("Scale", options["scale"]),
                          _number("Heights", options["zoom_z"]), self.view.box() if options["visible_only"] else None)
        with open(path, "wb") as f:
            f.write(data)

    def mesh(self, visible_only):
        return view3d.mesh(self.view, self.cell, self.view.box() if visible_only else None)

    # -- The tools of tools.py

    def translate(self, message):
        return messages.translate(message)

    def set_language(self, language):
        tools.language = "pt" if language.startswith("pt") else "en"

    def tools(self):
        return json.dumps(tools.catalog())

    def tool_fields(self, name):
        """What has to be asked before the tool can run, in the format of app_bridge.parameters."""
        return json.dumps(tools.fields(self, name))

    def run_tool(self, name, values_json="{}"):
        """The text to be shown, or an empty one. If the tool fails, the layout stays as it was."""
        tool = tools.TOOLS[name]
        values = tools.values(name, json.loads(values_json))
        result = []
        if not tool["edits"]:
            self._guard(lambda: result.append(tool["run"](self, values)), edits=False)
            return result[0] or ""
        if self.points or self.drag:
            self.set_mode(self.mode)  # also clears the selection
        title = tools._(*tool["titles"])
        before = self.manager.transaction_for_undo() if self.manager.has_undo() else None
        if title == before:
            title += "\u200b"  # so that the two can be told apart below

        def run():
            self.view.transaction(title)
            try:
                with self._without_leftovers():
                    result.append(tool["run"](self, values))
                # Now, so that one undo takes back the layout and the list of layers
                self._update_layers()
            except BaseException:
                self.view.clear_object_selection()
                self.view.commit()
                # KLayout keeps no transaction that has changed nothing
                if self.manager.has_undo() and self.manager.transaction_for_undo() == title:
                    self.manager.undo()
                raise
            finally:
                if self.view.is_transacting():
                    self.view.commit()
                if not self.layout.is_valid_cell_index(self.view.active_cellview().cell_index):
                    tops = self.layout.top_cells()
                    self.view.active_cellview().cell = tops[0] if tops else self.layout.create_cell("TOP")
        self._guard(run)
        return result[0] or ""

    def _show_results(self, results):
        """Marks regions in the drawing, as the errors of the DRC. results: pairs of name and region."""
        self.view.clear_selection()
        self.drc.show(results, self.layout.dbu)
        self.drc_changes = self.changes

    # -- Options

    def set_option(self, name, text):
        key = {"grid": "edit-grid", "angle": "edit-connect-angle-mode", "path_width": "edit-path-width",
               "text": "edit-text-string", "background": "background-color",
               "inst_angle": "edit-inst-angle", "inst_mirror": "edit-inst-mirror"}[name]
        if name in ("grid", "path_width"):
            value = _number("Grid" if name == "grid" else "Width", text)
            if value <= 0:
                raise ValueError("The value must be positive")
            text = _micron(value)
        if name == "angle":
            self.view.set_config("edit-move-angle-mode", text)
        self.view.set_config(key, text)

    def option(self, name):
        return self.view.get_config({"path_width": "edit-path-width", "text": "edit-text-string"}[name])


def _parameter_string(values):
    """As lay::pcell_parameters_to_string, which reads the parameters of the instance tool."""
    def quoted(text):
        return "'" + str(text).replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"

    def encode(value):
        if value is None:
            return "nil"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, int):
            return f"#{value}"
        if isinstance(value, float):
            return f"##{value!r}"
        if isinstance(value, pya.LayerInfo):
            return f"[layer:{value.to_s()}]"
        return quoted(value)
    return "".join(f"{quoted(name)}:{encode(value)};" for name, value in values.items())
