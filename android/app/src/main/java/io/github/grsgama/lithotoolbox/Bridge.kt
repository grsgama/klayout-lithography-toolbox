package io.github.grsgama.lithotoolbox

import android.content.Context
import com.chaquo.python.PyException
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.io.File
import org.json.JSONArray
import org.json.JSONObject

/** Calls android/python/app_bridge.py. Slow: never use it on the main thread. */
class Bridge(context: Context) {
    private val module: PyObject

    init {
        if (!Python.isStarted()) Python.start(AndroidPlatform(context))
        module = Python.getInstance().getModule("app_bridge")
    }

    fun catalog(): List<PCell> =
        JSONArray(call("catalog").toString()).objects().map { PCell(it.getString("library"), it.getString("name")) }

    fun parameters(cell: PCell): List<Param> =
        JSONArray(call("parameters", cell.library, cell.name).toString()).objects().map { p ->
            val choices = p.getJSONArray("choices")
            Param(
                name = p.getString("name"),
                description = p.getString("description"),
                type = ParamType.valueOf(p.getString("type").uppercase()),
                unit = p.getString("unit"),
                readonly = p.getBoolean("readonly"),
                default = p.get("default").toString(),
                choices = (0 until choices.length()).map {
                    val choice = choices.getJSONArray(it)
                    choice.getString(0) to choice.get(1).toString()
                },
            )
        }

    fun render(cell: PCell, values: Map<String, String>): Drawing {
        val result = call("render", cell.library, cell.name, JSONObject(values).toString()).asList()
        val header = JSONObject(result[0].toString())
        val errors = header.getJSONArray("errors")
        val box = header.optJSONArray("bbox")
        return Drawing(
            dbu = header.getDouble("dbu"),
            errors = (0 until errors.length()).map { errors.getString(it) },
            layers = header.getJSONArray("layers").objects().map {
                LayerInfo(it.getInt("layer"), it.getInt("datatype"), it.getInt("polygons"), it.getInt("start"), it.getInt("count"))
            },
            box = box?.let { Box(it.getDouble(0), it.getDouble(1), it.getDouble(2), it.getDouble(3)) },
            data = decodeInts(result[1].toJava(ByteArray::class.java)),
        )
    }

    fun export(cell: PCell, values: Map<String, String>, file: File) {
        run("export", cell.library, cell.name, JSONObject(values).toString(), file.path)
    }

    private fun call(function: String, vararg args: Any): PyObject =
        checkNotNull(run(function, *args)) { "$function returned nothing" }

    /** The result is null when the Python function returns None. */
    private fun run(function: String, vararg args: Any): PyObject? =
        try {
            module.callAttr(function, *args)
        } catch (e: PyException) {
            // "ValueError: message" -> "message"
            throw IllegalArgumentException(e.message?.substringAfter(": ") ?: e.toString(), e)
        }
}

private fun JSONArray.objects(): List<JSONObject> = (0 until length()).map { getJSONObject(it) }
