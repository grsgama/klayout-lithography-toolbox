package io.github.grsgama.lithotoolbox

import org.junit.Assert.assertEquals
import org.junit.Test

class GesturesTest {
    private val done = mutableListOf<String>()
    private var hand = false
    private var fingerMoves = false
    private val gestures = Gestures(10f, { hand }, { fingerMoves }, object : CanvasActions {
        override fun penFound() { fingerMoves = true }
        override fun hover(x: Float, y: Float) { done += "hover ${x.toInt()}" }
        override fun hoverEnd() { done += "hover end" }
        override fun tap(x: Float, y: Float, start: Long, end: Long, pen: Boolean) { done += "tap ${x.toInt()}${mark(pen)}" }
        override fun buttonTap(x: Float, y: Float) { done += "button ${x.toInt()}" }
        override fun areaStart(x: Float, y: Float) { done += "area ${x.toInt()}" }
        override fun dragStart(x: Float, y: Float, pen: Boolean) { done += "start ${x.toInt()}${mark(pen)}" }
        override fun dragMove(x: Float, y: Float) { done += "drag ${x.toInt()}" }
        override fun dragEnd(x: Float, y: Float) { done += "end ${x.toInt()}" }
        override fun dragAbort() { done += "abort" }
        override fun move(zoom: Float, cx: Float, cy: Float, dx: Float, dy: Float) { done += "move ${dx.toInt()}" + if (zoom != 1f) " x$zoom" else "" }
    })

    private fun mark(pen: Boolean) = if (pen) " pen" else ""
    private var time = 0L
    private val last = mutableMapOf<Long, Float>()

    /** Each change is id, kind, x, or null when it leaves the screen. */
    private fun send(id: Long, kind: Pointer, x: Float?, after: Long = 10, cancelled: Boolean = false, button: Boolean = false) {
        time += after
        val old = last[id]
        val others = last.filterKeys { it != id }.map { (i, at) -> Touch(i, kinds.getValue(i), time, at, 0f) }
        kinds[id] = kind
        gestures.handle(others + Touch(id, kind, time, x ?: old!!, 0f, old ?: x!!, 0f, x != null, old != null, cancelled = cancelled, button = button))
        if (x == null) last -= id else last[id] = x
    }

    private val kinds = mutableMapOf<Long, Pointer>()
    private fun finger(x: Float?, id: Long = 1, after: Long = 10, cancelled: Boolean = false) = send(id, Pointer.FINGER, x, after, cancelled)
    private fun pen(x: Float?, after: Long = 10, cancelled: Boolean = false, button: Boolean = false) =
        send(9, Pointer.PEN, x, after, cancelled, button)
    private fun near(x: Float?, after: Long = 10) {
        time += after
        gestures.handle(listOf(Touch(8, Pointer.PEN, time, x ?: 0f, 0f, down = false, near = x != null)))
    }

    private fun check(vararg expected: String) {
        assertEquals(expected.toList(), done)
        done.clear()
    }

    @Test
    fun fingerAlone() {
        finger(100f); finger(103f); finger(null)
        check("tap 103")
        finger(100f); finger(120f); finger(130f); finger(null)
        check("start 100", "drag 120", "drag 130", "end 130")
        hand = true
        finger(100f); finger(120f); finger(130f); finger(null)
        check("move 0", "move 20", "move 10")
    }

    @Test
    fun twoFingers() {
        finger(100f); finger(120f); finger(200f, 2)
        check("start 100", "drag 120", "abort")
        finger(280f, 2)
        check("move 40 x2.0")
        // Neither a tap nor a drag until both are up
        finger(null, 2); finger(200f); finger(null)
        check()
        finger(50f); finger(null)
        check("tap 50")
    }

    @Test
    fun withThePenTheFingerMoves() {
        pen(100f); pen(null)
        check("tap 100 pen")
        finger(100f, after = 1000); finger(130f); finger(null)
        check("move 0", "move 30")
        finger(100f); finger(null)
        check()
        // Turned off with the button
        fingerMoves = false
        finger(100f, after = 1000); finger(null)
        check("tap 100")
    }

    @Test
    fun palm() {
        // Before, during and after the pen; and it may stay while the pen draws again
        finger(500f); pen(100f); finger(530f); pen(140f); finger(600f, 2); finger(640f, 2); pen(null); finger(560f)
        check("start 100 pen", "drag 140", "end 140")
        pen(200f); pen(null); finger(null); finger(null, 2)
        check("tap 200 pen")
        finger(500f, after = 100); finger(600f); finger(null)
        check()
        finger(500f, after = 600); finger(600f); finger(null)
        check("move 0", "move 100")
    }

    @Test
    fun palmThatWasAlreadyDrawing() {
        finger(500f); finger(530f); pen(100f); pen(null); finger(null)
        check("start 500", "drag 530", "abort", "tap 100 pen")
    }

    @Test
    fun takenBackByAndroid() {
        finger(100f); finger(null, cancelled = true)
        check()
        finger(100f); finger(130f); finger(null, cancelled = true)
        check("start 100", "drag 130", "abort")
        pen(100f); pen(130f); pen(null, cancelled = true)
        check("start 100 pen", "drag 130", "abort")
        pen(100f); pen(null)
        check("tap 100 pen")
    }

    @Test
    fun penOverTheScreen() {
        near(100f); near(110f)
        check("hover 100", "hover 110")
        // The palm arrives before the pen
        finger(500f); finger(560f); finger(null)
        check()
        near(null); near(null)
        check("hover end")
        near(100f); pen(100f); pen(null)
        check("hover 100", "tap 100 pen")
        near(120f); near(null)
        check("hover 120", "hover end")
    }

    @Test
    fun palmWithThePenStill() {
        // Android takes the pen away when something touches the screen, however long the pen was still
        near(100f); near(null, after = 5000); finger(500f, after = 0); finger(560f); finger(620f, after = 900); finger(null)
        check("hover 100", "hover end")
        finger(500f, after = 600); finger(560f); finger(null)
        check("move 0", "move 60")
    }

    @Test
    fun buttonOfThePen() {
        pen(100f, button = true); pen(null)
        check("button 100")
        pen(100f, button = true); pen(130f, button = true); finger(500f); pen(150f, button = true); pen(null)
        check("area 100", "drag 130", "drag 150", "end 150")
        finger(null)
        // Pressed a little late; released before the end
        pen(100f); pen(103f, button = true); pen(130f); pen(null)
        check("area 100", "drag 130", "end 130")
        // Pressed during a drag: nothing changes. And the next touch is without it
        pen(100f); pen(130f); pen(140f, button = true); pen(null); pen(100f); pen(null)
        check("start 100 pen", "drag 130", "drag 140", "end 140", "tap 100 pen")
        hand = true
        pen(100f, button = true); pen(130f, button = true); pen(null)
        check("area 100", "drag 130", "end 130")
        pen(100f, button = true); pen(130f, button = true); pen(null, cancelled = true)
        check("area 100", "drag 130", "abort")
    }

    @Test
    fun actionsOfSamsung() {
        // Down, up, move and cancel of MotionEvent, and what is already usual
        assertEquals(listOf(0, 1, 2, 3), (211..214).map(::usualAction))
        assertEquals((0..12).toList(), (0..12).map(::usualAction))
    }

    @Test
    fun penWithTheHandTool() {
        hand = true
        pen(100f); pen(130f); pen(null)
        check("move 0", "move 30")
    }
}
