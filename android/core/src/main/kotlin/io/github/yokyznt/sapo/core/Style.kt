package io.github.yokyznt.sapo.core

import java.util.Locale

object Style {
    private val laughRegex = Regex(
        "\\b(?:(?:j+[aeiou]+){2,}j*|(?:[aeiou]?j+[aeiou]+j+[aeiou]*)|(?:js){2,}j?|(?:h+[ae]+){2,}h*|x+d+|lol+|lmao+)\\b",
        RegexOption.IGNORE_CASE
    )
    private val fillerWords = listOf(
        "wey", "guey", "we", "neta", "pues", "bueno", "osea", "va", "sale", "ok", "oki", "oye", "bro",
        "carnal", "chido", "vale", "tipo", "literal", "nmms", "alv", "simon", "nel", "equis", "porfa", "ntp",
        "obvio", "aja", "mmm", "ah", "eh", "este", "bueeno", "dale", "listo", "orale", "ya"
    )

    private val shortWords = listOf(
        "q", "k", "xq", "pq", "porq", "tmb", "tb", "tmbn", "d", "x", "xfa", "pa", "ps", "bn", "dnd", "cdo", "msj", "tqm", "ntc", "nms", "toy", "ta", "aki", "ahi", "tons", "entons", "grax", "salu2"
    )
    private val needAccent = setOf("mas", "asi", "tambien", "estas", "dia", "dias", "aqui", "ahi", "despues", "manana", "adios", "todavia", "alla", "quiza", "ademas", "facil", "ultimo", "numero")
    private val anyMark = Regex("[áéíóúÁÉÍÓÚ]")
    private val plainWord = Regex("[^\\p{L}]+")

    fun mix(a: StyleProfile, b: StyleProfile): StyleProfile {
        if (a.samples <= 0) return b
        if (b.samples <= 0) return a
        val wa = a.samples.toDouble()
        val wb = b.samples.toDouble()
        fun m(x: Double, y: Double) = (x * wa + y * wb) / (wa + wb)
        fun known(x: Double, y: Double) = if (x < 0) y else if (y < 0) x else m(x, y)
        return StyleProfile(
            avgWords = m(a.avgWords, b.avgWords),
            emojiRate = m(a.emojiRate, b.emojiRate),
            topEmojis = rank(a.topEmojis, wa, b.topEmojis, wb, 5),
            lowercaseRate = m(a.lowercaseRate, b.lowercaseRate),
            laugh = if (wb > wa) b.laugh ?: a.laugh else a.laugh ?: b.laugh,
            fillers = rank(a.fillers, wa, b.fillers, wb, 6),
            endsWithPunct = m(a.endsWithPunct, b.endsWithPunct),
            samples = a.samples + b.samples,
            shortcuts = rank(a.shortcuts, wa, b.shortcuts, wb, 6),
            accents = known(a.accents, b.accents),
            opens = known(a.opens, b.opens)
        )
    }

    private fun rank(a: List<String>, wa: Double, b: List<String>, wb: Double, n: Int): List<String> {
        val score = LinkedHashMap<String, Double>()
        a.forEachIndexed { i, x -> score[x] = (score[x] ?: 0.0) + wa / (i + 1) }
        b.forEachIndexed { i, x -> score[x] = (score[x] ?: 0.0) + wb / (i + 1) }
        return score.entries.sortedByDescending { it.value }.take(n).map { it.key }
    }

    fun profile(myMessages: List<String>): StyleProfile {
        val msgs = myMessages.map { it.trim() }.filter { it.isNotEmpty() }
        val n = msgs.size
        if (n == 0) return StyleProfile(0.0, 0.0, emptyList(), 0.0, null, emptyList(), 0.0, 0)
        val avgWords = msgs.sumOf { m -> m.split(Regex("\\s+")).count { it.isNotEmpty() } }.toDouble() / n
        val emojiCounts = HashMap<String, Int>()
        var withEmoji = 0
        for (m in msgs) {
            val e = Text.emojis(m)
            if (e.isNotEmpty()) withEmoji++
            for (x in e) emojiCounts[x] = (emojiCounts[x] ?: 0) + 1
        }
        val topEmojis = emojiCounts.entries.sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .take(5).map { it.key }
        var withLetter = 0
        var lower = 0
        for (m in msgs) {
            val c = m.firstOrNull { it.isLetter() } ?: continue
            withLetter++
            if (c.isLowerCase()) lower++
        }
        val laughCounts = HashMap<String, Int>()
        for (m in msgs) for (r in laughRegex.findAll(m)) {
            val k = r.value.lowercase(Locale.ROOT)
            laughCounts[k] = (laughCounts[k] ?: 0) + 1
        }
        val laugh = laughCounts.entries.sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .firstOrNull()?.key
        val fillerCounts = HashMap<String, Int>()
        for (m in msgs) {
            val ws = Text.words(m).toSet()
            for (f in fillerWords) if (f in ws) fillerCounts[f] = (fillerCounts[f] ?: 0) + 1
        }
        val minCount = maxOf(2, (n * 0.03).toInt())
        val fillers = fillerCounts.entries.filter { it.value >= minCount }
            .sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .take(6).map { it.key }
        val shortCounts = HashMap<String, Int>()
        var need = 0
        var marked = 0
        for (m in msgs) {
            val ws = plainWord.split(m.lowercase()).filter { it.isNotEmpty() }
            for (w in ws) if (Text.fold(w) in needAccent) {
                need++
                if (anyMark.containsMatchIn(w) || 'ñ' in w) marked++
            }
            for (w in ws.toSet()) if (w in shortWords) shortCounts[w] = (shortCounts[w] ?: 0) + 1
        }
        val shortcuts = shortCounts.entries.filter { it.value >= minCount }
            .sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .take(6).map { it.key }
        val asks = msgs.filter { '?' in it || '!' in it }
        val punct = msgs.count { it.last() in ".!?…" }
        return StyleProfile(
            avgWords = avgWords,
            emojiRate = withEmoji.toDouble() / n,
            topEmojis = topEmojis,
            lowercaseRate = if (withLetter == 0) 0.0 else lower.toDouble() / withLetter,
            laugh = laugh,
            fillers = fillers,
            endsWithPunct = punct.toDouble() / n,
            samples = n,
            shortcuts = shortcuts,
            accents = if (need < 5) -1.0 else marked.toDouble() / need,
            opens = if (asks.size < 5) -1.0 else asks.count { '¿' in it || '¡' in it }.toDouble() / asks.size
        )
    }

    fun describe(p: StyleProfile): String {
        if (p.samples == 0) return "Sin muestras de estilo: escribe breve, casual y natural."
        val parts = ArrayList<String>()
        val len = when {
            p.avgWords < 5 -> "mensajes muy cortos"
            p.avgWords < 12 -> "mensajes cortos"
            p.avgWords < 25 -> "mensajes de longitud media"
            else -> "mensajes largos"
        }
        parts.add("$len (unas ${Math.round(p.avgWords)} palabras en promedio)")
        parts.add(
            when {
                p.lowercaseRate >= 0.7 -> "casi siempre empieza en minúscula"
                p.lowercaseRate >= 0.4 -> "a veces empieza en minúscula"
                else -> "suele empezar con mayúscula"
            }
        )
        parts.add(
            when {
                p.endsWithPunct >= 0.6 -> "suele cerrar con punto o signo"
                p.endsWithPunct >= 0.25 -> "a veces cierra con puntuación"
                else -> "casi nunca pone punto final"
            }
        )
        if (p.emojiRate >= 0.05 && p.topEmojis.isNotEmpty()) {
            parts.add("usa emojis en ${Math.round(p.emojiRate * 100)}% de sus mensajes, sobre todo ${p.topEmojis.joinToString(" ")}")
        } else {
            parts.add("casi no usa emojis")
        }
        if (p.shortcuts.isNotEmpty()) parts.add("abrevia: ${p.shortcuts.joinToString(", ")}")
        if (p.accents >= 0) parts.add(if (p.accents < 0.3) "casi no pone acentos" else if (p.accents < 0.7) "a veces olvida los acentos" else "sí pone acentos")
        if (p.opens >= 0) parts.add(if (p.opens < 0.3) "no abre con ¿ ni ¡, solo cierra" else "suele abrir con ¿ y ¡")
        if (p.laugh != null) parts.add("se ríe escribiendo \"${p.laugh}\"")
        if (p.fillers.isNotEmpty()) parts.add("muletillas frecuentes: ${p.fillers.joinToString(", ")}")
        return "Estilo (de ${p.samples} mensajes): " + parts.joinToString("; ") + "."
    }
}
