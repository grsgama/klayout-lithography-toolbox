package io.github.grsgama.lithotoolbox

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

/** The menu of the tools of tools.py: one item for each category. */
@Composable
internal fun ToolsMenu(model: EditorModel, dialog: (Dialog) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        Text(
            stringResource(R.string.menu_tools),
            Modifier.clickable { open = true }.padding(horizontal = 12.dp, vertical = 12.dp),
            style = MaterialTheme.typography.bodyMedium,
        )
        DropdownMenu(open, { open = false }) {
            DropdownMenuItem({ Text(stringResource(R.string.tools_all)) }, { open = false; dialog(Dialog.Tools(null)) })
            HorizontalDivider()
            model.tools.categories.forEach { (id, title) ->
                DropdownMenuItem({ Text(title) }, { open = false; dialog(Dialog.Tools(id)) })
            }
        }
    }
}

/** The list of tools of one category, or of all of them. */
@Composable
internal fun ToolsDialog(model: EditorModel, category: String?, close: () -> Unit) {
    var search by remember { mutableStateOf("") }
    val title = model.tools.categories.find { it.first == category }?.second ?: stringResource(R.string.menu_tools)
    FormWindow(title, close, null, {}) {
        if (category == null) {
            OutlinedTextField(
                search, { search = it }, Modifier.fillMaxWidth().padding(8.dp), singleLine = true,
                label = { Text(stringResource(R.string.search)) },
            )
        }
        val words = plain(search).split(' ').filter { it.isNotEmpty() }
        LazyColumn(Modifier.fillMaxSize()) {
            model.tools.categories.filter { category == null || it.first == category }.forEach { (id, name) ->
                val shown = model.tools.all.filter { t -> t.category == id && words.all { it in plain(t.title) } }
                if (category == null && shown.isNotEmpty()) {
                    item(id) {
                        Text(
                            name, Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 16.dp, vertical = 6.dp),
                            fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                }
                items(shown, { it.id }) { tool ->
                    Text(tool.title, Modifier.fillMaxWidth().clickable { close(); model.tool = tool }.padding(horizontal = 16.dp, vertical = 12.dp))
                    HorizontalDivider()
                }
            }
        }
    }
}

/** Asks for the values and the file that the chosen tool needs, runs it and shows what it says. */
@Composable
internal fun ToolRunner(model: EditorModel) {
    val scope = rememberCoroutineScope()
    val open = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument(), model::toolFile)
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream"), model::toolFile)
    val saveImage = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("image/png"), model::toolFile)

    /** With a file, the tool runs after the file is chosen: errors are shown over the drawing. */
    suspend fun start(tool: Tool, values: Map<String, String>) {
        if (tool.file == null) {
            model.runTool(tool, values)
            return
        }
        model.toolWaiting = tool to values
        when (tool.file) {
            "open" -> open.launch(arrayOf("*/*"))
            "open_image" -> open.launch(arrayOf("image/*"))
            "save_image" -> saveImage.launch(tool.fileName)
            else -> save.launch(tool.fileName)
        }
    }

    model.toolResult?.let { (title, text) ->
        val close = { model.toolResult = null }
        AlertDialog(
            onDismissRequest = close,
            title = { Text(title, style = MaterialTheme.typography.titleMedium) },
            text = { SelectionContainer { Text(text, Modifier.verticalScroll(rememberScrollState())) } },
            confirmButton = { TextButton(close) { Text(stringResource(R.string.close)) } },
        )
    }

    val tool = model.tool ?: return
    val close = { model.tool = null }
    if (!tool.hasFields) {
        LaunchedEffect(tool) {
            // Closed first, because the tool takes this effect away with it
            scope.launch {
                close()
                try {
                    start(tool, emptyMap())
                } catch (e: IllegalArgumentException) {
                    model.error = e.message
                }
            }
        }
        return
    }
    var params by remember(tool) { mutableStateOf<List<Param>>(emptyList()) }
    val values = remember(tool) { mutableStateMapOf<String, String>() }
    var error by remember(tool) { mutableStateOf<String?>(null) }
    LaunchedEffect(tool) {
        try {
            params = model.toolFields(tool)
            values.putAll(params.associate { it.name to it.default })
        } catch (e: IllegalArgumentException) {
            error = e.message
        }
    }
    FormWindow(tool.title, close, if (params.isEmpty()) null else R.string.run_tool, {
        scope.launch {
            try {
                start(tool, values.toMap())
                close()
            } catch (e: IllegalArgumentException) {
                error = e.message
            }
        }
    }) {
        ErrorText(error)
        ParameterList(params, values)
    }
}
