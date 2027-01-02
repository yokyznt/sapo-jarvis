package io.github.yokyznt.sapo

import android.content.Context
import io.github.yokyznt.sapo.core.ChatLine
import io.github.yokyznt.sapo.core.Contacts
import io.github.yokyznt.sapo.core.Guard
import io.github.yokyznt.sapo.core.Prompt
import io.github.yokyznt.sapo.core.Riesgo
import io.github.yokyznt.sapo.core.Sugerencia
import io.github.yokyznt.sapo.core.Turno
import kotlinx.coroutines.CancellationException
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId

object Sugeridor {
    private const val VENTANA = 15 * 60_000L
    private const val SISTEMA = "Escribes una sola respuesta de WhatsApp por el dueño del teléfono. Devuelve solo el texto del mensaje."

    fun linea(m: Mensaje, autor: String) =
        ChatLine(LocalDateTime.ofInstant(Instant.ofEpochMilli(m.hora), ZoneId.systemDefault()), autor, m.texto)

    fun lote(contacto: String): List<Mensaje> {
        val sin = Store.conversaciones[contacto]?.mensajes.orEmpty().takeLastWhile { !it.mio }
        val ultimo = sin.lastOrNull() ?: return emptyList()
        return sin.filter { ultimo.hora - it.hora <= VENTANA }.takeLast(6)
    }

    fun prompt(contacto: String, entrante: String, auto: Boolean): String {
        val yo = Store.importado.yo?.ifBlank { null } ?: "el dueño del teléfono"
        val conv = Store.conversaciones[contacto]
        val grupo = conv?.grupo == true
        val lote = lote(contacto).toSet()
        val historia = conv?.mensajes.orEmpty().filter { it !in lote }.takeLast(15)
            .map { linea(it, if (it.mio) yo else if (grupo) it.autor else contacto) }
        val ejemplos = Store.ejemplos().nearest(entrante, contacto)
        val quien = conv?.mensajes?.lastOrNull { !it.mio }?.autor
        return Prompt.reply(
            entrante, contacto, historia, Store.perfil(contacto), ejemplos,
            auto = auto, group = if (grupo) contacto else null, sender = quien, owner = yo
        )
    }

    suspend fun pensar(ctx: Context, contacto: String, entrante: String, auto: Boolean): String? {
        val key = Llave.leer(ctx) ?: return null
        val pide = prompt(contacto, entrante, auto)
        val modelo = Store.ajustes.modelo
        val bruto = if (modelo == Gemini.PREDETERMINADO) Conversa.decir(key, SISTEMA, listOf(Turno(true, pide))) {}
        else Gemini.generar(key, modelo, pide)
        return Guard.clean(bruto)
    }

    suspend fun paraVoz(ctx: Context, quien: String): Sugerencia {
        val chat = Contacts.best(quien, Store.conversaciones.keys.toList())
            ?: return Sugerencia("", "", null, "No he visto mensajes de $quien.")
        val mensajes = lote(chat).ifEmpty { listOfNotNull(Store.conversaciones[chat]?.mensajes?.lastOrNull { !it.mio }) }
        val entrante = mensajes.joinToString("\n") { it.texto }
        if (entrante.isEmpty()) return Sugerencia(chat, "", null, "$chat no te ha escrito nada.")
        val riesgo = Riesgo.entrada(entrante)
        if (riesgo == Riesgo.Codigo || riesgo == Riesgo.Archivo) return Sugerencia(chat, "", null, "Ese te toca a ti: ${riesgo.nombre}.")
        if (!Llave.existe(ctx)) return Sugerencia(chat, "", null, "Me falta la llave de Gemini. La pones en Ajustes.")
        val texto = try {
            pensar(ctx, chat, entrante, false)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            return Sugerencia(chat, "", null, "No me llegó la respuesta. Revisa tu internet.")
        }
        return Sugerencia(chat, entrante.takeLast(160), texto, "No se me ocurrió nada bueno para $chat.")
    }
}
