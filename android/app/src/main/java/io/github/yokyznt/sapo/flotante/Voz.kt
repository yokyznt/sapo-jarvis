package io.github.yokyznt.sapo.flotante

import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.PlaybackParams
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.util.Log
import io.github.yokyznt.sapo.Llave
import io.github.yokyznt.sapo.core.Boca
import io.github.yokyznt.sapo.core.Hilo
import io.github.yokyznt.sapo.core.Oido
import io.github.yokyznt.sapo.core.Pausas
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.cancel
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import java.util.Locale

class Voz(ctx: Context) : Boca {
    private val app = ctx.applicationContext
    private val mano = Handler(Looper.getMainLooper())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val audio = app.getSystemService(AudioManager::class.java)
    private val rasgos = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_ASSISTANT)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()
    private val foco = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK).setAudioAttributes(rasgos).build()
    private var tibia: Vivo? = null
    private var hilo: Toca? = null
    private var tts: TextToSpeech? = null
    private var ttsLista = false
    private var alAbrir: (() -> Unit)? = null

    override val hablando get() = hilo != null

    override fun decir(texto: String, fin: () -> Unit) {
        val h = abrir(fin)
        h.mas(texto)
        h.cerrar()
    }

    override fun abrir(fin: () -> Unit): Hilo {
        callar()
        return Toca(fin).also { hilo = it }
    }

    override fun calentar() {
        scope.launch { Llave.leer(app)?.let { calentar(it) } }
    }

    @Synchronized
    private fun calentar(key: String) {
        if (tibia?.sirve == true) return
        tibia?.cerrar()
        tibia = Vivo(key)
    }

    @Synchronized
    private fun tomar(key: String): Vivo {
        val v = tibia?.takeIf { it.sirve }
        tibia = null
        return v ?: Vivo(key)
    }

    override fun callar() {
        val h = hilo
        hilo = null
        h?.parar()
        alAbrir = null
        tts?.stop()
    }

    fun cerrar() {
        callar()
        synchronized(this) {
            tibia?.cerrar()
            tibia = null
        }
        scope.cancel()
        tts?.shutdown()
        tts = null
        ttsLista = false
    }

    private inner class Toca(private val fin: () -> Unit) : Hilo {
        private val frases = Channel<String>(Channel.UNLIMITED)
        private val audios = Channel<Channel<ShortArray>>(3)
        private val trabajo = scope.launch {
            val key = Llave.leer(app)
            if (key == null) {
                val todo = StringBuilder()
                for (f in frases) todo.append(f).append(' ')
                mano.post { if (hilo === this@Toca) local(todo.toString().trim()) { acabar() } }
                return@launch
            }
            launch {
                for (f in frases) {
                    val sale = Channel<ShortArray>(Channel.UNLIMITED)
                    audios.send(sale)
                    launch { pedir(key, f, sale) }
                }
                audios.close()
            }
            try {
                tocar()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.i("Sapo", "sonido: ${e.javaClass.simpleName}")
                audios.cancel()
            }
            mano.post { acabar() }
        }

        override fun mas(texto: String) {
            limpiar(texto).ifBlank { null }?.let { frases.trySend(it) }
        }

        override fun cerrar() {
            frases.close()
        }

        fun parar() = trabajo.cancel()

        private fun acabar() {
            if (hilo !== this) return
            hilo = null
            fin()
        }

        private suspend fun pedir(key: String, frase: String, sale: Channel<ShortArray>) {
            var hubo = false
            try {
                for (vuelta in 0..1) {
                    val v = tomar(key)
                    val paso = Channel<ShortArray>(Channel.UNLIMITED)
                    try {
                        kotlinx.coroutines.coroutineScope {
                            launch {
                                for (a in paso) {
                                    hubo = true
                                    sale.send(a)
                                }
                            }
                            try {
                                v.leer(frase, paso)
                            } finally {
                                paso.close()
                            }
                        }
                        return
                    } catch (e: TimeoutCancellationException) {
                        Log.i("Sapo", "la voz tardó")
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        Log.i("Sapo", "voz: ${e.javaClass.simpleName}")
                    } finally {
                        v.cerrar()
                    }
                    if (hubo) return
                }
            } finally {
                sale.close()
            }
        }

        private suspend fun tocar() {
            val forma = AudioFormat.Builder()
                .setSampleRate(Vivo.HERTZ)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .build()
            val minimo = AudioTrack.getMinBufferSize(Vivo.HERTZ, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
            var pista: AudioTrack? = null
            var puestos = 0
            try {
                for (sale in audios) {
                    val pausas = Pausas()
                    suspend fun poner(a: ShortArray) {
                        val t = pista ?: AudioTrack.Builder()
                            .setAudioAttributes(rasgos)
                            .setAudioFormat(forma)
                            .setTransferMode(AudioTrack.MODE_STREAM)
                            .setBufferSizeInBytes(maxOf(minimo * 4, 19_200))
                            .build()
                            .also {
                                pista = it
                                audio.requestAudioFocus(foco)
                                runCatching { it.playbackParams = PlaybackParams().setSpeed(RITMO).setPitch(1f) }
                                it.play()
                            }
                        var i = 0
                        while (i < a.size) {
                            currentCoroutineContext().ensureActive()
                            val n = t.write(a, i, minOf(2_400, a.size - i))
                            if (n <= 0) return
                            i += n
                            puestos += n
                        }
                    }
                    for (a in sale) poner(pausas.mas(a))
                    poner(pausas.resto())
                }
                pista?.let { t ->
                    t.stop()
                    var espera = 0
                    while (t.playbackHeadPosition < puestos && espera++ < 60) delay(25)
                }
            } finally {
                pista?.let { t ->
                    runCatching { t.pause() }
                    runCatching { t.flush() }
                    t.release()
                    audio.abandonAudioFocusRequest(foco)
                }
            }
        }
    }

    private fun local(texto: String, listo: () -> Unit) {
        if (texto.isBlank()) {
            listo()
            return
        }
        val habla = {
            tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String?) {}
                override fun onDone(id: String?) {
                    mano.post(listo)
                }

                @Deprecated("Deprecated in Java")
                override fun onError(id: String?) {
                    mano.post(listo)
                }
            })
            tts?.speak(texto, TextToSpeech.QUEUE_FLUSH, null, "sapo")
            Unit
        }
        if (ttsLista) {
            habla()
            return
        }
        alAbrir = habla
        if (tts != null) return
        tts = TextToSpeech(app) { estado ->
            val t = tts
            if (estado == TextToSpeech.SUCCESS && t != null) {
                val r = t.setLanguage(Locale.forLanguageTag("es-MX"))
                if (r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED) t.setLanguage(Locale.forLanguageTag("es"))
                ttsLista = true
                alAbrir?.invoke()
            } else listo()
            alAbrir = null
        }
    }

    private val simbolos = Regex("[\\p{So}\\p{Sk}\\p{Cs}\\x{FE0F}\\x{200D}\\x{1F000}-\\x{1FFFF}«»*_#]")

    private fun limpiar(t: String) = t.replace(simbolos, "").replace(Regex("\\s+"), " ").trim()

    companion object {
        private const val RITMO = 1.2f
    }
}

class Oreja(
    private val ctx: Context,
    private val parcial: (String) -> Unit,
    private val final: (String) -> Unit,
    private val fallo: (String) -> Unit
) : Oido {
    private var sr: SpeechRecognizer? = null
    private var sinRed = true
    override var escuchando = false
        private set

    override fun escuchar() = abrir(true)

    private fun abrir(offline: Boolean) {
        if (!SpeechRecognizer.isRecognitionAvailable(ctx)) {
            fallo("Tu cel no tiene reconocimiento de voz. Instala o activa la app de Google")
            return
        }
        sr?.destroy()
        val r = runCatching { SpeechRecognizer.createSpeechRecognizer(ctx) }.getOrNull()
        if (r == null) {
            fallo("No pude abrir el oído")
            return
        }
        sr = r
        r.setRecognitionListener(oyente)
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE, "es-MX")
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "es-MX")
            .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, offline)
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.packageName)
        sinRed = offline
        escuchando = true
        runCatching { r.startListening(i) }.onFailure {
            escuchando = false
            fallo("No pude escucharte")
        }
    }

    override fun parar() {
        escuchando = false
        runCatching { sr?.cancel() }
    }

    private val oyente = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {}
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) {}
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}

        override fun onPartialResults(partialResults: Bundle?) {
            if (escuchando) primero(partialResults)?.let(parcial)
        }

        override fun onResults(results: Bundle?) {
            if (!escuchando) return
            escuchando = false
            val t = primero(results)
            if (t.isNullOrBlank()) fallo("No te oí bien, tócame y repite") else final(t)
        }

        override fun onError(error: Int) {
            if (!escuchando) return
            escuchando = false
            if (sinRed && error in setOf(4, 11, 12, 13)) {
                abrir(false)
                return
            }
            fallo(mensaje(error))
        }
    }

    private fun primero(b: Bundle?): String? =
        b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim()?.ifBlank { null }

    private fun mensaje(e: Int) = when (e) {
        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "Sin internet no te entiendo"
        SpeechRecognizer.ERROR_AUDIO -> "No pude usar el micrófono"
        SpeechRecognizer.ERROR_SPEECH_TIMEOUT, SpeechRecognizer.ERROR_NO_MATCH -> "No te oí bien, tócame y repite"
        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "Estoy ocupado oyendo, espérame tantito"
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Me falta el permiso del micrófono"
        SpeechRecognizer.ERROR_CLIENT -> "Se me trabó el oído, tócame otra vez"
        12, 13 -> "Tu cel no entiende español de México todavía"
        else -> "No te entendí (error $e)"
    }
}
