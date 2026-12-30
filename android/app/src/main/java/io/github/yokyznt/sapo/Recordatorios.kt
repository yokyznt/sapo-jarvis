package io.github.yokyznt.sapo

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

object Recordatorios {
    private const val CANAL = "recordatorios"
    const val SONAR = "io.github.yokyznt.sapo.RECORDAR"

    fun crearCanal(ctx: Context) {
        val c = NotificationChannel(CANAL, "Recordatorios", NotificationManager.IMPORTANCE_HIGH)
        c.description = "Lo que le pides al Sapo que te recuerde"
        ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(c)
    }

    fun poner(ctx: Context, texto: String, hora: Long) {
        val r = Recordatorio(((Store.recordatorios.maxOfOrNull { it.id } ?: 0) + 1) % 1_000_000, texto, hora)
        Store.ponerRecordatorios { it + r }
        programar(ctx, r)
    }

    fun borrar(ctx: Context) {
        val am = ctx.getSystemService(AlarmManager::class.java)
        Store.recordatorios.forEach { am.cancel(aviso(ctx, it.id)) }
        Store.ponerRecordatorios { emptyList() }
    }

    fun revisar(ctx: Context) {
        val ahora = System.currentTimeMillis()
        Store.recordatorios.forEach { if (it.hora <= ahora) sonar(ctx, it.id) else programar(ctx, it) }
    }

    fun sonar(ctx: Context, id: Int) {
        val r = Store.recordatorios.firstOrNull { it.id == id } ?: return
        Store.ponerRecordatorios { l -> l.filter { it.id != id } }
        if (!Permisos.avisos(ctx)) return
        val abrir = PendingIntent.getActivity(ctx, 3, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, CANAL)
            .setSmallIcon(R.drawable.ic_stat_sapo)
            .setColor(0xFF58B368.toInt())
            .setContentTitle("Recordatorio")
            .setContentText(r.texto)
            .setStyle(NotificationCompat.BigTextStyle().bigText(r.texto))
            .setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(abrir)
            .build()
        runCatching { NotificationManagerCompat.from(ctx).notify(CANAL, id, n) }
    }

    private fun programar(ctx: Context, r: Recordatorio) {
        val am = ctx.getSystemService(AlarmManager::class.java)
        val p = aviso(ctx, r.id)
        val exacta = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()
        val ok = exacta && runCatching { am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, r.hora, p) }.isSuccess
        if (!ok) am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, r.hora, p)
    }

    private fun aviso(ctx: Context, id: Int) = PendingIntent.getBroadcast(
        ctx, id, Intent(ctx, RecordatorioReceiver::class.java).setAction(SONAR).putExtra("id", id),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
    )
}

class RecordatorioReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        Store.init(ctx)
        when (intent.action) {
            Recordatorios.SONAR -> Recordatorios.sonar(ctx, intent.getIntExtra("id", -1))
            Intent.ACTION_BOOT_COMPLETED, Intent.ACTION_MY_PACKAGE_REPLACED -> Recordatorios.revisar(ctx)
        }
    }
}
