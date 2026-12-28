package io.github.grsgama.lithotoolbox

import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class ModelTest {
    // Two polygons: a square with a hole, and a triangle
    private val data = intArrayOf(
        2, 4, 0, 0, 0, 9, 9, 9, 9, 0, 4, 3, 3, 6, 3, 6, 6, 3, 6,
        1, 3, -5, 0, -5, 5, 0, 0,
    )

    @Test
    fun decodesLittleEndianIntegers() {
        val bytes = ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putInt(-2).putInt(70000).array()
        assertArrayEquals(intArrayOf(-2, 70000), decodeInts(bytes))
    }

    @Test
    fun visitsHullsAndHoles() {
        val found = mutableListOf<Pair<Int, Int>>()
        forEachContour(data, LayerInfo(1, 0, 2, 0, data.size)) { start, points -> found += start to points }
        assertEquals(listOf(2 to 4, 11 to 4, 21 to 3), found)
    }

    @Test
    fun rejectsDamagedGeometry() {
        assertThrows(IllegalStateException::class.java) {
            forEachContour(data, LayerInfo(1, 0, 1, 0, data.size)) { _, _ -> }
        }
    }

    @Test
    fun fitShowsTheWholeBoxAndYPointsUp() {
        val view = Viewport.fit(Box(0.0, 0.0, 1000.0, 500.0), 400f, 400f)
        assertEquals(20f, view.toScreenX(0.0, 400f), 0.01f)
        assertEquals(380f, view.toScreenX(1000.0, 400f), 0.01f)
        assertEquals(290f, view.toScreenY(0.0, 400f), 0.01f)
        assertEquals(110f, view.toScreenY(500.0, 400f), 0.01f)
    }

    @Test
    fun pinchKeepsThePointUnderTheFingers() {
        val before = Viewport(100.0, 50.0, 0.5)
        val after = before.moved(320f, 90f, 12f, -7f, 1.7f, 400f, 300f)
        assertEquals(before.toLayoutX(308f, 400f), after.toLayoutX(320f, 400f), 1e-9)
        assertEquals(before.toLayoutY(97f, 300f), after.toLayoutY(90f, 300f), 1e-9)
        assertEquals(0.85, after.scale, 1e-6)
    }

    @Test
    fun rulerSnapsToTheNearestVisibleVertex() {
        val drawing = Drawing(0.001, emptyList(), listOf(LayerInfo(1, 0, 2, 0, data.size)), Box(-5.0, 0.0, 9.0, 9.0), data)
        assertEquals(9 to 9, nearestVertex(drawing, emptyList(), 8.0, 8.5, 2.0))
        assertEquals(3 to 6, nearestVertex(drawing, emptyList(), 3.4, 5.8, 2.0)) // on the hole
        assertEquals(null, nearestVertex(drawing, emptyList(), 20.0, 20.0, 2.0))
        assertEquals(null, nearestVertex(drawing, listOf(1 to 0), 8.0, 8.5, 2.0))
    }

    @Test
    fun lengthsAreReadable() {
        assertEquals(20.0, niceLength(49.0), 1e-9)
        assertEquals(0.05, niceLength(0.05), 1e-9)
        assertEquals("350 nm", formatLength(0.35))
        assertEquals("12.5 µm", formatLength(12.5))
        assertEquals("2 mm", formatLength(2000.0))
        assertEquals("100 µm", formatLength(100.0))
    }
}
