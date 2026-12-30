package io.github.yokyznt.sapo

import android.content.Context
import io.github.yokyznt.sapo.core.ChatLine
import io.github.yokyznt.sapo.core.Examples
import io.github.yokyznt.sapo.core.Learner
import io.github.yokyznt.sapo.core.StyleProfile
import io.github.yokyznt.sapo.core.Pair as ParCore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.File

@Serializable
data class Mensaje(val autor: String, val texto: String, val hora: Long, val mio: Boolean)

@Serializable
data class Conversacion(
    val contacto: String,
    val app: String,
    val mensajes: List<Mensaje> = emptyList(),
    val ultima: Long = 0,
    val grupo: Boolean = false
)

@Serializable
data class ParGuardado(val them: String, val me: String, val contact: String)

@Serializable
data class EstiloGuardado(
    val avgWords: Double = 0.0,
    val emojiRate: Double = 0.0,
    val topEmojis: List<String> = emptyList(),
    val lowercaseRate: Double = 0.0,
    val laugh: String? = null,
    val fillers: List<String> = emptyList(),
    val endsWithPunct: Double = 0.0,
    val samples: Int = 0
) {
    fun perfil() = StyleProfile(avgWords, emojiRate, topEmojis, lowercaseRate, laugh, fillers, endsWithPunct, samples)

    companion object {
        fun de(p: StyleProfile) = EstiloGuardado(
            p.avgWords, p.emojiRate, p.topEmojis, p.lowercaseRate, p.laugh, p.fillers, p.endsWithPunct, p.samples
        )
    }
}

@Serializable
data class Importado(
    val yo: String? = null,
    val chats: Int = 0,
    val mensajes: Int = 0,
    val mios: Int = 0,
    val pares: Int = 0,
    val descripcion: String = ""
)

@Serializable
data class Auto(
    val activo: Boolean = false,
    val pausado: Boolean = false,
    val manual: Boolean = false,
    val dnd: Boolean = true,
    val pantalla: Boolean = false,
    val minutosPantalla: Int = 10,
    val horario: Boolean = false,
    val desde: Int = 22 * 60,
    val hasta: Int = 7 * 60,
    val separacion: Int = 10,
    val porContacto: Int = 3,
    val global: Int = 12,
    val pcJuego: Boolean = false
) {
    val corriendo get() = activo && !pausado

    fun rangos(): List<IntRange> = when {
        !horario || desde == hasta -> emptyList()
        desde < hasta -> listOf(desde until hasta)
        hasta == 0 -> listOf(desde..1439)
        else -> listOf(desde..1439, 0 until hasta)
    }
}

@Serializable
data class Respondido(
    val contacto: String,
    val entrante: String,
    val respuesta: String,
    val hora: Long,
    val razon: String
)

@Serializable
data class PcVinculada(val nombre: String, val host: String, val puerto: Int)

@Serializable
data class Ajustes(
    val modelo: String = Gemini.PREDETERMINADO,
    val lista: Set<String> = emptySet(),
    val yoManual: String? = null,
    val auto: Auto = Auto(),
    val aprender: Boolean = true,
    val pc: PcVinculada? = null,
    val enlace: Boolean = true,
    val flotante: Boolean = false,
    val voz: Boolean = true,
    val tamano: Int = 1,
    val leer: Set<String> = emptySet()
)

object Store {
    private const val CONV = "conversaciones.json"
    private const val AJUSTES = "ajustes.json"
    private const val IMPORTADO = "importado.json"
    private const val PARES = "pares.json"
    private const val ESTILO = "estilo.json"
    private const val HISTORIAL = "historial.json"
    private const val APRENDIDO = "learner.json"
    private const val MAX_HISTORIAL = 300
    private const val MAX_MENSAJES = 40
    private const val MAX_CONV = 80

    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }
    private var dir: File? = null
    private val _cambios = MutableStateFlow(0)
    val cambios: StateFlow<Int> = _cambios

    @Volatile var conversaciones: Map<String, Conversacion> = emptyMap()
        private set
    @Volatile var ajustes = Ajustes()
        private set
    @Volatile var importado = Importado()
        private set
    @Volatile var pares: List<ParGuardado> = emptyList()
        private set
    @Volatile var estilo: EstiloGuardado? = null
        private set
    @Volatile var historial: List<Respondido> = emptyList()
        private set
    @Volatile var evento: String = "Recién despierto 🐸"
        private set
    private var ejemplos: Examples? = null
    private var learner = Learner()

    @Synchronized
    fun init(ctx: Context) {
        if (dir != null) return
        dir = ctx.applicationContext.filesDir
        conversaciones = leer<List<Conversacion>>(CONV)?.associateBy { it.contacto } ?: emptyMap()
        ajustes = (leer<Ajustes>(AJUSTES) ?: Ajustes()).let { if (it.modelo.startsWith("gemini-2.") || it.modelo.startsWith("gemini-1.")) it.copy(modelo = Gemini.PREDETERMINADO) else it }
        importado = leer<Importado>(IMPORTADO) ?: Importado()
        pares = leer<List<ParGuardado>>(PARES) ?: emptyList()
        estilo = leer<EstiloGuardado>(ESTILO)
        historial = leer<List<Respondido>>(HISTORIAL) ?: emptyList()
        learner = File(dir, APRENDIDO).takeIf { it.exists() }
            ?.let { f -> runCatching { Learner.fromJson(f.readText()) }.getOrNull() }
            ?: Learner()
    }

    private inline fun <reified T> leer(nombre: String): T? {
        val f = File(dir ?: return null, nombre)
        if (!f.exists()) return null
        return runCatching { json.decodeFromString<T>(f.readText()) }.getOrNull()
    }

    private inline fun <reified T> guardar(nombre: String, valor: T) = escribir(nombre, json.encodeToString(valor))

    private fun escribir(nombre: String, texto: String) {
        val d = dir ?: return
        val destino = File(d, nombre)
        val tmp = File(d, "$nombre.tmp")
        tmp.writeText(texto)
        if (!tmp.renameTo(destino)) {
            destino.writeText(tmp.readText())
            tmp.delete()
        }
    }

    fun avisar() = _cambios.update { it + 1 }

    @Synchronized
    fun agregar(contacto: String, app: String, m: Mensaje, grupo: Boolean = false) {
        val previa = conversaciones[contacto]
        val lista = ((previa?.mensajes ?: emptyList()) + m).takeLast(MAX_MENSAJES)
        val nueva = Conversacion(contacto, app, lista, maxOf(previa?.ultima ?: 0L, m.hora), grupo || previa?.grupo == true)
        conversaciones = (conversaciones + (contacto to nueva)).values
            .sortedByDescending { it.ultima }
            .take(MAX_CONV)
            .associateBy { it.contacto }
        guardar(CONV, conversaciones.values.toList())
        avisar()
    }

    fun ultimaHora(contacto: String): Long = conversaciones[contacto]?.mensajes?.maxOfOrNull { it.hora } ?: 0L

    fun activo(contacto: String) = contacto in ajustes.lista

    @Synchronized
    fun activar(contacto: String, on: Boolean) {
        ajustes = ajustes.copy(lista = if (on) ajustes.lista + contacto else ajustes.lista - contacto)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun leerDe(contacto: String, on: Boolean) {
        ajustes = ajustes.copy(leer = if (on) ajustes.leer + contacto else ajustes.leer - contacto)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun noLeer() {
        ajustes = ajustes.copy(leer = emptySet())
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerModelo(modelo: String) {
        ajustes = ajustes.copy(modelo = modelo.ifBlank { Gemini.PREDETERMINADO })
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerYo(yo: String?) {
        ajustes = ajustes.copy(yoManual = yo?.trim()?.ifEmpty { null })
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerAuto(cambio: (Auto) -> Auto) {
        ajustes = ajustes.copy(auto = cambio(ajustes.auto))
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun registrar(r: Respondido) {
        historial = (historial + r).takeLast(MAX_HISTORIAL)
        guardar(HISTORIAL, historial)
        avisar()
    }

    @Synchronized
    fun guardarImportacion(i: Importado, p: List<ParGuardado>, e: EstiloGuardado?) {
        importado = i
        pares = p
        estilo = e
        ejemplos = null
        guardar(IMPORTADO, i)
        guardar(PARES, p)
        val d = dir
        if (e != null) guardar(ESTILO, e) else if (d != null) File(d, ESTILO).delete()
        avisar()
    }

    fun anotar(texto: String) {
        evento = texto
        avisar()
    }

    @Synchronized
    fun ponerAprender(on: Boolean) {
        ajustes = ajustes.copy(aprender = on)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerPc(pc: PcVinculada?) {
        ajustes = ajustes.copy(pc = pc, enlace = if (pc == null) ajustes.enlace else true)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerEnlace(on: Boolean) {
        ajustes = ajustes.copy(enlace = on)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerFlotante(on: Boolean) {
        ajustes = ajustes.copy(flotante = on)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerVoz(on: Boolean) {
        ajustes = ajustes.copy(voz = on)
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun ponerTamano(t: Int) {
        ajustes = ajustes.copy(tamano = t.coerceIn(0, 2))
        guardar(AJUSTES, ajustes)
        avisar()
    }

    @Synchronized
    fun aprender(chat: String, texto: String, hora: Long, entrante: ChatLine?) {
        learner.addMine(chat, texto, hora, entrante)
        ejemplos = null
        escribir(APRENDIDO, learner.toJson())
        avisar()
    }

    @Synchronized
    fun aprendidos(): Int = learner.mine().size

    @Synchronized
    fun borrarAprendido() {
        learner = Learner()
        ejemplos = null
        dir?.let { File(it, APRENDIDO).delete() }
        avisar()
    }

    @Synchronized
    fun perfil(): StyleProfile = learner.profile(estilo?.perfil())

    @Synchronized
    fun ejemplos(): Examples =
        ejemplos ?: Examples(pares.map { ParCore(it.them, it.me, it.contact) } + learner.pairs()).also { ejemplos = it }
}
