package io.github.yokyznt.sapo

import io.github.yokyznt.sapo.core.Turno
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference

object Conversa {
    private val modelos = listOf("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemma-4-26b-a4b-it")
    private const val VENTAJA = 600L
    internal val red: OkHttpClient by lazy {
        OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS).readTimeout(20, TimeUnit.SECONDS).build()
    }

    suspend fun decir(key: String, sistema: String, turnos: List<Turno>, trozo: suspend (String) -> Unit): String = coroutineScope {
        val gana = AtomicReference<String?>(null)
        val fin = CompletableDeferred<String>()
        val caida = Channel<Unit>(Channel.CONFLATED)
        val vivos = AtomicInteger(modelos.size)
        for (m in modelos) {
            launch {
                val junto = StringBuilder()
                val error = try {
                    fluir(key, m, sistema, turnos) {
                        if (!gana.compareAndSet(null, m) && gana.get() != m) throw CancellationException("ganó otro")
                        junto.append(it)
                        trozo(it)
                    }
                    if (junto.isEmpty()) IOException("Gemini no contestó") else null
                } catch (e: IOException) {
                    e
                }
                if (gana.get() == m) fin.complete(junto.toString())
                else {
                    caida.trySend(Unit)
                    if (vivos.decrementAndGet() == 0) fin.completeExceptionally(error ?: IOException("Gemini no contestó"))
                }
            }
            withTimeoutOrNull(VENTAJA) { caida.receive() }
            if (gana.get() != null) break
        }
        try {
            fin.await()
        } finally {
            coroutineContext.cancelChildren()
        }
    }

    private suspend fun fluir(key: String, modelo: String, sistema: String, turnos: List<Turno>, trozo: suspend (String) -> Unit) {
        for (pensar in 0..2) {
            val pide = Request.Builder()
                .url("https://generativelanguage.googleapis.com/v1beta/models/$modelo:streamGenerateContent?alt=sse")
                .header("x-goog-api-key", key)
                .post(cuerpo(sistema, turnos, pensar).toRequestBody("application/json; charset=utf-8".toMediaType()))
                .build()
            val r = runInterruptible(Dispatchers.IO) { red.newCall(pide).execute() }
            val sigue = r.use {
                if (r.code == 400 && pensar < 2) return@use true
                if (!r.isSuccessful) throw IOException("Gemini ${r.code}")
                val fuente = r.body?.source() ?: throw IOException("Gemini no contestó")
                while (true) {
                    val linea = runInterruptible(Dispatchers.IO) { fuente.readUtf8Line() } ?: break
                    if (linea.startsWith("data:")) texto(linea.drop(5)).takeIf { it.isNotEmpty() }?.let { trozo(it) }
                }
                false
            }
            if (!sigue) return
        }
    }

    private fun cuerpo(sistema: String, turnos: List<Turno>, pensar: Int) = buildJsonObject {
        putJsonObject("systemInstruction") { putJsonArray("parts") { addJsonObject { put("text", sistema) } } }
        putJsonArray("contents") {
            turnos.forEach { t ->
                addJsonObject {
                    put("role", if (t.mio) "user" else "model")
                    putJsonArray("parts") { addJsonObject { put("text", t.texto) } }
                }
            }
        }
        putJsonObject("generationConfig") {
            put("temperature", 0.8)
            put("maxOutputTokens", 400)
            when (pensar) {
                0 -> putJsonObject("thinkingConfig") { put("thinkingLevel", "minimal") }
                1 -> putJsonObject("thinkingConfig") { put("thinkingBudget", 0) }
            }
        }
    }.toString()

    private fun texto(dato: String): String = runCatching {
        Json.parseToJsonElement(dato).jsonObject["candidates"]?.jsonArray?.firstOrNull()?.jsonObject
            ?.get("content")?.jsonObject?.get("parts")?.jsonArray
            ?.filter { it.jsonObject["thought"]?.jsonPrimitive?.contentOrNull != "true" }
            ?.joinToString("") { it.jsonObject["text"]?.jsonPrimitive?.contentOrNull.orEmpty() }
    }.getOrNull().orEmpty()
}
