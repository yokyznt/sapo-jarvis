package io.github.yokyznt.sapo.core

enum class Animo { Normal, Escuchando, Pensando, Hablando, Dormido }

enum class Opcion(val nombre: String) { Si("Sí"), No("No"), Cambiar("Cambiar") }

data class Linea(val id: Int, val mio: Boolean, val texto: String)

data class Pregunta(val texto: String, val detalle: String, val borrador: String, val opciones: List<Opcion>)

data class Escena(
    val animo: Animo = Animo.Normal,
    val oyo: String = "",
    val dice: String = "",
    val nota: String = "",
    val lineas: List<Linea> = emptyList(),
    val pregunta: Pregunta? = null
) {
    val ocupada get() = animo != Animo.Normal && animo != Animo.Dormido

    fun escucha() = copy(animo = Animo.Escuchando, oyo = "", dice = "", nota = "")

    fun oye(parcial: String) = if (animo == Animo.Escuchando) copy(oyo = parcial) else this

    fun dicho(texto: String) =
        copy(animo = Animo.Pensando, oyo = texto, dice = "", nota = "", pregunta = null, lineas = mas(true, texto))

    fun piensa(nota: String = "") = copy(animo = Animo.Pensando, dice = "", nota = nota)

    fun trozo(texto: String): Escena {
        val junto = (dice + texto).trimStart()
        return if (junto.isBlank()) this else copy(animo = Animo.Hablando, dice = junto, nota = "", lineas = ultima(junto))
    }

    fun cuenta(texto: String, hablando: Boolean): Escena =
        copy(animo = if (hablando) Animo.Hablando else Animo.Normal, dice = texto, nota = "", pregunta = null, lineas = ultima(texto))

    fun pregunta(p: Pregunta, hablando: Boolean) =
        copy(animo = if (hablando) Animo.Hablando else Animo.Normal, dice = "", nota = "", pregunta = p)

    fun reposa() = copy(animo = Animo.Normal, nota = "")

    fun calla() = copy(animo = Animo.Normal, oyo = "", dice = "", nota = "", pregunta = null)

    private fun ultima(texto: String) =
        if (dice.isEmpty() || lineas.lastOrNull()?.mio != false) mas(false, texto)
        else lineas.dropLast(1) + lineas.last().copy(texto = texto)

    private fun mas(mio: Boolean, texto: String) =
        (lineas + Linea((lineas.lastOrNull()?.id ?: 0) + 1, mio, texto)).takeLast(TOPE)

    companion object {
        const val TOPE = 60
    }
}
