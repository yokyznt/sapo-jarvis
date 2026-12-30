package io.github.yokyznt.sapo.core

import java.time.LocalDateTime
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

class PedidosTest {
    private val now = LocalDateTime.of(2026, 10, 31, 15, 0)

    private fun check(vararg cases: kotlin.Pair<String, Command>) = cases.forEach { (t, c) -> assertEquals(c, Intents.parse(t, now), t) }

    @Test
    fun answering() = check(
        "contesta solo a Ana" to Command.AutoReply("Ana", true),
        "contéstale tú a mi mamá" to Command.AutoReply("mi mamá", true),
        "sapo, responde por mí a Ana y a Luis" to Command.AutoReply("Ana y a Luis", true),
        "contéstale a Ana por mí" to Command.AutoReply("Ana", true),
        "contesta siempre solo a Ana" to Command.AutoReply("Ana", true, true),
        "contesta mis mensajes por mi" to Command.AutoReply("", true),
        "ya no le contestes a Ana" to Command.AutoReply("Ana", false),
        "ya no contestes solo" to Command.AutoReply("", false),
        "deja de contestar mis mensajes" to Command.AutoReply("", false),
        "q le contesto a ana" to Command.Suggest("ana"),
        "ayúdame a contestarle a Ana" to Command.Suggest("Ana"),
        "qué contestaste por mí" to Command.Answered,
        "a quién le contestas" to Command.Answered
    )

    @Test
    fun notAnswering() {
        listOf("contéstame", "no me contestaste", "contesta el teléfono", "dile a Ana que ya voy", "contesta esto", "responde la pregunta 3").forEach {
            val c = Intents.parse(it, now)
            assertFalse(c is Command.AutoReply || c is Command.Suggest || c is Command.Answered, "$it -> $c")
        }
    }

    @Test
    fun reminders() = check(
        "recuérdame en 10 minutos sacar la ropa" to Command.Remind("sacar la ropa", now.plusMinutes(10)),
        "recuérdame sacar la ropa en media hora" to Command.Remind("sacar la ropa", now.plusMinutes(30)),
        "recuerdame mañana a las 8 de la mañana llevar la tarea" to Command.Remind("llevar la tarea", LocalDateTime.of(2026, 11, 1, 8, 0)),
        "recuérdame a las 5 llamar a Ana" to Command.Remind("llamar a Ana", LocalDateTime.of(2026, 10, 31, 17, 0)),
        "recuérdame que mañana hay examen" to Command.Remind("hay examen", LocalDateTime.of(2026, 11, 1, 9, 0)),
        "recuérdame comprar leche" to Command.Remind("comprar leche", null),
        "avísame en 10 minutos" to Command.Timer(600),
        "qué recordatorios tengo" to Command.Reminders(false)
    )

    @Test
    fun searchWords() = listOf(
        "cuándo sale GTA 6" to "gta 6 fecha de lanzamiento",
        "quién ganó el último mundial de futbol" to "ultimo mundial de futbol ganador",
        "noticias de México" to "",
        "noticias del América" to "america"
    ).forEach { (q, k) -> assertEquals(k, Busqueda.claves(q), q) }

    @Test
    fun everydayThings() = check(
        "qué día es hoy" to Command.Date,
        "tira un dado" to Command.Chance(1, 6),
        "águila o sol" to Command.Chance(0, 1),
        "dame un número del 1 al 50" to Command.Chance(1, 50),
        "cuánto espacio me queda" to Command.Storage,
        "qué canción es esta" to Command.Song,
        "anota comprar tortillas" to Command.Note("comprar tortillas"),
        "apúntame que debo leer el capítulo 3" to Command.Note("debo leer el capítulo 3"),
        "léeme mis notas" to Command.Notes(false),
        "borra la última nota" to Command.Notes(true),
        "qué me perdí" to Command.Missed,
        "quién me escribió" to Command.Missed,
        "qué me dijo Ana" to Command.Said("Ana"),
        "léeme el último mensaje de Ana" to Command.Said("Ana"),
        "cómo está el clima" to Command.Weather("", false),
        "va a llover mañana en Puebla" to Command.Weather("Puebla", true),
        "clima en Puebla mañana" to Command.Weather("Puebla", true),
        "busca en internet cuándo sale GTA 6" to Command.Lookup("cuándo sale GTA 6"),
        "cuánto está el dólar" to Command.Lookup("cuánto está el dólar"),
        "cuánto llevo en TikTok" to Command.Used("TikTok"),
        "en qué se me fue el día" to Command.Used("")
    )
}
