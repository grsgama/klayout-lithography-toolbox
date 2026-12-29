package io.github.grsgama.lithotoolbox

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

/** The same as CHECKS in drc.py. */
private class Check(val id: String, val title: Int, val second: Boolean, val unit: String)

private val CHECKS = listOf(
    Check("width", R.string.drc_width, false, "µm"),
    Check("space", R.string.drc_space, false, "µm"),
    Check("separation", R.string.drc_separation, true, "µm"),
    Check("enclosing", R.string.drc_enclosing, true, "µm"),
    Check("overlap", R.string.drc_overlap, true, "µm"),
    Check("with_area", R.string.drc_area, false, "µm²"),
    Check("ongrid", R.string.drc_grid, false, "µm"),
    Check("not", R.string.drc_inside, true, ""),
    Check("and", R.string.drc_not_over, true, ""),
)

private fun check(id: String) = CHECKS.find { it.id == id } ?: CHECKS[0]

/** Also the name of a rule for which the user gives none. */
@Composable
private fun describe(rule: DrcRule): String {
    val check = check(rule.check)
    val layers = if (check.second) "${rule.layer} → ${rule.other}" else rule.layer
    return "${stringResource(check.title)}: $layers" + if (check.unit.isEmpty()) "" else " · ${rule.value} ${check.unit}"
}

@Composable
fun RulesDialog(model: EditorModel, close: () -> Unit) {
    var editing by remember { mutableStateOf<Int?>(null) } // -1 is a new rule
    val index = editing
    if (index != null) {
        val rule = model.rules.getOrNull(index)
            ?: DrcRule(layer = (model.layers.find { it.current } ?: model.layers.firstOrNull())?.source ?: "1/0")
        RuleDialog(model, index, rule) { editing = null }
        return
    }
    val run = if (model.rules.isEmpty()) null else R.string.drc_check
    FormWindow(stringResource(R.string.drc_title), close, run, { close(); model.check() }) {
        LazyColumn(Modifier.fillMaxSize()) {
            itemsIndexed(model.rules) { position, rule ->
                Row(Modifier.fillMaxWidth().clickable { editing = position }.padding(start = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
                        val description = describe(rule)
                        Text(rule.name)
                        if (rule.name != description) {
                            Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    TextButton({ model.deleteRule(position) }) { Text(stringResource(R.string.delete)) }
                }
                HorizontalDivider()
            }
            item {
                TextButton({ editing = -1 }, Modifier.padding(8.dp)) { Text(stringResource(R.string.drc_new_rule)) }
                Text(stringResource(R.string.drc_hint), Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun RuleDialog(model: EditorModel, index: Int, original: DrcRule, close: () -> Unit) {
    // A name that was made from the rule follows its changes
    val automatic = describe(original)
    var rule by remember { mutableStateOf(if (original.name == automatic) original.copy(name = "") else original) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val check = check(rule.check)
    val description = describe(rule)
    FormWindow(stringResource(R.string.drc_rule), close, R.string.ok, {
        scope.launch {
            try {
                model.setRule(index, if (rule.name.isBlank()) rule.copy(name = description) else rule)
                close()
            } catch (e: IllegalArgumentException) {
                error = e.message
            }
        }
    }) {
        ErrorText(error)
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val checks = CHECKS.map { stringResource(it.title) to it.id }
            Field(R.string.drc_kind, rule.check, checks) { rule = rule.copy(check = it) }
            val layers = (model.layers.map { it.source } + rule.layer + rule.other).filter { it.isNotEmpty() }.distinct().map { it to it }
            Field(R.string.drc_layer, rule.layer, layers) { rule = rule.copy(layer = it) }
            if (check.second) Field(R.string.drc_other, rule.other, layers) { rule = rule.copy(other = it) }
            if (check.unit.isNotEmpty()) {
                Field(R.string.drc_value, rule.value, type = ParamType.DOUBLE, unit = check.unit) { rule = rule.copy(value = it) }
            }
            Field(R.string.drc_name, rule.name) { rule = rule.copy(name = it) }
        }
    }
}

@Composable
private fun Field(
    label: Int, value: String, choices: List<Pair<String, String>> = emptyList(),
    type: ParamType = ParamType.STRING, unit: String = "", onChange: (String) -> Unit,
) = ParameterField(Param("", stringResource(label), type, unit, false, "", choices), value, onChange)

@Composable
fun CheckingDialog(model: EditorModel, done: Int) = AlertDialog(
    onDismissRequest = {},
    text = { Text(stringResource(R.string.drc_checking, done + 1, model.rules.size, model.rules.getOrNull(done)?.name ?: "")) },
    confirmButton = { TextButton(model::stopCheck) { Text(stringResource(R.string.cancel)) } },
)

/** The errors found by the check, below the drawing. */
@Composable
fun DrcPanel(model: EditorModel, modifier: Modifier) {
    val drc = model.drc ?: return
    if (drc.results.isEmpty()) return
    val total = drc.results.sumOf { it.count }
    fun go(rule: Int, index: Int) = model.act { it.run("drc_go", rule, index) }
    Column(modifier) {
        HorizontalDivider()
        Row(
            Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surfaceVariant).padding(start = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            val title = when {
                !drc.check -> stringResource(R.string.results_found, total)
                total == 0 -> stringResource(R.string.drc_none)
                else -> stringResource(R.string.drc_errors, total)
            }
            Text(
                if (drc.outdated) title + " · " + stringResource(R.string.drc_outdated) else title, Modifier.weight(1f),
                fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis,
            )
            drc.results.getOrNull(drc.rule)?.let { shown ->
                TextButton({ go(drc.rule, drc.index - 1) }, enabled = drc.index > 0) { Text("◀") }
                Text("${drc.index + 1}/${shown.listed}  (${drc.text})", style = MaterialTheme.typography.bodySmall, maxLines = 1)
                TextButton({ go(drc.rule, drc.index + 1) }, enabled = drc.index + 1 < shown.listed) { Text("▶") }
            }
            TextButton({ model.act { it.run("drc_clear") } }) { Text(stringResource(R.string.close)) }
        }
        LazyColumn(Modifier.fillMaxSize()) {
            itemsIndexed(drc.results) { position, result ->
                Row(
                    Modifier.fillMaxWidth()
                        .background(if (position == drc.rule) MaterialTheme.colorScheme.primaryContainer else Color.Transparent)
                        .clickable(result.listed > 0) { go(position, 0) }.padding(horizontal = 8.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(result.name, style = MaterialTheme.typography.bodyMedium)
                        if (result.missing.isNotEmpty()) {
                            Text(
                                stringResource(R.string.drc_missing, result.missing.joinToString()),
                                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error,
                            )
                        }
                    }
                    Text(
                        if (result.count == 0 && drc.check) "✓" else result.count.toString(), fontWeight = FontWeight.Bold,
                        color = if (!drc.check) MaterialTheme.colorScheme.onSurface else if (result.count == 0) Color(0xFF2E7D32) else MaterialTheme.colorScheme.error,
                    )
                }
                HorizontalDivider()
            }
        }
    }
}
