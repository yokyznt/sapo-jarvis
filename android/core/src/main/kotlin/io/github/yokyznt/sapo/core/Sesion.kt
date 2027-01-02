package io.github.yokyznt.sapo.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.time.LocalDateTime
import kotlin.coroutines.ContinuationInterceptor
import kotlin.coroutines.EmptyCoroutineContext

data class Contacto(val nombre: String, val numero: String)

enum class Permiso { Microfono, Contactos, Llamar, Sms }

data class Sugerencia(val chat: String, val entrante: String, val texto: String?, val razon: String = "")

interface Oido {
    val escuchando: Boolean
    fun escuchar()
    fun parar()
}

interface Hilo {
    fun mas(texto: String)
    fun cerrar()
}

interface Boca {
    val hablando: Boolean
    fun decir(texto: String, fin: () -> Unit)
    fun abrir(fin: () -> Unit): Hilo
    fun calentar()
    fun callar()
}

interface Manos {
    suspend fun hacer(c: Command): String
    suspend fun platicar(texto: String, trozo: suspend (String) -> Unit): String
    suspend fun contacto(quien: String): Contacto?
    suspend fun redactar(quien: String, tema: String): String?
    suspend fun cambiar(quien: String, texto: String, cambio: String): String?
    fun llamar(k: Contacto): String
    fun sms(k: Contacto, texto: String): String
    fun whatsapp(k: Contacto, texto: String): String
    fun avisoSolo(c: Command.AutoReply): String?
    suspend fun sugerir(quien: String): Sugerencia
    suspend fun contestar(chat: String, texto: String): String
    fun olvidar()
}

interface Portero {
    fun tiene(p: Permiso): Boolean
    fun pedir(p: Permiso, razon: String): Boolean
}

class Sesion(
    private val scope: CoroutineScope,
    private val oido: Oido,
    private val boca: Boca,
    private val manos: Manos,
    private val portero: Portero,
    private val voz: () -> Boolean,
    private val hoy: () -> LocalDateTime = LocalDateTime::now
) {
    private class Asunto(val orden: Command, val k: Contacto, val texto: String, val cambiando: Boolean = false)

    private val turno = scope.coroutineContext[ContinuationInterceptor] ?: EmptyCoroutineContext
    private val _escena = MutableStateFlow(Escena())
    val escena: StateFlow<Escena> = _escena

    private var asunto: Asunto? = null
    private var pendiente: kotlin.Pair<Permiso, () -> Unit>? = null
    private var trabajo: Job? = null
    private var vence: Job? = null
    private var olvida: Job? = null
    private var hablada = true

    val ocupada get() = _escena.value.ocupada || asunto != null

    private fun pinta(cambio: Escena.() -> Escena) {
        _escena.value = _escena.value.cambio()
    }

    fun tocar() {
        if (oido.escuchando) {
            oido.parar()
            pinta { reposa() }
            return
        }
        boca.callar()
        if (asunto == null) trabajo?.cancel()
        hablada = true
        if (portero.tiene(Permiso.Microfono)) escuchar()
        else pedir(Permiso.Microfono, "Para oírte necesito el micrófono. Solo escucho cuando me tocas o cuando te pregunto algo.") { escuchar() }
    }

    fun escribir(texto: String) {
        if (texto.isBlank()) return
        oido.parar()
        boca.callar()
        hablada = false
        recibir(texto.trim())
    }

    fun parcial(texto: String) = pinta { oye(texto) }

    fun entendi(texto: String) {
        hablada = true
        recibir(texto.trim())
    }

    fun noOi(razon: String) {
        if (asunto != null) pinta { reposa() } else decir(razon)
    }

    fun elegir(o: Opcion) {
        val a = asunto ?: return
        oido.parar()
        boca.callar()
        when (o) {
            Opcion.Si -> hacerlo(a)
            Opcion.No -> dejarlo()
            Opcion.Cambiar -> {
                abrirAsunto(Asunto(a.orden, a.k, a.texto, true))
                preguntar(Pregunta("¿Qué le cambio?", a.k.nombre, a.texto, listOf(Opcion.No)), "¿Qué le cambio?")
            }
        }
    }

    fun callar() {
        soltar()
        pendiente = null
        trabajo?.cancel()
        oido.parar()
        boca.callar()
        pinta { calla() }
    }

    fun borrar() {
        callar()
        olvida?.cancel()
        manos.olvidar()
        _escena.value = Escena()
    }

    fun permisoListo(p: Permiso, ok: Boolean) {
        val (cual, luego) = pendiente ?: return
        if (cual != p) return
        pendiente = null
        if (ok) luego() else {
            soltar()
            decir("Sin ese permiso no puedo hacerlo.")
        }
    }

    private fun escuchar() {
        if (voz()) boca.calentar()
        pinta { escucha() }
        oido.escuchar()
    }

    private fun recibir(texto: String) {
        if (texto.isEmpty()) return
        recordar()
        trabajo?.cancel()
        val a = asunto
        pinta { dicho(texto) }
        val orden = runCatching { Intents.parse(texto, hoy()) }.getOrElse { Command.Chat(texto) }
        when {
            orden is Command.Hush -> callar()
            a == null -> procesar(orden)
            a.cambiando -> if (Dictamen.leer(texto) == Dictamen.No) dejarlo() else cambiar(a, texto)
            else -> when (val d = Dictamen.leer(texto)) {
                Dictamen.Si -> hacerlo(a)
                Dictamen.No -> dejarlo()
                is Dictamen.Cambio -> if (a.texto.isNotEmpty()) cambiar(a, d.texto) else {
                    soltar()
                    procesar(orden)
                }
            }
        }
    }

    private fun procesar(c: Command) {
        when {
            c is Command.Chat -> platicar(c.text)
            Intents.needsConfirm(c) -> conContacto(c)
            c is Command.Suggest -> sugerirle(c.who)
            c is Command.AutoReply && c.on && manos.avisoSolo(c) != null -> {
                val aviso = manos.avisoSolo(c).orEmpty()
                abrirAsunto(Asunto(c, Contacto(c.who, ""), ""))
                preguntar(Pregunta(aviso, c.who, "", listOf(Opcion.Si, Opcion.No)), aviso)
            }
            else -> {
                pinta { piensa(if (c is Command.Pc) "Le pregunto a tu PC" else "") }
                trabajar { decir(manos.hacer(c)) }
            }
        }
    }

    private fun trabajar(tarea: suspend () -> Unit) {
        trabajo?.cancel()
        trabajo = scope.launch {
            try {
                tarea()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                decir("Algo me salió mal. Inténtalo otra vez.")
            }
        }
    }

    private fun platicar(texto: String) {
        pinta { piensa() }
        trabajar {
            val hilo = if (suena()) boca.abrir { terminar() } else null
            val corta = Cortador()
            var hubo = false
            val todo = manos.platicar(texto) { t ->
                withContext(turno) {
                    hubo = true
                    pinta { trozo(t) }
                    corta.mas(t).forEach { hilo?.mas(it) }
                }
            }
            if (hubo) corta.resto()?.let { hilo?.mas(it) } else hilo?.mas(todo)
            pinta { cuenta(todo, hilo != null) }
            hilo?.cerrar()
            recordar()
        }
    }

    private fun conContacto(c: Command) {
        val quien = when (c) {
            is Command.Call -> c.who
            is Command.Sms -> c.who
            is Command.WhatsApp -> c.who
            is Command.Draft -> c.who
            else -> return
        }
        if (!portero.tiene(Permiso.Contactos)) {
            pedir(Permiso.Contactos, "Para encontrar a «$quien» necesito ver tus contactos. Solo busco el número; no salen de tu cel.") { conContacto(c) }
            return
        }
        pinta { piensa() }
        trabajar {
            val k = manos.contacto(quien)
            when {
                k == null -> decir("No encontré a «$quien» en tus contactos.")
                c is Command.Draft -> {
                    pinta { piensa("Se lo redacto") }
                    val texto = manos.redactar(k.nombre.substringBefore(" "), c.topic)
                    if (texto == null) decir("No pude redactarlo. Revisa tu internet y tu llave de Gemini.")
                    else confirmar(if (c.sms) Command.Sms(c.who, texto) else Command.WhatsApp(c.who, texto), k)
                }
                else -> confirmar(c, k)
            }
        }
    }

    private fun sugerirle(quien: String) {
        pinta { piensa("Veo qué te escribió") }
        trabajar {
            val s = manos.sugerir(quien)
            if (s.texto == null) decir(s.razon) else confirmar(Command.Reply(s.chat, s.texto), Contacto(s.chat, s.entrante))
        }
    }

    private fun escrito(c: Command) = when (c) {
        is Command.Reply -> c.text
        is Command.Sms -> c.text
        is Command.WhatsApp -> c.text
        else -> ""
    }

    private fun confirmar(c: Command, k: Contacto) {
        val texto = escrito(c)
        val nombre = k.nombre.substringBefore(" ")
        val pide = when (c) {
            is Command.Call -> "¿Le marco a $nombre?"
            is Command.Sms -> "¿Le mando este SMS a $nombre?"
            is Command.Reply -> "¿Contesto esto a ${c.chat}?"
            else -> "¿Le preparo este WhatsApp a $nombre?"
        }
        abrirAsunto(Asunto(c, k, texto))
        val opciones = if (texto.isEmpty()) listOf(Opcion.Si, Opcion.No) else Opcion.entries
        preguntar(Pregunta(pide, "${k.nombre} · ${k.numero}", texto, opciones), if (texto.isEmpty()) pide else "$pide $texto")
    }

    private fun preguntar(p: Pregunta, dicho: String) {
        val a = asunto
        val suena = suena()
        pinta { pregunta(p, suena) }
        if (!hablada) return
        val oir = {
            if (asunto === a && a != null) {
                if (portero.tiene(Permiso.Microfono)) escuchar() else pinta { reposa() }
            }
        }
        if (suena) boca.decir(dicho, oir) else oir()
    }

    private fun cambiar(a: Asunto, cambio: String) {
        pinta { piensa("Lo cambio") }
        trabajar {
            val texto = manos.cambiar(a.k.nombre.substringBefore(" "), a.texto, cambio)
            when (val c = a.orden) {
                is Command.Sms -> confirmar(c.copy(text = texto ?: a.texto), a.k)
                is Command.WhatsApp -> confirmar(c.copy(text = texto ?: a.texto), a.k)
                is Command.Reply -> confirmar(c.copy(text = texto ?: a.texto), a.k)
                else -> soltar()
            }
            if (texto == null) pinta { copy(pregunta = pregunta?.copy(texto = "No pude cambiarlo. ¿Lo mando así?")) }
        }
    }

    private fun hacerlo(a: Asunto) {
        val falta = when (a.orden) {
            is Command.Call -> Permiso.Llamar
            is Command.Sms -> Permiso.Sms
            else -> null
        }
        if (falta != null && !portero.tiene(falta)) {
            val para = if (falta == Permiso.Llamar) "marcarle a ${a.k.nombre}" else "mandarle el SMS a ${a.k.nombre}"
            pedir(falta, "Para $para necesito tu permiso. Solo hago lo que confirmas.") { hacerlo(a) }
            return
        }
        soltar()
        if (a.orden is Command.AutoReply || a.orden is Command.Reply) {
            pinta { piensa() }
            trabajar { decir(if (a.orden is Command.Reply) manos.contestar(a.orden.chat, a.orden.text) else manos.hacer(a.orden)) }
            return
        }
        decir(
            when (a.orden) {
                is Command.Call -> manos.llamar(a.k)
                is Command.Sms -> manos.sms(a.k, a.texto)
                else -> manos.whatsapp(a.k, a.texto)
            }
        )
    }

    private fun dejarlo() {
        soltar()
        decir("Va, no hago nada.")
    }

    private fun abrirAsunto(a: Asunto) {
        asunto = a
        vence?.cancel()
        vence = scope.launch {
            delay(VENCE)
            if (asunto === a) callar()
        }
    }

    private fun soltar() {
        asunto = null
        vence?.cancel()
        vence = null
    }

    private fun suena() = hablada && voz()

    private fun decir(texto: String) {
        if (texto.isBlank()) {
            pinta { calla() }
            return
        }
        val suena = suena()
        pinta { cuenta(texto, suena) }
        if (suena) boca.decir(texto) { terminar() }
        recordar()
    }

    private fun terminar() {
        if (_escena.value.animo == Animo.Hablando) pinta { reposa() }
    }

    private fun recordar() {
        olvida?.cancel()
        olvida = scope.launch {
            delay(OLVIDA)
            borrar()
        }
    }

    private fun pedir(p: Permiso, razon: String, luego: () -> Unit) {
        pendiente = p to luego
        pinta { reposa() }
        if (!portero.pedir(p, razon)) {
            pendiente = null
            soltar()
            decir("Abre la app del Sapo para darme el permiso.")
        }
    }

    companion object {
        const val VENCE = 90_000L
        const val OLVIDA = 15 * 60_000L
    }
}
