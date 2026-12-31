package io.github.grsgama.lithotoolbox

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog as Window
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun Dialogs(model: EditorModel, dialog: Dialog, show: (Dialog) -> Unit) {
    val close = { show(Dialog.None) }
    model.importing?.let { ImportDialog(model, it) }
    model.checking?.let { CheckingDialog(model, it) }
    ToolRunner(model)
    when (dialog) {
        Dialog.None, Dialog.View3d -> Unit
        Dialog.PCells -> PCellDialog(model, close)
        Dialog.Properties -> PropertiesDialog(model, close)
        is Dialog.Tools -> ToolsDialog(model, dialog.category, close)
        Dialog.Rules -> RulesDialog(model, close)
        Dialog.About -> Message(R.string.app_name, R.string.about_text, close)
        Dialog.Help -> Message(R.string.help, R.string.help_text, close)
        is Dialog.Discard -> AlertDialog(
            onDismissRequest = close,
            text = { Text(stringResource(R.string.discard_text)) },
            confirmButton = { TextButton({ close(); dialog.then() }) { Text(stringResource(R.string.discard)) } },
            dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } },
        )
        is Dialog.Ask -> AskDialog(dialog, close)
    }
}

@Composable
private fun Message(title: Int, text: Int, close: () -> Unit) = AlertDialog(
    onDismissRequest = close,
    title = { Text(stringResource(title)) },
    text = { Text(stringResource(text), Modifier.verticalScroll(rememberScrollState())) },
    confirmButton = { TextButton(close) { Text(stringResource(R.string.close)) } },
)

@Composable
private fun AskDialog(dialog: Dialog.Ask, close: () -> Unit) {
    // All of the text is selected, so that typing replaces it
    var value by remember(dialog) { mutableStateOf(TextFieldValue(dialog.value, TextRange(0, dialog.value.length))) }
    val focus = remember { FocusRequester() }
    val accept = { close(); dialog.then(value.text) }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(stringResource(dialog.title), style = MaterialTheme.typography.titleMedium) },
        text = {
            OutlinedTextField(
                value, { value = it }, Modifier.fillMaxWidth().focusRequester(focus), singleLine = true,
                keyboardOptions = KeyboardOptions(
                    keyboardType = if (dialog.number) KeyboardType.Phone else KeyboardType.Text, imeAction = ImeAction.Done,
                ),
                keyboardActions = KeyboardActions { accept() },
            )
        },
        confirmButton = { TextButton(accept, enabled = value.text.isNotBlank()) { Text(stringResource(R.string.ok)) } },
        dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } },
    )
    LaunchedEffect(dialog) { focus.requestFocus() }
}

/** A window that uses the whole height, for lists and forms. */
@Composable
internal fun FormWindow(title: String, close: () -> Unit, accept: Int?, onAccept: () -> Unit, content: @Composable () -> Unit) =
    Window(close, DialogProperties(usePlatformDefaultWidth = false)) {
        Surface(Modifier.padding(12.dp).imePadding().widthIn(max = 820.dp).fillMaxWidth().fillMaxHeight(), MaterialTheme.shapes.medium) {
            // Takes the focus, or the first field would, and the keyboard would hide the others
            val focus = remember { FocusRequester() }
            LaunchedEffect(Unit) { focus.requestFocus() }
            Column(Modifier.fillMaxSize().focusRequester(focus).focusable()) {
                Row(Modifier.padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, maxLines = 1)
                    TextButton(close) { Text(stringResource(R.string.cancel)) }
                    if (accept != null) TextButton(onAccept) { Text(stringResource(accept)) }
                }
                HorizontalDivider()
                content()
            }
        }
    }

@Composable
private fun PropertiesDialog(model: EditorModel, close: () -> Unit) {
    var params by remember { mutableStateOf<List<Param>>(emptyList()) }
    val values = remember { mutableStateMapOf<String, String>() }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(Unit) {
        params = model.properties()
        values.putAll(params.associate { it.name to it.default })
    }
    FormWindow(stringResource(R.string.properties), close, R.string.apply, {
        scope.launch {
            try {
                model.setProperties(values.toMap())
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

@Composable
private fun ImportDialog(model: EditorModel, import: Import) {
    val labels = mapOf("unit" to stringResource(R.string.dxf_unit), "join" to stringResource(R.string.dxf_join))
    val values = remember(import) { mutableStateMapOf<String, String>().apply { putAll(import.questions.map { it.name to it.default }) } }
    AlertDialog(
        onDismissRequest = model::cancelImport,
        title = { Text(import.name, style = MaterialTheme.typography.titleMedium) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                import.questions.forEach { param ->
                    val shown = param.copy(description = labels[param.name] ?: param.description)
                    ParameterField(shown, values[param.name] ?: param.default) { values[param.name] = it }
                }
            }
        },
        confirmButton = { TextButton({ model.finishImport(import, values.toMap()) }) { Text(stringResource(R.string.open_file)) } },
        dismissButton = { TextButton(model::cancelImport) { Text(stringResource(R.string.cancel)) } },
    )
}

@Composable
private fun PCellDialog(model: EditorModel, close: () -> Unit) {
    var search by remember { mutableStateOf("") }
    var cell by remember { mutableStateOf<PCell?>(null) }
    val selected = cell
    if (selected == null) {
        FormWindow(stringResource(R.string.choose_pcell), close, null, {}) {
            OutlinedTextField(
                search, { search = it }, Modifier.fillMaxWidth().padding(8.dp), singleLine = true,
                label = { Text(stringResource(R.string.search)) },
            )
            val words = search.lowercase().split(' ', '_').filter { it.isNotEmpty() }
            LazyColumn(Modifier.fillMaxSize()) {
                items(model.catalog.filter { c -> words.all { it in c.name.lowercase() } }) { item ->
                    Column(Modifier.fillMaxWidth().clickable { cell = item }.padding(horizontal = 16.dp, vertical = 8.dp)) {
                        Text(item.name)
                        Text(item.library, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    HorizontalDivider()
                }
            }
        }
        return
    }

    var params by remember { mutableStateOf<List<Param>>(emptyList()) }
    val values = remember { mutableStateMapOf<String, String>() }
    var image by remember { mutableStateOf<Bitmap?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(selected) {
        params = model.parameters(selected)
        values.putAll(params.associate { it.name to it.default })
    }
    val sent = values.toMap()
    LaunchedEffect(sent) {
        if (sent.isEmpty()) return@LaunchedEffect
        delay(if (image == null) 0 else 300) // while typing, waits for a pause
        try {
            image = model.preview(selected, sent, 800, 400)
            error = null
        } catch (e: IllegalArgumentException) {
            error = e.message
        }
    }
    FormWindow(selected.name, close, if (error == null) R.string.place else null, { model.place(selected, sent); close() }) {
        image?.let { Image(it.asImageBitmap(), null, Modifier.fillMaxWidth().height(200.dp), contentScale = ContentScale.Fit) }
        ErrorText(error)
        ParameterList(params, values)
    }
}

@Composable
internal fun ParameterList(params: List<Param>, values: MutableMap<String, String>) {
    fun current(name: String) = values[name] ?: params.find { it.name == name }?.default
    // Not a LazyColumn, which would drop the field being edited when it is scrolled away
    Column(
        Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        params.filter { param -> param.hiddenFor.none { (name, hiding) -> current(name) in hiding } }.forEach { param ->
            key(param.name) {
                ParameterField(param, values[param.name] ?: param.default) { values[param.name] = it }
            }
        }
    }
}

@Composable
internal fun ParameterField(param: Param, value: String, onChange: (String) -> Unit) {
    val label = param.description + if (param.unit.isEmpty()) "" else " (${param.unit})"
    when {
        param.choices.isNotEmpty() -> {
            var open by remember { mutableStateOf(false) }
            Box {
                Column(Modifier.fillMaxWidth().clickable(enabled = !param.readonly) { open = true }.padding(vertical = 8.dp)) {
                    Text(label, style = MaterialTheme.typography.bodySmall)
                    Text((param.choices.find { it.second == value }?.first ?: value) + "  ▾")
                }
                DropdownMenu(open, { open = false }) {
                    param.choices.forEach { (text, choice) ->
                        DropdownMenuItem({ Text(text) }, { open = false; onChange(choice) })
                    }
                }
            }
        }
        param.type == ParamType.BOOL -> Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(label, Modifier.weight(1f))
            Switch(value.toBoolean(), { onChange(it.toString()) }, enabled = !param.readonly)
        }
        else -> Column {
            Text(label, style = MaterialTheme.typography.bodySmall)
            OutlinedTextField(
                value = value,
                onValueChange = onChange,
                singleLine = param.type != ParamType.CODE,
                minLines = if (param.type == ParamType.CODE) 12 else 1,
                textStyle = if (param.type == ParamType.CODE) LocalTextStyle.current.copy(fontFamily = FontFamily.Monospace) else LocalTextStyle.current,
                enabled = !param.readonly,
                // The numeric keyboard of some devices has no minus sign or slash
                keyboardOptions = KeyboardOptions(
                    // Without the changes that keyboards make to words, which would break a script
                    autoCorrectEnabled = param.type != ParamType.CODE,
                    keyboardType = when (param.type) {
                        ParamType.STRING -> KeyboardType.Text
                        ParamType.CODE -> KeyboardType.Ascii
                        else -> KeyboardType.Phone
                    },
                ),
                modifier = Modifier.fillMaxWidth().semantics { contentDescription = label },
            )
        }
    }
}
