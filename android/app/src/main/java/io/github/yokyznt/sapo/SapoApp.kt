package io.github.yokyznt.sapo

import android.app.Application
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch

class SapoApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Store.init(this)
        Cerebro.iniciar(this)
        Avisos.crearCanal(this)
        Modo.crearCanal(this)
        Recordatorios.crearCanal(this)
        Modo.refrescar(this)
        scope.launch { Recordatorios.revisar(this@SapoApp) }
        Enlace.arrancar(this)
    }

    companion object {
        val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    }
}
