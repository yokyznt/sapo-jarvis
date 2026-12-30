package io.github.yokyznt.sapo.core

enum class Riesgo(val nombre: String) {
    Codigo("trae un código o una contraseña"),
    Dinero("habla de dinero"),
    Lugar("pregunta dónde estás"),
    Urgente("parece urgente"),
    Cita("es un plan o una cita"),
    Intimo("es un tema personal"),
    Documento("pide documentos"),
    Bot("pregunta si eres tú"),
    Enlace("trae un enlace"),
    Vida("pregunta algo que solo tú sabes"),
    Archivo("es audio, foto o archivo");

    companion object {
        private val codigo = Regex("\\b(?:codigos?|contrasenas?|password|otp|nip|cvv|token|clave|pin|verificacion)\\b")
        private val soloNumeros = Regex("^[\\d\\s-]{4,}$")
        private val pesos = Regex("\\$\\s?\\d|\\d\\s?(?:pesos|varos|mxn|usd|dolares)\\b", RegexOption.IGNORE_CASE)
        private val enlace = Regex("https?://|www\\.", RegexOption.IGNORE_CASE)
        private val archivo = Regex("^\\s*(?:🎤|📷|📹|🎥|📄|📍|👤|🎵|GIF\\b|Sticker\\b)|^\\s*(?:mensaje de voz|nota de voz|foto|video|documento|ubicaci[oó]n|contacto)(?:\\s*\\([\\d:]+\\))?\\s*$", RegexOption.IGNORE_CASE)
        private val temas = listOf(
            Dinero to "dinero|lana|feria|varos|pesos|depositas?|depositame|deposito|depositar|transferencia|transfiere\\w*|transferir|prestas?|prestame|prestamo|prestarme|tarjeta|clabe|spei|me debes|te debo|pagas|pagame|pagar|pagaste|pago|cobr\\w+|cuenta de banco|numero de cuenta",
            Lugar to "donde (?:estas|vives|andas|te encuentras|queda tu casa)|tu direccion|tu ubicacion|(?:manda|pasa|mandame|pasame|comparte)\\w* (?:la |tu )?(?:direccion|ubicacion)|por donde (?:vas|vienes)|ya llegaste|quien esta contigo|estas sol[oa]",
            Urgente to "urge|urgente|urgencia|emergencia|hospital|ambulancia|policia|accidente|chocaron|choque|murio|fallecio|velorio|auxilio|ayudame|ayuda por favor|me siento mal|esta grave|doctor|suicid\\w+|matar\\w*|amenaz\\w+|llamame|marcame|contesta el tel\\w*",
            Cita to "nos vemos|vienes|vas a (?:venir|ir)|puedes venir|podrias venir|quedamos|paso por ti|te (?:veo|espero|recojo)|(?:a|como a) que hora|confirmas?|cuento contigo|vamos (?:a|al|por|hoy|manana)|jalas|te lanzas|se arma|salimos|puedes (?:manana|hoy|el|a las)|me acompanas|tienes tiempo",
            Intimo to "te amo|terminamos|cortamos|tenemos que hablar|embarazad\\w+|infiel|enganaste|ya no quiero (?:nada|estar)|sexo|nudes|pack|estas enojad[oa]|que tenemos",
            Documento to "ine|curp|rfc|acta|pasaporte|contrato|factura|estado de cuenta",
            Bot to "eres (?:un |una )?(?:bot|robot|ia|maquina|inteligencia artificial)|es (?:un )?bot|eres tu|si eres tu|quien (?:es|eres|contesta)|por que (?:el|ese) robot"
        ).map { (r, p) -> r to Regex("\\b(?:$p)\\b") }

        private val vida = Regex(
            "\\bya (?:(?:te|lo|la|los|las|le|me) )?(?!(?:ch|tr|ex|as)iste\\b)\\w+[ai]ste\\b|" +
                "\\b(?!(?:chiste|triste|existe|asiste|insiste|consiste|traste|contraste|baste)\\b)\\w+[ai]ste\\b"
        )
        private val gusto = Regex("\\bte (?:fue|gusto|salio|quedo|dijo|dijeron|dieron|late|gustaria)\\b")
        private val yaHizo = Regex("\\bya (?:(?:te|lo|la|los|las|le|me) )?(?!(?:ch|tr|ex|as)iste\\b)\\w+[ai]ste\\b")

        private val acepta = Regex(
            "\\b(?:ya voy|voy para alla|voy en camino|ahi (?:estoy|estare|nos vemos|llego)|nos vemos|te veo|llego (?:a|en)|paso por ti|cuenta conmigo|" +
                "te (?:lo|la|los|las) (?:mando|paso|llevo|presto|pago)|te (?:deposito|transfiero|pago|presto|prometo|confirmo)|prometo|confirmo|acepto|si voy|claro que voy|a las? \\d)\\b"
        )
        private val correo = Regex("\\S+@\\S+\\.\\S+")

        private val nada = setOf(
            "ok", "oki", "okey", "okay", "va", "vale", "sale", "dale", "listo", "gracias", "grax", "graciass", "muchas", "de", "nada", "si", "sip",
            "simon", "no", "nop", "nel", "jaja", "xd", "lol", "bye", "adios", "ntp", "perfecto", "excelente", "orale", "aja", "mmm", "ah", "oh", "wow",
            "bueno", "ya", "zas", "arre", "igualmente", "descansa", "sticker", "gif"
        )
        private val risa = Regex("^(?:[ja]{3,}|[je]{3,}|[ji]{3,}|[js]{3,}|[ha]{3,}|x+d+|lo+l)$")

        fun entrada(texto: String): Riesgo? {
            if (texto.lines().any { archivo.containsMatchIn(it) }) return Archivo
            val f = llano(texto)
            if (soloNumeros.matches(texto.trim()) || codigo.containsMatchIn(f)) return Codigo
            if (pesos.containsMatchIn(texto)) return Dinero
            temas.firstOrNull { it.second.containsMatchIn(f) }?.let { return it.first }
            if (enlace.containsMatchIn(texto)) return Enlace
            return if (yaHizo.containsMatchIn(f) || '?' in texto && (vida.containsMatchIn(f) || gusto.containsMatchIn(f))) Vida else null
        }

        fun salida(texto: String): Riesgo? {
            val f = llano(texto)
            return when {
                enlace.containsMatchIn(texto) || correo.containsMatchIn(texto) -> Enlace
                codigo.containsMatchIn(f) || texto.count { it.isDigit() } >= 6 -> Codigo
                pesos.containsMatchIn(texto) -> Dinero
                acepta.containsMatchIn(f) -> Cita
                else -> null
            }
        }

        fun sobra(texto: String): Boolean {
            if ('?' in texto) return false
            val palabras = llano(texto).split(" ").filter { it.isNotEmpty() }
            return palabras.size <= 5 && palabras.all { it in nada || risa.matches(it) }
        }
    }
}
