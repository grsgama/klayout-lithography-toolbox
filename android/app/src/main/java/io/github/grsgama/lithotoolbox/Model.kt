package io.github.grsgama.lithotoolbox

import org.json.JSONArray
import org.json.JSONObject

data class PCell(val library: String, val name: String)

enum class ParamType { INT, DOUBLE, STRING, BOOL, LAYER }

data class Param(
    val name: String,
    val description: String,
    val type: ParamType,
    val unit: String,
    val readonly: Boolean,
    /** As text, the way it is typed and sent to Python. */
    val default: String,
    /** Description and value of each choice, or empty. */
    val choices: List<Pair<String, String>>,
)

/** [icon]: ARGB pixels, as KLayout draws the layer in its list. */
class Layer(val source: String, val visible: Boolean, val current: Boolean, val icon: ByteArray)

data class Cell(val index: Int, val name: String, val fromLibrary: Boolean, val children: List<Int>)

data class Cells(val current: Int, val top: List<Int>, val all: Map<Int, Cell>)

/** A design rule. [value] and [other], the second layer, are empty if the check has no use for them. */
data class DrcRule(val name: String = "", val check: String = "width", val layer: String = "", val other: String = "", val value: String = "") {
    fun toJson() = JSONObject(mapOf("name" to name, "check" to check, "layer" to layer, "other" to other, "value" to value)).toString()
}

/** Of one rule. Only the first [listed] errors can be shown. [missing]: layers that the layout does not have. */
data class DrcResult(val name: String, val count: Int, val listed: Int, val missing: List<String>)

/** [rule] and [index] are those of the error being shown, or -1. [text]: its measure. */
data class Drc(val results: List<DrcResult>, val rule: Int, val index: Int, val text: String, val outdated: Boolean)

/** What editor.py says after each action. Layers, cells and [drc] are null if they have not changed. */
data class EditorState(
    val mode: String = "select",
    val undo: String? = null,
    val redo: String? = null,
    val changed: Boolean = false,
    val changes: Int = 0,
    val selected: Int = 0,
    val drawing: Boolean = false,
    val clipboard: Boolean = false,
    val grid: String = "",
    val angle: String = "any",
    val background: String = "",
    val pcell: String? = null,
    val position: String = "",
    val layers: List<Layer>? = null,
    val cells: Cells? = null,
    val drc: Drc? = null,
)

fun parseState(text: String, decode: (String) -> ByteArray): EditorState {
    val json = JSONObject(text)
    fun optional(name: String) = if (json.isNull(name)) null else json.getString(name)
    return EditorState(
        mode = json.getString("mode"),
        undo = optional("undo"),
        redo = optional("redo"),
        changed = json.getBoolean("changed"),
        changes = json.getInt("changes"),
        selected = json.getInt("selected"),
        drawing = json.getBoolean("drawing"),
        clipboard = json.getBoolean("clipboard"),
        grid = json.getString("grid"),
        angle = json.getString("angle"),
        background = json.getString("background"),
        pcell = optional("pcell"),
        position = json.getString("position"),
        layers = json.optJSONArray("layers")?.objects()?.map {
            Layer(it.getString("source"), it.getBoolean("visible"), it.getBoolean("current"), decode(it.getString("icon")))
        },
        cells = json.optJSONObject("cells")?.let { cells ->
            Cells(
                cells.getInt("current"),
                cells.getJSONArray("top").ints(),
                cells.getJSONArray("all").objects().map {
                    Cell(it.getInt("index"), it.getString("name"), it.getBoolean("library"), it.getJSONArray("children").ints())
                }.associateBy { it.index },
            )
        },
        drc = json.optJSONObject("drc")?.let { drc ->
            Drc(
                drc.optJSONArray("rules")?.objects().orEmpty().map {
                    DrcResult(it.getString("name"), it.getInt("count"), it.getInt("listed"), it.getJSONArray("missing").strings())
                },
                drc.getInt("rule"), drc.getInt("index"), drc.getString("text"), drc.getBoolean("outdated"),
            )
        },
    )
}

fun parseRules(text: String): List<DrcRule> = JSONArray(text).objects().map {
    DrcRule(it.getString("name"), it.getString("check"), it.getString("layer"), it.getString("other"), it.getString("value"))
}

fun parseParams(text: String): List<Param> = JSONArray(text).objects().map { p ->
    val choices = p.getJSONArray("choices")
    Param(
        name = p.getString("name"),
        description = p.getString("description"),
        type = ParamType.valueOf(p.getString("type").uppercase()),
        unit = p.getString("unit"),
        readonly = p.getBoolean("readonly"),
        default = p.get("default").toString(),
        choices = (0 until choices.length()).map {
            val choice = choices.getJSONArray(it)
            choice.getString(0) to choice.get(1).toString()
        },
    )
}

fun parseCatalog(text: String): List<PCell> =
    JSONArray(text).objects().map { PCell(it.getString("library"), it.getString("name")) }

private fun JSONArray.objects(): List<JSONObject> = (0 until length()).map { getJSONObject(it) }
private fun JSONArray.strings(): List<String> = (0 until length()).map { getString(it) }
private fun JSONArray.ints(): List<Int> = (0 until length()).map { getInt(it) }

/** A cell in the tree, with its depth. [path] tells apart the places where the same cell is used. */
data class TreeRow(val cell: Cell, val depth: Int, val path: String, val open: Boolean)

/** The visible rows of the cell tree. */
fun treeRows(cells: Cells, open: Set<String>): List<TreeRow> {
    val rows = mutableListOf<TreeRow>()
    fun add(index: Int, depth: Int, parent: String) {
        val cell = cells.all[index] ?: return
        val path = "$parent/$index"
        rows += TreeRow(cell, depth, path, path in open)
        if (path in open) cell.children.forEach { add(it, depth + 1, path) }
    }
    cells.top.forEach { add(it, 0, "") }
    return rows
}

/** Moves a point p of the screen to scale * p + (x, y). */
data class Movement(val scale: Float = 1f, val x: Float = 0f, val y: Float = 0f) {
    /** Then moves by dx, dy and enlarges around cx, cy. */
    fun then(zoom: Float, cx: Float, cy: Float, dx: Float, dy: Float) =
        Movement(scale * zoom, zoom * (x - cx) + cx + dx, zoom * (y - cy) + cy + dy)

    /** What is left to be done if [done], the first part of this movement, is already done. */
    fun after(done: Movement): Movement {
        val rest = scale / done.scale
        return Movement(rest, x - rest * done.x, y - rest * done.y)
    }
}
