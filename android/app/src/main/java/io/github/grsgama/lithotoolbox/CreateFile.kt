package io.github.grsgama.lithotoolbox

import android.content.Context
import android.content.Intent
import android.webkit.MimeTypeMap
import androidx.activity.result.contract.ActivityResultContracts

const val UNKNOWN_TYPE = "application/octet-stream"

/**
 * Asks where to save a file with the suggested name. If the type is not the one that this Android has
 * for the extension, a repeated name becomes "a.stl (1)" instead of "a (1).stl".
 */
class CreateFile : ActivityResultContracts.CreateDocument(UNKNOWN_TYPE) {
    override fun createIntent(context: Context, input: String): Intent {
        val type = MimeTypeMap.getSingleton().getMimeTypeFromExtension(input.substringAfterLast('.').lowercase())
        return super.createIntent(context, input).setType(type ?: UNKNOWN_TYPE)
    }
}
