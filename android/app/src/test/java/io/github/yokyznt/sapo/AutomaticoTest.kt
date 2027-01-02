package io.github.yokyznt.sapo

import android.app.Application
import io.github.yokyznt.sapo.core.Command
import io.github.yokyznt.sapo.flotante.Diario
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.time.LocalDateTime

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
class AutomaticoTest {
    private val ctx get() = RuntimeEnvironment.getApplication()
    private val h = System.currentTimeMillis()

    @Before
    fun antes() = Store.init(ctx)

    private fun llega(chat: String, texto: String, hace: Long, mio: Boolean = false) =
        Store.agregar(chat, "com.whatsapp", Mensaje(if (mio) "Yo" else chat, texto, h - hace, mio))

    @Test
    fun juntaLosMensajesSeguidos() {
        llega("Lote", "va", 400_000, true)
        llega("Lote", "oye", 30_000)
        llega("Lote", "ya viste el capítulo?", 20_000)
        assertEquals(listOf("oye", "ya viste el capítulo?"), Sugeridor.lote("Lote").map { it.texto })
        val p = Sugeridor.prompt("Lote", "oye\nya viste el capítulo?", true)
        assertEquals(1, Regex("ya viste el capítulo").findAll(p).count())
        llega("Lote", "sí jaja", 10_000, true)
        assertTrue(Sugeridor.lote("Lote").isEmpty())
    }

    @Test
    fun ayudarNoEsContestarSolo() {
        Store.activar("Luz", true)
        assertFalse(Store.solo("Luz"))
        Store.ponerSolo("Luz", true)
        assertTrue(Store.solo("Luz") && Store.activo("Luz"))
        Store.activar("Luz", false)
        assertFalse(Store.solo("Luz"))
    }

    @Test
    fun cadaChatTieneSuEstilo() {
        repeat(20) {
            Store.aprender("Jefe", "Claro, con gusto lo reviso número $it.", h, Sugeridor.linea(Mensaje("Jefe", "¿puedes revisar $it?", h - 1000, false), "Jefe"))
            Store.aprender("Compa", "jaja q onda we $it", h, Sugeridor.linea(Mensaje("Compa", "eit $it", h - 1000, false), "Compa"))
        }
        assertTrue("q" in Store.perfil("Compa").shortcuts)
        assertTrue(Store.perfil("Jefe").lowercaseRate < 0.1 && Store.perfil("Compa").lowercaseRate > 0.9)
        assertEquals(Store.perfil(), Store.perfil("Nadie"))
    }

    @Test
    fun avisaSoloLaPrimeraVez() {
        val d = Diario(ctx)
        llega("Nora", "hola", 5_000)
        assertNotNull(d.aviso(Command.AutoReply("Nora", true)))
        assertNull(d.aviso(Command.AutoReply("Zutano", true)))
        assertNull(d.aviso(Command.AutoReply("Nora", false)))
        Store.aceptarSolo()
        assertNull(d.aviso(Command.AutoReply("Nora", true)))
    }

    @Test
    fun notasYRecordatorios() {
        val d = Diario(ctx)
        d.anotar("comprar pan")
        assertTrue("comprar pan" in d.notas(false))
        d.notas(true)
        assertEquals("No tienes notas.", d.notas(false))
        d.recordar(Command.Remind("regar", LocalDateTime.now().plusHours(1)))
        val alarmas = shadowOf(ctx.getSystemService(android.app.AlarmManager::class.java))
        assertEquals(1, alarmas.scheduledAlarms.size)
        assertTrue("regar" in d.recordatorios(false))
        Recordatorios.sonar(ctx, Store.recordatorios.single().id)
        assertTrue(Store.recordatorios.isEmpty())
    }

    @Test
    fun losCodigosNoSeLeen() {
        val d = Diario(ctx)
        llega("Banco", "tu código es 482913", 5_000)
        assertFalse("482913" in d.dijo("Banco").orEmpty())
        llega("Rita", "ya llegué", 4_000)
        assertTrue("ya llegué" in d.dijo("Rita").orEmpty())
    }
}
