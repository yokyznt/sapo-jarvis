package io.github.yokyznt.sapo

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import io.github.yokyznt.sapo.flotante.SapoFlotante
import io.github.yokyznt.sapo.ui.Principal
import io.github.yokyznt.sapo.ui.SapoTema

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val barras = SystemBarStyle.dark(Color.TRANSPARENT)
        enableEdgeToEdge(barras, barras)
        Store.init(this)
        setContent { SapoTema { Principal() } }
    }

    override fun onStart() {
        super.onStart()
        Cerebro.enApp.value = true
    }

    override fun onStop() {
        if (!isChangingConfigurations) {
            Cerebro.enApp.value = false
            if (!SapoFlotante.visible) Cerebro.sesion.callar()
        }
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        SapoFlotante.sincronizar(this)
        Actualizador.revisar(this, "sapo")
    }
}
