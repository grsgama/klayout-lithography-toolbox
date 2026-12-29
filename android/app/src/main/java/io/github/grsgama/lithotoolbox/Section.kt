package io.github.grsgama.lithotoolbox

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.unit.toSize
import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.pow

/** What a line cuts of each layer, from view3d.py. [pieces] has the starts and ends, in µm from the start of the line. */
data class Section(val length: Float, val layers: List<StackLayer>, val pieces: List<List<Pair<Float, Float>>>)

/** A part of the layer [layer], from [start] to [end]. */
data class Piece(val layer: Int, val start: Float, val end: Float)

/** In the order in which they are drawn: where heights overlap, the layer that starts higher covers the other. */
fun Section.drawn(stack: List<StackLayer>): List<Piece> =
    stack.indices.filter { stack[it].visible }.sortedBy { stack[it].base }
        .flatMap { i -> pieces[i].map { (start, end) -> Piece(i, start, end) } }

/** The piece at a distance and height in µm. If there is none, one that is at most [dx], [dz] away: films can be too thin to hit. */
fun Section.pieceAt(stack: List<StackLayer>, x: Float, z: Float, dx: Float, dz: Float): Piece? {
    val all = drawn(stack)
    fun hit(dx: Float, dz: Float) = all.lastOrNull { piece ->
        val layer = stack[piece.layer]
        x in piece.start - dx..piece.end + dx && z in layer.base - dz..layer.top + dz
    }
    return hit(0f, 0f) ?: hit(dx, dz)
}

/** 1, 2 or 5 times a power of ten, at least [least]. */
fun niceStep(least: Float): Float {
    val power = 10f.pow(floor(log10(least)))
    return power * (listOf(1f, 2f, 5f).firstOrNull { it * power >= least * 0.9999f } ?: 10f)
}

/** From µm to the screen. [zoom] is 1 when the whole line fits. */
private class Scale(section: Section, stack: List<StackLayer>, size: Size, border: Float, zoom: Float, val zoomZ: Float, pan: Offset) {
    private val low = stack.minOfOrNull { it.base } ?: 0f
    private val high = stack.maxOfOrNull { it.top } ?: 1f
    private val fit = ((size.width - 2 * border) / section.length).coerceAtLeast(1e-6f)
    val x = fit * zoom
    val z = fit * zoom * zoomZ
    val left = border + pan.x
    val zero = size.height / 2 + (low + high) / 2 * z + pan.y
}

/** Takes the place of the editor. */
@Composable
fun SectionScreen(model: EditorModel, section: Section, again: () -> Unit, close: () -> Unit) {
    var stack by remember(section) { mutableStateOf(section.layers) }
    val suggested = remember(section) {
        val cut = section.layers.filterIndexed { i, _ -> section.pieces[i].isNotEmpty() }
        suggestedZoomZ(section.length, if (cut.isEmpty()) 0f else cut.maxOf { it.top } - cut.minOf { it.base }, 0.3f)
    }
    var zoomZ by remember(section) { mutableFloatStateOf(suggested) }
    var zoom by remember(section) { mutableFloatStateOf(1f) }
    var pan by remember(section) { mutableStateOf(Offset.Zero) }
    var size by remember { mutableStateOf(Size.Zero) }
    var chosen by remember(section) { mutableStateOf<Piece?>(null) }
    var editing by remember { mutableStateOf<StackLayer?>(null) }
    val texts = rememberTextMeasurer()
    val border = with(LocalDensity.current) { 48.dp.toPx() }
    // Only the layers of the drawing that the line cuts
    val cut = stack.filterIndexed { i, _ -> section.pieces[i].isNotEmpty() }
    val scale by rememberUpdatedState(Scale(section, cut, size, border, zoom, zoomZ, pan))
    val heights by rememberUpdatedState(stack)
    BackHandler(onBack = close)

    BoxWithConstraints(Modifier.fillMaxSize()) {
        val wide = maxWidth >= 700.dp
        Row(Modifier.fillMaxSize()) {
            Box(Modifier.weight(1f).fillMaxHeight().background(BACKGROUND)) {
                Canvas(
                    Modifier.fillMaxSize().clipToBounds().onSizeChanged { size = it.toSize() }
                        .pointerInput(section) {
                            detectTransformGestures { center, moved, factor, _ ->
                                val next = (zoom * factor).coerceIn(0.5f, 2000f)
                                // What is under the fingers stays there
                                val origin = center - Offset(border, size.height / 2f)
                                pan = origin + (pan - origin) * (next / zoom) + moved
                                zoom = next
                            }
                        }
                        .pointerInput(section) {
                            val reach = 12.dp.toPx()
                            detectTapGestures { at ->
                                chosen = section.pieceAt(heights, (at.x - scale.left) / scale.x, (scale.zero - at.y) / scale.z, reach / scale.x, reach / scale.z)
                            }
                        },
                ) {
                    drawAxes(scale, section.length, texts)
                    for (piece in section.drawn(stack)) drawPiece(scale, stack[piece.layer], piece, piece == chosen)
                }
                val piece = chosen
                Text(
                    when {
                        cut.isEmpty() -> stringResource(R.string.section_empty)
                        piece == null || !stack[piece.layer].visible -> stringResource(R.string.section_hint)
                        else -> stringResource(
                            R.string.section_piece, stack[piece.layer].name, micron(piece.end - piece.start),
                            micron(stack[piece.layer].height), micron(piece.start), micron(piece.end),
                        )
                    },
                    Modifier.align(Alignment.TopStart).padding(start = 48.dp, top = 8.dp, end = 8.dp).background(BACKGROUND).padding(4.dp), color = Color.White, style = MaterialTheme.typography.bodyMedium,
                )
            }
            VerticalDivider()
            Column(Modifier.width(if (wide) 260.dp else 170.dp).fillMaxHeight().background(MaterialTheme.colorScheme.surface)) {
                Row(Modifier.fillMaxWidth().padding(start = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(R.string.section), Modifier.weight(1f), fontWeight = FontWeight.Bold)
                    TextButton(close) { Text(stringResource(R.string.close)) }
                }
                TextButton(again) { Text(stringResource(R.string.section_again)) }
                TextButton({ zoom = 1f; pan = Offset.Zero }) { Text(stringResource(R.string.section_fit)) }
                Column(Modifier.padding(horizontal = 12.dp)) {
                    Text(stringResource(R.string.section_length, micron(section.length)), style = MaterialTheme.typography.bodySmall)
                    ZoomZ(zoomZ, 10 * suggested) { zoomZ = it }
                }
                HorizontalDivider()
                LayerHeights(cut, Modifier.weight(1f), { editing = it }) { name, on ->
                    stack = stack.map { if (it.name == name) it.copy(visible = on) else it }
                }
            }
        }
    }
    editing?.let { layer -> HeightDialog(model, layer, { editing = null }) { layers -> stack = stack.withHeights(layers) } }
}

@Composable
fun ZoomZ(value: Float, most: Float, change: (Float) -> Unit) {
    val shown = value.coerceAtLeast(1f)
    Text(stringResource(R.string.zoom_z, if (shown < 10) "%.1f".format(shown) else "%.0f".format(shown)), style = MaterialTheme.typography.bodySmall)
    Slider(log10(shown), { change(10f.pow(it)) }, valueRange = 0f..log10(most))
}

/** Keeps which layers are visible. */
fun List<StackLayer>.withHeights(layers: List<StackLayer>) = map { old ->
    layers.find { it.name == old.name }?.let { old.copy(base = it.base, height = it.height) } ?: old
}

private val BACKGROUND = Color(0xFF1C1F24)

private fun DrawScope.drawPiece(scale: Scale, layer: StackLayer, piece: Piece, chosen: Boolean) {
    val color = Color(layer.color or 0xFF000000.toInt())
    // Never so thin that it is not seen
    val corner = Offset(scale.left + piece.start * scale.x, scale.zero - layer.top * scale.z)
    val size = Size(((piece.end - piece.start) * scale.x).coerceAtLeast(1f), (layer.height * scale.z).coerceAtLeast(1f))
    drawRect(color, corner, size)
    drawRect(if (chosen) Color.White else BACKGROUND, corner, size, style = Stroke(if (chosen) 3.dp.toPx() else 0.5.dp.toPx()))
}

private fun DrawScope.drawAxes(scale: Scale, length: Float, texts: TextMeasurer) {
    val style = TextStyle(Color(0xFFB0B8C0), 11.sp)
    val line = Color(0xFF39404A)
    // Each number of a step is exact: added steps would drift
    fun ticks(from: Float, to: Float, step: Float, mark: (Float) -> Unit) {
        for (i in ceil(from / step).toInt()..floor(to / step).toInt()) mark(i * step)
    }
    val stepZ = niceStep(40.dp.toPx() / scale.z)
    ticks((scale.zero - size.height) / scale.z, scale.zero / scale.z, stepZ) { z ->
        val y = scale.zero - z * scale.z
        drawLine(line, Offset(0f, y), Offset(size.width, y))
        val label = texts.measure(micron(z), style)
        drawText(label, topLeft = Offset(4.dp.toPx(), y - label.size.height))
    }
    val stepX = niceStep(80.dp.toPx() / scale.x)
    ticks(maxOf(0f, -scale.left / scale.x), minOf(length, (size.width - scale.left) / scale.x), stepX) { x ->
        val at = scale.left + x * scale.x
        drawLine(line, Offset(at, 0f), Offset(at, size.height))
        val label = texts.measure(micron(x) + " µm", style)
        drawText(label, topLeft = Offset(at + 3.dp.toPx(), size.height - label.size.height - 4.dp.toPx()))
    }
}
