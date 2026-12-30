package io.github.grsgama.lithotoolbox

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.opengl.GLES20
import android.opengl.GLSurfaceView
import android.opengl.Matrix
import android.view.MotionEvent
import androidx.activity.compose.BackHandler
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import java.nio.ByteBuffer
import java.nio.ByteOrder
import javax.microedition.khronos.egl.EGLConfig
import javax.microedition.khronos.opengles.GL10
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.tan
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.launch

/** A layer as a solid. Heights in µm. */
data class StackLayer(val name: String, val color: Int, val base: Float, val height: Float, val visible: Boolean = true) {
    val top get() = base + height
}

/** From view3d.py. Each point of [layers] has x, y in µm, 0 or 1 for bottom or top, and the normal. */
class Mesh(val width: Float, val depth: Float, val layers: List<ByteBuffer>)

fun parseMesh(bytes: ByteArray): Mesh {
    val data = ByteBuffer.allocateDirect(bytes.size).order(ByteOrder.nativeOrder()).put(bytes)
    data.position(0)
    val width = data.float
    val depth = data.float
    val layers = List(data.int) {
        val size = data.int * Mesh3dRenderer.STRIDE
        val start = data.position()
        data.position(start + size)
        (data.duplicate().position(start).limit(start + size) as ByteBuffer).slice().order(ByteOrder.nativeOrder())
    }
    return Mesh(width, depth, layers)
}

/** How many times the heights have to be enlarged to be seen: thin films are flat at their true scale. */
fun suggestedZoomZ(size: Float, height: Float, share: Float = 0.15f): Float =
    if (height <= 0f || size <= 0f) 1f else (size * share / height).coerceIn(1f, MAX_ZOOM_Z).let { if (it < 2f) 1f else it.roundToInt().toFloat() }

const val MAX_ZOOM_Z = 1000f

/** Looks at the point x, y, z, in units of half the size of the drawing. Angles in degrees. */
data class Camera(
    val yaw: Float = -60f, val pitch: Float = 35f, val distance: Float = 4.5f,
    val x: Float = 0f, val y: Float = 0f, val z: Float = 0f,
) {
    private val sinYaw get() = sin(yaw * PI / 180).toFloat()
    private val cosYaw get() = cos(yaw * PI / 180).toFloat()
    private val sinPitch get() = sin(pitch * PI / 180).toFloat()
    private val cosPitch get() = cos(pitch * PI / 180).toFloat()

    /** From the point to the eye, then the directions of the top and of the right side of the screen. */
    val back get() = floatArrayOf(cosPitch * cosYaw, cosPitch * sinYaw, sinPitch)
    val up get() = floatArrayOf(-sinPitch * cosYaw, -sinPitch * sinYaw, cosPitch)
    val right get() = floatArrayOf(-sinYaw, cosYaw, 0f)

    fun turned(dx: Float, dy: Float) = copy(yaw = (yaw - dx) % 360f, pitch = (pitch + dy).coerceIn(-90f, 90f))

    fun zoomed(factor: Float) = copy(distance = (distance / factor).coerceIn(0.02f, 30f))

    /** Moves the drawing with the fingers. dx, dy: fraction of the height of the screen, down positive. */
    fun moved(dx: Float, dy: Float): Camera {
        val size = 2 * distance * tan(FIELD * PI / 360).toFloat()
        fun change(i: Int) = (-right[i] * dx + up[i] * dy) * size
        return copy(x = x + change(0), y = y + change(1), z = z + change(2))
    }

    companion object {
        /** Of view, vertical, in degrees. */
        const val FIELD = 35f
    }
}

class Mesh3dRenderer : GLSurfaceView.Renderer {
    // Only used by the thread of OpenGL
    private var mesh: Mesh? = null
    private var buffers = IntArray(0)
    private var stale = true
    private var program = 0
    private var aspect = 1f
    private var width = 1
    private var height = 1

    @Volatile
    var stack: List<StackLayer> = emptyList()

    @Volatile
    var zoomZ = 1f

    @Volatile
    var camera = Camera()

    fun show(next: Mesh?) {
        mesh = next
        stale = true
    }

    override fun onSurfaceCreated(gl: GL10?, config: EGLConfig?) {
        // Also after the app comes back: everything that OpenGL had is gone
        buffers = IntArray(0)
        stale = true
        program = GLES20.glCreateProgram().also { program ->
            GLES20.glAttachShader(program, shader(GLES20.GL_VERTEX_SHADER, VERTEX))
            GLES20.glAttachShader(program, shader(GLES20.GL_FRAGMENT_SHADER, FRAGMENT))
            GLES20.glLinkProgram(program)
            val linked = IntArray(1)
            GLES20.glGetProgramiv(program, GLES20.GL_LINK_STATUS, linked, 0)
            check(linked[0] != 0) { GLES20.glGetProgramInfoLog(program) }
        }
    }

    private fun shader(kind: Int, source: String): Int = GLES20.glCreateShader(kind).also {
        GLES20.glShaderSource(it, source)
        GLES20.glCompileShader(it)
    }

    override fun onSurfaceChanged(gl: GL10?, width: Int, height: Int) {
        GLES20.glViewport(0, 0, width, height)
        this.width = width
        this.height = height.coerceAtLeast(1)
        aspect = width.toFloat() / height.coerceAtLeast(1)
    }

    private fun upload(mesh: Mesh) {
        GLES20.glDeleteBuffers(buffers.size, buffers, 0)
        buffers = IntArray(mesh.layers.size)
        GLES20.glGenBuffers(buffers.size, buffers, 0)
        mesh.layers.forEachIndexed { i, layer ->
            GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, buffers[i])
            GLES20.glBufferData(GLES20.GL_ARRAY_BUFFER, layer.capacity(), layer.position(0), GLES20.GL_STATIC_DRAW)
        }
        stale = false
    }

    /** Gets the next image, with a white background. */
    @Volatile
    var capture: ((Bitmap) -> Unit)? = null

    override fun onDrawFrame(gl: GL10?) {
        val capture = capture
        if (capture == null) GLES20.glClearColor(0.11f, 0.12f, 0.14f, 1f) else GLES20.glClearColor(1f, 1f, 1f, 1f)
        drawMesh()
        if (capture != null) {
            this.capture = null
            capture(read())
        }
    }

    private fun read(): Bitmap {
        val pixels = ByteBuffer.allocateDirect(width * height * 4)
        GLES20.glReadPixels(0, 0, width, height, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, pixels)
        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        bitmap.copyPixelsFromBuffer(pixels)
        // OpenGL starts at the bottom
        val flip = android.graphics.Matrix().apply { setScale(1f, -1f) }
        return Bitmap.createBitmap(bitmap, 0, 0, width, height, flip, false)
    }

    private fun drawMesh() {
        GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT or GLES20.GL_DEPTH_BUFFER_BIT)
        val mesh = mesh ?: return
        val stack = stack
        if (stale) upload(mesh)
        if (stack.size != mesh.layers.size || stack.isEmpty()) return
        GLES20.glEnable(GLES20.GL_DEPTH_TEST)
        GLES20.glUseProgram(program)

        val camera = camera
        val scale = 2f / maxOf(mesh.width, mesh.depth)
        val middle = (stack.minOf { it.base } + stack.maxOf { it.top }) / 2
        val height = (stack.maxOf { it.top } - stack.minOf { it.base }) * zoomZ * scale
        val far = camera.distance + 4f + height + hypot(hypot(camera.x, camera.y), camera.z)
        val projection = FloatArray(16)
        Matrix.perspectiveM(projection, 0, Camera.FIELD, aspect, camera.distance / 50, far)
        val view = FloatArray(16)
        val (bx, by, bz) = camera.back
        val (ux, uy, uz) = camera.up
        val d = camera.distance
        Matrix.setLookAtM(view, 0, camera.x + d * bx, camera.y + d * by, camera.z + d * bz, camera.x, camera.y, camera.z, ux, uy, uz)
        val all = FloatArray(16)
        Matrix.multiplyMM(all, 0, projection, 0, view, 0)
        GLES20.glUniformMatrix4fv(GLES20.glGetUniformLocation(program, "camera"), 1, false, all, 0)
        // From above the left shoulder, so that no side is ever black
        val light = FloatArray(3) { camera.back[it] * 0.75f + camera.up[it] * 0.5f - camera.right[it] * 0.43f }
        GLES20.glUniform3fv(GLES20.glGetUniformLocation(program, "light"), 1, light, 0)

        val point = GLES20.glGetAttribLocation(program, "point")
        val normal = GLES20.glGetAttribLocation(program, "normal")
        GLES20.glEnableVertexAttribArray(point)
        GLES20.glEnableVertexAttribArray(normal)
        stack.forEachIndexed { i, layer ->
            val points = mesh.layers[i].capacity() / STRIDE
            if (!layer.visible || points == 0) return@forEachIndexed
            GLES20.glBindBuffer(GLES20.GL_ARRAY_BUFFER, buffers[i])
            GLES20.glVertexAttribPointer(point, 3, GLES20.GL_FLOAT, false, STRIDE, 0)
            GLES20.glVertexAttribPointer(normal, 3, GLES20.GL_FLOAT, false, STRIDE, 12)
            GLES20.glUniform3f(GLES20.glGetUniformLocation(program, "place"), scale, (layer.base - middle) * zoomZ * scale, layer.height * zoomZ * scale)
            GLES20.glUniform3f(
                GLES20.glGetUniformLocation(program, "color"),
                (layer.color shr 16 and 255) / 255f, (layer.color shr 8 and 255) / 255f, (layer.color and 255) / 255f,
            )
            GLES20.glDrawArrays(GLES20.GL_TRIANGLES, 0, points)
        }
    }

    companion object {
        /** Bytes of each point. */
        const val STRIDE = 24
        private const val VERTEX = """
            uniform mat4 camera;
            uniform vec3 place; // scale of the drawing, base and thickness of the layer
            attribute vec3 point;
            attribute vec3 normal;
            varying vec3 side;
            void main() {
                side = normal;
                gl_Position = camera * vec4(point.xy * place.x, place.y + point.z * place.z, 1.0);
            }"""
        private const val FRAGMENT = """
            precision mediump float;
            uniform vec3 color;
            uniform vec3 light;
            varying vec3 side;
            void main() {
                float bright = 0.3 + 0.7 * max(dot(normalize(side), light), 0.0);
                gl_FragColor = vec4(color * bright, 1.0);
            }"""
    }
}

/** One finger turns the drawing, two move and zoom it. */
@SuppressLint("ViewConstructor")
private class Mesh3dView(context: Context) : GLSurfaceView(context) {
    val renderer = Mesh3dRenderer()
    private var fingers = 0
    private var x = 0f
    private var y = 0f
    private var spread = 0f

    init {
        setEGLContextClientVersion(2)
        setEGLConfigChooser(8, 8, 8, 0, 24, 0)
        setRenderer(renderer)
        renderMode = RENDERMODE_WHEN_DIRTY
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(event: MotionEvent): Boolean {
        val lifted = if (event.actionMasked == MotionEvent.ACTION_POINTER_UP) event.actionIndex else -1
        val down = (0 until event.pointerCount).filter { it != lifted }
        val cx = down.map { event.getX(it) }.average().toFloat()
        val cy = down.map { event.getY(it) }.average().toFloat()
        val size = if (down.size < 2) 0f else hypot(event.getX(down[0]) - event.getX(down[1]), event.getY(down[0]) - event.getY(down[1]))
        // When a finger comes or goes, the center jumps
        if (event.actionMasked == MotionEvent.ACTION_MOVE && down.size == fingers) {
            val dx = (cx - x) / height
            val dy = (cy - y) / height
            renderer.camera = if (fingers == 1) {
                renderer.camera.turned(dx * 200, dy * 200)
            } else {
                renderer.camera.moved(dx, dy).zoomed(if (spread > 0 && size > 0) size / spread else 1f)
            }
            requestRender()
        }
        fingers = down.size
        x = cx
        y = cy
        spread = size
        return true
    }
}

/** Takes the place of the editor. */
@Composable
fun View3dScreen(model: EditorModel, close: () -> Unit) {
    var mesh by remember { mutableStateOf<Mesh?>(null) }
    var stack by remember { mutableStateOf<List<StackLayer>>(emptyList()) }
    var visibleOnly by remember { mutableStateOf(false) }
    var zoomZ by remember { mutableFloatStateOf(0f) } // 0 until the first mesh
    var maxZoomZ by remember { mutableFloatStateOf(10f) }
    var editing by remember { mutableStateOf<StackLayer?>(null) }
    var exporting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var view by remember { mutableStateOf<Mesh3dView?>(null) }
    BackHandler(onBack = close)
    LaunchedEffect(visibleOnly) {
        try {
            error = null
            val hidden = stack.filter { !it.visible }.map { it.name }.toSet()
            val (layers, next) = model.mesh(visibleOnly)
            stack = layers.map { it.copy(visible = it.name !in hidden) }
            mesh = next
            if (zoomZ == 0f) {
                zoomZ = suggestedZoomZ(maxOf(next.width, next.depth), layers.maxOf { it.top } - layers.minOf { it.base })
                maxZoomZ = 10 * zoomZ
            }
        } catch (e: IllegalArgumentException) {
            mesh = null
            error = e.message
        }
    }
    suspend fun take(): Pair<Bitmap, Float> {
        val view = checkNotNull(view)
        val picture = CompletableDeferred<Bitmap>()
        view.renderer.capture = { picture.complete(it) }
        view.requestRender()
        return picture.await().also { view.requestRender() } to 1f
    }
    fun look(yaw: Float, pitch: Float) = view?.run {
        renderer.camera = Camera(yaw, pitch)
        requestRender()
    }

    BoxWithConstraints(Modifier.fillMaxSize()) {
        val wide = maxWidth >= 700.dp
        Row(Modifier.fillMaxSize()) {
            Box(Modifier.weight(1f).fillMaxHeight()) {
                // Clipped, or the hole for the 3D surface would take the background of the whole screen with it
                AndroidView({ context -> Mesh3dView(context).also { view = it } }, Modifier.fillMaxSize().clipToBounds(), onRelease = { it.onPause() })
                if (mesh == null && error == null) Text(stringResource(R.string.loading), Modifier.align(Alignment.Center), color = Color.Gray)
                ErrorText(error ?: model.error, Modifier.align(Alignment.BottomCenter))
            }
            VerticalDivider()
            Column(Modifier.width(if (wide) 260.dp else 170.dp).fillMaxHeight().background(MaterialTheme.colorScheme.surface)) {
                Row(Modifier.fillMaxWidth().padding(start = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(stringResource(R.string.view_3d), Modifier.weight(1f), fontWeight = FontWeight.Bold)
                    TextButton(close) { Text(stringResource(R.string.close)) }
                }
                Row {
                    TextButton({ look(-60f, 35f) }) { Text("3D") }
                    TextButton({ look(-90f, 90f) }) { Text(stringResource(R.string.view_top)) }
                    TextButton({ look(-90f, 0f) }) { Text(stringResource(R.string.view_side)) }
                }
                SavePicture(model, "3d", mesh != null, stack, zoomZ, ::take)
                TextButton({ exporting = true }, enabled = mesh != null && stack.any { it.visible }) { Text(stringResource(R.string.stl_open)) }
                Column(Modifier.padding(horizontal = 12.dp)) {
                    ZoomZ(zoomZ, maxZoomZ) { zoomZ = it }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(stringResource(R.string.visible_area_only), Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
                        Switch(visibleOnly, { visibleOnly = it })
                    }
                }
                HorizontalDivider()
                LayerHeights(stack, Modifier.weight(1f), { editing = it }) { name, on ->
                    stack = stack.map { if (it.name == name) it.copy(visible = on) else it }
                }
                Text(stringResource(R.string.view_3d_hint), Modifier.padding(12.dp), style = MaterialTheme.typography.bodySmall)
            }
        }
    }
    editing?.let { layer -> HeightDialog(model, layer, { editing = null }) { layers -> stack = stack.withHeights(layers) } }

    mesh?.takeIf { exporting }?.let { StlDialog(model, it, stack.filter { layer -> layer.visible }, visibleOnly) { exporting = false } }

    LaunchedEffect(view, mesh) {
        val shown = mesh
        view?.run { queueEvent { renderer.show(shown) }; requestRender() }
    }
    LaunchedEffect(view, stack, zoomZ) {
        view?.run {
            renderer.stack = stack
            renderer.zoomZ = zoomZ.coerceAtLeast(1f)
            requestRender()
        }
    }
}

fun micron(value: Float) = "%.4f".format(java.util.Locale.ROOT, value).trimEnd('0').trimEnd('.')

/** From the top to the bottom, as they are seen. */
@Composable
fun LayerHeights(stack: List<StackLayer>, modifier: Modifier, edit: (StackLayer) -> Unit, show: (String, Boolean) -> Unit) {
    LazyColumn(modifier) {
        items(stack.sortedByDescending { it.top }, { it.name }) { layer ->
            Row(
                Modifier.fillMaxWidth().clickable { edit(layer) }.padding(start = 12.dp, end = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(Modifier.size(18.dp).background(Color(layer.color or 0xFF000000.toInt())))
                Column(Modifier.weight(1f).padding(8.dp)) {
                    Text(layer.name, style = MaterialTheme.typography.bodyMedium)
                    Text("${micron(layer.base)} → ${micron(layer.top)} µm", style = MaterialTheme.typography.bodySmall)
                }
                Switch(layer.visible, { show(layer.name, it) })
            }
            HorizontalDivider()
        }
    }
}

@Composable
fun HeightDialog(model: EditorModel, layer: StackLayer, close: () -> Unit, done: (List<StackLayer>) -> Unit) {
    var base by remember { mutableStateOf(micron(layer.base)) }
    var height by remember { mutableStateOf(micron(layer.height)) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    @Composable
    fun field(title: Int, value: String, change: (String) -> Unit) =
        ParameterField(Param("", stringResource(title), ParamType.DOUBLE, "µm", false, value, emptyList()), value, change)
    AlertDialog(
        onDismissRequest = close,
        title = { Text(layer.name, style = MaterialTheme.typography.titleMedium) },
        text = {
            Column {
                ErrorText(error)
                field(R.string.layer_base, base) { base = it }
                field(R.string.layer_height, height) { height = it }
            }
        },
        confirmButton = {
            TextButton({
                scope.launch {
                    try {
                        done(model.setHeight(layer.name, base, height))
                        close()
                    } catch (e: IllegalArgumentException) {
                        error = e.message
                    }
                }
            }) { Text(stringResource(R.string.ok)) }
        },
        dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } },
    )
}

/** The number typed by the user, or null if it is not positive. */
fun positive(text: String): Double? = text.trim().replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() && it > 0 }

/** Largest width, depth and height in mm (less if the layers of the edge are hidden), or null if a value is not valid. */
fun stlSize(mesh: Mesh, stack: List<StackLayer>, scale: String, zoomZ: String): List<Double>? {
    val mm = positive(scale) ?: return null
    val zoom = positive(zoomZ) ?: return null
    return listOf(mesh.width * mm, mesh.depth * mm, (stack.maxOf { it.top } - stack.minOf { it.base }) * mm * zoom)
}

@Composable
private fun StlDialog(model: EditorModel, mesh: Mesh, stack: List<StackLayer>, visibleOnly: Boolean, close: () -> Unit) {
    var scale by rememberSaveable { mutableStateOf("1") }
    var zoomZ by rememberSaveable { mutableStateOf("1") }
    val done = stringResource(R.string.saved)
    val size = stlSize(mesh, stack, scale, zoomZ)
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("model/stl")) { uri ->
        if (uri != null) model.saveStl(uri, stack.map { it.name }, scale, zoomZ, visibleOnly, done)
        close()
    }
    @Composable
    fun field(title: Int, unit: String, value: String, change: (String) -> Unit) =
        ParameterField(Param("", stringResource(title), ParamType.DOUBLE, unit, false, value, emptyList()), value, change)
    AlertDialog(
        onDismissRequest = close,
        title = { Text(stringResource(R.string.stl_title), style = MaterialTheme.typography.titleMedium) },
        text = {
            Column {
                field(R.string.stl_scale, "mm", scale) { scale = it }
                field(R.string.stl_heights, "", zoomZ) { zoomZ = it }
                Text(
                    size?.let { (x, y, z) -> stringResource(R.string.stl_size, millimeters(x), millimeters(y), millimeters(z)) }
                        ?: stringResource(R.string.stl_invalid),
                    Modifier.padding(vertical = 8.dp),
                )
                Text(stringResource(R.string.stl_hint), style = MaterialTheme.typography.bodySmall)
            }
        },
        confirmButton = {
            TextButton({ save.launch(model.fileName.substringBeforeLast('.') + ".stl") }, enabled = size != null) {
                Text(stringResource(R.string.stl_save))
            }
        },
        dismissButton = { TextButton(close) { Text(stringResource(R.string.cancel)) } },
    )
}

/** With 4 digits, never in the notation with exponent. */
fun millimeters(value: Double): String =
    java.math.BigDecimal(value).round(java.math.MathContext(4)).stripTrailingZeros().toPlainString()
