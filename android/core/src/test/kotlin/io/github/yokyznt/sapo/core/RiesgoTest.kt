package io.github.yokyznt.sapo.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class RiesgoTest {
    @Test
    fun delicateThingsAreForTheOwner() {
        listOf(
            "pásame el código que te llegó" to Riesgo.Codigo, "482913" to Riesgo.Codigo, "me prestas 200 pesos" to Riesgo.Dinero, "me depositas?" to Riesgo.Dinero,
            "dnd estas? donde andas" to Riesgo.Lugar, "mi mamá está en el hospital" to Riesgo.Urgente, "nos vemos al rato?" to Riesgo.Cita, "a que hora llegas" to Riesgo.Cita,
            "tenemos que hablar" to Riesgo.Intimo, "mándame tu curp" to Riesgo.Documento, "eres un bot?" to Riesgo.Bot, "mira https://x.com/a" to Riesgo.Enlace, "🎤 Mensaje de voz (0:05)" to Riesgo.Archivo,
            "ya viste el capítulo nuevo?" to Riesgo.Vida, "ya comiste" to Riesgo.Vida, "te gustó la peli?" to Riesgo.Vida, "q hiciste ayer?" to Riesgo.Vida
        ).forEach { (t, r) -> assertEquals(r, Riesgo.entrada(t), t) }
        listOf("jaja te pasaste", "qué chiste tan malo", "estoy triste, tú qué tal?", "q haces", "jaja te pasas", "qué tal la escuela", "feliz cumple!!").forEach { assertNull(Riesgo.entrada(it), it) }
    }

    @Test
    fun repliesThatCommitAreHeld() {
        listOf("sí voy, nos vemos a las 5", "ahí llego", "te lo mando al rato", "mi clave es 1", "va, 5512345678", "https://a.b").forEach { assertNotNull(Riesgo.salida(it), it) }
        listOf("jaja no manches", "aún no lo veo, qué tal?", "todo bien y tú", "ahorita ando ocupado, al rato te digo").forEach { assertNull(Riesgo.salida(it), it) }
    }

    @Test
    fun smallTalkEndings() {
        listOf("ok", "va gracias", "jajajaja", "jsjsjs", "👍", "😂😂", "Okey, sale").forEach { assertTrue(Riesgo.sobra(it), it) }
        listOf("ok?", "qué haces", "hola", "ya comiste").forEach { assertFalse(Riesgo.sobra(it), it) }
    }

    @Test
    fun promptKeepsGroupMessageAndOwner() {
        val h = listOf(ChatLine(null, "Luis", "qué onda"))
        val p = Prompt.reply("Beto ya viste?", "Primos", h, Style.profile(emptyList()), emptyList(), true, "Primos", "Luis", "Beto")
        assertTrue("Beto ya viste?" in p)
        assertTrue(p.startsWith("Eres Beto"))
        assertTrue("PASO" in p)
        assertNull(Guard.clean("PASO."))
        assertNull(Guard.clean("*paso*"))
        assertEquals("paso al rato", Guard.clean("paso al rato"))
    }

    @Test
    fun learnsShortcutsAndAccents() {
        val s = Style.profile(List(20) { listOf("q haces tmb mañana", "xq no estas aqui", "asi mas o menos", "ya estas?")[it % 4] })
        assertTrue("q" in s.shortcuts && "tmb" in s.shortcuts && "xq" in s.shortcuts)
        val d = Style.describe(s)
        assertTrue("abrevia" in d && "casi no pone acentos" in d && "no abre con ¿" in d, d)
    }
}
