package io.github.grsgama.lithotoolbox

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.input.pointer.AwaitPointerEventScope
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChanged
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntSize
import kotlin.math.max
import kotlin.math.pow

private const val DOUBLE_TAP = 300L
private const val LONG_TAP = 450L

/** The layout, drawn by KLayout. One finger uses the tool; two fingers move and zoom. */
@Composable
fun EditorCanvas(model: EditorModel, modifier: Modifier, onProperties: () -> Unit) {
    // KLayout draws lines, patterns and fonts for screens with large pixels
    val pixel = max(1f, LocalDensity.current.density / 1.5f)
    val properties by rememberUpdatedState(onProperties)
    Canvas(
        modifier.clipToBounds()
            .onSizeChanged { model.resize(it.width, it.height, pixel) }
            .pointerInput(model) { wheel(model) }
            .pointerInput(model) {
                var lastTap = 0L
                var lastPlace = Offset.Zero
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val end = gesture(model, down.position, down.id.value) ?: return@awaitEachGesture
                    // A tap
                    val near = (end.second - lastPlace).getDistance() < viewConfiguration.touchSlop * 2
                    val twice = end.first - lastTap < DOUBLE_TAP && near
                    val mode = model.state.mode
                    when {
                        model.hand -> Unit
                        twice && (mode == "polygon" || mode == "path") -> model.act { it.run("finish") }
                        twice && mode == "select" -> properties()
                        else -> model.tap(end.second.x, end.second.y, end.first - down.uptimeMillis > LONG_TAP)
                    }
                    lastTap = if (twice) 0 else end.first
                    lastPlace = end.second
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
    }
}

/** Handles moves until all fingers are up. Returns the time and the place if it was only a tap. */
private suspend fun AwaitPointerEventScope.gesture(model: EditorModel, start: Offset, finger: Long): Pair<Long, Offset>? {
    var dragging = false
    var fingers = false // two fingers have been used: until the end, it is not a tap or a drag
    var last = start
    while (true) {
        val event = awaitPointerEvent()
        val pressed = event.changes.filter { it.pressed }
        if (pressed.size > 1 && !fingers) {
            if (dragging) model.dragAbort()
            dragging = false
            fingers = true
        }
        val change = event.changes.firstOrNull { it.id.value == finger }
        if (fingers) {
            if (pressed.size > 1) {
                val center = event.calculateCentroid()
                val pan = event.calculatePan()
                if (center != Offset.Unspecified) {
                    // The centroid is that of the current positions: the zoom is around the previous one
                    val before = center - pan
                    model.move(event.calculateZoom(), before.x, before.y, pan.x, pan.y)
                }
            }
        } else if (change != null && change.pressed && change.positionChanged()) {
            if (model.hand) {
                val moved = change.position - last
                if (dragging || (change.position - start).getDistance() > viewConfiguration.touchSlop) {
                    dragging = true
                    model.move(1f, 0f, 0f, moved.x, moved.y)
                    last = change.position
                }
            } else {
                if (!dragging && (change.position - start).getDistance() > viewConfiguration.touchSlop) {
                    dragging = true
                    model.dragStart(start.x, start.y)
                }
                last = change.position
                if (dragging) model.dragMove(last.x, last.y)
            }
        }
        event.changes.forEach { it.consume() }
        if (pressed.isEmpty()) {
            if (fingers) return null
            val end = change?.position ?: last
            if (!dragging) return (change?.uptimeMillis ?: 0L) to end
            if (!model.hand) model.dragEnd(end.x, end.y)
            return null
        }
    }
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
