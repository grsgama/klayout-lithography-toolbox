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
    fun searchIgnoresAccents() = assertEquals("circulo e selecao", plain("Círculo e Seleção"))
}
