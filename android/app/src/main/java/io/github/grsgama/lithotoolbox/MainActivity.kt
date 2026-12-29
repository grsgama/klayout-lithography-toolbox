package io.github.grsgama.lithotoolbox

import android.os.Bundle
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

    override fun onStop() {
        super.onStop()
        model.onBackground()
    }
}
