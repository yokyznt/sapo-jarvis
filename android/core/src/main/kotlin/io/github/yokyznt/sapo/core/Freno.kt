package io.github.yokyznt.sapo.core

object Freno {
    private val manda = Regex(
        "^\\s*(?:(?:enviar|envía|envia|mandar|send|publicar|publish|postear|tuitear|llamar|llamada|videollamada|call)\\b|(?:post|tweet)\\s*$)",
        RegexOption.IGNORE_CASE
    )
    private val boton = Regex("^\\s*(?:enviar|mandar|send|publicar|postear|post)\\s*$", RegexOption.IGNORE_CASE)

    fun toque(texto: String) = manda.containsMatchIn(texto)

    fun enter(pantalla: List<String>) = pantalla.any { boton.matches(it) }
}
