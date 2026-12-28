package io.github.grsgama.lithotoolbox

import android.app.Application
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.File
import java.util.concurrent.Executors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class AppViewModel(application: Application) : AndroidViewModel(application) {
    // One thread for all Python calls: KLayout's objects must not be used in parallel
    private val python = Executors.newSingleThreadExecutor().asCoroutineDispatcher()
    private var bridge: Bridge? = null
    private var renderJob: Job? = null

    var catalog by mutableStateOf<List<PCell>?>(null)
        private set
    var search by mutableStateOf("")
    var library by mutableStateOf<String?>(null)

    var cell by mutableStateOf<PCell?>(null)
        private set
    var params by mutableStateOf<List<Param>>(emptyList())
        private set
    val values = mutableStateMapOf<String, String>()
    var drawing by mutableStateOf<Drawing?>(null)
        private set
    val hiddenLayers = mutableStateListOf<Pair<Int, Int>>()
    var viewport by mutableStateOf<Viewport?>(null)
    var error by mutableStateOf<String?>(null)
        private set
    var busy by mutableStateOf(false)
        private set
    var message by mutableStateOf<String?>(null)

    init {
        viewModelScope.launch {
            attempt { catalog = onPython { it.catalog() } }
        }
    }

    fun open(selected: PCell) {
        close()
        cell = selected
        viewModelScope.launch {
            attempt {
                val list = onPython { it.parameters(selected) }
                if (cell != selected) return@attempt
                params = list
                values.putAll(list.associate { it.name to it.default })
                draw(selected, 0)
            }
        }
    }

    fun close() {
        renderJob?.cancel()
        cell = null
        params = emptyList()
        values.clear()
        drawing = null
        hiddenLayers.clear()
        viewport = null
        error = null
        busy = false
    }

    fun change(name: String, value: String) {
        val selected = cell ?: return
        values[name] = value
        draw(selected, 300) // while typing, waits for a pause
    }

    fun restoreDefaults() {
        val selected = cell ?: return
        values.putAll(params.associate { it.name to it.default })
        draw(selected, 0)
    }

    private fun draw(selected: PCell, wait: Long) {
        renderJob?.cancel()
        renderJob = viewModelScope.launch {
            delay(wait)
            busy = true
            attempt {
                val sent = values.toMap()
                val result = onPython { it.render(selected, sent) }
                error = result.errors.takeIf { it.isNotEmpty() }?.joinToString("\n")
                if (result.box != null || result.errors.isEmpty()) {
                    drawing = result
                }
            }
            busy = false
        }
    }

    /** Writes the file in the cache, where other apps can only read what is shared with them. */
    private suspend fun exportToCache(extension: String): File? {
        val selected = cell ?: return null
        val sent = values.toMap()
        return onPython { bridge ->
            val folder = File(getApplication<Application>().cacheDir, "export").apply { mkdirs() }
            File(folder, "${selected.name}.$extension").also { bridge.export(selected, sent, it) }
        }
    }

    fun share(extension: String, onReady: (File) -> Unit) {
        viewModelScope.launch {
            attempt { exportToCache(extension)?.let(onReady) }
        }
    }

    fun save(uri: Uri, extension: String, done: String) {
        viewModelScope.launch {
            attempt {
                val file = exportToCache(extension) ?: return@attempt
                withContext(python) {
                    val stream = getApplication<Application>().contentResolver.openOutputStream(uri, "wt")
                    checkNotNull(stream) { uri.toString() }.use { out -> file.inputStream().use { it.copyTo(out) } }
                }
                message = done
            }
        }
    }

    private suspend fun <T> onPython(block: (Bridge) -> T): T = withContext(python) {
        block(bridge ?: Bridge(getApplication()).also { bridge = it })
    }

    /** Shows the message of any failure instead of closing the app. */
    private suspend fun attempt(block: suspend () -> Unit) {
        try {
            block()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            error = e.message ?: e.toString()
        } catch (e: OutOfMemoryError) {
            error = e.toString()
        }
    }

    override fun onCleared() {
        python.close()
    }
}
