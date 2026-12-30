package io.github.yokyznt.sapo.core

import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class HablaTest {
    private fun p(t: String) = Intents.parse(t, LocalDateTime.of(2026, 12, 30, 10, 0))

    @Test
    fun hush() {
        for (t in listOf("cállate", "Sapo, cállate", "ya cállate", "guarda silencio", "silencio", "callate ya", "deja de hablar", "Sapo cállate por favor"))
            assertEquals(Command.Hush, p(t), t)
        for (t in listOf("mi hermano nunca se calla", "qué silencio hay", "silencia el cel")) assertTrue(p(t) != Command.Hush, t)
    }

    @Test
    fun music() {
        for (t in listOf("pon música", "Sapo, pon música", "ponme una canción", "pon musica porfa", "pon algo de música")) assertEquals(Command.Music(""), p(t), t)
        assertEquals(Command.Music("Caifanes"), p("pon música de Caifanes"))
        assertEquals(Command.Music("Bad Bunny"), p("pon una rola de Bad Bunny"))
        assertEquals(Command.Music("Peso Pluma"), p("pon música de Peso Pluma"))
        assertTrue(p("pon música de Caifanes en YouTube") is Command.Agent)
        assertEquals(Command.Media(Command.Media.PAUSE), p("pausa la música"))
        assertEquals(Command.Media(Command.Media.PAUSE), p("quita la música"))
        assertEquals(Command.Media(Command.Media.NEXT), p("siguiente canción"))
        assertEquals(Command.Media(Command.Media.NEXT), p("pon la siguiente"))
        assertEquals(Command.Media(Command.Media.PREVIOUS), p("pon la canción anterior"))
        assertEquals(Command.Media(Command.Media.PLAY), p("sigue con la música"))
        assertEquals(Command.Chat("me gusta la música de Caifanes"), p("me gusta la música de Caifanes"))
    }

    @Test
    fun drafts() {
        assertEquals(Command.Draft("Ana", "un saludo", false), p("mándale un saludo a Ana"))
        assertEquals(Command.Draft("Ana", "un saludo", false), p("mandale un saludo a Ana por whatsapp"))
        assertEquals(Command.Draft("Ana", "un saludo", true), p("mándale un saludo a Ana por sms"))
        assertEquals(Command.Draft("mi mamá", "un saludo", false), p("saluda a mi mamá"))
        assertEquals(Command.Draft("Luis", "una felicitación por su cumpleaños", false), p("felicita a Luis por su cumpleaños"))
        assertEquals(Command.Draft("Luis", "preguntarle si va a venir", false), p("pregúntale a Luis si va a venir"))
        assertEquals(Command.Draft("Ana", "invitarle al cine", false), p("invita a Ana al cine"))
        assertEquals(Command.Draft("Ana", "las gracias por la comida", false), p("dale las gracias a Ana por la comida"))
        assertEquals(Command.Sms("Ana", "ya voy"), p("dile a Ana que ya voy"))
    }

    @Test
    fun readingChats() {
        assertEquals(Command.ReadChats("Ana", true), p("léeme los mensajes de Ana"))
        assertEquals(Command.ReadChats("Ana", false), p("ya no me leas los mensajes de Ana"))
        assertEquals(Command.ReadChats(null, false), p("deja de leerme los mensajes"))
    }

    @Test
    fun answers() {
        for (t in listOf("sí", "Sí, mándalo", "va", "dale", "ok", "simón", "así está bien")) assertEquals(Dictamen.Si, Dictamen.leer(t), t)
        for (t in listOf("no", "No, gracias", "cancela", "mejor no", "no lo mandes", "")) assertEquals(Dictamen.No, Dictamen.leer(t), t)
        assertEquals(Dictamen.Cambio("hazlo más corto"), Dictamen.leer("no, mejor hazlo más corto"))
        assertEquals(Dictamen.Cambio("dile que llego a las ocho"), Dictamen.leer("dile que llego a las ocho"))
        assertEquals(Dictamen.Cambio("agrégale un abrazo"), Dictamen.leer("sí pero agrégale un abrazo"))
    }

    @Test
    fun sentencesComeOutAsTheyFinish() {
        val c = Cortador()
        assertEquals(emptyList(), c.mas("Yo empezaría con"))
        assertEquals(listOf("Yo empezaría con Python."), c.mas(" Python. Se lee"))
        assertEquals("Se lee fácil.", c.mas(" fácil.").let { c.resto() })
        assertNull(c.resto())
        assertEquals(emptyList(), Cortador().mas("Son 3.5 kilos de"))
    }

    @Test
    fun longSilencesShrinkAndVoiceStays() {
        val voz = ShortArray(4800) { if (it % 2 == 0) 8000 else -8000 }
        val p = Pausas()
        val sale = p.mas(voz + ShortArray(24000) + voz)
        assertEquals(4800 * 2 + 240 * 16, sale.size)
        val q = Pausas()
        val partes = (voz + ShortArray(24000) + voz).toList().chunked(1000).sumOf { q.mas(it.toShortArray()).size } + q.resto().size
        assertEquals(sale.size, partes)
    }

    @Test
    fun memoryIsShortAndForgets() {
        val m = Platica(tope = 4, olvido = 1000)
        m.guardar("a", "b", 100)
        m.guardar("c", "d", 200)
        m.guardar("e", "f", 300)
        assertEquals(listOf("c", "d", "e", "f", "g"), m.con("g", 400).map { it.texto })
        assertEquals(listOf("g"), m.con("g", 5000).map { it.texto })
    }

    @Test
    fun secretsAreNeverReadAloud() {
        assertEquals("Ana dice: ya llegué", Lectura.dicho("Ana", null, "ya llegué"))
        assertEquals("Ana, en Familia, dice: hola", Lectura.dicho("Ana", "Familia", "hola"))
        for (t in listOf("tu código es 482913", "482913", "la contraseña es gato22", "123-456")) assertNull(Lectura.dicho("Ana", null, t), t)
        assertEquals("Ana te mandó un enlace.", Lectura.dicho("Ana", null, "https://ejemplo.com/a"))
    }
}
