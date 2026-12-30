package io.github.yokyznt.sapo.core

object Busqueda {
    private val cambios = listOf(
        "^(?:a |en )?cuanto (?:cuestan?|valen?|esta|estan|salen?|anda) " to "precio mexico",
        "^cuant[oa]s (?:habitantes|personas) (?:tiene|hay en|viven en) " to "poblacion",
        "^cuantos anos tiene " to "edad",
        "^quien(?:es)? (?:gano|ganaron|va ganando) " to "ganador",
        "^como (?:quedo|quedaron|va) " to "resultado",
        "^cuando (?:juega|juegan) " to "proximo partido",
        "^cuando (?:sale|salen|se estrena|estrenan) " to "fecha de lanzamiento",
        "^(?:(?:que|cuales son las|dame las|hay) )?(?:ultimas )?noticias(?: (?:hay|de hoy))?(?: (?:de|del|sobre))? ?(?:hoy|mexico)?$" to "",
        "^(?:ultimas )?noticias (?:de|del|sobre) " to "",
        "^(?:quien(?:es)?|cual(?:es)?|que|donde|como|cuando) (?:es|son|esta|estan|fue) " to "",
        "^(?:cuant[oa]s?|cual|que|como|cuando|donde|si) " to ""
    ).map { (p, extra) -> Regex(p) to extra }
    private val articulo = Regex("^(?:(?:el|la|los|las|un|una|del|de) )+")

    fun claves(que: String): String {
        var s = llano(que)
        var mas = ""
        for ((p, extra) in cambios) if (p.containsMatchIn(s)) {
            s = p.replaceFirst(s, "")
            mas = extra
            break
        }
        return (articulo.replace(s, "").trim() + " " + mas).trim()
    }
}
