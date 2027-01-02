package io.github.yokyznt.sapo.flotante

import android.content.Context
import android.content.Intent
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.app.SearchManager
import android.media.AudioManager
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.provider.AlarmClock
import android.provider.MediaStore
import android.view.KeyEvent
import android.provider.ContactsContract.CommonDataKinds.Phone
import android.provider.Settings
import android.telephony.SmsManager
import io.github.yokyznt.sapo.Agente
import io.github.yokyznt.sapo.Control
import io.github.yokyznt.sapo.Conversa
import io.github.yokyznt.sapo.Enlace
import io.github.yokyznt.sapo.Permisos
import io.github.yokyznt.sapo.Gemini
import io.github.yokyznt.sapo.Llave
import io.github.yokyznt.sapo.Store
import io.github.yokyznt.sapo.Sugeridor
import io.github.yokyznt.sapo.core.Borrador
import io.github.yokyznt.sapo.core.Command
import io.github.yokyznt.sapo.core.Contacto
import io.github.yokyznt.sapo.core.Contacts
import io.github.yokyznt.sapo.core.Manos
import io.github.yokyznt.sapo.core.Platica
import io.github.yokyznt.sapo.core.Sugerencia
import io.github.yokyznt.sapo.core.Turno
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.net.URLEncoder
import java.text.Normalizer
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToInt

class Ejecutor(private val ctx: Context) : Manos {
    private val diario = Diario(ctx)

    override fun avisoSolo(c: Command.AutoReply): String? = diario.aviso(c)

    override suspend fun sugerir(quien: String): Sugerencia = withContext(Dispatchers.IO) { Sugeridor.paraVoz(ctx, quien) }

    override suspend fun contestar(chat: String, texto: String): String {
        diario.contestar(chat, texto)?.let { return it }
        val k = contacto(chat) ?: return "Ya no puedo contestarle desde aquí. Ábrelo en WhatsApp."
        return whatsapp(k, texto)
    }

    override suspend fun contacto(quien: String): Contacto? = withContext(Dispatchers.IO) { runCatching { buscar(quien) }.getOrNull() }

    override fun olvidar() = platica.olvidar()

    private fun buscar(quien: String): Contacto? {
        val filas = LinkedHashMap<String, MutableList<Triple<String, Int, Boolean>>>()
        ctx.contentResolver.query(
            Phone.CONTENT_URI,
            arrayOf(Phone.DISPLAY_NAME, Phone.NUMBER, Phone.TYPE, Phone.IS_SUPER_PRIMARY),
            null,
            null,
            null
        )?.use { c ->
            while (c.moveToNext()) {
                val nombre = c.getString(0)?.trim()?.ifBlank { null } ?: continue
                val numero = c.getString(1)?.trim()?.ifBlank { null } ?: continue
                filas.getOrPut(nombre) { mutableListOf() }.add(Triple(numero, c.getInt(2), c.getInt(3) == 1))
            }
        }
        val nombre = Contacts.best(quien, filas.keys.toList()) ?: return null
        val numeros = filas[nombre] ?: return null
        val mejor = numeros.firstOrNull { it.third } ?: numeros.firstOrNull { it.second == Phone.TYPE_MOBILE } ?: numeros.first()
        return Contacto(nombre, mejor.first)
    }

    override fun llamar(k: Contacto): String = abrir(
        Intent(Intent.ACTION_CALL, Uri.fromParts("tel", k.numero, null)),
        "Llamando a ${k.nombre}",
        "No pude marcarle a ${k.nombre}"
    )

    override fun sms(k: Contacto, texto: String): String = if (texto.isBlank()) abrir(
        Intent(Intent.ACTION_SENDTO, Uri.fromParts("smsto", k.numero, null)),
        "Te abrí los mensajes con ${k.nombre}",
        "No encontré la app de mensajes"
    ) else runCatching {
        val sm = (if (Build.VERSION.SDK_INT >= 31) ctx.getSystemService(SmsManager::class.java) else null)
            ?: @Suppress("DEPRECATION") SmsManager.getDefault()
        val partes = sm.divideMessage(texto)
        if (partes.size > 1) sm.sendMultipartTextMessage(k.numero, null, partes, null, null)
        else sm.sendTextMessage(k.numero, null, texto, null, null)
        "Listo, le mandé el mensaje a ${k.nombre}"
    }.getOrElse { "No pude mandar el mensaje. ${it.message.orEmpty()}".trim() }

    override fun whatsapp(k: Contacto, texto: String): String {
        val numero = numeroWa(k.numero) ?: return "El número de ${k.nombre} no me cuadra para WhatsApp"
        val url = "https://wa.me/$numero" + if (texto.isBlank()) "" else "?text=" + URLEncoder.encode(texto, "UTF-8").replace("+", "%20")
        val base = Intent(Intent.ACTION_VIEW, Uri.parse(url))
        for (paquete in listOf("com.whatsapp", "com.whatsapp.w4b", null)) {
            val i = Intent(base).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            if (paquete != null) i.setPackage(paquete)
            if (runCatching { ctx.startActivity(i) }.isSuccess) return "Te dejé el mensaje listo para ${k.nombre}; tú le das enviar"
        }
        return "No encontré WhatsApp"
    }

    fun numeroWa(crudo: String): String? {
        val mas = crudo.trim().startsWith("+")
        var d = crudo.filter { it.isDigit() }
        if (d.startsWith("00")) d = d.drop(2)
        if (!mas && (d.startsWith("044") || d.startsWith("045")) && d.length == 13) d = d.drop(3)
        if (d.startsWith("521") && d.length == 13) d = "52" + d.drop(3)
        if (!mas && d.length == 10) d = "52$d"
        return d.takeIf { it.length in 11..15 }
    }

    override suspend fun hacer(c: Command): String = when (c) {
        is Command.OpenApp -> abrirApp(c.name)
        is Command.Alarm -> alarma(c)
        is Command.Timer -> temporizador(c.seconds)
        is Command.Torch -> linterna(c.on)
        is Command.Volume -> volumen(c.level)
        is Command.Settings -> ajuste(c.panel)
        is Command.Time -> hora()
        is Command.Battery -> pila()
        is Command.Pc -> pc(c.text)
        is Command.Chat -> platicar(c.text) {}
        is Command.Call, is Command.Sms, is Command.WhatsApp, is Command.Draft -> "Eso necesita que me confirmes"
        is Command.Screen -> pantalla(c.action)
        is Command.Tap -> tocar(c.target)
        is Command.Scroll -> sinAcceso() ?: if (Control.deslizar(c.down)) "Va" else "No hay nada que deslizar aquí"
        is Command.Type -> sinAcceso() ?: if (Control.escribir(c.text)) "Escrito" else "No encontré dónde escribir"
        Command.ReadScreen -> leer()
        is Command.Music -> musica(c.what)
        is Command.Media -> medio(c.action)
        is Command.ReadChats -> leerChats(c)
        Command.Hush -> ""
        is Command.AutoReply -> diario.solo(c)
        is Command.Suggest, is Command.Reply -> "Eso necesita que me confirmes"
        Command.Answered -> diario.contestado()
        Command.Date -> diario.fecha()
        is Command.Chance -> diario.suerte(c)
        Command.Storage -> diario.espacio()
        Command.Song -> diario.cancion()
        is Command.Note -> diario.anotar(c.text)
        is Command.Notes -> diario.notas(c.dropLast)
        is Command.Remind -> diario.recordar(c)
        is Command.Reminders -> diario.recordatorios(c.clear)
        Command.Missed -> diario.perdidos()
        is Command.Said -> diario.dijo(c.who) ?: "No he visto mensajes de ${c.who}."
        is Command.Weather -> diario.clima(c)
        is Command.Lookup -> diario.buscar(c.what)
        is Command.Used -> withContext(Dispatchers.IO) { diario.uso(c.app) }
        is Command.Agent -> Agente.hacer(ctx, c.goal) { abrirApp(it) }
    }

    private fun sinAcceso(): String? {
        if (Control.listo()) return null
        Permisos.abrirAccesibilidad(ctx)
        return "Actívame en Accesibilidad → Sapo para poder mover tu cel"
    }

    private fun pantalla(accion: String): String {
        sinAcceso()?.let { return it }
        val ok = Control.global(accion)
        return when {
            !ok && (accion == Command.Screen.SCREENSHOT || accion == Command.Screen.LOCK) && Build.VERSION.SDK_INT < 28 -> "Tu Android es muy viejito para eso"
            !ok -> "No pude"
            accion == Command.Screen.SCREENSHOT -> "Captura tomada"
            accion == Command.Screen.LOCK -> "Bloqueado"
            else -> "Va"
        }
    }

    private suspend fun tocar(objetivo: String): String {
        sinAcceso()?.let { return it }
        var n = Control.buscar(objetivo)
        val rumbo = listOf(true, true, true, false, false, false, false, false, false)
        for (abajo in rumbo) {
            if (n != null || !Control.deslizar(abajo)) break
            kotlinx.coroutines.delay(700)
            n = Control.buscar(objetivo)
        }
        if (n == null) return "No veo «$objetivo» en la pantalla"
        return if (Control.tocar(n)) "Toqué «${n.texto.substringBefore(" / ").take(40)}»" else "No pude tocarlo"
    }

    private suspend fun leer(): String {
        sinAcceso()?.let { return it }
        val texto = Control.textoPantalla().ifEmpty { return "No veo texto en la pantalla" }
        val key = withContext(Dispatchers.IO) { Llave.leer(ctx) } ?: return texto.take(220)
        val prompt = "Eres el Sapo. Dile a tu dueño en dos frases cortas, en español de México, qué hay en su pantalla. " +
            "No leas números de cuenta, contraseñas ni códigos.\n\nTexto visible: $texto"
        return runCatching { Gemini.generar(key, Store.ajustes.modelo, prompt) }.getOrElse { texto.take(220) }
            .replace(Regex("[*_#`]"), "").trim()
    }

    private fun abrir(i: Intent, ok: String, mal: String): String =
        if (runCatching { ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }.isSuccess) ok else mal

    private fun plano(s: String) = Normalizer.normalize(s, Normalizer.Form.NFD)
        .replace(Regex("\\p{M}+"), "")
        .lowercase()
        .filter { it.isLetterOrDigit() }

    private fun abrirApp(nombre: String): String {
        val pm = ctx.packageManager
        val apps = pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
            .filter { it.activityInfo.packageName != ctx.packageName || plano(nombre) == "sapo" }
        val porNombre = apps.groupBy { it.loadLabel(pm).toString() }
        val buscado = plano(nombre)
        val elegido = porNombre.keys.firstOrNull { plano(it) == buscado }
            ?: Contacts.best(nombre, porNombre.keys.toList())
            ?: porNombre.keys.filter { buscado.length >= 3 && plano(it).contains(buscado) }.singleOrNull()
            ?: return "No encontré la app «$nombre»"
        val ri = porNombre.getValue(elegido).first()
        val i = Intent(Intent.ACTION_MAIN)
            .addCategory(Intent.CATEGORY_LAUNCHER)
            .setClassName(ri.activityInfo.packageName, ri.activityInfo.name)
            .addFlags(Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED)
        return abrir(i, "Abriendo $elegido", "No pude abrir $elegido")
    }

    private fun alarma(c: Command.Alarm): String {
        val i = Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, c.hour)
            .putExtra(AlarmClock.EXTRA_MINUTES, c.minute)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        c.label?.takeIf { it.isNotBlank() }?.let { i.putExtra(AlarmClock.EXTRA_MESSAGE, it) }
        return abrir(i, "Alarma lista para las ${hhmm(c.hour, c.minute)}", "No encontré la app de alarmas")
    }

    private fun temporizador(s: Int): String {
        val i = Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, s.coerceIn(1, 86_400))
            .putExtra(AlarmClock.EXTRA_MESSAGE, "Sapito")
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        return abrir(i, "Temporizador de ${duracion(s)} corriendo", "No encontré la app de temporizador")
    }

    private fun duracion(s: Int): String {
        val h = s / 3600
        val m = (s % 3600) / 60
        val seg = s % 60
        return listOfNotNull(
            h.takeIf { it > 0 }?.let { "$it ${if (it == 1) "hora" else "horas"}" },
            m.takeIf { it > 0 }?.let { "$it ${if (it == 1) "minuto" else "minutos"}" },
            seg.takeIf { it > 0 }?.let { "$it ${if (it == 1) "segundo" else "segundos"}" }
        ).joinToString(" y ").ifBlank { "$s segundos" }
    }

    private fun linterna(on: Boolean): String = runCatching {
        val cm = ctx.getSystemService(CameraManager::class.java)
        val id = cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
            ?: return "Tu cel no tiene linterna"
        cm.setTorchMode(id, on)
        if (on) "Linterna prendida" else "Linterna apagada"
    }.getOrElse { "No pude con la linterna; ¿la cámara está ocupada?" }

    private fun volumen(nivel: Int?): String {
        val am = ctx.getSystemService(AudioManager::class.java)
        val s = AudioManager.STREAM_MUSIC
        val max = am.getStreamMaxVolume(s)
        when (nivel) {
            null -> am.adjustStreamVolume(s, AudioManager.ADJUST_SAME, AudioManager.FLAG_SHOW_UI)
            Command.Volume.UP -> am.adjustStreamVolume(s, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI)
            Command.Volume.DOWN -> am.adjustStreamVolume(s, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
            else -> runCatching {
                am.setStreamVolume(s, (nivel.coerceIn(0, 100) * max / 100f).roundToInt(), AudioManager.FLAG_SHOW_UI)
            }
        }
        val pct = if (max > 0) am.getStreamVolume(s) * 100 / max else 0
        return when (nivel) {
            null -> "El volumen está en $pct%"
            Command.Volume.UP -> "Le subí: $pct%"
            Command.Volume.DOWN -> "Le bajé: $pct%"
            else -> "Volumen al $pct%"
        }
    }

    private fun ajuste(panel: String): String {
        val p = plano(panel)
        val (i, que) = when {
            p.contains("blue") -> Intent(Settings.ACTION_BLUETOOTH_SETTINGS) to "el Bluetooth"
            p.contains("wifi") || p.contains("wi") && p.contains("fi") ->
                (if (Build.VERSION.SDK_INT >= 29) Intent(Settings.Panel.ACTION_WIFI) else Intent(Settings.ACTION_WIFI_SETTINGS)) to "el wifi"
            p.contains("internet") || p.contains("datos") || p.contains("red") ->
                (if (Build.VERSION.SDK_INT >= 29) Intent(Settings.Panel.ACTION_INTERNET_CONNECTIVITY) else Intent(Settings.ACTION_WIRELESS_SETTINGS)) to "el internet"
            p.contains("vol") || p.contains("sonido") ->
                (if (Build.VERSION.SDK_INT >= 29) Intent(Settings.Panel.ACTION_VOLUME) else Intent(Settings.ACTION_SOUND_SETTINGS)) to "el volumen"
            p.contains("nfc") ->
                (if (Build.VERSION.SDK_INT >= 29) Intent(Settings.Panel.ACTION_NFC) else Intent(Settings.ACTION_NFC_SETTINGS)) to "el NFC"
            p.contains("avion") || p == "airplane" -> Intent(Settings.ACTION_AIRPLANE_MODE_SETTINGS) to "el modo avión"
            p.contains("pantalla") || p.contains("brillo") || p == "display" -> Intent(Settings.ACTION_DISPLAY_SETTINGS) to "la pantalla"
            p.contains("bateria") || p.contains("pila") -> Intent(Intent.ACTION_POWER_USAGE_SUMMARY) to "la batería"
            p.contains("ubicacion") || p.contains("gps") || p == "location" -> Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS) to "la ubicación"
            else -> Intent(Settings.ACTION_SETTINGS) to "los ajustes"
        }
        return abrir(i, "Te abrí $que", "No pude abrir $que")
    }

    private fun hhmm(h: Int, m: Int) = "%d:%02d".format(if (h % 12 == 0) 12 else h % 12, m) + " " + parteDelDia(h)

    private fun parteDelDia(h: Int) = when (h) {
        in 0..5 -> "de la madrugada"
        in 6..11 -> "de la mañana"
        in 12..18 -> "de la tarde"
        else -> "de la noche"
    }

    private fun hora(): String {
        val t = LocalTime.now()
        val h12 = if (t.hour % 12 == 0) 12 else t.hour % 12
        val m = "%02d".format(t.minute)
        return (if (h12 == 1) "Es la $h12:$m " else "Son las $h12:$m ") + parteDelDia(t.hour) + ""
    }

    private fun pila(): String {
        val bm = ctx.getSystemService(BatteryManager::class.java)
        val pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        if (pct !in 0..100) return "No pude ver la pila"
        val cargando = bm.isCharging
        return buildString {
            append("Traes $pct% de pila")
            if (cargando) append(" y estás cargando")
            else if (pct <= 20) append(". ¡Cárgame tantito!")
        }
    }

    private suspend fun pc(texto: String): String {
        if (Store.ajustes.pc == null) return "Aún no me vinculas con tu PC; hazlo en Ajustes › Tu PC"
        return Enlace.preguntar(texto) ?: "No estoy conectado a tu PC"
    }

    override suspend fun platicar(texto: String, trozo: suspend (String) -> Unit): String {
        val key = withContext(Dispatchers.IO) { Llave.leer(ctx) }
            ?: return "Para platicar necesito tu key de Gemini; ponla en Ajustes."
        val cuando = LocalDateTime.now().format(DateTimeFormatter.ofPattern("EEEE d 'de' MMMM, H:mm", Locale.forLanguageTag("es-MX")))
        val dicho = try {
            Conversa.decir(key, Platica.sistema(cuando), platica.con(texto, System.currentTimeMillis()), trozo)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return if (e.message.orEmpty().startsWith("Gemini 4")) "Tu key de Gemini no me dejó contestar; revísala en Ajustes." else "No me llegó la respuesta. Revisa tu internet y dime otra vez."
        }
        val limpio = dicho.replace(Regex("[*_#`]"), "").trim()
        platica.guardar(texto, limpio, System.currentTimeMillis())
        return limpio
    }

    override suspend fun redactar(quien: String, tema: String): String? = borrador(Borrador.pedir(quien, tema))

    override suspend fun cambiar(quien: String, texto: String, cambio: String): String? = borrador(Borrador.cambiar(quien, texto, cambio))

    private suspend fun borrador(prompt: String): String? {
        val key = withContext(Dispatchers.IO) { Llave.leer(ctx) } ?: return null
        return try {
            Borrador.limpio(Conversa.decir(key, Borrador.SISTEMA, listOf(Turno(true, prompt))) {})
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            null
        }
    }

    private fun tecla(codigo: Int) {
        val am = ctx.getSystemService(AudioManager::class.java)
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, codigo))
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, codigo))
    }

    private suspend fun musica(que: String): String {
        val am = ctx.getSystemService(AudioManager::class.java)
        if (que.isEmpty()) {
            tecla(KeyEvent.KEYCODE_MEDIA_PLAY)
            repeat(8) {
                kotlinx.coroutines.delay(250)
                if (am.isMusicActive) return "Va, música"
            }
        }
        val i = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH)
            .putExtra(MediaStore.EXTRA_MEDIA_FOCUS, if (que.isEmpty()) "vnd.android.cursor.item/*" else "vnd.android.cursor.item/artist")
            .putExtra(SearchManager.QUERY, que)
        if (que.isNotEmpty()) i.putExtra(MediaStore.EXTRA_MEDIA_ARTIST, que)
        return abrir(i, if (que.isEmpty()) "Te abrí la música" else "Busco $que", "No encontré con qué poner música")
    }

    private fun medio(accion: String): String {
        val (codigo, dicho) = when (accion) {
            Command.Media.PAUSE -> KeyEvent.KEYCODE_MEDIA_PAUSE to "Pausada"
            Command.Media.NEXT -> KeyEvent.KEYCODE_MEDIA_NEXT to "Va la siguiente"
            Command.Media.PREVIOUS -> KeyEvent.KEYCODE_MEDIA_PREVIOUS to "Va la anterior"
            else -> KeyEvent.KEYCODE_MEDIA_PLAY to "Le sigo"
        }
        tecla(codigo)
        return dicho
    }

    private fun leerChats(c: Command.ReadChats): String {
        val quien = c.who
        if (quien == null) {
            Store.noLeer()
            return "Va, ya no te leo mensajes."
        }
        val chat = Contacts.best(quien, Store.conversaciones.keys.toList())
            ?: return "Todavía no veo un chat con $quien. Cuando te escriba, lo prendes en Mensajes."
        Store.leerDe(chat, c.on)
        return when {
            !c.on -> "Va, ya no te leo lo de $chat."
            !Store.ajustes.voz -> "Listo, pero prende mi voz en Ajustes para que te lea lo de $chat."
            else -> "Listo, te leo lo que te escriba $chat."
        }
    }

    companion object {
        private val platica = Platica()
    }
}
