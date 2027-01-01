package io.github.grsgama.lithotoolbox

import android.os.Bundle
import android.view.MotionEvent
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.graphics.Color

class MainActivity : ComponentActivity() {
    private val model: EditorModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val colors = if (isSystemInDarkTheme()) {
                darkColorScheme(primary = Color(0xFF9CCAFF), primaryContainer = Color(0xFF1F4A70))
            } else {
                lightColorScheme(primary = Color(0xFF16527F), primaryContainer = Color(0xFFC9E2FF))
            }
            MaterialTheme(colorScheme = colors) {
                Surface { EditorScreen(model) }
            }
            LaunchedEffect(model.message) {
                model.message?.let {
                    Toast.makeText(this@MainActivity, it, Toast.LENGTH_SHORT).show()
                    model.message = null
                }
            }
        }
    }

    override fun dispatchTouchEvent(event: MotionEvent): Boolean {
        val action = when (event.actionMasked) {
            SPEN_DOWN -> MotionEvent.ACTION_DOWN
            SPEN_UP -> MotionEvent.ACTION_UP
            SPEN_MOVE -> MotionEvent.ACTION_MOVE
            SPEN_CANCEL -> MotionEvent.ACTION_CANCEL
            else -> return super.dispatchTouchEvent(event)
        }
        val fixed = withButton(event, action)
        try {
            return super.dispatchTouchEvent(fixed)
        } finally {
            fixed.recycle()
        }
    }

    private fun withButton(event: MotionEvent, action: Int): MotionEvent {
        val n = event.pointerCount
        val properties = Array(n) { i -> MotionEvent.PointerProperties().also { event.getPointerProperties(i, it) } }
        val places = Array(n) { i -> MotionEvent.PointerCoords().also { event.getPointerCoords(i, it) } }
        return MotionEvent.obtain(
            event.downTime, event.eventTime, action, n, properties, places, event.metaState,
            event.buttonState or MotionEvent.BUTTON_STYLUS_PRIMARY, event.xPrecision, event.yPrecision,
            event.deviceId, event.edgeFlags, event.source, event.flags,
        )
    }

    override fun onStop() {
        super.onStop()
        model.onBackground()
    }

    /** Samsung has its own actions when the button of the S Pen is pressed. They are also in SPenSupport.java of Chromium. */
    private companion object {
        const val SPEN_DOWN = 211
        const val SPEN_UP = 212
        const val SPEN_MOVE = 213
        const val SPEN_CANCEL = 214
    }
}
