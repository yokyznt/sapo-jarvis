package io.github.yokyznt.sapo.flotante

import android.app.SearchManager
import android.app.usage.UsageEvents
import android.app.usage.UsageStatsManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.media.MediaMetadata
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Environment
import android.os.StatFs
import io.github.yokyznt.sapo.Autorespuesta
import io.github.yokyznt.sapo.Avisos
import io.github.yokyznt.sapo.Internet
import io.github.yokyznt.sapo.Llave
import io.github.yokyznt.sapo.Mensaje
import io.github.yokyznt.sapo.Modo
import io.github.yokyznt.sapo.Permisos
import io.github.yokyznt.sapo.Recordatorios
import io.github.yokyznt.sapo.Respuestas
import io.github.yokyznt.sapo.SapoListener
import io.github.yokyznt.sapo.Store
import io.github.yokyznt.sapo.core.Command
import io.github.yokyznt.sapo.core.Contacts
import io.github.yokyznt.sapo.core.Riesgo
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt
import kotlin.random.Random

class Diario(private val ctx: Context) {
    private val zona get() = ZoneId.systemDefault()
    private val es = Locale.forLanguageTag("es-MX")

    private fun chat(quien: String) = Contacts.best(quien, Store.conversaciones.keys.toList())

    private fun nombres(quien: String) = quien.split(Regex("\\s*,\\s*|\\s+y\\s+(?:a\\s+|al\\s+)?")).filter { it.isNotBlank() }

    private fun junta(l: List<String>) = if (l.size < 2) l.joinToString("") else l.dropLast(1).joinToString(", ") + " y " + l.last()

    fun aviso(c: Command.AutoReply): String? {
        if (!c.on || Store.ajustes.soloAceptado) return null
        if (c.who.isNotEmpty() && nombres(c.who).all { chat(it) == null }) return null
        return "¿Contesto solo por ti? Los mensajes de esos chats pasan por Google, salen marcados con un robot, y WhatsApp puede limitar números que contestan en automático."
    }

    fun solo(c: Command.AutoReply): String {
        if (!c.on) {
            if (c.who.isEmpty()) {
                Modo.cambiar(ctx) { it.copy(activo = false, manual = false, siempre = false) }
                return "Va, ya no contesto solo."
            }
            val fuera = nombres(c.who).mapNotNull { chat(it) }
            if (fuera.isEmpty()) return "No veo un chat con ${c.who}."
            fuera.forEach {
                Store.ponerSolo(it, false)
                Autorespuesta.cancelar(it, "me lo pediste")
            }
            return "Va, ya no le contesto a ${junta(fuera)}."
        }
        val pedidos = nombres(c.who)
        val chats = pedidos.mapNotNull { chat(it) }.distinct()
        if (pedidos.isNotEmpty() && chats.isEmpty()) return "Todavía no veo un chat con ${c.who}. Cuando te escriba, me lo pides otra vez."
        if (pedidos.isEmpty() && Store.ajustes.solos.orEmpty().isEmpty()) return "Dime a quién. Por ejemplo: contesta solo a Ana."
        if (!Permisos.lector(ctx)) return "Primero dame permiso de leer notificaciones en Ajustes."
        if (!Llave.existe(ctx)) return "Me falta la llave de Gemini. La pones en Ajustes."
        chats.forEach { Store.ponerSolo(it, true) }
        Store.aceptarSolo()
        Modo.cambiar(ctx) { it.copy(activo = true, pausado = false, siempre = it.siempre || c.always) }
        val quien = junta(chats.ifEmpty { Store.ajustes.solos.orEmpty().toList() })
        return if (Store.ajustes.auto.siempre) "Listo, le contesto solo a $quien a toda hora."
        else "Listo, le contesto solo a $quien cuando estés ocupado. Si quieres que sea a toda hora, dime: contesta siempre solo a $quien."
    }

    fun contestado(): String {
        val a = Store.ajustes
        val hoy = LocalDate.now().atStartOfDay(zona).toInstant().toEpochMilli()
        val hechos = Store.historial.filter { it.hora >= hoy }
        val quien = a.solos.orEmpty().toList()
        val estado = if (!a.auto.corriendo || quien.isEmpty()) "Contestar solo está apagado." else "Le contesto solo a ${junta(quien.take(5))}."
        if (hechos.isEmpty()) return "$estado Hoy no he contestado nada por ti."
        val cuenta = hechos.groupingBy { it.contacto }.eachCount().map { "${it.key}, ${veces(it.value)}" }
        return "$estado Hoy contesté a ${junta(cuenta)}. Lo ves completo en Mensajes."
    }

    private fun veces(n: Int) = if (n == 1) "una vez" else "$n veces"

    fun contestar(chat: String, texto: String): String? {
        val app = Respuestas.de(chat)?.app ?: return null
        if (!Respuestas.enviar(ctx, chat, texto)) return null
        Autorespuesta.cancelar(chat, "ya contestaste")
        Store.agregar(chat, app, Mensaje("Yo", texto, System.currentTimeMillis(), true))
        Avisos.quitar(ctx, chat)
        return "Listo, se lo mandé a $chat."
    }

    fun fecha(): String = "Hoy es " + LocalDate.now().format(DateTimeFormatter.ofPattern("EEEE d 'de' MMMM 'de' yyyy", es)) + "."

    fun suerte(c: Command.Chance): String {
        val n = Random.nextInt(c.low, c.high + 1)
        return if (c.low == 0 && c.high == 1) (if (n == 0) "Águila." else "Sol.") else "Salió el $n."
    }

    fun espacio(): String {
        val s = StatFs(Environment.getDataDirectory().path)
        return "Te quedan ${(s.availableBytes / 1e9).roundToInt()} de ${(s.totalBytes / 1e9).roundToInt()} gigas."
    }

    fun cancion(): String {
        if (!Permisos.lector(ctx)) return "Para saberlo necesito el permiso de leer notificaciones."
        val sesiones = runCatching {
            ctx.getSystemService(MediaSessionManager::class.java).getActiveSessions(ComponentName(ctx, SapoListener::class.java))
        }.getOrNull().orEmpty()
        val m = sesiones.firstOrNull { it.playbackState?.state == PlaybackState.STATE_PLAYING }?.metadata ?: return "No veo nada sonando."
        val titulo = m.getString(MediaMetadata.METADATA_KEY_TITLE)?.ifBlank { null } ?: return "No veo el nombre de lo que suena."
        val artista = m.getString(MediaMetadata.METADATA_KEY_ARTIST)?.ifBlank { null }
        return if (artista == null) "Suena $titulo." else "Suena $titulo, de $artista."
    }

    fun anotar(texto: String): String {
        Store.ponerNotas { it + texto }
        return "Anotado."
    }

    fun notas(borrar: Boolean): String {
        val l = Store.notas
        if (l.isEmpty()) return "No tienes notas."
        if (borrar) {
            Store.ponerNotas { it.dropLast(1) }
            return "Borré la nota: ${l.last()}."
        }
        return (if (l.size == 1) "Tienes una nota: " else "Tienes ${l.size} notas. Las últimas: ") + l.takeLast(5).reversed().joinToString("; ") + "."
    }

    fun recordar(c: Command.Remind): String {
        if (c.text.isEmpty()) return "¿Qué te recuerdo? Dímelo completo, como: recuérdame a las 5 regar las plantas."
        val cuando = c.at ?: return "¿Cuándo? Dímelo completo, como: recuérdame a las 5 ${c.text}."
        Recordatorios.poner(ctx, c.text, cuando.atZone(zona).toInstant().toEpochMilli())
        val listo = "Te lo recuerdo ${momento(cuando)}."
        return if (Permisos.avisos(ctx)) listo else "$listo Pero prende mis avisos en Ajustes o no lo vas a ver."
    }

    fun recordatorios(borrar: Boolean): String {
        val l = Store.recordatorios
        if (l.isEmpty()) return "No tienes recordatorios."
        if (borrar) {
            Recordatorios.borrar(ctx)
            return if (l.size == 1) "Borré tu recordatorio." else "Borré tus ${l.size} recordatorios."
        }
        return l.take(5).joinToString("; ", postfix = ".") { "${it.texto}, ${momento(LocalDateTime.ofInstant(Instant.ofEpochMilli(it.hora), zona))}" }
    }

    private fun momento(t: LocalDateTime): String {
        val hoy = LocalDate.now()
        val h12 = if (t.hour % 12 == 0) 12 else t.hour % 12
        val hora = (if (h12 == 1) "a la 1" else "a las $h12") + (if (t.minute == 0) "" else ":%02d".format(t.minute)) + when (t.hour) {
            in 0..5 -> " de la madrugada"
            in 6..11 -> " de la mañana"
            in 12..18 -> " de la tarde"
            else -> " de la noche"
        }
        return when (t.toLocalDate()) {
            hoy -> hora
            hoy.plusDays(1) -> "mañana $hora"
            else -> "el " + t.format(DateTimeFormatter.ofPattern("EEEE d 'de' MMMM", es)) + " " + hora
        }
    }

    fun perdidos(): String {
        if (!Permisos.lector(ctx)) return "Para verlos necesito el permiso de leer notificaciones."
        val desde = System.currentTimeMillis() - 12 * 3_600_000L
        val l = Store.conversaciones.values.sortedByDescending { it.ultima }
            .map { c -> c.contacto to c.mensajes.takeLastWhile { !it.mio }.count { it.hora >= desde } }.filter { it.second > 0 }
        if (l.isEmpty()) return "No veo mensajes sin contestar."
        val primeros = l.take(5).map { (quien, n) -> if (n == 1) quien else "$quien, $n mensajes" }
        val mas = l.size - primeros.size
        return "Sin contestar: ${primeros.joinToString("; ")}" + (if (mas > 0) " y $mas chats más." else ".")
    }

    fun dijo(quien: String): String? {
        val chat = chat(quien) ?: return null
        val suyos = Store.conversaciones[chat]?.mensajes.orEmpty().takeLastWhile { !it.mio }.takeLast(3)
            .ifEmpty { listOfNotNull(Store.conversaciones[chat]?.mensajes?.lastOrNull { !it.mio }) }
        if (suyos.isEmpty()) return "$chat no te ha escrito nada."
        if (suyos.any { Riesgo.entrada(it.texto) == Riesgo.Codigo }) return "El mensaje de $chat trae un código o una contraseña; mejor léelo tú."
        return "$chat dijo: " + suyos.joinToString(". ") { it.texto }
    }

    suspend fun clima(c: Command.Weather): String {
        val ciudad = c.city.ifEmpty { Store.ajustes.ciudad }
        if (ciudad.isEmpty()) return "¿De qué ciudad? Dime, por ejemplo: clima en Puebla. Ya después me acuerdo."
        val r = try {
            Internet.clima(ciudad, c.tomorrow)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return "No pude ver el clima. Revisa tu internet."
        } ?: return "No encontré la ciudad $ciudad."
        if (Store.ajustes.ciudad.isEmpty()) Store.ponerCiudad(ciudad)
        return r
    }

    suspend fun buscar(que: String): String {
        val key = withContext(Dispatchers.IO) { Llave.leer(ctx) }
        if (key != null) try {
            return Internet.buscar(key, que)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            android.util.Log.i("Sapo", "busca: ${e.javaClass.simpleName}")
        }
        val i = Intent(Intent.ACTION_WEB_SEARCH).putExtra(SearchManager.QUERY, que).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        return if (runCatching { ctx.startActivity(i) }.isSuccess) "Te abrí la búsqueda." else "No pude buscar eso."
    }

    fun uso(app: String): String {
        if (!Permisos.uso(ctx)) {
            Permisos.abrirUso(ctx)
            return "Dame permiso de ver el uso de tus apps y me preguntas otra vez."
        }
        val ahora = System.currentTimeMillis()
        val e = ctx.getSystemService(UsageStatsManager::class.java)
            .queryEvents(LocalDate.now().atStartOfDay(zona).toInstant().toEpochMilli(), ahora)
        val total = HashMap<String, Long>()
        val ev = UsageEvents.Event()
        var actual: String? = null
        var desde = 0L
        fun cierra(t: Long) {
            actual?.let { total[it] = (total[it] ?: 0L) + (t - desde) }
            actual = null
        }
        while (e.hasNextEvent()) {
            e.getNextEvent(ev)
            when (ev.eventType) {
                UsageEvents.Event.ACTIVITY_RESUMED -> if (actual != ev.packageName) {
                    cierra(ev.timeStamp)
                    actual = ev.packageName
                    desde = ev.timeStamp
                }
                UsageEvents.Event.SCREEN_NON_INTERACTIVE, UsageEvents.Event.DEVICE_SHUTDOWN -> cierra(ev.timeStamp)
                UsageEvents.Event.ACTIVITY_PAUSED -> if (actual == ev.packageName) cierra(ev.timeStamp)
            }
        }
        cierra(ahora)
        val pm = ctx.packageManager
        val casa = pm.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0)?.activityInfo?.packageName
        val porNombre = total.filterKeys { it != casa }.entries
            .groupBy({ runCatching { pm.getApplicationLabel(pm.getApplicationInfo(it.key, 0)).toString() }.getOrDefault("") }, { it.value })
            .filterKeys { it.isNotEmpty() }.mapValues { it.value.sum() }.filterValues { it >= 60_000 }
        if (app.isNotEmpty()) {
            val n = Contacts.best(app, porNombre.keys.toList()) ?: return "Hoy casi no has usado $app."
            return "Hoy llevas ${rato(porNombre.getValue(n))} en $n."
        }
        if (porNombre.isEmpty()) return "Hoy casi no has usado el cel."
        val top = porNombre.entries.sortedByDescending { it.value }.take(3).map { "${it.key}, ${rato(it.value)}" }
        return "Hoy llevas ${rato(porNombre.values.sum())} en el cel. Lo que más: ${top.joinToString("; ")}."
    }

    private fun rato(ms: Long): String {
        val m = ms / 60_000
        val h = m / 60
        val min = "${m % 60} ${if (m % 60 == 1L) "minuto" else "minutos"}"
        val hora = "$h ${if (h == 1L) "hora" else "horas"}"
        return if (h == 0L) min else if (m % 60 == 0L) hora else "$hora y $min"
    }
}
