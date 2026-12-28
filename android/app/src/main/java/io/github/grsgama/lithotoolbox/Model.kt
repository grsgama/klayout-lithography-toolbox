package io.github.grsgama.lithotoolbox

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.pow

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

data class LayerInfo(val layer: Int, val datatype: Int, val polygons: Int, val start: Int, val count: Int)

/** Limits in database units. */
data class Box(val left: Double, val bottom: Double, val right: Double, val top: Double) {
    val width get() = right - left
    val height get() = top - bottom
    val centerX get() = (left + right) / 2
    val centerY get() = (bottom + top) / 2
}

data class Drawing(
    val dbu: Double,
    val errors: List<String>,
    val layers: List<LayerInfo>,
    val box: Box?,
    val data: IntArray,
)

/** The geometry of app_bridge.render: little-endian int32. */
fun decodeInts(bytes: ByteArray): IntArray {
    val buffer = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asIntBuffer()
    return IntArray(buffer.remaining()).also { buffer.get(it) }
}

/** Calls [contour] with the position of the first x and the number of points of each contour. */
inline fun forEachContour(data: IntArray, layer: LayerInfo, contour: (start: Int, points: Int) -> Unit) {
    var i = layer.start
    repeat(layer.polygons) {
        val contours = data[i++]
        repeat(contours) {
            val points = data[i++]
            contour(i, points)
            i += 2 * points
        }
    }
    check(i == layer.start + layer.count) { "Geometry of layer ${layer.layer}/${layer.datatype} is damaged" }
}

/** The vertex closest to x, y in the visible layers, if there is one within [radius]. */
fun nearestVertex(drawing: Drawing, hidden: List<Pair<Int, Int>>, x: Double, y: Double, radius: Double): Pair<Int, Int>? {
    var best = radius * radius
    var found: Pair<Int, Int>? = null
    for (layer in drawing.layers) {
        if ((layer.layer to layer.datatype) in hidden) continue
        forEachContour(drawing.data, layer) { start, points ->
            for (i in start until start + 2 * points step 2) {
                val dx = drawing.data[i] - x
                val dy = drawing.data[i + 1] - y
                if (dx * dx + dy * dy <= best) {
                    best = dx * dx + dy * dy
                    found = drawing.data[i] to drawing.data[i + 1]
                }
            }
        }
    }
    return found
}

/** What part of the layout is on screen: [scale] in pixels per database unit, y up. */
data class Viewport(val centerX: Double, val centerY: Double, val scale: Double) {
    fun toLayoutX(x: Float, width: Float) = centerX + (x - width / 2) / scale
    fun toLayoutY(y: Float, height: Float) = centerY - (y - height / 2) / scale
    fun toScreenX(x: Double, width: Float) = ((x - centerX) * scale + width / 2).toFloat()
    fun toScreenY(y: Double, height: Float) = ((centerY - y) * scale + height / 2).toFloat()

    /** Drag and pinch: the layout point under the fingers stays under them. */
    fun moved(focusX: Float, focusY: Float, panX: Float, panY: Float, zoom: Float, width: Float, height: Float): Viewport {
        val newScale = (scale * zoom).coerceIn(MIN_SCALE, MAX_SCALE)
        val x = toLayoutX(focusX - panX, width)
        val y = toLayoutY(focusY - panY, height)
        return Viewport(x - (focusX - width / 2) / newScale, y + (focusY - height / 2) / newScale, newScale)
    }

    companion object {
        const val MIN_SCALE = 1e-6
        const val MAX_SCALE = 100.0

        fun fit(box: Box, width: Float, height: Float): Viewport {
            val scale = minOf(width / maxOf(box.width, 1.0), height / maxOf(box.height, 1.0)) * 0.9
            return Viewport(box.centerX, box.centerY, scale.coerceIn(MIN_SCALE, MAX_SCALE))
        }
    }
}

/** Largest 1, 2 or 5 times a power of ten that is not above [max]. */
fun niceLength(max: Double): Double {
    val power = 10.0.pow(floor(log10(max)))
    return listOf(5.0, 2.0, 1.0).map { it * power }.firstOrNull { it <= max * (1 + 1e-9) } ?: power
}

/** A length in um, as nm, um or mm. */
fun formatLength(um: Double): String {
    val (value, unit) = when {
        um < 1 -> um * 1000 to "nm"
        um < 1000 -> um to "µm"
        else -> um / 1000 to "mm"
    }
    return "%.3f".format(java.util.Locale.ROOT, value).trimEnd('0').trimEnd('.') + " " + unit
}
