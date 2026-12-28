package io.github.grsgama.lithotoolbox

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

private val COLORS = listOf(
    0xFF80A8, 0xC080FF, 0x9580FF, 0x8086FF, 0x80A8FF, 0xFF0000, 0xFF0080, 0xFF00FF,
    0x8000FF, 0x0000FF, 0x0080FF, 0x00FFFF, 0x01FF6B, 0x91FF00, 0xFFD700, 0xFF9D00,
)
// Position in KLayout's list of patterns: solid, none, and five of the usual ones
private val PATTERNS = listOf(
    0 to R.string.pattern_solid, 1 to R.string.pattern_none, 2 to R.string.pattern_dotted,
    5 to R.string.pattern_left, 9 to R.string.pattern_right, 12 to R.string.pattern_cross,
)

@Composable
private fun PanelTitle(title: String, onAdd: () -> Unit, menu: List<Pair<Int, () -> Unit>> = emptyList()) {
    var open by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceVariant), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.labelLarge, maxLines = 1)
        Text("+", Modifier.clickable(onClick = onAdd).padding(horizontal = 12.dp, vertical = 6.dp), style = MaterialTheme.typography.titleMedium)
        if (menu.isNotEmpty()) Box {
            Text("⋮", Modifier.clickable { open = true }.padding(horizontal = 12.dp, vertical = 6.dp), style = MaterialTheme.typography.titleMedium)
            DropdownMenu(open, { open = false }) {
                menu.forEach { (text, action) -> DropdownMenuItem({ Text(stringResource(text)) }, { open = false; action() }) }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun CellsPanel(model: EditorModel, dialog: (Dialog) -> Unit, modifier: Modifier) {
    val open = remember { mutableStateListOf<String>() }
    val cells = model.cells
    Column(modifier) {
        PanelTitle(stringResource(R.string.cells), { dialog(Dialog.Ask(R.string.cell_name) { model.action("new_cell", it) }) })
        LazyColumn {
            items(cells?.let { treeRows(it, open.toSet()) }.orEmpty(), key = { it.path }) { row ->
                var menu by remember { mutableStateOf(false) }
                val shown = row.cell.index == cells?.current
                Box {
                    Row(
                        Modifier.fillMaxWidth()
                            .background(if (shown) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                            .combinedClickable(onLongClick = { menu = true }) { menu = true }
                            .padding(start = (4 + 12 * row.depth).dp, end = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            if (row.cell.children.isEmpty()) "" else if (row.open) "▾" else "▸",
                            Modifier.clickable(row.cell.children.isNotEmpty()) {
                                if (row.open) open.remove(row.path) else open.add(row.path)
                            }.width(28.dp).padding(8.dp),
                        )
                        Text(
                            row.cell.name, Modifier.padding(vertical = 8.dp), maxLines = 1, overflow = TextOverflow.Ellipsis,
                            fontWeight = if (shown) FontWeight.Bold else FontWeight.Normal, style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    DropdownMenu(menu, { menu = false }) {
                        val index = row.cell.index
                        DropdownMenuItem({ Text(stringResource(R.string.show_cell)) }, { menu = false; model.act { it.run("show_cell", index) } })
                        DropdownMenuItem({ Text(stringResource(R.string.place_cell)) }, { menu = false; model.placeCell(index) }, enabled = !shown)
                        DropdownMenuItem({ Text(stringResource(R.string.rename)) }, {
                            menu = false
                            dialog(Dialog.Ask(R.string.cell_name, row.cell.name) { model.action("rename_cell", index, it) })
                        }, enabled = !row.cell.fromLibrary)
                        DropdownMenuItem({ Text(stringResource(R.string.delete)) }, { menu = false; model.action("delete_cell", index) }, enabled = !shown)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun LayersPanel(model: EditorModel, dialog: (Dialog) -> Unit, modifier: Modifier) {
    Column(modifier) {
        PanelTitle(
            stringResource(R.string.layers), { dialog(Dialog.Ask(R.string.new_layer, "", true) { model.action("new_layer", it) }) },
            listOf(
                R.string.show_all to { model.act { it.run("set_all_visible", true) } },
                R.string.hide_all to { model.act { it.run("set_all_visible", false) } },
                R.string.only_current to { model.act { it.run("set_all_visible", false, true) } },
            ),
        )
        LazyColumn {
            itemsIndexed(model.layers) { position, layer ->
                var menu by remember { mutableStateOf(false) }
                Box {
                    Row(
                        Modifier.fillMaxWidth()
                            .background(if (layer.current) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                            .combinedClickable(onLongClick = { menu = true }) { model.act { it.run("select_layer", position) } },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        val icon = remember(layer) { decodeImage(layer.icon).asImageBitmap() }
                        val action = stringResource(if (layer.visible) R.string.hide else R.string.show)
                        Image(icon, action, Modifier.clickable {
                            model.act { it.run("set_layer_visible", position, !layer.visible) }
                        }.padding(8.dp).size(36.dp, 24.dp))
                        Text(
                            layer.source, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis,
                            color = MaterialTheme.colorScheme.onSurface.copy(alpha = if (layer.visible) 1f else 0.4f),
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Text("⋮", Modifier.clickable { menu = true }.padding(horizontal = 12.dp, vertical = 8.dp))
                    }
                    LayerMenu(model, position, layer, menu) { menu = false }
                }
            }
        }
    }
}

@Composable
private fun LayerMenu(model: EditorModel, position: Int, layer: Layer, open: Boolean, close: () -> Unit) {
    DropdownMenu(open, close) {
        DropdownMenuItem({ Text(stringResource(if (layer.visible) R.string.hide else R.string.show)) }, {
            close(); model.act { it.run("set_layer_visible", position, !layer.visible) }
        })
        DropdownMenuItem({ Text(stringResource(R.string.delete)) }, { close(); model.action("delete_layer", position) })
        HorizontalDivider()
        COLORS.chunked(8).forEach { row ->
            Row(Modifier.padding(horizontal = 8.dp)) {
                row.forEach { color ->
                    Box(Modifier.clickable { close(); model.act { it.run("set_layer_color", position, color) } }
                        .padding(3.dp).size(28.dp).background(Color(0xFF000000L or color.toLong())))
                }
            }
        }
        HorizontalDivider()
        PATTERNS.forEach { (pattern, name) ->
            DropdownMenuItem({ Text(stringResource(name)) }, { close(); model.act { it.run("set_layer_pattern", position, pattern) } })
        }
    }
}
