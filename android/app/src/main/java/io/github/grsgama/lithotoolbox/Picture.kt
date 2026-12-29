package io.github.grsgama.lithotoolbox

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.TextButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import kotlinx.coroutines.launch

/** Where each of the [widths] goes when they fill rows of [width], and the number of rows. */
fun rows(widths: List<Float>, width: Float): Pair<List<Pair<Float, Int>>, Int> {
    var x = 0f
    var row = 0
    val places = widths.map {
        if (x > 0 && x + it > width) {
            x = 0f
            row++
        }
        (x to row).also { _ -> x += it }
    }
    return places to if (places.isEmpty()) 0 else row + 1
}

/** The picture, and below it the heights of the visible layers: without them, a picture with enlarged heights would mislead. */
fun withLegend(picture: Bitmap, stack: List<StackLayer>, note: String, sp: Float): Bitmap {
    val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 13 * sp }
    val square = 12 * sp
    val gap = 8 * sp
    val line = 22 * sp
    val entries = stack.filter { it.visible }.sortedByDescending { it.top }
        .map { it.color to "${it.name}: ${micron(it.base)} → ${micron(it.top)} µm" } + (null to note)
    val widths = entries.map { (color, text) -> paint.measureText(text) + 3 * gap + if (color == null) 0f else square }
    val (places, count) = rows(widths, picture.width - 2 * gap)
    val result = Bitmap.createBitmap(picture.width, picture.height + (count * line + 2 * gap).toInt(), Bitmap.Config.ARGB_8888)
    val canvas = Canvas(result)
    canvas.drawColor(Color.WHITE)
    canvas.drawBitmap(picture, 0f, 0f, null)
    entries.zip(places) { (color, text), (left, row) ->
        var x = gap + left
        val bottom = picture.height + gap + row * line + square
        if (color != null) {
            paint.color = color or Color.BLACK
            canvas.drawRect(x, bottom - square, x + square, bottom, paint)
            x += square + gap / 2
        }
        paint.color = Color.BLACK
        canvas.drawText(text, x, bottom - sp, paint)
    }
    return result
}

/** Takes the picture and asks where to save it. [take] also says how many pixels it has for each one of the screen. */
@Composable
fun SavePicture(model: EditorModel, suffix: String, enabled: Boolean, stack: List<StackLayer>, zoomZ: Float, take: suspend () -> Pair<Bitmap, Float>) {
    val scope = rememberCoroutineScope()
    val density = LocalDensity.current
    val done = stringResource(R.string.saved)
    val note = stringResource(R.string.zoom_z, zoomText(zoomZ))
    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("image/png")) { uri ->
        if (uri == null) model.picture = null else model.savePicture(uri, done)
    }
    TextButton(
        {
            scope.launch {
                val (picture, more) = take()
                model.picture = withLegend(picture, stack, note, density.density * density.fontScale * more)
                save.launch(model.fileName.substringBeforeLast('.') + "-$suffix.png")
            }
        },
        enabled = enabled,
    ) { Text(stringResource(R.string.save_picture)) }
}
