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
        val action = usualAction(event.actionMasked)
        // PointerButtons of Compose does not tell this button from the tip of other pens
        model.penButton = action != event.actionMasked || event.buttonState and PEN_BUTTONS != 0
        if (action == event.actionMasked) return super.dispatchTouchEvent(event)
        val usual = MotionEvent.obtain(event)
        usual.action = action
        try {
            return super.dispatchTouchEvent(usual)
        } finally {
            usual.recycle()
        }
    }

    override fun onStop() {
        super.onStop()
        model.onBackground()
    }
}

private const val PEN_BUTTONS = MotionEvent.BUTTON_STYLUS_PRIMARY or MotionEvent.BUTTON_STYLUS_SECONDARY or MotionEvent.BUTTON_SECONDARY

/** Samsung has its own actions when the button of the S Pen is pressed. They are also in SPenSupport.java of Chromium. */
fun usualAction(action: Int): Int = when (action) {
    211 -> MotionEvent.ACTION_DOWN
    212 -> MotionEvent.ACTION_UP
    213 -> MotionEvent.ACTION_MOVE
    214 -> MotionEvent.ACTION_CANCEL
    else -> action
}
