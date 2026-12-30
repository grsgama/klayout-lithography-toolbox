package io.github.grsgama.lithotoolbox

import org.junit.Assert.assertEquals
import org.junit.Test

class ModelTest {
    private fun cells() = Cells(
        1, listOf(1, 4),
        listOf(Cell(1, "TOP", false, listOf(2, 3)), Cell(2, "A", false, listOf(3)), Cell(3, "B", true, emptyList()), Cell(4, "OTHER", false, emptyList()))
            .associateBy { it.index },
    )

    @Test
    fun treeShowsOnlyOpenCells() {
        assertEquals(listOf("TOP", "OTHER"), treeRows(cells(), emptySet()).map { it.cell.name })
        val rows = treeRows(cells(), setOf("/1", "/1/2"))
        assertEquals(listOf("TOP" to 0, "A" to 1, "B" to 2, "B" to 1, "OTHER" to 0), rows.map { it.cell.name to it.depth })
        assertEquals(rows.size, rows.map { it.path }.toSet().size)
    }

    private fun Movement.apply(px: Float, py: Float) = scale * px + x to scale * py + y

    @Test
    fun zoomKeepsThePointBetweenTheFingers() {
        val m = Movement().then(2f, 100f, 50f, 0f, 0f)
        assertEquals(100f to 50f, m.apply(100f, 50f))
        assertEquals(120f to 50f, m.apply(110f, 50f))
        assertEquals(103f to 54f, Movement().then(2f, 100f, 50f, 3f, 4f).apply(100f, 50f))
    }

    @Test
    fun whatIsLeftCompletesTheMovement() {
        val done = Movement().then(2f, 100f, 50f, 10f, 0f)
        val all = done.then(0.5f, 30f, 20f, 0f, -8f)
        val rest = all.after(done)
        val (x, y) = done.apply(7f, 9f)
        assertEquals(all.apply(7f, 9f), rest.apply(x, y))
        assertEquals(Movement(), all.after(all))
    }

    @Test
    fun cameraDirectionsArePerpendicular() {
        val camera = Camera(yaw = 25f, pitch = 40f)
        fun dot(a: FloatArray, b: FloatArray) = a.indices.sumOf { (a[it] * b[it]).toDouble() }
        for ((a, b) in listOf(camera.back to camera.up, camera.up to camera.right, camera.right to camera.back)) assertEquals(0.0, dot(a, b), 1e-6)
        // From above, with x to the right and y up, as in the editor
        val top = Camera(-90f, 90f)
        assertEquals(1f, top.right[0], 1e-6f)
        assertEquals(1f, top.up[1], 1e-6f)
        assertEquals(1f, top.back[2], 1e-6f)
        val moved = top.moved(0.1f, 0f)
        assertEquals(true, moved.x < 0)
        assertEquals(90f, camera.turned(0f, 500f).pitch)
    }

    @Test
    fun thinLayersAreEnlarged() {
        assertEquals(15f, suggestedZoomZ(100f, 1f))
        assertEquals(1f, suggestedZoomZ(10f, 5f))
        assertEquals(1f, suggestedZoomZ(0f, 0f))
    }

    @Test
    fun findsThePieceOfTheSection() {
        val stack = listOf(StackLayer("1/0", 0, 0f, 1f), StackLayer("2/0", 0, 0.5f, 1f), StackLayer("3/0", 0, 5f, 0.01f))
        val section = Section(20f, stack, listOf(listOf(0f to 10f), listOf(2f to 4f, 6f to 8f), listOf(0f to 20f)))
        fun at(x: Float, z: Float, shown: List<StackLayer> = stack) = section.pieceAt(shown, x, z, 0.1f, 0.2f)
        assertEquals(Piece(0, 0f, 10f), at(5f, 0.7f))
        assertEquals(Piece(1, 6f, 8f), at(7f, 0.7f))
        assertEquals(Piece(2, 0f, 20f), at(7f, 5.1f))
        assertEquals(null, at(15f, 1f))
        assertEquals(Piece(0, 0f, 10f), at(7f, 0.7f, stack.map { it.copy(visible = it.name != "2/0") }))
    }

    @Test
    fun legendFillsRows() {
        assertEquals(listOf(0f to 0, 40f to 0, 0f to 1, 0f to 2) to 3, rows(listOf(40f, 50f, 120f, 30f), 100f))
        assertEquals(0, rows(emptyList(), 100f).second)
    }

    @Test
    fun stepsAreRound() {
        for ((least, step) in listOf(0.03f to 0.05f, 1f to 1f, 1.1f to 2f, 7f to 10f, 230f to 500f)) assertEquals(step, niceStep(least), step * 1e-5f)
    }

    @Test
    fun newHeightsKeepWhatIsHidden() {
        val old = listOf(StackLayer("1/0", 7, 0f, 1f, false), StackLayer("2/0", 7, 1f, 1f))
        assertEquals(listOf(old[0].copy(height = 3f), old[1]), old.withHeights(listOf(StackLayer("1/0", 7, 0f, 3f))))
    }

    @Test
    fun readsTheMesh() {
        val bytes = java.nio.ByteBuffer.allocate(16 + 24 + 4).order(java.nio.ByteOrder.nativeOrder())
            .putFloat(4f).putFloat(3f).putInt(2).putInt(1).putFloat(7f).also { it.position(40) }.putInt(0).array()
        val mesh = parseMesh(bytes)
        assertEquals(listOf(4f, 3f), listOf(mesh.width, mesh.depth))
        assertEquals(listOf(24, 0), mesh.layers.map { it.capacity() })
        assertEquals(7f, mesh.layers[0].getFloat(0))
    }

    @Test
    fun sizeOfTheStl() {
        val mesh = Mesh(2000f, 50f, emptyList())
        val stack = listOf(StackLayer("1/0", 0, -1f, 1f), StackLayer("2/0", 0, 2f, 0.5f))
        assertEquals(listOf("2", "0.05", "0.035"), stlSize(mesh, stack, "0,001", "10")?.map(::millimeters))
        assertEquals("2000", millimeters(2000.0))
        for (bad in listOf("", "0", "-1", "x", "NaN", "Infinity")) assertEquals(null, stlSize(mesh, stack, bad, "1"))
    }

    @Test
    fun searchIgnoresAccents() = assertEquals("circulo e selecao", plain("Círculo e Seleção"))
}
