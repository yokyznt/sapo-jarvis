package io.github.yokyznt.sapo.core

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class SesionTest {
    private class FOido : Oido {
        override var escuchando = false
        var veces = 0
        override fun escuchar() {
            escuchando = true
            veces++
        }

        override fun parar() {
            escuchando = false
        }
    }

    private class FBoca : Boca {
        override var hablando = false
        val dijo = ArrayList<String>()
        var fin: (() -> Unit)? = null
        override fun decir(texto: String, fin: () -> Unit) {
            dijo += texto
            hablando = true
            this.fin = fin
        }

        override fun abrir(fin: () -> Unit): Hilo {
            hablando = true
            this.fin = fin
            return object : Hilo {
                override fun mas(texto: String) {
                    dijo += texto
                }

                override fun cerrar() {}
            }
        }

        override fun calentar() {}
        override fun callar() {
            hablando = false
            fin = null
        }

        fun acaba() {
            hablando = false
            fin?.also { fin = null }?.invoke()
        }
    }

    private class FManos : Manos {
        val hizo = ArrayList<String>()
        var trozos = listOf("Está muy rico. ", "Yo le pongo ", "harto rábano.")
        var traba: CompletableDeferred<Unit>? = null
        var truena = false
        var cambio: String? = "Hola Ana, llego a las ocho."
        var olvidos = 0
        override suspend fun hacer(c: Command): String {
            if (truena) error("x")
            hizo += c.toString()
            return "Listo"
        }

        override suspend fun platicar(texto: String, trozo: suspend (String) -> Unit): String {
            trozos.forEach { trozo(it) }
            traba?.await()
            return trozos.joinToString("").trim()
        }

        override suspend fun contacto(quien: String) = if (quien == "Nadie") null else Contacto("$quien López", "5500000000")
        override suspend fun redactar(quien: String, tema: String) = "Hola $quien, te mando un saludo."
        override suspend fun cambiar(quien: String, texto: String, cambio: String) = this.cambio
        override fun llamar(k: Contacto) = "Llamando".also { hizo += "llamar ${k.nombre}" }
        override fun sms(k: Contacto, texto: String) = "Mandado".also { hizo += "sms $texto" }
        override fun whatsapp(k: Contacto, texto: String) = "Te lo dejé listo".also { hizo += "wa $texto" }
        var aviso: String? = "¿Contesto solo?"
        var sugerencia = Sugerencia("Ana", "¿ya comiste?", "apenas jaja")
        override fun avisoSolo(c: Command.AutoReply) = aviso
        override suspend fun sugerir(quien: String) = sugerencia
        override suspend fun contestar(chat: String, texto: String) = "Mandado".also { hizo += "re $chat $texto" }
        override fun olvidar() {
            olvidos++
        }
    }

    private class FPortero : Portero {
        val faltan = HashSet<Permiso>()
        val pidio = ArrayList<Permiso>()
        override fun tiene(p: Permiso) = p !in faltan
        override fun pedir(p: Permiso, razon: String) = pidio.add(p)
    }

    private class Mesa(t: TestScope, voz: Boolean = true) {
        val oido = FOido()
        val boca = FBoca()
        val manos = FManos()
        val portero = FPortero()
        val s = Sesion(t.backgroundScope, oido, boca, manos, portero, { voz })
        val e get() = s.escena.value
        fun oye(texto: String) {
            oido.escuchando = false
            s.entendi(texto)
        }
    }

    private fun prueba(voz: Boolean = true, caso: suspend TestScope.(Mesa) -> Unit) =
        runTest(UnconfinedTestDispatcher()) { caso(Mesa(this, voz)) }

    @Test
    fun talksBySentenceAndKeepsOneLine() = prueba { m ->
        m.s.tocar()
        assertEquals(Animo.Escuchando, m.e.animo)
        m.s.parcial("qué opinas")
        assertEquals("qué opinas", m.e.oyo)
        m.oye("qué opinas del pozole")
        assertEquals(listOf("Está muy rico.", "Yo le pongo harto rábano."), m.boca.dijo)
        assertEquals(listOf("qué opinas del pozole", "Está muy rico. Yo le pongo harto rábano."), m.e.lineas.map { it.texto })
        assertEquals(Animo.Hablando, m.e.animo)
        m.boca.acaba()
        assertEquals(Animo.Normal, m.e.animo)
    }

    @Test
    fun typedTextIsAnsweredInSilence() = prueba { m ->
        m.s.escribir("hola sapo cómo andas")
        assertTrue(m.boca.dijo.isEmpty())
        assertEquals(Animo.Normal, m.e.animo)
        assertEquals(2, m.e.lineas.size)
    }

    @Test
    fun nothingIsSentWithoutYes() = prueba { m ->
        m.oye("mándale un saludo a Ana")
        assertEquals("Hola Ana, te mando un saludo.", m.e.pregunta?.borrador)
        assertTrue(m.manos.hizo.isEmpty())
        m.boca.acaba()
        assertTrue(m.oido.escuchando)
        m.oye("no, gracias")
        assertTrue(m.manos.hizo.isEmpty())
        assertNull(m.e.pregunta)
        m.oye("sí")
        assertTrue(m.manos.hizo.none { it.startsWith("wa") })
    }

    @Test
    fun yesByVoiceOrButtonSendsOnce() = prueba { m ->
        m.oye("mándale un saludo a Ana")
        m.boca.acaba()
        m.oye("sí, mándalo")
        assertEquals(listOf("wa Hola Ana, te mando un saludo."), m.manos.hizo)
        m.s.elegir(Opcion.Si)
        assertEquals(1, m.manos.hizo.size)
        m.oye("mándale un saludo a Ana por sms")
        m.s.elegir(Opcion.Si)
        m.s.elegir(Opcion.Si)
        assertEquals(2, m.manos.hizo.size)
    }

    @Test
    fun changesAskAgain() = prueba { m ->
        m.oye("mándale un saludo a Ana")
        m.s.elegir(Opcion.Cambiar)
        assertEquals("¿Qué le cambio?", m.e.pregunta?.texto)
        m.boca.acaba()
        m.oye("dile que llego a las ocho")
        assertEquals("Hola Ana, llego a las ocho.", m.e.pregunta?.borrador)
        assertTrue(m.manos.hizo.isEmpty())
        m.manos.cambio = null
        m.oye("hazlo más corto")
        assertEquals("Hola Ana, llego a las ocho.", m.e.pregunta?.borrador)
        assertTrue(m.manos.hizo.isEmpty())
    }

    @Test
    fun hushStopsEverything() = prueba { m ->
        m.oye("mándale un saludo a Ana")
        m.oye("cállate")
        assertNull(m.e.pregunta)
        assertFalse(m.oido.escuchando)
        assertFalse(m.boca.hablando)
        m.s.elegir(Opcion.Si)
        assertTrue(m.manos.hizo.isEmpty())
    }

    @Test
    fun oldQuestionsExpire() = prueba { m ->
        m.oye("márcale a Ana")
        assertNotNull(m.e.pregunta)
        advanceTimeBy(Sesion.VENCE + 1)
        assertNull(m.e.pregunta)
        m.s.elegir(Opcion.Si)
        assertTrue(m.manos.hizo.isEmpty())
    }

    @Test
    fun anotherOrderReplacesACall() = prueba { m ->
        m.oye("márcale a Ana")
        m.oye("pausa la música")
        assertEquals(1, m.manos.hizo.size)
        assertFalse(m.manos.hizo.single().startsWith("llamar"))
    }

    @Test
    fun permissionsResumeOrStop() = prueba { m ->
        m.portero.faltan += Permiso.Llamar
        m.oye("márcale a Ana")
        m.s.elegir(Opcion.Si)
        assertEquals(listOf(Permiso.Llamar), m.portero.pidio)
        m.portero.faltan.clear()
        m.s.permisoListo(Permiso.Llamar, true)
        assertEquals(listOf("llamar Ana López"), m.manos.hizo)
        m.portero.faltan += Permiso.Microfono
        m.s.tocar()
        m.s.permisoListo(Permiso.Microfono, false)
        assertFalse(m.oido.escuchando)
        assertEquals("Sin ese permiso no puedo hacerlo.", m.e.dice)
    }

    @Test
    fun aNewMessageCancelsTheOldAnswer() = prueba { m ->
        m.manos.traba = CompletableDeferred()
        m.s.escribir("cuéntame algo largo")
        m.manos.traba = null
        m.manos.trozos = listOf("Va.")
        m.s.escribir("mejor dime otra cosa")
        assertEquals("Va.", m.e.lineas.last().texto)
        assertEquals(Animo.Normal, m.e.animo)
        assertEquals(4, m.e.lineas.size)
    }

    @Test
    fun failuresAreToldAndItKeepsWorking() = prueba { m ->
        m.manos.truena = true
        m.s.escribir("pausa la música")
        assertEquals("Algo me salió mal. Inténtalo otra vez.", m.e.dice)
        m.manos.truena = false
        m.s.escribir("pausa la música")
        assertEquals("Listo", m.e.dice)
        m.s.escribir("márcale a Nadie")
        assertEquals("No encontré a «Nadie» en tus contactos.", m.e.dice)
    }

    @Test
    fun talkIsForgotten() = prueba { m ->
        m.s.escribir("hola sapo")
        advanceTimeBy(Sesion.OLVIDA + 1)
        assertTrue(m.e.lineas.isEmpty())
        assertEquals(1, m.manos.olvidos)
    }

    @Test
    fun withoutVoiceItStillAnswers() = prueba(voz = false) { m ->
        m.oye("márcale a Ana")
        assertTrue(m.boca.dijo.isEmpty())
        assertTrue(m.oido.escuchando)
        m.oye("sí")
        assertEquals(listOf("llamar Ana López"), m.manos.hizo)
    }

    @Test
    fun answeringAloneAsksTheFirstTime() = prueba { m ->
        m.oye("contesta solo a Ana")
        assertEquals("¿Contesto solo?", m.e.pregunta?.texto)
        assertTrue(m.manos.hizo.isEmpty())
        m.oye("no")
        assertTrue(m.manos.hizo.isEmpty())
        m.oye("contéstale tú a Ana")
        m.oye("sí")
        assertEquals(1, m.manos.hizo.size)
        m.manos.aviso = null
        m.oye("contesta solo a Luis")
        assertEquals(2, m.manos.hizo.size)
        m.oye("ya no contestes")
        assertEquals(3, m.manos.hizo.size)
    }

    @Test
    fun suggestedReplyWaitsForYes() = prueba { m ->
        m.oye("q le contesto a ana")
        assertEquals("apenas jaja", m.e.pregunta?.borrador)
        assertTrue(m.manos.hizo.isEmpty())
        m.oye("ponle que ya merito")
        assertTrue(m.manos.hizo.isEmpty())
        m.s.elegir(Opcion.Si)
        assertEquals(listOf("re Ana Hola Ana, llego a las ocho."), m.manos.hizo)
        m.manos.sugerencia = Sugerencia("", "", null, "No veo ese chat.")
        m.oye("qué le contesto a Beto")
        assertNull(m.e.pregunta)
        assertEquals("No veo ese chat.", m.e.dice)
    }
}
