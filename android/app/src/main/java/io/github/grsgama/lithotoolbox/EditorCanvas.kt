package io.github.grsgama.lithotoolbox

import androidx.compose.foundation.Canvas
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.PointerEvent
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.PointerInputChange
import androidx.compose.ui.input.pointer.PointerType
import androidx.compose.ui.input.pointer.isPressed
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntSize
import kotlin.math.max
import kotlin.math.pow

private const val DOUBLE_TAP = 300L
private const val LONG_TAP = 450L

/** As in editor.py: where the pen looks for shapes, in pixels of KLayout. */
private const val PEN_RANGE = 6f
/** Bits of MotionEvent: BUTTON_SECONDARY, BUTTON_STYLUS_PRIMARY and BUTTON_STYLUS_SECONDARY. */
private val PEN_BUTTONS = listOf(1, 5, 6)
private val SELECTING = setOf("select", "partial", "move")

/** The layout, drawn by KLayout. What the fingers and the pen do is in [Gestures]. */
@Composable
fun EditorCanvas(model: EditorModel, modifier: Modifier, onProperties: () -> Unit) {
    // KLayout draws lines, patterns and fonts for screens with large pixels
    val pixel = max(1f, LocalDensity.current.density / 1.5f)
    val properties by rememberUpdatedState(onProperties)
    val penColor = MaterialTheme.colorScheme.inversePrimary
    Canvas(
        modifier.clipToBounds()
            .onSizeChanged { model.resize(it.width, it.height, pixel) }
            .pointerInput(model) { wheel(model) }
            .pointerInput(model) {
                val actions = Actions(model, viewConfiguration.touchSlop) { properties() }
                val gestures = Gestures(viewConfiguration.touchSlop, { model.hand }, { model.penOnly }, actions)
                awaitPointerEventScope {
                    while (true) {
                        val event = awaitPointerEvent()
                        if (event.type == PointerEventType.Scroll) continue
                        gestures.handle(event.changes.map { touch(it, event) })
                        event.changes.forEach { it.consume() }
                    }
                }
            },
    ) {
        val frame = model.frame ?: return@Canvas
        val movement = model.movement
        withTransform({
            translate(movement.x, movement.y)
            scale(movement.scale, movement.scale, Offset.Zero)
        }) {
            drawImage(
                frame.bitmap.asImageBitmap(),
                dstSize = IntSize((frame.bitmap.width * model.pixelSize).toInt(), (frame.bitmap.height * model.pixelSize).toInt()),
                filterQuality = if (model.pixelSize == 1f) FilterQuality.None else FilterQuality.Low,
            )
        }
        // The other tools have a cursor of KLayout
        val pen = model.pen
        if (pen != null && !model.hand && model.state.mode in SELECTING) {
            drawCircle(penColor, PEN_RANGE * model.pixelSize, Offset(pen.first, pen.second), style = Stroke(1.5f * density))
        }
    }
}

private fun touch(change: PointerInputChange, event: PointerEvent): Touch {
    val kind = when (change.type) {
        PointerType.Stylus, PointerType.Eraser -> Pointer.PEN
        PointerType.Mouse -> Pointer.MOUSE
        else -> Pointer.FINGER
    }
    return Touch(
        change.id.value, kind, change.uptimeMillis, change.position.x, change.position.y,
        change.previousPosition.x, change.previousPosition.y, change.pressed, change.previousPressed,
        near = !change.pressed && !change.previousPressed && event.type != PointerEventType.Exit,
        // Compose ends what Android has cancelled with a change that is already consumed
        cancelled = !change.pressed && change.isConsumed,
        button = kind == Pointer.PEN && PEN_BUTTONS.any(event.buttons::isPressed),
    )
}

private class Actions(private val model: EditorModel, slop: Float, private val properties: () -> Unit) : CanvasActions {
    private val twiceDistance = slop * 2
    private var lastTap = 0L
    private var lastPlace = Offset.Zero

    override fun tap(x: Float, y: Float, start: Long, end: Long, pen: Boolean) {
        val place = Offset(x, y)
        val twice = end - lastTap < DOUBLE_TAP && (place - lastPlace).getDistance() < twiceDistance
        val mode = model.state.mode
        when {
            twice && (mode == "polygon" || mode == "path") -> model.act { it.run("finish") }
            twice && mode == "select" -> properties()
            else -> model.tap(x, y, end - start > LONG_TAP, pen)
        }
        lastTap = if (twice) 0 else end
        lastPlace = place
    }

    override fun buttonTap(x: Float, y: Float) {
        lastTap = 0
        model.buttonTap(x, y)
    }

    override fun areaStart(x: Float, y: Float) = model.areaStart(x, y)
    override fun penFound() = model.penFound()
    override fun hover(x: Float, y: Float) = model.hover(x, y)
    override fun hoverEnd() = model.hoverEnd()
    override fun dragStart(x: Float, y: Float, pen: Boolean) = model.dragStart(x, y, pen)
    override fun dragMove(x: Float, y: Float) = model.dragMove(x, y)
    override fun dragEnd(x: Float, y: Float) = model.dragEnd(x, y)
    override fun dragAbort() = model.dragAbort()
    override fun move(zoom: Float, cx: Float, cy: Float, dx: Float, dy: Float) = model.move(zoom, cx, cy, dx, dy)
}

private suspend fun androidx.compose.ui.input.pointer.PointerInputScope.wheel(model: EditorModel) =
    awaitPointerEventScope {
        while (true) {
            val event = awaitPointerEvent()
            if (event.type == PointerEventType.Scroll) {
                val change = event.changes.first()
                model.move(1.2f.pow(-change.scrollDelta.y), change.position.x, change.position.y, 0f, 0f)
                change.consume()
            }
        }
    }
