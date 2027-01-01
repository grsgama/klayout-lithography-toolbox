package io.github.grsgama.lithotoolbox

import kotlin.math.hypot

enum class Pointer { FINGER, PEN, MOUSE }

/** What is known of a finger, a pen or a mouse, now and in the event before. [near] is a pen over the screen that does not touch it. */
class Touch(
    val id: Long, val kind: Pointer, val time: Long,
    val x: Float, val y: Float, val oldX: Float = x, val oldY: Float = y,
    val down: Boolean = true, val wasDown: Boolean = down, val near: Boolean = false,
    /** Android took it back, for example because it was the palm. */
    val cancelled: Boolean = false,
    /** The button on the side of the pen is pressed. */
    val button: Boolean = false,
)

interface CanvasActions {
    fun penFound()
    fun hover(x: Float, y: Float)
    fun hoverEnd()
    fun tap(x: Float, y: Float, start: Long, end: Long, pen: Boolean)
    fun buttonTap(x: Float, y: Float)
    fun areaStart(x: Float, y: Float)
    fun dragStart(x: Float, y: Float, pen: Boolean)
    fun dragMove(x: Float, y: Float)
    fun dragEnd(x: Float, y: Float)
    fun dragAbort()
    fun move(zoom: Float, cx: Float, cy: Float, dx: Float, dy: Float)
}

/**
 * Tells what the fingers and the pen are doing. Two fingers always move and zoom. One finger uses the tool, or moves the drawing
 * if [fingerMoves]. The pen uses the tool, and then the hand on the screen does nothing. Has nothing of Android, for the tests.
 */
class Gestures(private val slop: Float, private val hand: () -> Boolean, private val fingerMoves: () -> Boolean, private val out: CanvasActions) {
    private var main: Touch? = null // as it was when it touched the screen
    private var dragging = false
    private var moving = false // the view, and not with the tool
    private var button = false // of the pen: it came down, or started to move, with it
    private var several = false // two fingers have been used: until the end, it is not a tap or a drag
    private var penNear = false
    private var penTime = -PALM
    private val ignored = mutableSetOf<Long>()

    fun handle(touches: List<Touch>) {
        touches.filter { it.kind == Pointer.PEN }.forEach(::pen)
        val fingers = touches.filter { it.kind != Pointer.PEN }
        for (finger in fingers) {
            if (finger.down && !finger.wasDown && finger.kind == Pointer.FINGER &&
                (main?.kind == Pointer.PEN || penNear || finger.time - penTime < PALM)
            ) ignored += finger.id
        }
        if (main?.kind != Pointer.PEN) fingers(fingers.filter { it.id !in ignored })
        fingers.forEach { if (!it.down) ignored -= it.id }
    }

    private fun pen(pen: Touch) {
        if (pen.down || pen.near) out.penFound()
        if (pen.down && !pen.wasDown) {
            // The hand that was already there is not a gesture
            stop()
            penNear = false
            begin(pen)
        }
        if (main?.id == pen.id && main?.kind == Pointer.PEN) {
            penTime = pen.time
            one(pen)
        } else if (pen.near) {
            penNear = true
            penTime = pen.time
            out.hover(pen.x, pen.y)
        } else if (penNear && !pen.down) {
            // Also when a hand touches the screen, with the pen still there
            penNear = false
            penTime = pen.time
            out.hoverEnd()
        }
    }

    private fun fingers(fingers: List<Touch>) {
        val down = fingers.filter { it.down }
        if (main == null) {
            val first = down.firstOrNull { !it.wasDown } ?: return
            begin(first)
        }
        if (down.size > 1 && !several) {
            if (dragging && !moving) out.dragAbort()
            dragging = false
            several = true
        }
        if (several) {
            zoom(down.filter { it.wasDown })
            if (down.isEmpty()) clear()
        } else {
            fingers.firstOrNull { it.id == main?.id }?.let(::one)
        }
    }

    private fun begin(touch: Touch) {
        main = touch
        dragging = false
        several = false
        button = false
        moving = hand() || (touch.kind == Pointer.FINGER && fingerMoves())
    }

    private fun one(touch: Touch) {
        val start = main ?: return
        if (touch.cancelled) return stop()
        if (touch.down) {
            if (touch.button && !dragging) {
                button = true
                moving = false
            }
            if (!dragging && hypot(touch.x - start.x, touch.y - start.y) > slop) {
                dragging = true
                if (moving) out.move(1f, 0f, 0f, touch.oldX - start.x, touch.oldY - start.y)
                else if (button) out.areaStart(start.x, start.y)
                else out.dragStart(start.x, start.y, touch.kind == Pointer.PEN)
            }
            if (dragging && (touch.x != touch.oldX || touch.y != touch.oldY)) {
                if (moving) out.move(1f, 0f, 0f, touch.x - touch.oldX, touch.y - touch.oldY) else out.dragMove(touch.x, touch.y)
            }
            return
        }
        if (!moving) {
            if (dragging) out.dragEnd(touch.x, touch.y)
            else if (button) out.buttonTap(touch.x, touch.y)
            else out.tap(touch.x, touch.y, start.time, touch.time, touch.kind == Pointer.PEN)
        }
        clear()
    }

    private fun zoom(both: List<Touch>) {
        if (both.size < 2) return
        val n = both.size
        val x = both.sumOf { it.x.toDouble() }.toFloat() / n
        val y = both.sumOf { it.y.toDouble() }.toFloat() / n
        val oldX = both.sumOf { it.oldX.toDouble() }.toFloat() / n
        val oldY = both.sumOf { it.oldY.toDouble() }.toFloat() / n
        val size = both.sumOf { hypot(it.x - x, it.y - y).toDouble() }
        val oldSize = both.sumOf { hypot(it.oldX - oldX, it.oldY - oldY).toDouble() }
        val zoom = if (size > 0 && oldSize > 0) (size / oldSize).toFloat() else 1f
        if (zoom != 1f || x != oldX || y != oldY) out.move(zoom, oldX, oldY, x - oldX, y - oldY)
    }

    /** Without the end of what was being done. */
    private fun stop() {
        if (dragging && !moving) out.dragAbort()
        clear()
    }

    private fun clear() {
        main = null
        dragging = false
        several = false
    }

    private companion object {
        /** After the pen leaves the screen, the hand may still be there for this time. */
        const val PALM = 500L
    }
}
