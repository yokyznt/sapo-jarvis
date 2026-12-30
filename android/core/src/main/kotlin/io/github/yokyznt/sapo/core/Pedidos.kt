package io.github.yokyznt.sapo.core

internal object Pedidos {
    private const val DO = "(?:contesta|contestale|contestales|contestar|contestarle|responde|respondele|respondeles|responder|responderle)"
    private const val HOW = "(?:tu|siempre|solo|solito|por mi|automaticamente|en automatico)"
    private const val MSGS = "(?:(?:mis|los|todos mis) )?(?:mensajes?|whats|whatsapps?|chats?)"

    private val onHead = Regex("^$DO((?: $HOW)+) (?:a|al) (.+?)((?: $HOW)*)$")
    private val onTail = Regex("^$DO (?:a|al) (.+?)((?: $HOW)+)$")
    private val onAll = Regex("^$DO((?: $HOW)*) $MSGS((?: $HOW)+)$|^$DO((?: $HOW)+) $MSGS$|^$DO (?:solo|solito|en automatico|automaticamente)$")
    private val off = Regex(
        "^(?:ya )?no (?:le |les )?(?:contestes|respondas)(?: mas)?(?: $HOW)*(?: $MSGS)?(?: $HOW)*(?: (?:a|al) (.+?))?(?: $HOW)*$|" +
            "^deja de (?:contestar|responder)(?:le|les)?(?: $HOW)*(?: $MSGS)?(?: $HOW)*(?: (?:a|al) (.+?))?(?: $HOW)*$"
    )
    private val suggest = Regex(
        "^(?:que|q|k) (?:le|les) (?:contesto|respondo|pongo) (?:a|al) (.+)$|^(?:ayudame a |ayudame con )(?:contestarle|responderle|contestar|responder) (?:a|al) (.+)$|" +
            "^(?:sugiereme|dame) (?:que contestarle|que responderle|una respuesta) (?:a|al|para) (.+)$"
    )
    private val log = Regex(
        "^(?:que|q|a quien|a quienes) (?:les? )?(?:has )?(?:contestaste|respondiste|contestado|respondido)(?: (?:por mi|solo|tu|hoy))*$|" +
            "^a quien(?:es)? les? (?:contestas|respondes)(?: (?:por mi|solo))*$"
    )

    private val date = Regex("^(?:(?:que|q) (?:dia|fecha) es(?: hoy)?|a cuant[oa]s? estamos(?: hoy)?|en que (?:dia|fecha) estamos|(?:cual es )?la fecha(?: de hoy)?)$")
    private val dice = Regex("^(?:tira|lanza|avienta|echa)(?:me)? (?:un|el|los|unos) dados?$")
    private val coin = Regex("^(?:tira|lanza|avienta|echa)(?:me)? (?:una|la) moneda$|^(?:echa(?:mos)? )?(?:un )?volado$|^aguila o sol$|^cara o cruz$")
    private val number = Regex("^(?:(?:dime|dame|elige|escoge|piensa)(?: en)? )?(?:un )?numero (?:al azar )?(?:del|de|entre)(?: el)? (\\d{1,6}) (?:al?|y|hasta)(?: el)? (\\d{1,6})$")
    private val storage = Regex("^cuanto (?:espacio|almacenamiento|memoria)(?: libre)? (?:me |le )?(?:queda|tengo)(?: libre)?(?: (?:en|al) (?:el |mi )?(?:cel|celular|telefono))?$")
    private val song = Regex("^(?:que|cual) (?:cancion|rola|musica) (?:es (?:esta|esa|la que (?:suena|esta sonando))|esta sonando|suena|estoy (?:escuchando|oyendo))$|^como se llama (?:esta|esa|la) (?:cancion|rola)(?: que (?:suena|esta sonando))?$|^quien canta (?:esta|esa|esto)(?: cancion| rola)?$")

    private val noteAdd = Regex("^(?:anota|anotame|apunta|apuntame|toma nota(?: de)?|(?:haz|hazme|guarda|guardame|crea|agrega) una nota(?: de| con| que diga)?)(?: que| esto)?[ :,]+(.+)$")
    private val noteList = Regex("^(?:(?:que|cuales) notas tengo|cuales son mis notas|(?:lee|leeme|dime|ensename|muestrame) (?:mis|las) notas|mis notas)$")
    private val noteDrop = Regex("^(?:borra|borrame|elimina|quita) (?:mi |la )?ultima nota$")
    private val remindList = Regex("^(?:que|cuales) recordatorios tengo$|^(?:lee|leeme|dime|ensename|muestrame) (?:mis|los) recordatorios$|^mis recordatorios$")
    private val remindDrop = Regex("^(?:borra|cancela|quita|elimina)(?:me)? (?:todos )?(?:mis|los) recordatorios$")

    private val missed = Regex(
        "^(?:de )?(?:que|q) me (?:perdi|he perdido)$|^quien(?:es)? me (?:escribio|escribieron|hablo|ha escrito|han escrito|mando mensajes?|mandaron mensajes?)(?: hoy)?$|" +
            "^(?:que mensajes tengo|tengo mensajes(?: nuevos)?|hay mensajes(?: nuevos)?)$"
    )
    private val said = Regex(
        "^(?:que|q) me (?:dijo|escribio|mando|puso|contesto|dijeron|escribieron|mandaron) (?:(?:en|el) )?(.+)$|" +
            "^(?:lee|leeme|dime|ensename) (?:el |los )?ultimos? mensajes? (?:de|del) (.+)$|^(?:lee|leeme) (?:el|mi) chat (?:de|del|con) (.+)$"
    )
    private val notWho = Regex("^(?:la|mi|una?) (?:pc|compu|pantalla|vez|dia)\\b|^(?:ayer|hoy|ese|esa)\\b")

    private const val WHEN = "(?: (hoy|manana|ahorita|al rato))?"
    private val weather = Regex(
        "^(?:(?:como (?:esta|va a estar|estara)|dime|dame) el (?:clima|tiempo|pronostico)|(?:que|cual es el) clima(?: (?:hace|hay|va a hacer|tenemos))?|(?:el )?clima|" +
            "(?:va a|ira a) llover|que temperatura (?:hace|hay)|a cuantos grados estamos|(?:hace|va a hacer) (?:frio|calor)|necesito (?:paraguas|sueter|chamarra))$WHEN(?: en (.+?))?$WHEN$"
    )
    private val look = Regex("^(?:(?:busca|buscame|investiga|checa|consulta) en (?:internet|google|la web)|investiga|investigame|googlea|googleame) (.+)$")
    private val lookSelf = Regex(
        "^(?:(?:a |en )?cuanto (?:esta|anda|cuesta|vale) (?:el dolar|el euro|el bitcoin|la gasolina)|(?:que|cuales son las) noticias.*|(?:ultimas )?noticias (?:de|del|sobre) .+|" +
            "quien (?:gano|va ganando) .+|como (?:quedo|quedaron|va) (?:el partido|el juego|la final) ?.*|cuando (?:juega|sale|se estrena) .+)$"
    )
    private val used = Regex("^cuanto(?: tiempo)? (?:llevo|he usado|use|he estado|he pasado|pase)(?: hoy)? (?:en |usando |viendo |jugando )?(?:el |la |mi )?(.+?)(?: hoy)?$")
    private val usedAll = Regex("^en que se me (?:fue|ha ido) el dia$|^(?:que|cuales) apps (?:he usado|use|uso)(?: mas)?(?: hoy)?$|^cuanto(?: tiempo)? (?:llevo|he estado|he usado)(?: hoy)? (?:en |usando )?(?:el|mi) (?:cel|celular|telefono)(?: hoy)?$")
    private val notApp = Regex("^(?:aqui|esperando|despiert[oa]|sin|de|en|con|casa|la escuela|clases?|fila)\\b")

    fun parse(f: String, cut: (IntRange) -> String): Command? {
        fun MatchResult.first() = groups.drop(1).firstOrNull { it != null }?.let { cut(it.range) }.orEmpty()
        val siempre = Regex("\\bsiempre\\b").containsMatchIn(f)
        off.find(f)?.let { return Command.AutoReply(it.first(), false) }
        onAll.find(f)?.let { return Command.AutoReply("", true, siempre) }
        onHead.find(f)?.let { return Command.AutoReply(cut(it.groups[2]!!.range), true, siempre) }
        onTail.find(f)?.let { return Command.AutoReply(cut(it.groups[1]!!.range), true, siempre) }
        suggest.find(f)?.let { return Command.Suggest(it.first()) }
        if (log.matches(f)) return Command.Answered
        if (date.matches(f)) return Command.Date
        if (dice.matches(f)) return Command.Chance(1, 6)
        if (coin.matches(f)) return Command.Chance(0, 1)
        number.find(f)?.let {
            val a = it.groupValues[1].toInt()
            val b = it.groupValues[2].toInt()
            if (a < b) return Command.Chance(a, b)
        }
        if (storage.matches(f)) return Command.Storage
        if (song.matches(f)) return Command.Song
        noteAdd.find(f)?.let { return Command.Note(it.first()) }
        if (noteList.matches(f)) return Command.Notes(false)
        if (noteDrop.matches(f)) return Command.Notes(true)
        if (remindList.matches(f)) return Command.Reminders(false)
        if (remindDrop.matches(f)) return Command.Reminders(true)
        if (missed.matches(f)) return Command.Missed
        said.find(f)?.let { m -> m.first().takeIf { it.isNotEmpty() && !notWho.containsMatchIn(llano(it)) }?.let { return Command.Said(it) } }
        weather.find(f)?.let { m ->
            return Command.Weather(m.groups[2]?.let { cut(it.range) }.orEmpty(), m.groupValues[1] == "manana" || m.groupValues[3] == "manana")
        }
        look.find(f)?.let { return Command.Lookup(it.first()) }
        if (lookSelf.matches(f)) return Command.Lookup(cut(f.indices))
        if (usedAll.matches(f)) return Command.Used("")
        used.find(f)?.let { m -> m.first().takeIf { it.isNotEmpty() && !notApp.containsMatchIn(llano(it)) }?.let { return Command.Used(it) } }
        return null
    }
}
