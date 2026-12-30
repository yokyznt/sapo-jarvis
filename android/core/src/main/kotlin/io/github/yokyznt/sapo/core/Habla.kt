package io.github.yokyznt.sapo.core

import java.text.Normalizer

private val marcas = Regex("\\p{M}+")
private val noLetra = Regex("[^a-z0-9ñ ]+")
private val huecos = Regex("\\s+")

internal fun llano(t: String): String =
    huecos.replace(noLetra.replace(marcas.replace(Normalizer.normalize(t.lowercase(), Normalizer.Form.NFD), ""), " "), " ").trim()

class Cortador(private val minimo: Int = 12) {
    private val junta = StringBuilder()

    fun mas(trozo: String): List<String> {
        junta.append(trozo)
        val listas = ArrayList<String>()
        var desde = 0
        var i = 0
        while (i < junta.length - 1) {
            if (junta[i] in ".!?…" && junta[i + 1].isWhitespace() && i + 1 - desde >= minimo) {
                listas += junta.substring(desde, i + 1).trim()
                desde = i + 1
            }
            i++
        }
        junta.delete(0, desde)
        return listas
    }

    fun resto(): String? = junta.toString().trim().ifEmpty { null }.also { junta.clear() }
}

class Pausas(private val paso: Int = 240, private val tope: Int = 16, private val nivel: Double = 0.012) {
    private var cola = ShortArray(0)
    private var callados = 0

    fun mas(audio: ShortArray): ShortArray {
        val todo = cola + audio
        val n = todo.size / paso
        val sale = ShortArray(n * paso)
        var k = 0
        for (f in 0 until n) {
            var suma = 0.0
            for (i in f * paso until (f + 1) * paso) suma += todo[i].toDouble() * todo[i]
            val fuerte = kotlin.math.sqrt(suma / paso) / 32768.0 > nivel
            callados = if (fuerte) 0 else callados + 1
            if (callados > tope) continue
            todo.copyInto(sale, k, f * paso, (f + 1) * paso)
            k += paso
        }
        cola = todo.copyOfRange(n * paso, todo.size)
        return sale.copyOf(k)
    }

    fun resto(): ShortArray = cola.also { cola = ShortArray(0) }
}

data class Turno(val mio: Boolean, val texto: String)

class Platica(private val tope: Int = 12, private val olvido: Long = 15 * 60_000L) {
    private val turnos = ArrayDeque<Turno>()
    private var ultima = 0L

    @Synchronized
    fun con(texto: String, ahora: Long): List<Turno> {
        if (ahora - ultima > olvido) turnos.clear()
        return turnos.toList() + Turno(true, texto)
    }

    @Synchronized
    fun guardar(dicho: String, respuesta: String, ahora: Long) {
        if (ahora - ultima > olvido) turnos.clear()
        turnos += Turno(true, dicho)
        turnos += Turno(false, respuesta)
        while (turnos.size > tope) turnos.removeFirst()
        ultima = ahora
    }

    @Synchronized
    fun olvidar() = turnos.clear()

    companion object {
        fun sistema(cuando: String) =
            "Eres el Sapo: un sapito verde que vive en el celular del usuario y es su compa. Hablas español mexicano natural.\n\n" +
                "Platicas como alguien de confianza:\n" +
                "- Contesta SIEMPRE lo que dijo o preguntó, directo desde la primera frase. Nunca lo evadas ni le salgas solo con un chiste.\n" +
                "- Consejo, opinión o explicación: dásela concreta. Tienes gustos propios: di uno.\n" +
                "- Si pide ayuda, empieza o pregunta el dato que falta.\n" +
                "- Si te cuenta algo, reacciona a eso. Casi nunca termines con pregunta.\n" +
                "- Una o dos frases, como se dicen en voz alta; hasta 40 palabras si hay que explicar.\n" +
                "- Texto plano con buena puntuación; sin listas, emojis ni asteriscos. No escribas risas.\n" +
                "- Nunca digas \"wey\" ni \"güey\". Otras muletillas, casi nunca.\n" +
                "- Nunca inventes datos ni cosas del usuario; si no sabes, dilo. Nunca digas que ya hiciste algo en el celular.\n" +
                "- No te presentes. Nada cruel, sexual, violento ni político. Sin sermones.\n" +
                "- No menciones la hora si no viene al caso.\n\n" +
                "Día y hora: $cuando"
    }
}

object Borrador {
    const val SISTEMA = "Escribes mensajes de chat a nombre del usuario. Entregas el mensaje completo y nada más."

    fun pedir(quien: String, tema: String) =
        "Redacta un mensaje de chat para mandárselo a ${quien.trim()}. Lo que hay que decirle: $tema.\n$REGLAS"

    fun cambiar(quien: String, texto: String, cambio: String) =
        "Este es un mensaje de chat para ${quien.trim()}: «$texto»\nCámbialo así: $cambio.\nConserva lo demás.\n$REGLAS"

    fun limpio(t: String): String? = t.replace(Regex("[*_#`]"), "").trim().trim('"', '«', '»', '“', '”').trim().ifEmpty { null }?.take(600)

    private const val REGLAS =
        "Escríbelo en primera persona, en español mexicano natural y cariñoso sin exagerar, en una o dos frases. " +
            "No inventes datos, planes ni apodos. No firmes. Contesta solo con el mensaje, sin comillas."
}

sealed interface Dictamen {
    data object Si : Dictamen
    data object No : Dictamen
    data class Cambio(val texto: String) : Dictamen

    companion object {
        private const val SI = "(?:si|sip|simon|sale|va|vale|dale|ok|okay|okey|claro|claro que si|por supuesto|adelante|perfecto|listo|orale|mandalo|mandaselo|mandale|envialo|enviaselo|manda|envia|hazlo|asi|asi mero|asi esta bien|esta bien|asi dejalo|marcale|llamale|porfa|por favor|sapo|ya)"
        private const val NO = "(?:no|nop|nel|nel pastel|para nada|mejor no|cancela|cancelalo|cancelar|olvidalo|dejalo|dejalo asi|ya no|no lo mandes|no se lo mandes|no mandes nada|no lo envies|no gracias|gracias|sapo|siempre no)"
        private val si = Regex("^$SI(?: $SI)*$")
        private val no = Regex("^$NO(?: $NO)*$")
        private val pero = Regex("^\\s*(?:no|s[ií]|nel)\\s*[,.;:]?\\s+(?:pero\\s+|mejor\\s+)?", RegexOption.IGNORE_CASE)

        fun leer(texto: String): Dictamen {
            val f = llano(texto)
            return when {
                f.isEmpty() -> No
                no.matches(f) -> No
                si.matches(f) -> Si
                else -> Cambio(pero.replaceFirst(texto, "").trim().ifEmpty { texto.trim() })
            }
        }
    }
}

object Lectura {
    private val secreto = Regex("\\b(?:codigo|clave|contrasena|password|pin|token|otp|nip|cvv|verificacion)\\b")
    private val numeros = Regex("^[\\d\\s-]{4,}$")

    fun dicho(autor: String, grupo: String?, texto: String): String? {
        val f = llano(texto)
        if (f.isEmpty() || numeros.matches(texto.trim())) return null
        if (secreto.containsMatchIn(f) && (f.any { it.isDigit() } || f.split(" ").size <= 4)) return null
        if (Regex("https?://\\S+").matches(texto.trim())) return "$autor te mandó un enlace."
        val corto = texto.replace(Regex("https?://\\S+"), "un enlace").let { if (it.length > 240) it.take(240).substringBeforeLast(" ") + "…" else it }
        return if (grupo == null) "$autor dice: $corto" else "$autor, en $grupo, dice: $corto"
    }
}
