package io.github.grsgama.lithotoolbox

import android.content.Context
import com.chaquo.python.PyException
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

/** Calls android/python/documents.py, and through it the editor of the layout being shown. Slow: never use it on the main thread. */
class Bridge(context: Context) {
    private val library: PyObject
    private val editor: PyObject

    init {
        if (!Python.isStarted()) Python.start(AndroidPlatform(context))
        library = Python.getInstance().getModule("app_bridge")
        editor = Python.getInstance().getModule("documents").callAttr("Documents")
    }

    fun catalog(): String = catching { library.callAttr("catalog") }.toString()

    fun parameters(cell: PCell): String = catching { library.callAttr("parameters", cell.library, cell.name) }.toString()

    /** The result is null when the Python function returns None. */
    fun run(function: String, vararg args: Any): PyObject? = catching { editor.callAttr(function, *args) }

    fun text(function: String, vararg args: Any): String = run(function, *args).toString()

    fun bytes(function: String, vararg args: Any): ByteArray =
        checkNotNull(run(function, *args)) { "$function returned nothing" }.toJava(ByteArray::class.java)

    private fun <T> catching(block: () -> T): T =
        try {
            block()
        } catch (e: PyException) {
            // "ValueError: message" -> "message"
            val message = e.message?.substringAfter(": ") ?: e.toString()
            throw IllegalArgumentException(editor.callAttr("translate", message).toString(), e)
        }
}
