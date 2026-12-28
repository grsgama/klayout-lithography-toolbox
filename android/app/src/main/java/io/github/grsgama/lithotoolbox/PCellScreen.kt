package io.github.grsgama.lithotoolbox

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import java.io.File

@Composable
fun appVersion(): String {
    val context = LocalContext.current
    return remember { context.packageManager.getPackageInfo(context.packageName, 0).versionName.orEmpty() }
}

@Composable
fun PCellScreen(model: AppViewModel) {
    var ruler by rememberSaveable { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        TopBar(model)
        // Not from the size of this area: it changes when the keyboard opens, and moving the
        // fields to another place would take their focus and close the keyboard again
        Box(Modifier.fillMaxSize()) {
            if (LocalConfiguration.current.orientation == Configuration.ORIENTATION_LANDSCAPE) {
                Row {
                    Viewer(model, ruler, { ruler = it }, Modifier.weight(3f).fillMaxHeight())
                    Parameters(model, Modifier.weight(2f).fillMaxHeight())
                }
            } else {
                Column {
                    Viewer(model, ruler, { ruler = it }, Modifier.weight(1f).fillMaxWidth())
                    Parameters(model, Modifier.weight(1f).fillMaxWidth())
                }
            }
        }
    }
}

@Composable
private fun TopBar(model: AppViewModel) {
    var menu by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val saved = stringResource(R.string.saved)
    val name = model.cell?.name.orEmpty()
    val saveGds = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(MIME)) { uri ->
        uri?.let { model.save(it, "gds", saved) }
    }
    val saveOas = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument(MIME)) { uri ->
        uri?.let { model.save(it, "oas", saved) }
    }
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        TextButton(onClick = { model.close() }) { Text("‹ " + stringResource(R.string.back)) }
        Text(name, Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleMedium)
        Box {
            TextButton(onClick = { menu = true }) { Text(stringResource(R.string.more)) }
            DropdownMenu(menu, { menu = false }) {
                DropdownMenuItem({ Text(stringResource(R.string.save_gds)) }, { menu = false; saveGds.launch("$name.gds") })
                DropdownMenuItem({ Text(stringResource(R.string.save_oas)) }, { menu = false; saveOas.launch("$name.oas") })
                DropdownMenuItem({ Text(stringResource(R.string.share)) }, { menu = false; model.share("gds") { share(context, it) } })
                DropdownMenuItem({ Text(stringResource(R.string.defaults)) }, { menu = false; model.restoreDefaults() })
            }
        }
    }
}

private const val MIME = "application/octet-stream"

private fun share(context: Context, file: File) {
    val uri = FileProvider.getUriForFile(context, context.packageName + ".files", file)
    val send = Intent(Intent.ACTION_SEND).setType(MIME).putExtra(Intent.EXTRA_STREAM, uri)
        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    try {
        context.startActivity(Intent.createChooser(send, file.name))
    } catch (_: ActivityNotFoundException) {
        // The chooser is part of Android: this only happens on unusual devices
    }
}

@Composable
private fun Viewer(model: AppViewModel, ruler: Boolean, onRuler: (Boolean) -> Unit, modifier: Modifier) {
    Column(modifier) {
        Box(Modifier.weight(1f).fillMaxWidth()) {
            val drawing = model.drawing
            if (drawing != null) {
                LayoutView(drawing, model.hiddenLayers, model.viewport, { model.viewport = it }, ruler, Modifier.fillMaxSize())
                if (drawing.box == null) Text(stringResource(R.string.empty), Modifier.align(Alignment.Center))
            }
            if (model.busy) CircularProgressIndicator(Modifier.align(Alignment.TopEnd).padding(8.dp).size(24.dp))
        }
        model.error?.let {
            Text(
                it,
                Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.errorContainer).padding(8.dp),
                color = MaterialTheme.colorScheme.onErrorContainer,
                style = MaterialTheme.typography.bodySmall,
                maxLines = 6,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Row(
            Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = { model.viewport = null }) { Text(stringResource(R.string.fit)) }
            FilterChip(ruler, { onRuler(!ruler) }, { Text(stringResource(R.string.ruler)) })
            model.drawing?.layers.orEmpty().forEach { layer ->
                val key = layer.layer to layer.datatype
                val visible = key !in model.hiddenLayers
                FilterChip(
                    selected = visible,
                    onClick = { if (visible) model.hiddenLayers.add(key) else model.hiddenLayers.remove(key) },
                    label = { Text("${layer.layer}/${layer.datatype}") },
                    leadingIcon = { Box(Modifier.size(12.dp).background(layerColor(layer.layer, layer.datatype))) },
                )
            }
        }
    }
}

@Composable
private fun Parameters(model: AppViewModel, modifier: Modifier) {
    // Not a LazyColumn, which would drop the field being edited when it is scrolled away
    Column(
        modifier.verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        model.params.forEach { param ->
            key(param.name) {
                ParameterField(param, model.values[param.name] ?: param.default) { model.change(param.name, it) }
            }
        }
    }
}

@Composable
private fun ParameterField(param: Param, value: String, onChange: (String) -> Unit) {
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
                singleLine = true,
                enabled = !param.readonly,
                // The numeric keyboard of some devices has no minus sign or slash
                keyboardOptions = KeyboardOptions(
                    keyboardType = if (param.type == ParamType.STRING) KeyboardType.Text else KeyboardType.Phone,
                ),
                modifier = Modifier.fillMaxWidth().semantics { contentDescription = label },
            )
        }
    }
}
