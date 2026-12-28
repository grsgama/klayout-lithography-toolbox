package io.github.grsgama.lithotoolbox

import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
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
    private val model: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val colors = if (isSystemInDarkTheme()) {
                darkColorScheme(primary = Color(0xFF9CCAFF))
            } else {
                lightColorScheme(primary = Color(0xFF16527F))
            }
            MaterialTheme(colorScheme = colors) {
                Surface {
                    BackHandler(enabled = model.cell != null) { model.close() }
                    if (model.cell == null) CatalogScreen(model) else PCellScreen(model)
                }
            }
            LaunchedEffect(model.message) {
                model.message?.let {
                    Toast.makeText(this@MainActivity, it, Toast.LENGTH_SHORT).show()
                    model.message = null
                }
            }
        }
    }
}
