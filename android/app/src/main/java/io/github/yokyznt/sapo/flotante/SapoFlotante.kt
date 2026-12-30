package io.github.yokyznt.sapo.flotante

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.content.res.Configuration
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.util.TypedValue
import android.view.WindowManager
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import io.github.yokyznt.sapo.Cerebro
import io.github.yokyznt.sapo.MainActivity
import io.github.yokyznt.sapo.Permisos
import io.github.yokyznt.sapo.R
import io.github.yokyznt.sapo.Store
import io.github.yokyznt.sapo.core.Animo
import io.github.yokyznt.sapo.core.Escena
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

class SapoFlotante : Service() {
    private val mano = Handler(Looper.getMainLooper())
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var vista: SapoVista
    private lateinit var burbuja: Burbuja
    private lateinit var mueve: Movimiento
    private var tamAjuste = -1
    private var escondido = false
    private var listo = false

    private val dormir = Runnable {
        if (vista.animo == Animo.Normal && !burbuja.visible) vista.animo = Animo.Dormido
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        Store.init(this)
        Cerebro.iniciar(this)
        vivo = this
        promover()
        val wm = getSystemService(WindowManager::class.java)
        vista = SapoVista(this)
        burbuja = Burbuja(this, wm)
        tamAjuste = Store.ajustes.tamano
        mueve = Movimiento(
            this, wm, vista, tamano(),
            alMover = burbuja::seguir,
            alAgarrar = ::despierto,
            alArrastrar = { if (!burbuja.pregunta) burbuja.esconder() },
            alMantener = ::menu
        )
        vista.setOnClickListener { Cerebro.sesion.tocar() }
        vista.setOnLongClickListener {
            menu()
            true
        }
        scope.launch {
            Store.cambios.collect {
                if (!Store.ajustes.flotante) stopSelf()
                else if (Store.ajustes.tamano != tamAjuste) {
                    tamAjuste = Store.ajustes.tamano
                    mueve.tamano(tamano())
                }
            }
        }
        scope.launch { Cerebro.sesion.escena.drop(1).collect { pintar(it) } }
        scope.launch { Cerebro.enApp.drop(1).collect { ajustar() } }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!Permisos.encima(this) || intent?.action == QUITAR) {
            if (intent?.action == QUITAR) Store.ponerFlotante(false)
            stopSelf()
            return START_NOT_STICKY
        }
        when (intent?.action) {
            ESCONDER -> escondido = true
            MOSTRAR -> escondido = false
        }
        listo = true
        ajustar()
        refrescarAviso()
        return START_STICKY
    }

    override fun onDestroy() {
        vivo = null
        mano.removeCallbacksAndMessages(null)
        scope.cancel()
        burbuja.esconder()
        mueve.quitar()
        if (!Cerebro.enApp.value) Cerebro.sesion.callar()
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        mano.postDelayed({ if (mueve.puesto) mueve.acomodar() }, 300)
    }

    private fun ajustar() {
        if (!listo) return
        if (escondido || Cerebro.enApp.value) {
            burbuja.esconder()
            mueve.quitar()
            if (escondido && !Cerebro.enApp.value) Cerebro.sesion.callar()
            return
        }
        if (mueve.puesto) return
        if (!mueve.poner()) {
            Toast.makeText(this, "No pude mostrar al sapito. Revisa el permiso de mostrarse encima.", Toast.LENGTH_LONG).show()
            stopSelf()
            return
        }
        despierto()
        val e = Cerebro.sesion.escena.value
        if (e.ocupada || e.pregunta != null) pintar(e)
    }

    private fun pintar(e: Escena) {
        if (!mueve.puesto) return
        despierto()
        vista.animo = e.animo
        val p = e.pregunta
        when {
            p != null -> burbuja.preguntar(p) { Cerebro.sesion.elegir(it) }
            e.animo == Animo.Escuchando -> burbuja.mostrar("", e.oyo.ifEmpty { "Te escucho" }, null)
            e.animo == Animo.Pensando -> burbuja.mostrar(e.oyo, e.nota.ifEmpty { "Déjame ver" }, null)
            e.dice.isNotEmpty() -> burbuja.mostrar(e.oyo, e.dice, if (e.animo == Animo.Hablando) null else lectura(e.dice))
            else -> burbuja.esconder()
        }
    }

    private fun lectura(t: String) = (4_000L + t.length * 70L).coerceAtMost(14_000L)

    private fun despierto() {
        if (vista.animo == Animo.Dormido) vista.animo = Animo.Normal
        mano.removeCallbacks(dormir)
        mano.postDelayed(dormir, DORMIR)
    }

    private fun menu() {
        Cerebro.sesion.callar()
        burbuja.menu(
            listOf(
                "Abrir la app" to { abrirApp() },
                "Esconder" to {
                    escondido = true
                    ajustar()
                    refrescarAviso()
                }
            )
        )
    }

    private fun abrirApp() {
        runCatching {
            startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        }
    }

    private fun tamano() = TypedValue.applyDimension(
        TypedValue.COMPLEX_UNIT_DIP,
        when (Store.ajustes.tamano) {
            0 -> 56f
            2 -> 92f
            else -> 72f
        },
        resources.displayMetrics
    ).roundToInt()

    private fun promover() {
        val n = aviso()
        val base = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        val mic = Build.VERSION.SDK_INT >= 30 && Permisos.tiene(this, Manifest.permission.RECORD_AUDIO)
        val conMic = if (mic) base or ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else base
        val ok = runCatching { ServiceCompat.startForeground(this, ID, n, conMic) }.isSuccess
        if (!ok) runCatching { ServiceCompat.startForeground(this, ID, n, base) }.onFailure { stopSelf() }
    }

    private fun canal() {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CANAL) != null) return
        val c = NotificationChannel(CANAL, "Sapito flotante", NotificationManager.IMPORTANCE_MIN)
        c.description = "Aviso fijo mientras el sapito flota en tu pantalla"
        c.setShowBadge(false)
        nm.createNotificationChannel(c)
    }

    private fun servicio(codigo: Int, accion: String) = PendingIntent.getService(
        this, codigo, Intent(this, SapoFlotante::class.java).setAction(accion), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )

    private fun aviso(): Notification {
        canal()
        val abrir = PendingIntent.getActivity(
            this, 10, Intent(this, MainActivity::class.java), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val alternar = servicio(11, if (escondido) MOSTRAR else ESCONDER)
        return NotificationCompat.Builder(this, CANAL)
            .setSmallIcon(R.drawable.ic_stat_sapo)
            .setColor(0xFF58B368.toInt())
            .setContentTitle("Sapito flotante")
            .setContentText(if (escondido) "Está escondido. Toca aquí para que vuelva." else "Tócalo y háblale. Mantenlo apretado para ver su menú.")
            .setOngoing(true)
            .setSilent(true)
            .setOnlyAlertOnce(true)
            .setPriority(NotificationCompat.PRIORITY_MIN)
            .setContentIntent(if (escondido) alternar else abrir)
            .addAction(0, if (escondido) "Mostrar" else "Esconder", alternar)
            .addAction(0, "Quitar", servicio(12, QUITAR))
            .build()
    }

    private fun refrescarAviso() {
        runCatching { getSystemService(NotificationManager::class.java).notify(ID, aviso()) }
    }

    companion object {
        const val ESCONDER = "io.github.yokyznt.sapo.flotante.ESCONDER"
        const val MOSTRAR = "io.github.yokyznt.sapo.flotante.MOSTRAR"
        const val QUITAR = "io.github.yokyznt.sapo.flotante.QUITAR"
        private const val CANAL = "flotante"
        private const val ID = 0x5A70
        private const val DORMIR = 120_000L

        @Volatile private var vivo: SapoFlotante? = null

        fun sincronizar(ctx: Context) {
            val app = ctx.applicationContext
            Store.init(app)
            val quiere = Store.ajustes.flotante && Permisos.encima(app)
            if (quiere && vivo == null) {
                runCatching { ContextCompat.startForegroundService(app, Intent(app, SapoFlotante::class.java)) }
            } else if (!quiere && vivo != null) {
                app.stopService(Intent(app, SapoFlotante::class.java))
            }
        }

        val visible get() = vivo?.mueve?.puesto == true

        fun conMicro() {
            vivo?.promover()
        }
    }
}
