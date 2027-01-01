package io.github.grsgama.lithotoolbox

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke

/** The icon of a tool, drawn in a square of 24 units. */
@Composable
fun ToolIcon(tool: String, color: Color, modifier: Modifier) {
    Canvas(modifier) {
        val u = size.minDimension / 24
        val thin = Stroke(1.6f * u)
        val fill = color.copy(alpha = 0.3f)
        fun shape(vararg p: Float, closed: Boolean = true) = Path().apply {
            moveTo(p[0] * u, p[1] * u)
            for (i in 2 until p.size step 2) lineTo(p[i] * u, p[i + 1] * u)
            if (closed) close()
        }
        fun line(x0: Float, y0: Float, x1: Float, y1: Float) =
            drawLine(color, Offset(x0 * u, y0 * u), Offset(x1 * u, y1 * u), 1.6f * u, StrokeCap.Round)
        fun arrows() {
            line(12f, 3f, 12f, 21f); line(3f, 12f, 21f, 12f)
            line(12f, 3f, 9f, 6f); line(12f, 3f, 15f, 6f); line(12f, 21f, 9f, 18f); line(12f, 21f, 15f, 18f)
            line(3f, 12f, 6f, 9f); line(3f, 12f, 6f, 15f); line(21f, 12f, 18f, 9f); line(21f, 12f, 18f, 15f)
        }
        fun filled(path: Path) {
            drawPath(path, fill)
            drawPath(path, color, style = thin)
        }
        when (tool) {
            "hand" -> {
                dashedBox(color, u)
                line(8f, 12f, 16f, 12f); line(12f, 8f, 12f, 16f)
            }
            "select" -> drawPath(shape(6f, 3f, 6f, 18f, 10f, 14.5f, 13f, 21f, 15.5f, 20f, 12.7f, 13.7f, 18f, 13.5f), color)
            "move" -> arrows()
            "partial" -> {
                filled(shape(4f, 9f, 14f, 9f, 14f, 20f, 4f, 20f))
                line(14f, 9f, 21f, 3f); line(21f, 3f, 17f, 3f); line(21f, 3f, 21f, 7f)
            }
            "ruler" -> {
                filled(shape(2f, 16f, 16f, 2f, 22f, 8f, 8f, 22f))
                line(6f, 12f, 8f, 14f); line(9f, 9f, 12f, 12f); line(12f, 6f, 14f, 8f)
            }
            "polygon" -> filled(shape(4f, 20f, 3f, 9f, 11f, 3f, 21f, 8f, 15f, 12f, 19f, 20f))
            "box" -> filled(shape(3f, 6f, 21f, 6f, 21f, 18f, 3f, 18f))
            "path" -> {
                drawPath(shape(4f, 20f, 4f, 9f, 18f, 9f, 18f, 3f, closed = false), fill, style = Stroke(6 * u))
                drawPath(shape(4f, 20f, 4f, 9f, 18f, 9f, 18f, 3f, closed = false), color, style = thin)
            }
            "text" -> { line(5f, 5f, 19f, 5f); line(12f, 5f, 12f, 20f); line(5f, 5f, 5f, 8f); line(19f, 5f, 19f, 8f) }
            "instance" -> {
                filled(shape(3f, 3f, 21f, 3f, 21f, 21f, 3f, 21f))
                drawCircle(color, 5 * u, Offset(12 * u, 12 * u), style = thin)
            }
            "undo" -> { line(4f, 9f, 9f, 4f); line(4f, 9f, 9f, 14f); curve(color, u, false) }
            "redo" -> { line(20f, 9f, 15f, 4f); line(20f, 9f, 15f, 14f); curve(color, u, true) }
            "fit" -> {
                drawPath(shape(3f, 8f, 3f, 3f, 8f, 3f, closed = false), color, style = thin)
                drawPath(shape(16f, 3f, 21f, 3f, 21f, 8f, closed = false), color, style = thin)
                drawPath(shape(21f, 16f, 21f, 21f, 16f, 21f, closed = false), color, style = thin)
                drawPath(shape(8f, 21f, 3f, 21f, 3f, 16f, closed = false), color, style = thin)
                filled(shape(8f, 8f, 16f, 8f, 16f, 16f, 8f, 16f))
            }
            "finger" -> {
                filled(shape(9f, 15f, 9f, 5f, 10.5f, 3.5f, 12f, 5f, 12f, 11f, 18f, 12.5f, 19f, 14f, 18f, 21f, 10f, 21f, 5f, 15.5f, 6.5f, 14f))
                line(2f, 6f, 6f, 6f); line(2f, 6f, 4f, 4f); line(2f, 6f, 4f, 8f)
                line(15f, 6f, 19f, 6f); line(19f, 6f, 17f, 4f); line(19f, 6f, 17f, 8f)
            }
            "delete" -> { line(5f, 5f, 19f, 19f); line(19f, 5f, 5f, 19f) }
            "properties" -> { for (y in listOf(6f, 12f, 18f)) { line(4f, y, 6f, y); line(9f, y, 20f, y) } }
        }
    }
}

private fun DrawScope.dashedBox(color: Color, u: Float) =
    drawRect(color, Offset(3 * u, 3 * u), Size(18 * u, 18 * u),
        style = Stroke(1.6f * u, pathEffect = PathEffect.dashPathEffect(floatArrayOf(3 * u, 2.4f * u))))

private fun DrawScope.curve(color: Color, u: Float, mirrored: Boolean) {
    fun x(v: Float) = (if (mirrored) 24 - v else v) * u
    val path = Path().apply {
        moveTo(x(4f), 9 * u)
        lineTo(x(14f), 9 * u)
        cubicTo(x(22f), 9 * u, x(22f), 20 * u, x(14f), 20 * u)
        lineTo(x(9f), 20 * u)
    }
    drawPath(path, color, style = Stroke(1.6f * u, cap = StrokeCap.Round))
}
