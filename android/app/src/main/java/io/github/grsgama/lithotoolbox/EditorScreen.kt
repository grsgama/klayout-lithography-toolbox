package io.github.grsgama.lithotoolbox

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.StringRes
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import java.io.File

/** The window that is open over the editor. */
sealed interface Dialog {
    data object None : Dialog
    data object PCells : Dialog
    data object Properties : Dialog
    data object Rules : Dialog
    /** Not a window: takes the place of the editor. */
    data object View3d : Dialog
    data class Tools(val category: String?) : Dialog
    data object About : Dialog
    data object Help : Dialog
    /** Asks before losing changes. */
    data class Discard(val then: () -> Unit) : Dialog
    data class Ask(@param:StringRes val title: Int, val value: String = "", val number: Boolean = false, val then: (String) -> Unit) : Dialog
}

private val TOOLS = listOf(
    "select" to R.string.tool_select, "move" to R.string.tool_move, "partial" to R.string.tool_partial,
    "ruler" to R.string.tool_ruler, "box" to R.string.tool_box, "polygon" to R.string.tool_polygon,
    "path" to R.string.tool_path, "text" to R.string.tool_text, "instance" to R.string.tool_instance,
)

@Composable
fun EditorScreen(model: EditorModel) {
    var dialog by remember { mutableStateOf<Dialog>(Dialog.None) }
    BoxWithConstraints(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.systemBars.union(WindowInsets.displayCutout))) {
        val wide = maxWidth >= 700.dp
        var showCells by rememberSaveable { mutableStateOf(wide) }
        var showLayers by rememberSaveable { mutableStateOf(wide) }
        if (dialog == Dialog.View3d) {
            View3dScreen(model) { dialog = Dialog.None }
            return@BoxWithConstraints
        }
        LaunchedEffect(model.showProperties) {
            if (model.showProperties) {
                dialog = Dialog.Properties
                model.showProperties = false
            }
        }
        LaunchedEffect(model.state.section) { if (model.state.section == "ready") model.loadSection() }
        model.section?.let { section ->
            SectionScreen(model, section, model::startSection) { model.section = null }
            return@BoxWithConstraints
        }
        Column(Modifier.fillMaxSize()) {
            MenuBar(model, { dialog = it }, showCells, { showCells = it }, showLayers, { showLayers = it })
            HorizontalDivider()
            ToolBar(model) { dialog = it }
            HorizontalDivider()
            DocumentTabs(model) { dialog = it }
            Row(Modifier.weight(1f).fillMaxWidth()) {
                if (showCells) {
                    CellsPanel(model, { dialog = it }, Modifier.width(if (wide) 210.dp else 150.dp).fillMaxHeight())
                    VerticalDivider()
                }
                Box(Modifier.weight(1f).fillMaxHeight().background(Color.Black)) {
                    EditorCanvas(model, Modifier.fillMaxSize()) {
                        if (model.state.selected == 1) dialog = Dialog.Properties
                    }
                    if (!model.ready || model.busy) {
                        Text(stringResource(R.string.loading), Modifier.align(Alignment.Center), color = Color.Gray)
                    }
                    ErrorText(model.error, Modifier.align(Alignment.BottomCenter)) { model.error = null }
                }
                if (showLayers) {
                    VerticalDivider()
                    LayersPanel(model, { dialog = it }, Modifier.width(if (wide) 190.dp else 130.dp).fillMaxHeight())
                }
            }
            DrcPanel(model, Modifier.fillMaxWidth().height(if (wide) 170.dp else 190.dp))
            HorizontalDivider()
            StatusBar(model) { dialog = it }
        }
    }
    Dialogs(model, dialog) { dialog = it }
}

@Composable
fun ErrorText(text: String?, modifier: Modifier = Modifier, onClose: () -> Unit = {}) {
    if (text == null) return
    Text(
        text,
        modifier.fillMaxWidth().background(MaterialTheme.colorScheme.errorContainer).clickable(onClick = onClose).padding(8.dp),
        color = MaterialTheme.colorScheme.onErrorContainer,
        style = MaterialTheme.typography.bodySmall,
        maxLines = 5,
        overflow = TextOverflow.Ellipsis,
    )
}

/** One of the menus at the top. */
@Composable
private fun Menu(@StringRes title: Int, content: @Composable (item: @Composable (Int, Boolean, () -> Unit) -> Unit) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        Text(
            stringResource(title),
            Modifier.clickable { open = true }.padding(horizontal = 12.dp, vertical = 12.dp),
            style = MaterialTheme.typography.bodyMedium,
        )
        DropdownMenu(open, { open = false }) {
            content { text, enabled, action ->
                DropdownMenuItem({ Text(stringResource(text)) }, { open = false; action() }, enabled = enabled)
            }
        }
    }
}

@Composable
private fun MenuBar(
    model: EditorModel, dialog: (Dialog) -> Unit,
    showCells: Boolean, onCells: (Boolean) -> Unit, showLayers: Boolean, onLayers: (Boolean) -> Unit,
) {
    val context = LocalContext.current
    val state = model.state
    val saved = stringResource(R.string.saved)
    val some = state.selected > 0
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { it?.let(model::open) }
    val saveGds = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.saveAs(it, "gds", saved) }
    }
    val saveOas = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.saveAs(it, "oas", saved) }
    }
    val exported = stringResource(R.string.exported)
    val exportDxf = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.export(it, "dxf", exported) }
    }
    val exportCif = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.export(it, "cif", exported) }
    }
    val exportGerber = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.export(it, "zip", exported) }
    }
    val openRules = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { it?.let(model::openRules) }
    val saveRules = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.saveRules(it, saved) }
    }
    val exportErrors = rememberLauncherForActivityResult(CreateFile()) { uri ->
        uri?.let { model.exportErrors(it, saved) }
    }
    val base = model.fileName.substringBeforeLast('.')
    Row(verticalAlignment = Alignment.CenterVertically) {
        Row(Modifier.weight(1f).horizontalScroll(rememberScrollState())) {
            Menu(R.string.menu_file) { item ->
                item(R.string.new_layout, true) { model.new() }
                item(R.string.open, true) { open.launch(arrayOf("*/*")) }
                item(R.string.save, true) { if (!model.save(saved)) saveGds.launch("$base.gds") }
                item(R.string.save_gds, true) { saveGds.launch("$base.gds") }
                item(R.string.save_oas, true) { saveOas.launch("$base.oas") }
                item(R.string.export_dxf, true) { exportDxf.launch("$base.dxf") }
                item(R.string.export_cif, true) { exportCif.launch("$base.cif") }
                item(R.string.export_gerber, true) { exportGerber.launch("$base-gerber.zip") }
                item(R.string.share, true) { model.share { share(context, it) } }
                HorizontalDivider()
                item(R.string.close_layout, true) { closeLayout(model, dialog) }
            }
            Menu(R.string.menu_edit) { item ->
                item(R.string.undo, state.undo != null) { model.action("undo") }
                item(R.string.redo, state.redo != null) { model.action("redo") }
                HorizontalDivider()
                item(R.string.cut, some) { model.action("cut") }
                item(R.string.copy, some) { model.action("copy") }
                item(R.string.paste, state.clipboard) { model.action("paste") }
                item(R.string.duplicate, some) { model.action("duplicate") }
                item(R.string.delete, some) { model.action("delete") }
                HorizontalDivider()
                item(R.string.select_all, true) { model.setMode("select"); model.action("select_all") }
                item(R.string.properties, state.selected == 1) { dialog(Dialog.Properties) }
            }
            Menu(R.string.menu_selection) { item ->
                item(R.string.rotate_left, some) { model.action("transform", "rotate_left") }
                item(R.string.rotate_right, some) { model.action("transform", "rotate_right") }
                item(R.string.flip_x, some) { model.action("transform", "flip_x") }
                item(R.string.flip_y, some) { model.action("transform", "flip_y") }
                HorizontalDivider()
                item(R.string.union, some) { model.action("union") }
                item(R.string.subtract, state.selected > 1) { model.action("subtract") }
                item(R.string.intersect, state.selected > 1) { model.action("intersect") }
                item(R.string.size, some) { dialog(Dialog.Ask(R.string.size_by, "1", true) { model.action("size", it) }) }
                item(R.string.round_corners, some) {
                    dialog(Dialog.Ask(R.string.radius, "1", true) { model.action("round_corners", it) })
                }
                HorizontalDivider()
                item(R.string.to_layer, some) { model.action("to_layer") }
                item(R.string.make_cell, some) { dialog(Dialog.Ask(R.string.cell_name) { model.action("make_cell", it) }) }
                item(R.string.flatten, some) { model.action("flatten") }
            }
            Menu(R.string.menu_view) { item ->
                item(R.string.fit, true) { model.act { it.run("fit") } }
                item(R.string.fit_selection, some) { model.act { it.run("fit_selection") } }
                item(R.string.view_3d_open, true) { dialog(Dialog.View3d) }
                item(R.string.section_open, true) { model.startSection() }
                if (model.penKnown) {
                    item(if (model.penSnap) R.string.pen_snap_off else R.string.pen_snap_on, true) { model.changePenSnap(!model.penSnap) }
                }
                item(R.string.clear_rulers, true) { model.action("clear_rulers") }
                item(R.string.background, true) {
                    val next = if (state.background == "#000000") "#ffffff" else "#000000"
                    model.act { it.run("set_option", "background", next) }
                }
                HorizontalDivider()
                item(if (showCells) R.string.hide_cells else R.string.show_cells, true) { onCells(!showCells) }
                item(if (showLayers) R.string.hide_layers else R.string.show_layers, true) { onLayers(!showLayers) }
            }
            ToolsMenu(model, dialog)
            Menu(R.string.menu_drc) { item ->
                item(R.string.drc_rules, true) { dialog(Dialog.Rules) }
                item(R.string.drc_run, model.rules.isNotEmpty()) { model.check() }
                item(R.string.drc_clear, model.drc?.results?.isNotEmpty() == true) { model.act { it.run("drc_clear") } }
                HorizontalDivider()
                item(R.string.drc_open, true) { openRules.launch(arrayOf("*/*")) }
                item(R.string.drc_save, model.rules.isNotEmpty()) { saveRules.launch("rules.drc") }
                item(R.string.drc_export, model.drc?.results?.isNotEmpty() == true) { exportErrors.launch("$base.lyrdb") }
            }
            Menu(R.string.menu_help) { item ->
                item(R.string.help, true) { dialog(Dialog.Help) }
                item(R.string.about, true) { dialog(Dialog.About) }
            }
        }
        Text(
            (if (state.changed) "● " else "") + model.fileName,
            Modifier.padding(horizontal = 12.dp), style = MaterialTheme.typography.bodySmall, maxLines = 1,
        )
    }
}

private fun closeLayout(model: EditorModel, dialog: (Dialog) -> Unit) =
    if (model.state.changed) dialog(Dialog.Discard { model.close() }) else model.close()

/** The open layouts, if there is more than one. */
@Composable
private fun DocumentTabs(model: EditorModel, dialog: (Dialog) -> Unit) {
    val documents = model.state.documents
    if (documents.size < 2) return
    val scroll = rememberScrollState()
    LaunchedEffect(documents.size, model.state.document, scroll.maxValue) {
        scroll.animateScrollTo(scroll.maxValue * documents.indexOfFirst { it.id == model.state.document } / (documents.size - 1))
    }
    Row(Modifier.fillMaxWidth().horizontalScroll(scroll), verticalAlignment = Alignment.CenterVertically) {
        val close = stringResource(R.string.close_layout)
        documents.forEach { document ->
            val shown = document.id == model.state.document
            Row(
                Modifier
                    .background(if (shown) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                    .clickable { if (!shown) model.showDocument(document.id) }
                    .semantics { selected = shown },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    (if (document.changed) "● " else "") + document.name,
                    Modifier.padding(start = 12.dp, end = if (shown) 0.dp else 12.dp).padding(vertical = 10.dp).widthIn(max = 220.dp),
                    style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
                // Only on the one that can be seen, so that no other is closed by mistake
                if (shown) Text(
                    "✕",
                    Modifier.clickable { closeLayout(model, dialog) }.semantics { contentDescription = close }
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                    style = MaterialTheme.typography.bodySmall,
                )
            }
            VerticalDivider(Modifier.height(24.dp))
        }
    }
    HorizontalDivider()
}

@Composable
private fun ToolButton(tool: String, @StringRes label: Int, selected: Boolean = false, enabled: Boolean = true, onClick: () -> Unit) {
    val text = stringResource(label)
    val color = MaterialTheme.colorScheme.onSurface.copy(alpha = if (enabled) 1f else 0.35f)
    Column(
        Modifier
            .background(if (selected) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
            .clickable(enabled, onClick = onClick)
            .semantics { contentDescription = text; this.selected = selected }
            .padding(horizontal = 8.dp, vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        ToolIcon(tool, color, Modifier.size(24.dp))
        Text(text, color = color, style = MaterialTheme.typography.labelSmall, maxLines = 1)
    }
}

@Composable
private fun ToolBar(model: EditorModel, dialog: (Dialog) -> Unit) {
    val state = model.state
    val some = state.selected > 0
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically) {
        // First the actions for what is being done, where they do not have to be searched for
        if (state.drawing) {
            if (state.mode == "polygon" || state.mode == "path") {
                TextButton({ model.act { it.run("finish") } }) { Text(stringResource(R.string.finish)) }
            }
            TextButton({ model.act { it.run("cancel") } }) { Text(stringResource(R.string.cancel)) }
            Divider()
        }
        ToolButton("hand", R.string.tool_hand, model.hand) { model.hand = !model.hand }
        if (model.penKnown) ToolButton("finger", R.string.tool_finger, model.penOnly) { model.changePenOnly(!model.penOnly) }
        TOOLS.forEach { (mode, label) ->
            ToolButton(mode, label, !model.hand && state.mode == mode) {
                when {
                    mode == "instance" -> dialog(Dialog.PCells)
                    mode == "text" -> {
                        model.setMode(mode)
                        dialog(Dialog.Ask(R.string.text) { text -> model.act { it.run("set_option", "text", text) } })
                    }
                    else -> model.setMode(mode)
                }
            }
        }
        Divider()
        when (state.mode) {
            "path" -> {
                TextButton({
                    dialog(Dialog.Ask(R.string.path_width, "1", true) { w -> model.act { it.run("set_option", "path_width", w) } })
                }) { Text(stringResource(R.string.path_width)) }
                AngleButton(model)
                Divider()
            }
            "polygon", "move" -> {
                AngleButton(model)
                Divider()
            }
        }
        ToolButton("undo", R.string.undo, enabled = state.undo != null) { model.action("undo") }
        ToolButton("redo", R.string.redo, enabled = state.redo != null) { model.action("redo") }
        ToolButton("delete", R.string.delete, enabled = some) { model.action("delete") }
        ToolButton("properties", R.string.properties, enabled = state.selected == 1) { dialog(Dialog.Properties) }
        ToolButton("fit", R.string.fit) { model.act { it.run("fit") } }
    }
}

@Composable
private fun AngleButton(model: EditorModel) {
    val (label, next) = when (model.state.angle) {
        "any" -> R.string.angle_any to "diagonal"
        "diagonal" -> R.string.angle_diagonal to "ortho"
        else -> R.string.angle_ortho to "any"
    }
    TextButton({ model.act { it.run("set_option", "angle", next) } }) { Text(stringResource(label)) }
}

@Composable
private fun Divider() = VerticalDivider(Modifier.height(36.dp).padding(horizontal = 4.dp))

@Composable
private fun StatusBar(model: EditorModel, dialog: (Dialog) -> Unit) {
    val state = model.state
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(20.dp), verticalAlignment = Alignment.CenterVertically,
    ) {
        val style = MaterialTheme.typography.bodySmall
        Text(
            stringResource(R.string.grid_value, state.grid),
            Modifier.clickable {
                dialog(Dialog.Ask(R.string.grid, state.grid, true) { grid -> model.act { it.run("set_option", "grid", grid) } })
            }.padding(vertical = 8.dp),
            color = MaterialTheme.colorScheme.primary, style = style,
        )
        Text(stringResource(R.string.selected_count, state.selected), style = style, maxLines = 1, softWrap = false)
        if (state.mode == "instance" && state.pcell != null) Text(stringResource(R.string.placing, state.pcell), style = style)
        if (state.section != null) Text(stringResource(R.string.section_draw), color = MaterialTheme.colorScheme.primary, style = style, maxLines = 1, softWrap = false)
        Text(state.position, style = style, maxLines = 1, softWrap = false)
    }
}

private fun share(context: Context, file: File) {
    val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
    val send = Intent(Intent.ACTION_SEND).setType(UNKNOWN_TYPE).putExtra(Intent.EXTRA_STREAM, uri)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    try {
        context.startActivity(Intent.createChooser(send, file.name))
    } catch (_: ActivityNotFoundException) {
        // The chooser is part of Android: this only happens on unusual devices
    }
}
