package io.github.grsgama.lithotoolbox

import android.app.Application
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import android.util.Base64
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale
import java.util.concurrent.Executors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/** The image of the layout. The number changes even if the bitmap is the same object. */
class Frame(val bitmap: Bitmap, val number: Int)

/** Pixels as in Editor.frame: width, height, then ARGB, all little-endian int32. */
fun decodeImage(bytes: ByteArray, reuse: Bitmap? = null, opaque: Boolean = false): Bitmap {
    val buffer = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN).asIntBuffer()
    val width = buffer.get()
    val height = buffer.get()
    val pixels = IntArray(width * height).also { buffer.get(it) }
    // KLayout leaves the background images without the opacity
    if (opaque) for (i in pixels.indices) pixels[i] = pixels[i] or 0xFF000000.toInt()
    val bitmap = reuse?.takeIf { it.width == width && it.height == height }
        ?: Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
    bitmap.setPixels(pixels, 0, width, 0, 0, width, height)
    return bitmap
}

/** Of the background images, in pixels. */
private const val MAX_IMAGE = 1000

class Import(val name: String, val uri: Uri, val questions: List<Param>)

class EditorModel(application: Application) : AndroidViewModel(application) {
    // One thread for all Python calls: KLayout's objects must not be used in parallel
    private val python = Executors.newSingleThreadExecutor().asCoroutineDispatcher()
    private var bridge: Bridge? = null

    var ready by mutableStateOf(false)
        private set
    var state by mutableStateOf(EditorState())
        private set
    var layers by mutableStateOf<List<Layer>>(emptyList())
        private set
    var cells by mutableStateOf<Cells?>(null)
        private set
    var frame by mutableStateOf<Frame?>(null)
        private set
    var drc by mutableStateOf<Drc?>(null)
        private set
    var catalog by mutableStateOf<List<PCell>>(emptyList())
        private set
    var error by mutableStateOf<String?>(null)
    var message by mutableStateOf<String?>(null)
    var busy by mutableStateOf(false)
        private set

    /** One finger moves the drawing instead of using the tool. */
    var hand by mutableStateOf(false)

    // -- The pen

    private val settings = application.getSharedPreferences("settings", 0)

    /** The pen uses the tool and one finger moves the drawing. Turned on when the first pen is found. */
    var penOnly by mutableStateOf(settings.getBoolean("pen_only", false))
        private set

    /** Of no use on a device without a pen. */
    var penKnown by mutableStateOf(settings.contains("pen_only"))
        private set

    /** The pen also finds the corners and edges of the shapes, and not only the grid. */
    var penSnap by mutableStateOf(settings.getBoolean("pen_snap", true))
        private set

    /** The button on the side of the pen, in the event that is being handled. */
    var penButton = false

    /** Where the pen is over the screen, without touching it. */
    var pen by mutableStateOf<Pair<Float, Float>?>(null)
        private set

    fun changePenOnly(on: Boolean) {
        penOnly = on
        penKnown = true
        settings.edit().putBoolean("pen_only", on).apply()
    }

    fun changePenSnap(on: Boolean) {
        penSnap = on
        settings.edit().putBoolean("pen_snap", on).apply()
    }

    fun penFound() {
        if (penKnown) return
        changePenOnly(true)
        message = getApplication<Application>().getString(R.string.pen_found)
    }

    fun hover(x: Float, y: Float) {
        pen = x to y
        draw()
    }

    fun hoverEnd() {
        pen = null
        act { it.run("hover_end") }
    }

    private fun Bridge.pointer(pen: Boolean) = run("pointer", pen, pen && penSnap)

    val fileName: String get() = state.documents.find { it.id == state.document }?.name ?: "layout.gds"

    /** Where each layout was opened or saved, by its id. */
    private val files = mutableMapOf<Int, Uri>()

    // -- Drawing. Only one image is waiting to be made at any time.

    /** The movement of the fingers that the image does not show yet. */
    var movement by mutableStateOf(Movement())
        private set

    /** Pixels of the screen for each pixel drawn by KLayout, whose lines are one pixel wide. */
    var pixelSize = 1f
    private var frameWaiting = false
    private var drag: Pair<Float, Float>? = null
    private val bitmaps = arrayOfNulls<Bitmap>(3)
    private var frames = 0
    private var autosave: Job? = null
    private val session = File(application.filesDir, "session")

    /** Up to version 0.11, when only one layout could be open. */
    private val oldSession = File(application.filesDir, "session.oas")
    private val rulesFile = File(application.filesDir, "rules.drc")
    private val stackFile = File(application.filesDir, "stack.json")
    private val incoming = File(application.cacheDir, "open.bin")

    /** A file that can only be opened after some questions to the user. */
    var importing by mutableStateOf<Import?>(null)
        private set

    init {
        launchSafely {
            val oldName = getApplication<Application>().getSharedPreferences("session", 0).getString("name", null)
            onPython { it.run("restore", session.path, oldSession.path, oldName ?: "layout.gds") }
            if (rulesFile.exists()) {
                try {
                    rules = onPython { bridge ->
                        bridge.run("drc_load", rulesFile.path)
                        parseRules(bridge.text("drc_rules"))
                    }
                } catch (_: IllegalArgumentException) {
                    // Incomplete file: starts without rules
                }
            }
            if (stackFile.exists()) {
                try {
                    onPython { it.run("stack_load", stackFile.path) }
                } catch (_: IllegalArgumentException) {
                    // Incomplete file: starts with the default heights
                }
            }
            tools = parseTools(onPython { bridge ->
                bridge.run("set_language", Locale.getDefault().language)
                bridge.text("tools")
            })
            catalog = parseCatalog(onPython { it.catalog() })
            ready = true
            draw()
        }
    }

    fun resize(width: Int, height: Int, pixel: Float) {
        pixelSize = pixel
        act { it.run("resize", (width / pixel).toInt(), (height / pixel).toInt()) }
    }

    /** Runs [block] in Python, then shows the result. Actions run in the order of the calls. */
    fun act(slow: Boolean = false, done: () -> Unit = {}, block: (Bridge) -> Unit) {
        launchSafely {
            if (slow) busy = true
            try {
                error = null
                onPython(block)
                done()
            } finally {
                busy = false
                draw()
            }
        }
    }

    fun action(name: String, vararg args: Any) = act { it.run("action", name, *args) }

    fun setMode(mode: String) {
        hand = false
        act { it.run("set_mode", mode) }
    }

    fun tap(x: Float, y: Float, add: Boolean, pen: Boolean) {
        this.pen = null
        act {
            it.pointer(pen)
            it.run("tap", x / pixelSize, y / pixelSize, add)
        }
    }

    fun dragStart(x: Float, y: Float, pen: Boolean) {
        this.pen = null
        act {
            it.pointer(pen)
            it.run("drag_start", x / pixelSize, y / pixelSize)
        }
    }

    /** The pen has asked for the properties of what it touched. */
    var showProperties by mutableStateOf(false)

    /** With the button of the pen, here and in [areaStart]. */
    fun buttonTap(x: Float, y: Float) {
        pen = null
        hand = false
        var found = false
        act(done = { showProperties = found }) {
            it.pointer(true)
            found = it.run("button_tap", x / pixelSize, y / pixelSize)?.toBoolean() == true
        }
    }

    fun areaStart(x: Float, y: Float) {
        pen = null
        hand = false
        act {
            it.pointer(true)
            it.run("area_start", x / pixelSize, y / pixelSize)
        }
    }

    fun dragMove(x: Float, y: Float) {
        drag = x to y
        draw()
    }

    fun dragEnd(x: Float, y: Float) {
        drag = null
        act { it.run("drag_end", x / pixelSize, y / pixelSize) }
    }

    fun dragAbort() {
        drag = null
        act { it.run("drag_abort") }
    }

    fun move(zoom: Float, cx: Float, cy: Float, dx: Float, dy: Float) {
        movement = movement.then(zoom, cx, cy, dx, dy)
        draw()
    }

    private fun draw() {
        if (frameWaiting || !ready) return
        frameWaiting = true
        launchSafely {
            // Read after all earlier actions: only the last position counts
            onPython { }
            val done = movement
            val point = drag
            val over = pen.takeIf { point == null && !hand }
            frameWaiting = false
            val number = frames++
            val (bitmap, next) = onPython { bridge ->
                if (point != null) bridge.run("drag_move", point.first / pixelSize, point.second / pixelSize)
                if (over != null) {
                    bridge.pointer(true)
                    bridge.run("hover", over.first / pixelSize, over.second / pixelSize)
                }
                if (done != Movement()) {
                    val s = done.scale
                    bridge.run("transform_view", done.x / pixelSize / s, done.y / pixelSize / s, s, 0, 0)
                }
                // Three images: the one on the screen may still be in use
                val bitmap = decodeImage(bridge.bytes("frame"), bitmaps[number % 3], opaque = true)
                bitmaps[number % 3] = bitmap
                bitmap to parseState(bridge.text("state")) { Base64.decode(it, Base64.DEFAULT) }
            }
            movement = movement.after(done)
            frame = Frame(bitmap, number)
            show(next)
        }
    }

    private fun show(next: EditorState) {
        next.layers?.let { layers = it }
        next.cells?.let { cells = it }
        next.drc?.let { drc = it }
        state = next.copy(layers = null, cells = null, drc = null)
        if (next.unkept && autosave?.isActive != true) saveSession(3000)
    }

    // -- Files

    private fun saveSession(wait: Long) {
        autosave = launchSafely {
            delay(wait)
            onPython { it.run("keep") }
        }
    }

    /** The app may be closed by Android at any time after this. */
    fun onBackground() {
        if (ready && state.unkept) {
            autosave?.cancel()
            saveSession(0)
        }
    }

    fun new() = act { it.run("new") }

    fun showDocument(id: Int) {
        // What is being done belongs to the layout on the screen
        if (!busy && checking == null) act { it.run("show", id) }
    }

    /** Without its changes: ask the user before. */
    fun close() {
        val id = state.document
        act(done = { files.remove(id) }) { it.run("close", id) }
    }

    fun open(uri: Uri) {
        launchSafely {
            busy = true
            error = null
            try {
                val name = nameOf(uri)
                val questions = onPython { bridge ->
                    val stream = getApplication<Application>().contentResolver.openInputStream(uri)
                    checkNotNull(stream) { uri.toString() }.use { input -> incoming.outputStream().use { input.copyTo(it) } }
                    parseParams(bridge.text("import_fields", incoming.path))
                }
                if (questions.isEmpty()) read(name, uri, emptyMap()) else importing = Import(name, uri, questions)
            } finally {
                busy = false
                draw()
            }
        }
    }

    /** Opens the file for which [importing] had questions. */
    fun finishImport(import: Import, values: Map<String, String>) {
        importing = null
        launchSafely {
            busy = true
            try {
                read(import.name, import.uri, values)
            } finally {
                busy = false
                draw()
            }
        }
    }

    fun cancelImport() {
        importing = null
        incoming.delete()
    }

    private suspend fun read(name: String, uri: Uri, values: Map<String, String>) {
        val id = onPython { bridge ->
            try {
                bridge.run("open", incoming.path, JSONObject(values).toString(), name)
                bridge.run("shown")!!.toInt()
            } finally {
                incoming.delete()
            }
        }
        files[id] = uri
    }

    private fun nameOf(uri: Uri): String =
        getApplication<Application>().contentResolver
            .query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: "layout.gds"

    /** False if the app has to ask for a place first. */
    fun save(done: String): Boolean {
        val uri = files[state.document] ?: return false
        if (extension(fileName) == null) return false
        save(uri, fileName, done)
        return true
    }

    fun saveAs(uri: Uri, format: String, done: String) = launchSafely {
        val name = nameOf(uri)
        save(uri, if (extension(name) == format) name else "$name.$format", done)
    }

    private fun save(uri: Uri, name: String, done: String) = launchSafely {
        val id = state.document
        busy = true
        error = null
        try {
            withContext(Dispatchers.IO) {
                removingEmpty(uri) {
                    val file = write(name, "save_document", id)
                    onPython { copyTo(uri, file) }
                }
            }
            onPython { it.run("document_saved", id, name) }
            files[id] = uri
            message = done
        } finally {
            busy = false
            draw()
        }
    }

    private fun copyTo(uri: Uri, file: File) {
        val stream = getApplication<Application>().contentResolver.openOutputStream(uri, "wt")
        checkNotNull(stream) { uri.toString() }.use { out -> file.inputStream().use { it.copyTo(out) } }
    }

    /**
     * Android creates the file before the app writes it. If [write] fails, removes the file, but only
     * if it was empty before: never one that already had something. Slow: not on the main thread.
     */
    private inline fun <T> removingEmpty(uri: Uri, write: () -> T): T {
        val empty = sizeOf(uri) == 0L
        try {
            return write()
        } catch (e: Exception) {
            if (empty) runCatching { DocumentsContract.deleteDocument(getApplication<Application>().contentResolver, uri) }
            throw e
        }
    }

    /** Null if unknown. */
    private fun sizeOf(uri: Uri): Long? = runCatching {
        getApplication<Application>().contentResolver.query(uri, arrayOf(OpenableColumns.SIZE), null, null, null)
            ?.use { if (it.moveToFirst() && !it.isNull(0)) it.getLong(0) else null }
    }.getOrNull()

    /** Writes a copy in a format that does not keep everything: the layout still counts as not saved. */
    fun export(uri: Uri, format: String, done: String) = writeWith("save", uri, "export.$format", done)

    /** [function] of editor.py writes a file, which goes to the place chosen by the user. */
    private fun writeWith(function: String, uri: Uri, name: String, done: String, vararg args: Any) = launchSafely {
        busy = true
        error = null
        try {
            withContext(Dispatchers.IO) {
                removingEmpty(uri) {
                    val file = write(name, function, *args)
                    onPython { copyTo(uri, file) }
                }
            }
            message = done
        } finally {
            busy = false
            draw()
        }
    }

    /** Writes the layout in the cache, where other apps can only read what is shared with them. */
    private suspend fun write(name: String, function: String = "save", vararg args: Any): File = onPython { bridge ->
        val folder = File(getApplication<Application>().cacheDir, "export").apply { mkdirs() }
        File(folder, File(name).name).also { bridge.run(function, it.path, *args) }
    }

    fun share(onReady: (File) -> Unit) {
        launchSafely { onReady(write(if (extension(fileName) == null) fileName.substringBeforeLast('.') + ".gds" else fileName)) }
    }

    private fun extension(name: String) = name.substringAfterLast('.', "").lowercase().takeIf { it == "gds" || it == "oas" }

    // -- Design rules

    var rules by mutableStateOf<List<DrcRule>>(emptyList())
        private set

    /** Number of rules already checked, while the check runs. */
    var checking by mutableStateOf<Int?>(null)
        private set
    private var checkJob: Job? = null

    /** Changes the rules, shows and keeps them. Fails with IllegalArgumentException if they are not valid. */
    private suspend fun changeRules(block: (Bridge) -> Unit) {
        rules = onPython { bridge ->
            block(bridge)
            bridge.run("drc_save", rulesFile.path)
            parseRules(bridge.text("drc_rules"))
        }
        draw()
    }

    suspend fun setRule(index: Int, rule: DrcRule) = changeRules { it.run("drc_set_rule", index, rule.toJson()) }

    fun deleteRule(index: Int) = launchSafely { changeRules { it.run("drc_delete_rule", index) } }

    fun openRules(uri: Uri) = launchSafely {
        error = null
        changeRules { bridge ->
            val file = File(getApplication<Application>().cacheDir, "rules.drc")
            try {
                val stream = getApplication<Application>().contentResolver.openInputStream(uri)
                checkNotNull(stream) { uri.toString() }.use { input -> file.outputStream().use { input.copyTo(it) } }
                bridge.run("drc_load", file.path)
            } finally {
                file.delete()
            }
        }
    }

    fun saveRules(uri: Uri, done: String) = writeWith("drc_save", uri, "rules.drc", done)

    fun exportErrors(uri: Uri, done: String) = writeWith("drc_export", uri, "errors.lyrdb", done)

    fun check() {
        if (checking != null) return
        checking = 0
        checkJob = launchSafely {
            error = null
            var finished = false
            try {
                onPython { it.run("drc_start") }
                for (i in rules.indices) {
                    checking = i
                    onPython { it.run("drc_step") }
                }
                finished = true
            } finally {
                checking = null
                if (!finished) act { it.run("drc_clear") } else draw()
            }
        }
    }

    /** Stops after the rule being checked, which cannot be interrupted. */
    fun stopCheck() {
        checkJob?.cancel()
    }

    // -- 3D view

    /** The solids of [layers]. [scale]: mm in the file for each µm. */
    fun saveStl(uri: Uri, layers: List<String>, scale: String, zoomZ: String, visibleOnly: Boolean, done: String) = writeWith(
        "stl_save", uri, "export.stl", done,
        JSONObject().put("layers", JSONArray(layers)).put("scale", scale).put("zoom_z", zoomZ).put("visible_only", visibleOnly).toString(),
    )

    /** The layers with shapes and their solids, in the same order. */
    suspend fun mesh(visibleOnly: Boolean): Pair<List<StackLayer>, Mesh> = onPython { bridge ->
        parseStack(bridge.text("stack_layers")) to parseMesh(bridge.bytes("mesh", visibleOnly))
    }

    suspend fun setHeight(layer: String, base: String, height: String): List<StackLayer> = onPython { bridge ->
        bridge.run("stack_set", layer, base, height)
        bridge.run("stack_save", stackFile.path)
        parseStack(bridge.text("stack_layers"))
    }

    // -- Cross section

    /** The one on the screen. */
    var section by mutableStateOf<Section?>(null)

    /** The next ruler is its line. When that is done, the state says so. */
    fun startSection() {
        hand = false
        section = null
        act { it.run("section_start") }
    }

    fun loadSection() = launchSafely {
        try {
            section = parseSection(onPython { it.text("section") })
        } finally {
            draw()
        }
    }

    // -- Pictures of the 3D view and of the cross section

    /** Taken, while the user chooses the file. */
    var picture: Bitmap? = null

    fun savePicture(uri: Uri, done: String) = launchSafely {
        error = null
        val bitmap = checkNotNull(picture)
        picture = null
        withContext(Dispatchers.IO) {
            removingEmpty(uri) {
                checkNotNull(getApplication<Application>().contentResolver.openOutputStream(uri, "wt")) { uri.toString() }
                    .use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) { uri.toString() } }
            }
        }
        message = done
    }

    // -- Tools

    var tools by mutableStateOf(Tools())
        private set

    /** The tool that was chosen, while its values are asked. */
    var tool by mutableStateOf<Tool?>(null)

    /** The tool that runs when its file is chosen, and its values. */
    var toolWaiting: Pair<Tool, Map<String, String>>? = null

    /** Title and text of what the last tool said. */
    var toolResult by mutableStateOf<Pair<String, String>?>(null)

    suspend fun toolFields(tool: Tool): List<Param> = parseParams(onPython { it.text("tool_fields", tool.id) })

    fun toolFile(uri: Uri?) {
        val (tool, values) = toolWaiting ?: return
        toolWaiting = null
        if (uri != null) launchSafely { runTool(tool, values, uri) }
    }

    /** Fails with IllegalArgumentException if the values are not valid. */
    suspend fun runTool(tool: Tool, values: Map<String, String>, uri: Uri? = null) {
        busy = true
        error = null
        hand = false
        try {
            val text = onPython { bridge ->
                if (uri == null) return@onPython bridge.text("run_tool", tool.id, JSONObject(values).toString())
                val file = File(getApplication<Application>().cacheDir, "tool.bin")
                val resolver = getApplication<Application>().contentResolver
                fun run(): String {
                    when (tool.file) {
                        "open" -> checkNotNull(resolver.openInputStream(uri)) { uri.toString() }
                            .use { input -> file.outputStream().use { input.copyTo(it) } }
                        "open_image" -> writeImage(uri, file)
                    }
                    val result = bridge.text("run_tool", tool.id, JSONObject(values + ("path" to file.path)).toString())
                    if (tool.file == "save" || tool.file == "save_image") copyTo(uri, file)
                    return result
                }
                try {
                    if (tool.file?.startsWith("save") == true) removingEmpty(uri) { run() } else run()
                } finally {
                    file.delete()
                }
            }
            if (text.isNotEmpty()) toolResult = tool.title to text
        } finally {
            busy = false
            draw()
        }
    }

    /** The pixels of an image, as the tool "image" of tools.py reads them. Large images are reduced. */
    private fun writeImage(uri: Uri, file: File) {
        val resolver = getApplication<Application>().contentResolver
        fun decode(options: BitmapFactory.Options) =
            checkNotNull(resolver.openInputStream(uri)) { uri.toString() }.use { BitmapFactory.decodeStream(it, null, options) }
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        decode(options)
        val size = maxOf(options.outWidth, options.outHeight)
        while (size / options.inSampleSize.coerceAtLeast(1) > MAX_IMAGE) options.inSampleSize = options.inSampleSize.coerceAtLeast(1) * 2
        options.inJustDecodeBounds = false
        options.inPreferredConfig = Bitmap.Config.ARGB_8888
        val bitmap = requireNotNull(decode(options)) { getApplication<Application>().getString(R.string.not_an_image) }
        val pixels = IntArray(bitmap.width * bitmap.height)
        bitmap.getPixels(pixels, 0, bitmap.width, 0, 0, bitmap.width, bitmap.height)
        val buffer = ByteBuffer.allocate(4 * pixels.size + 8).order(ByteOrder.LITTLE_ENDIAN)
        buffer.asIntBuffer().put(bitmap.width).put(bitmap.height).put(pixels)
        file.writeBytes(buffer.array())
    }

    // -- Dialogs

    suspend fun parameters(cell: PCell): List<Param> = parseParams(onPython { it.parameters(cell) })

    suspend fun properties(): List<Param> = parseParams(onPython { it.text("properties") })

    suspend fun preview(cell: PCell, values: Map<String, String>, width: Int, height: Int): Bitmap =
        onPython { decodeImage(it.bytes("preview", cell.library, cell.name, JSONObject(values).toString(), width, height)) }

    fun place(cell: PCell, values: Map<String, String>) {
        hand = false
        act { it.run("choose_pcell", cell.library, cell.name, JSONObject(values).toString()) }
    }

    fun placeCell(index: Int) {
        hand = false
        act { it.run("choose_cell", index) }
    }

    /** Throws if the values are not valid, so that the dialog can stay open. */
    suspend fun setProperties(values: Map<String, String>) {
        try {
            onPython { it.run("set_properties", JSONObject(values).toString()) }
        } finally {
            draw()
        }
    }

    suspend fun option(name: String): String = onPython { it.text("option", name) }

    private suspend fun <T> onPython(block: (Bridge) -> T): T = withContext(python) {
        block(bridge ?: Bridge(getApplication()).also { bridge = it })
    }

    /** Shows the message of any failure instead of closing the app. */
    private fun launchSafely(block: suspend CoroutineScope.() -> Unit): Job = viewModelScope.launch {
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
