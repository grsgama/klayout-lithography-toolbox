package io.github.grsgama.lithotoolbox

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp

@Composable
fun CatalogScreen(model: AppViewModel) {
    var about by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.app_name), Modifier.weight(1f), style = MaterialTheme.typography.titleLarge)
            TextButton(onClick = { about = true }) { Text(stringResource(R.string.about)) }
        }
        val catalog = model.catalog
        if (catalog == null) {
            Column(
                Modifier.fillMaxSize().padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                val error = model.error
                if (error == null) CircularProgressIndicator()
                Text(error ?: stringResource(R.string.loading))
            }
        } else {
            CatalogList(model, catalog)
        }
    }
    if (about) {
        AlertDialog(
            onDismissRequest = { about = false },
            confirmButton = { TextButton(onClick = { about = false }) { Text(stringResource(R.string.close)) } },
            title = { Text(stringResource(R.string.app_name) + " " + appVersion()) },
            text = { Text(stringResource(R.string.about_text)) },
        )
    }
}

@Composable
private fun CatalogList(model: AppViewModel, catalog: List<PCell>) {
    OutlinedTextField(
        value = model.search,
        onValueChange = { model.search = it },
        label = { Text(stringResource(R.string.search)) },
        singleLine = true,
        modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp),
    )
    Row(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilterChip(model.library == null, { model.library = null }, { Text(stringResource(R.string.all)) })
        catalog.map { it.library }.distinct().sorted().forEach { library ->
            FilterChip(model.library == library, { model.library = library }, { Text(shortName(library)) })
        }
    }
    val found = remember(catalog, model.search, model.library) {
        // "ring disk" also finds "Ring_Disk"
        val words = model.search.lowercase().split(' ', '_').filter { it.isNotEmpty() }
        catalog.filter { cell ->
            (model.library == null || cell.library == model.library) && words.all { it in cell.name.lowercase() }
        }
    }
    if (found.isEmpty()) {
        Box(Modifier.fillMaxWidth().padding(32.dp), Alignment.Center) { Text(stringResource(R.string.none_found)) }
    }
    LazyColumn(Modifier.fillMaxSize()) {
        items(found, key = { it.library + "/" + it.name }) { cell ->
            ListItem(
                headlineContent = { Text(cell.name) },
                supportingContent = { Text(shortName(cell.library)) },
                modifier = Modifier.clickable { model.open(cell) },
            )
            HorizontalDivider()
        }
    }
}

private fun shortName(library: String) = library.removePrefix("NIST_").replace('_', '/')
