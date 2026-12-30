package io.github.yokyznt.sapo.core

import kotlin.test.Test
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class FrenoTest {
    @Test
    fun sendingIsLeftToTheOwner() {
        listOf("Enviar", " enviar mensaje", "Send", "Publicar", "Post", "Llamar", "Videollamada").forEach { assertTrue(Freno.toque(it), it) }
        listOf("Buscar", "Mensajes enviados", "Reproducir", "Posts guardados", "Pausar", "Siguiente", "").forEach { assertFalse(Freno.toque(it), it) }
        assertTrue(Freno.enter(listOf("Hola", "Enviar")))
        assertFalse(Freno.enter(listOf("Buscar", "Enviar comentarios sobre la app")))
    }
}
