package io.github.grsgama.lithotoolbox

import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.gestures.drag
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalViewConfiguration
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.hypot

private val PALETTE = listOf(
    0xFF5B8DEF, 0xFFE8743B, 0xFF19A979, 0xFFED4A7B, 0xFF945ECF, 0xFF13A4B4, 0xFFC9A227, 0xFF8AB833,
).map { Color(it) }

fun layerColor(layer: Int, datatype: Int): Color = PALETTE[Math.floorMod(layer - 1 + 3 * datatype, PALETTE.size)]

private class LayerPath(val info: LayerInfo, val path: Path)

/** Paths in database units, relative to the center of the layout to keep the precision of floats. */
private fun buildPaths(drawing: Drawing, box: Box): List<LayerPath> = drawing.layers.map { layer ->
    val path = Path() // winding fill: overlapping polygons are filled, and holes run the other way
    forEachContour(drawing.data, layer) { start, points ->
        for (k in 0 until points) {
            val x = (drawing.data[start + 2 * k] - box.centerX).toFloat()
            val y = (drawing.data[start + 2 * k + 1] - box.centerY).toFloat()
            if (k == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        path.close()
    }
    LayerPath(layer, path)
}

/** [viewport] null shows the whole layout. */
@Composable
fun LayoutView(
    drawing: Drawing,
    hidden: List<Pair<Int, Int>>,
    viewport: Viewport?,
    onViewport: (Viewport) -> Unit,
    ruler: Boolean,
    modifier: Modifier,
) {
    val box = drawing.box ?: Box(-500.0, -500.0, 500.0, 500.0)
    val paths = remember(drawing) { buildPaths(drawing, box) }
    var size by remember { mutableStateOf(Size.Zero) }
    // Ends of the ruler, in database units
    var measure by remember(ruler, drawing) { mutableStateOf<Pair<Offset, Offset>?>(null) }
    val current by rememberUpdatedState(viewport ?: Viewport.fit(box, size.width, size.height))
    val report by rememberUpdatedState(onViewport)
    val slop = LocalViewConfiguration.current.touchSlop

    val gestures = if (ruler) {
        Modifier.pointerInput(drawing) {
            fun layout(p: Offset): Offset {
                val x = current.toLayoutX(p.x, size.width)
                val y = current.toLayoutY(p.y, size.height)
                // Snaps to a vertex near the finger
                val vertex = nearestVertex(drawing, hidden, x, y, 16.dp.toPx() / current.scale)
                return if (vertex != null) Offset(vertex.first.toFloat(), vertex.second.toFloat()) else Offset(x.toFloat(), y.toFloat())
            }
            // Not detectDragGestures, which only starts after the finger has moved a little
            awaitEachGesture {
                val down = awaitFirstDown()
                val start = layout(down.position)
                measure = start to start
                drag(down.id) {
                    measure = start to layout(it.position)
                    it.consume()
                }
            }
        }
    } else {
        Modifier.pointerInput(false) {
            detectTransformGestures { focus, pan, zoom, _ ->
                report(current.moved(focus.x, focus.y, pan.x, pan.y, zoom, size.width, size.height))
            }
        }
    }

    Canvas(
        modifier.clipToBounds().background(BACKGROUND)
            .onSizeChanged { size = Size(it.width.toFloat(), it.height.toFloat()) }
            .then(gestures),
    ) {
        if (this.size.minDimension <= 0) return@Canvas
        val view = viewport ?: Viewport.fit(box, this.size.width, this.size.height)
        drawLayers(paths, hidden, box, view)
        drawScaleBar(view, drawing.dbu)
        measure?.let { (a, b) -> if (hypot(b.x - a.x, b.y - a.y) * view.scale > slop) drawRuler(a, b, view, drawing.dbu) }
    }
}

private val BACKGROUND = Color(0xFF101418)

private fun DrawScope.drawLayers(paths: List<LayerPath>, hidden: List<Pair<Int, Int>>, box: Box, view: Viewport) {
    val matrix = Matrix().apply {
        setScale(view.scale.toFloat(), -view.scale.toFloat())
        postTranslate(view.toScreenX(box.centerX, size.width), view.toScreenY(box.centerY, size.height))
    }
    val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    val onScreen = Path()
    drawIntoCanvas { canvas ->
        for (layer in paths) {
            if ((layer.info.layer to layer.info.datatype) in hidden) continue
            val color = layerColor(layer.info.layer, layer.info.datatype)
            layer.path.transform(matrix, onScreen)
            paint.style = Paint.Style.FILL
            paint.color = color.copy(alpha = 0.45f).toArgb()
            canvas.nativeCanvas.drawPath(onScreen, paint)
            // The outline keeps shapes that are smaller than a pixel visible
            paint.style = Paint.Style.STROKE
            paint.strokeWidth = 1f
            paint.color = color.toArgb()
            canvas.nativeCanvas.drawPath(onScreen, paint)
        }
    }
}

private fun DrawScope.label(text: String, x: Float, y: Float, color: Color = Color.White) {
    val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        this.color = color.toArgb()
        textSize = 13.sp.toPx()
        setShadowLayer(4f, 0f, 0f, android.graphics.Color.BLACK)
    }
    drawIntoCanvas { it.nativeCanvas.drawText(text, x, y, paint) }
}

private fun DrawScope.drawScaleBar(view: Viewport, dbu: Double) {
    val um = niceLength(size.width / 3 / view.scale * dbu)
    val length = (um / dbu * view.scale).toFloat()
    val x = 12.dp.toPx()
    val y = size.height - 12.dp.toPx()
    drawLine(Color.White, Offset(x, y), Offset(x + length, y), 3.dp.toPx())
    label(formatLength(um), x, y - 6.dp.toPx())
}

private fun DrawScope.drawRuler(a: Offset, b: Offset, view: Viewport, dbu: Double) {
    val start = Offset(view.toScreenX(a.x.toDouble(), size.width), view.toScreenY(a.y.toDouble(), size.height))
    val end = Offset(view.toScreenX(b.x.toDouble(), size.width), view.toScreenY(b.y.toDouble(), size.height))
    val color = Color(0xFFFFE066)
    drawLine(color, start, end, 2.dp.toPx())
    for (p in listOf(start, end)) drawCircle(color, 4.dp.toPx(), p)
    val dx = (b.x - a.x).toDouble() * dbu
    val dy = (b.y - a.y).toDouble() * dbu
    label("${formatLength(hypot(dx, dy))}  (dx ${formatLength(kotlin.math.abs(dx))}, dy ${formatLength(kotlin.math.abs(dy))})", 12.dp.toPx(), 22.dp.toPx(), color)
}
