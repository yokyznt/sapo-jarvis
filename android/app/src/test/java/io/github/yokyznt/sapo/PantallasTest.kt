package io.github.yokyznt.sapo

import android.app.Application
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Rect
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.compose.runtime.Composable
import androidx.compose.ui.test.assertHeightIsAtLeast
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.core.Animo
import io.github.yokyznt.sapo.core.Escena
import io.github.yokyznt.sapo.core.Linea
import io.github.yokyznt.sapo.core.Opcion
import io.github.yokyznt.sapo.core.Pregunta
import io.github.yokyznt.sapo.flotante.Ancla
import io.github.yokyznt.sapo.flotante.Burbuja
import io.github.yokyznt.sapo.ui.AjustesPantalla
import io.github.yokyznt.sapo.ui.EstiloPantalla
import io.github.yokyznt.sapo.ui.LlavePagina
import io.github.yokyznt.sapo.ui.Lugar
import io.github.yokyznt.sapo.ui.Marco
import io.github.yokyznt.sapo.ui.Mensajes
import io.github.yokyznt.sapo.ui.ModoAutomatico
import io.github.yokyznt.sapo.ui.Pagina
import io.github.yokyznt.sapo.ui.Paso
import io.github.yokyznt.sapo.ui.Platica
import io.github.yokyznt.sapo.ui.Preparar
import io.github.yokyznt.sapo.ui.PrivacidadPagina
import io.github.yokyznt.sapo.ui.SapitoPagina
import io.github.yokyznt.sapo.ui.SapoTema
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.lang.reflect.Proxy

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], application = Application::class, qualifiers = "es-rMX-w412dp-h915dp-xhdpi")
class PantallasTest {
    @get:Rule
    val regla = createAndroidComposeRule<ComponentActivity>()

    @Before
    fun antes() = Store.init(RuntimeEnvironment.getApplication())

    private fun pinta(nombre: String, lugar: Lugar, contenido: @Composable () -> Unit) {
        regla.mainClock.autoAdvance = false
        regla.setContent { SapoTema { Marco(lugar, {}, contenido) } }
        foto(nombre)
    }

    private fun foto(nombre: String) {
        regla.mainClock.advanceTimeBy(600)
        val d = System.getenv("SAPO_FOTOS") ?: return
        val v = regla.activity.window.decorView
        val b = Bitmap.createBitmap(v.width, v.height, Bitmap.Config.ARGB_8888)
        regla.runOnUiThread { v.draw(Canvas(b)) }
        File(d).mkdirs()
        File(d, "$nombre.png").outputStream().use { b.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    @Composable
    private fun Mesa(e: Escena, faltan: Int = 0, tocar: () -> Unit = {}, escribir: (String) -> Unit = {}, elegir: (Opcion) -> Unit = {}) =
        Platica(e, faltan, tocar, escribir, elegir, {}, {}, {})

    @Test
    fun bienvenida() {
        val dichos = ArrayList<String>()
        var toques = 0
        pinta("1_inicio", Lugar.Sapo) { Mesa(Escena(), 2, { toques++ }, { dichos += it }) }
        regla.onNodeWithContentDescription("Hablarle al Sapo").performClick()
        regla.onNodeWithText("Pon música").performClick()
        regla.onNodeWithText("Escríbele al Sapo").performTextInput("hola")
        regla.mainClock.advanceTimeBy(200)
        regla.onNodeWithContentDescription("Mandar").performClick()
        assertEquals(1, toques)
        assertEquals(listOf("Pon música", "hola"), dichos)
    }

    @Test
    fun confirma() {
        val elegidas = ArrayList<Opcion>()
        val e = Escena(
            lineas = listOf(
                Linea(1, true, "qué opinas del pozole"),
                Linea(2, false, "Está muy rico. Yo le pongo harto rábano y orégano."),
                Linea(3, true, "mándale un saludo a Ana")
            ),
            pregunta = Pregunta("¿Le preparo este WhatsApp a Ana?", "Ana López · 5500000000", "Hola Ana, espero que estés muy bien. Te mando un abrazo.", Opcion.entries)
        )
        pinta("2_confirma", Lugar.Sapo) { Mesa(e, elegir = { elegidas += it }) }
        Opcion.entries.forEach { regla.onNodeWithText(it.nombre).performClick() }
        assertEquals(Opcion.entries.toList(), elegidas)
    }

    @Test
    fun escucha() {
        pinta("3_escucha", Lugar.Sapo) { Mesa(Escena(Animo.Escuchando, oyo = "pon música de")) }
        regla.onNodeWithText("pon música de").assertIsDisplayed()
        regla.onNodeWithContentDescription("Callar al Sapo").assertIsDisplayed()
    }

    @Test
    fun mensajes() {
        val cambios = ArrayList<String>()
        val h = System.currentTimeMillis() - 3_600_000
        val chats = listOf(
            Conversacion("Ana López", "com.whatsapp", listOf(Mensaje("Ana", "¿Vienes al rato?", h, false)), h),
            Conversacion("Familia", "com.whatsapp", listOf(Mensaje("Tía Lupe", "Buenos días a todos, que tengan un bonito miércoles", h, false)), h - 90_000_000, true),
            Conversacion("Luis", "com.whatsapp", listOf(Mensaje("Luis", "va", h, true)), h - 200_000_000)
        )
        pinta("4_mensajes", Lugar.Mensajes) { Mensajes(chats, setOf("Ana López"), setOf("Ana López"), setOf("Ana López"), true, true, { c, on -> cambios += "$c $on" }, { _, _ -> }, { _, _ -> }, {}) }
        regla.mainClock.autoAdvance = true
        regla.onNodeWithText("Ana López").performClick()
        regla.waitForIdle()
        foto("5_chat")
        regla.onNodeWithText("Ayúdame a contestar").performClick()
        assertEquals(listOf("Ana López false"), cambios)
    }

    @Test
    fun burbuja() {
        val a = regla.activity
        val wm = a.getSystemService(WindowManager::class.java)
        val puestas = ArrayList<View>()
        val espia = Proxy.newProxyInstance(javaClass.classLoader, arrayOf(WindowManager::class.java)) { _, m, args ->
            if (m.name == "addView") puestas += args!![0] as View
            if (m.name == "getDefaultDisplay") wm.defaultDisplay else null
        } as WindowManager
        val elegidas = ArrayList<Opcion>()
        a.runOnUiThread {
            val b = Burbuja(a, espia)
            b.seguir(Ancla(680, 600, 144, Rect(0, 48, 824, 1700)))
            b.preguntar(Pregunta("¿Le preparo este WhatsApp a Ana?", "Ana López · 5500000000", "Hola Ana, te mando un abrazo.", Opcion.entries)) { elegidas += it }
        }
        val v = puestas.single() as ViewGroup
        v.layout(0, 0, v.measuredWidth, v.measuredHeight)
        val botones = v.getChildAt(v.childCount - 1) as ViewGroup
        repeat(botones.childCount) { botones.getChildAt(it).performClick() }
        assertEquals(Opcion.entries.toList(), elegidas)
        val d = System.getenv("SAPO_FOTOS") ?: return
        val foto = Bitmap.createBitmap(v.width, v.height, Bitmap.Config.ARGB_8888)
        v.draw(Canvas(foto))
        File(d, "f_burbuja.png").outputStream().use { foto.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    @Test
    fun ajustes() = pinta("6_ajustes", Lugar.Ajustes) {
        AjustesPantalla(Ajustes(flotante = true), Paso.entries.toSet() - Paso.Llave - Paso.Bateria, Enlace.estado.value, true, "2.0.0") {}
    }

    @Test
    fun permisos() = pinta("7_permisos", Lugar.Permisos) { Preparar(regla.activity, setOf(Paso.Microfono, Paso.Avisos), {}, {}, {}) }

    @Test
    fun sapito() = pinta("8_sapito", Lugar.Sapito) { SapitoPagina(Ajustes(), {}, {}) }

    @Test
    fun llave() = pinta("9_llave", Lugar.Llave) { LlavePagina(Ajustes(), {}, {}) }

    @Test
    fun solo() = pinta("a_solo", Lugar.Auto) { Pagina("Contestar solo", "", {}) { ModoAutomatico() } }

    @Test
    fun estilo() = pinta("b_estilo", Lugar.Estilo) { EstiloPantalla {} }

    @Test
    fun privacidad() = pinta("c_privacidad", Lugar.Privacidad) { PrivacidadPagina {} }

    @Test
    fun vacio() = pinta("d_vacio", Lugar.Mensajes) { Mensajes(emptyList(), emptySet(), emptySet(), emptySet(), false, true, { _, _ -> }, { _, _ -> }, { _, _ -> }, {}) }

    @Test
    @Config(sdk = [35], application = Application::class, qualifiers = "w320dp-h568dp-xhdpi", fontScale = 1.5f)
    fun chicoConLetraGrande() {
        val e = Escena(
            lineas = listOf(Linea(1, true, "mándale un saludo a Ana")),
            pregunta = Pregunta("¿Le preparo este WhatsApp a Ana?", "Ana López · 5500000000", "Hola Ana, te mando un abrazo.", Opcion.entries)
        )
        pinta("e_chico", Lugar.Sapo) { Mesa(e) }
        Opcion.entries.forEach { regla.onNodeWithText(it.nombre).assertIsDisplayed() }
        regla.onNodeWithContentDescription("Hablarle al Sapo").assertHeightIsAtLeast(48.dp)
    }
}
