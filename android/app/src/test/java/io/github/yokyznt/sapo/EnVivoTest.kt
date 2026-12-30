package io.github.yokyznt.sapo

import io.github.yokyznt.sapo.core.Borrador
import io.github.yokyznt.sapo.core.Cortador
import io.github.yokyznt.sapo.core.Platica
import io.github.yokyznt.sapo.flotante.Vivo
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

class EnVivoTest {
    private val key = System.getenv("SAPO_PRUEBA_KEY").orEmpty()

    @Test
    fun platicaYHabla() = runBlocking {
        assumeTrue(key.isNotEmpty())
        val m = Platica()
        for ((i, t) in listOf("me llamo Beto y ando bien aburrido", "qué opinas del pozole", "cómo dije que me llamo").withIndex()) {
            val v = Vivo(key)
            val t0 = System.nanoTime()
            fun ms() = (System.nanoTime() - t0) / 1_000_000
            var texto = 0L
            var frase = ""
            var frase0 = 0L
            val corta = Cortador()
            val r = Conversa.decir(key, Platica.sistema("miércoles 30 de diciembre, 10:00"), m.con(t, 1000L + i)) {
                if (texto == 0L) texto = ms()
                corta.mas(it).firstOrNull()?.let { f -> if (frase.isEmpty()) { frase = f; frase0 = ms() } }
            }
            m.guardar(t, r, 1000L + i)
            if (frase.isEmpty()) frase = r
            val sale = Channel<ShortArray>(Channel.UNLIMITED)
            val a0 = System.nanoTime()
            var audio = 0L
            var n = 0
            val todo = ArrayList<ShortArray>()
            launch { v.leer(frase, sale); sale.close() }
            for (a in sale) {
                if (audio == 0L) audio = (System.nanoTime() - a0) / 1_000_000
                n += a.size
                todo += a
            }
            v.cerrar()
            println("VIVO «$t» -> «$r» | letra $texto ms, frase $frase0 ms, voz +$audio ms, audio ${n / 24} ms")
            System.getenv("SAPO_PRUEBA_DIR")?.let { d ->
                val b = ByteBuffer.allocate(n * 2).order(ByteOrder.LITTLE_ENDIAN)
                todo.forEach { a -> a.forEach { b.putShort(it) } }
                File(d, "voz$i.pcm").writeBytes(b.array())
                File(d, "voz$i.txt").writeText(frase)
            }
            assertTrue(n > 12_000)
        }
        for (p in listOf(
            Borrador.pedir("Ana", "un saludo"),
            Borrador.pedir("mi mamá", "preguntarle si ya comió"),
            Borrador.pedir("Luis", "una felicitación por su cumpleaños"),
            Borrador.cambiar("Ana", "Hola Ana, te mando un saludo.", "dile que llego a las ocho"),
            Borrador.cambiar("Ana", "Hola Ana, espero que estés muy bien, te mando un saludo.", "hazlo más corto")
        )) println("VIVO borrador: " + Borrador.limpio(Conversa.decir(key, Borrador.SISTEMA, listOf(io.github.yokyznt.sapo.core.Turno(true, p))) {}))
    }
}
