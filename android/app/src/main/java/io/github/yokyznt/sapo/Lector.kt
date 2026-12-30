package io.github.yokyznt.sapo

import android.app.NotificationManager
import android.content.Context
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import io.github.yokyznt.sapo.core.Lectura
import io.github.yokyznt.sapo.flotante.SapoFlotante
import io.github.yokyznt.sapo.flotante.Voz

object Lector {
    private val mano = Handler(Looper.getMainLooper())
    private val cola = ArrayDeque<String>()
    private var voz: Voz? = null

    fun llego(ctx: Context, contacto: String, grupo: Boolean, m: Mensaje) {
        if (!Store.ajustes.voz || contacto !in Store.ajustes.leer || !puede(ctx)) return
        val frase = Lectura.dicho(if (grupo) m.autor else contacto, contacto.takeIf { grupo }, m.texto) ?: return
        val app = ctx.applicationContext
        mano.post {
            if (cola.size >= 5) return@post
            cola += frase
            if (cola.size == 1) sigue(app)
        }
    }

    private fun puede(ctx: Context): Boolean {
        val a = ctx.getSystemService(AudioManager::class.java)
        val n = ctx.getSystemService(NotificationManager::class.java)
        return a.mode == AudioManager.MODE_NORMAL && a.ringerMode == AudioManager.RINGER_MODE_NORMAL &&
            n.currentInterruptionFilter <= NotificationManager.INTERRUPTION_FILTER_ALL
    }

    private fun sigue(app: Context) {
        val frase = cola.firstOrNull() ?: return
        if (SapoFlotante.ocupado) {
            mano.postDelayed({ sigue(app) }, 1_500)
            return
        }
        val v = voz ?: Voz(app).also { voz = it }
        v.decir(frase) {
            cola.removeFirstOrNull()
            sigue(app)
        }
    }

    fun callar() {
        mano.post {
            cola.clear()
            voz?.callar()
        }
    }
}
