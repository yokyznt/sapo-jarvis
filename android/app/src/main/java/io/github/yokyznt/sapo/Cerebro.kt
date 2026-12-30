package io.github.yokyznt.sapo

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import io.github.yokyznt.sapo.core.Boca
import io.github.yokyznt.sapo.core.Hilo
import io.github.yokyznt.sapo.core.Oido
import io.github.yokyznt.sapo.core.Permiso
import io.github.yokyznt.sapo.core.Portero
import io.github.yokyznt.sapo.core.Sesion
import io.github.yokyznt.sapo.flotante.Ejecutor
import io.github.yokyznt.sapo.flotante.Oreja
import io.github.yokyznt.sapo.flotante.PermisoActivity
import io.github.yokyznt.sapo.flotante.SapoFlotante
import io.github.yokyznt.sapo.flotante.Voz
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow

@SuppressLint("StaticFieldLeak")
object Cerebro {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var app: Context
    private val voz by lazy { Voz(app) }

    val enApp = MutableStateFlow(false)

    private val oreja: Oido by lazy {
        Oreja(
            app,
            parcial = { sesion.parcial(it) },
            final = { sesion.entendi(it) },
            fallo = { sesion.noOi(it) }
        )
    }

    private val boca = object : Boca {
        override val hablando get() = voz.hablando
        override fun calentar() = voz.calentar()

        override fun decir(texto: String, fin: () -> Unit) {
            Lector.callar()
            voz.decir(texto, fin)
        }

        override fun abrir(fin: () -> Unit): Hilo {
            Lector.callar()
            return voz.abrir(fin)
        }

        override fun callar() {
            Lector.callar()
            voz.callar()
        }
    }

    private val portero = object : Portero {
        override fun tiene(p: Permiso) = Permisos.tiene(app, nombre(p))

        override fun pedir(p: Permiso, razon: String) = runCatching {
            app.startActivity(
                Intent(app, PermisoActivity::class.java)
                    .putExtra(PermisoActivity.PERMISO, nombre(p))
                    .putExtra(PermisoActivity.RAZON, razon)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS)
            )
        }.isSuccess
    }

    val sesion: Sesion by lazy {
        Sesion(scope, oreja, boca, Ejecutor(app), portero, { Store.ajustes.voz })
    }

    fun iniciar(ctx: Context) {
        if (!::app.isInitialized) app = ctx.applicationContext
    }

    fun permisoListo(permiso: String, ok: Boolean) {
        Handler(Looper.getMainLooper()).post {
            if (ok && permiso == Manifest.permission.RECORD_AUDIO) SapoFlotante.conMicro()
            Permiso.entries.firstOrNull { nombre(it) == permiso }?.let { sesion.permisoListo(it, ok) }
        }
    }

    private fun nombre(p: Permiso) = when (p) {
        Permiso.Microfono -> Manifest.permission.RECORD_AUDIO
        Permiso.Contactos -> Manifest.permission.READ_CONTACTS
        Permiso.Llamar -> Manifest.permission.CALL_PHONE
        Permiso.Sms -> Manifest.permission.SEND_SMS
    }
}
