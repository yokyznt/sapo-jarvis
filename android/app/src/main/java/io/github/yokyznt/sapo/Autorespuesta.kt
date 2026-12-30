package io.github.yokyznt.sapo

import android.content.Context
import android.os.PowerManager
import io.github.yokyznt.sapo.core.Decision
import io.github.yokyznt.sapo.core.Delay
import io.github.yokyznt.sapo.core.Guard
import io.github.yokyznt.sapo.core.Policy
import io.github.yokyznt.sapo.core.Riesgo
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.concurrent.ConcurrentHashMap
import kotlin.random.Random

object Autorespuesta {
    private const val ESPERA = 12_000L
    private const val DESPIERTO = 180_000L
    private val pendientes = ConcurrentHashMap<String, Job>()
    private val menciones: MutableSet<String> = ConcurrentHashMap.newKeySet()

    fun llego(ctx: Context, contacto: String, grupo: Boolean, mencion: Boolean) {
        val app = ctx.applicationContext
        if (mencion) menciones += contacto
        val job = SapoApp.scope.launch(start = CoroutineStart.LAZY) {
            val candado = app.getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "sapo:contestar")
            candado.acquire(DESPIERTO)
            try {
                delay(ESPERA)
                atender(app, contacto, grupo)
                menciones -= contacto
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Store.anotar("No pude pensar una respuesta para $contacto. Revisa tu internet")
            } finally {
                if (candado.isHeld) candado.release()
            }
        }
        pendientes.put(contacto, job)?.cancel()
        job.invokeOnCompletion { pendientes.remove(contacto, job) }
        job.start()
    }

    private suspend fun atender(app: Context, contacto: String, grupo: Boolean) {
        val lote = Sugeridor.lote(contacto)
        if (lote.isEmpty()) return
        val entrante = lote.joinToString("\n") { it.texto }
        if (Riesgo.sobra(entrante)) {
            Store.anotar("Lo de $contacto no necesita respuesta")
            return
        }
        val riesgo = Riesgo.entrada(entrante)
        if (riesgo == Riesgo.Codigo || riesgo == Riesgo.Archivo) {
            Store.anotar("Lo de $contacto te toca a ti: ${riesgo.nombre}")
            return
        }
        val solo = riesgo == null && motivo(app, contacto, grupo) != null && Respuestas.de(contacto) != null
        if (!Llave.existe(app)) {
            Store.anotar("Te escribió $contacto. Sin llave de Gemini no puedo sugerirte nada")
            return
        }
        Store.anotar("Pensando qué contestarle a $contacto")
        val seguro = if (solo) Sugeridor.pensar(app, contacto, entrante, true) else null
        val texto = seguro ?: Sugeridor.pensar(app, contacto, entrante, false)
        if (texto == null) {
            Store.anotar("Prefiero que tú le contestes a $contacto")
            return
        }
        if (seguro == null || Riesgo.salida(texto) != null) {
            Avisos.sugerencia(app, contacto, entrante, texto)
            Store.anotar(if (riesgo != null) "Lo de $contacto ${riesgo.nombre}; te dejé una idea" else "Sugerencia lista para $contacto")
            return
        }
        delay(Delay.ms(texto, Random.Default))
        enviar(app, contacto, grupo, entrante, texto)
    }

    private fun motivo(ctx: Context, contacto: String, grupo: Boolean): String? {
        val a = Store.ajustes.auto
        if (!a.corriendo || !Store.solo(contacto)) return null
        val razon = Modo.razon(ctx)?.let { Modo.nombre(it) } ?: if (a.siempre) "A toda hora" else return null
        val decision = Policy.allow(
            contacto, true, grupo, a.pausado, Modo.enviados(), System.currentTimeMillis(), Modo.limites(), contacto in menciones
        )
        return if (decision is Decision.No) null else razon
    }

    private fun enviar(ctx: Context, contacto: String, grupo: Boolean, entrante: String, texto: String) {
        val razon = motivo(ctx, contacto, grupo)
        val app = Respuestas.de(contacto)?.app ?: "com.whatsapp"
        val marcado = Guard.mark(texto)
        if (razon == null || !Respuestas.enviar(ctx, contacto, marcado)) {
            Store.anotar("Ya no le contesto solo a $contacto; te dejo la sugerencia")
            Avisos.sugerencia(ctx, contacto, entrante, texto)
            return
        }
        val ahora = System.currentTimeMillis()
        Store.agregar(contacto, app, Mensaje("Yo", marcado, ahora, true), grupo)
        Store.registrar(Respondido(contacto, entrante, marcado, ahora, razon))
        Store.anotar("Le contesté solo a $contacto")
    }

    fun cancelar(contacto: String, porque: String) {
        menciones -= contacto
        val job = pendientes.remove(contacto) ?: return
        job.cancel()
        Store.anotar("Ya no le contesto a $contacto: $porque")
    }

    fun cancelarTodo(porque: String) {
        pendientes.keys.toList().forEach { cancelar(it, porque) }
    }

    fun pendiente(contacto: String) = pendientes.containsKey(contacto)
}
