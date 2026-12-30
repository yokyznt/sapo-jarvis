package io.github.yokyznt.sapo.ui

import android.Manifest
import android.content.Context
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.Llave
import io.github.yokyznt.sapo.Permisos

enum class Paso(val titulo: String, val texto: String, val boton: String, val esencial: Boolean) {
    Llave("Llave de Gemini", "Con ella platico, redacto y uso mi voz. Es gratis y se guarda cifrada.", "Poner", true),
    Microfono("Micrófono", "Para oírte cuando me tocas o cuando te pregunto algo.", "Permitir", true),
    Encima("Mostrarme encima", "Para flotar mientras usas otras apps.", "Permitir", true),
    Lector("Leer notificaciones", "Así veo los WhatsApp que te llegan.", "Activar", true),
    Avisos("Mandarte avisos", "Ahí te dejo las respuestas sugeridas.", "Permitir", true),
    Bateria("Sin ahorro de batería", "Para que Android no me cierre.", "Quitar", true),
    Accesibilidad("Mover tu cel", "Para tocar botones por ti y aprender cómo escribes en WhatsApp.", "Activar", false),
    Uso("Uso de tus apps", "Para decirte cuánto tiempo llevas en cada una.", "Permitir", false)
}

fun listo(ctx: Context, p: Paso) = when (p) {
    Paso.Llave -> Llave.existe(ctx)
    Paso.Microfono -> Permisos.tiene(ctx, Manifest.permission.RECORD_AUDIO)
    Paso.Encima -> Permisos.encima(ctx)
    Paso.Lector -> Permisos.lector(ctx)
    Paso.Avisos -> Permisos.avisos(ctx)
    Paso.Bateria -> Permisos.bateria(ctx)
    Paso.Accesibilidad -> Permisos.accesibilidad(ctx)
    Paso.Uso -> Permisos.uso(ctx)
}

@Composable
fun Preparar(ctx: Context, listos: Set<Paso>, refrescar: () -> Unit, ponerLlave: () -> Unit, atras: () -> Unit) {
    var pidioAvisos by rememberSaveable { mutableStateOf(false) }
    var pidioMicro by rememberSaveable { mutableStateOf(false) }
    var ayuda by rememberSaveable { mutableStateOf(false) }
    val pedir = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { refrescar() }
    val hacer: (Paso) -> Unit = remember(ponerLlave) {
        { p ->
            when (p) {
                Paso.Llave -> ponerLlave()
                Paso.Microfono -> if (!pidioMicro) {
                    pidioMicro = true
                    pedir.launch(Manifest.permission.RECORD_AUDIO)
                } else Permisos.abrirApp(ctx)
                Paso.Encima -> Permisos.abrirEncima(ctx)
                Paso.Lector -> Permisos.abrirLector(ctx)
                Paso.Avisos -> if (Build.VERSION.SDK_INT >= 33 && !pidioAvisos) {
                    pidioAvisos = true
                    pedir.launch(Manifest.permission.POST_NOTIFICATIONS)
                } else Permisos.abrirAvisos(ctx)
                Paso.Bateria -> Permisos.pedirBateria(ctx)
                Paso.Accesibilidad -> Permisos.abrirAccesibilidad(ctx)
                Paso.Uso -> Permisos.abrirUso(ctx)
            }
        }
    }
    Pagina("Permisos", "Da solo los que quieras usar. Los puedes quitar cuando sea.", atras) {
        Tarjeta("Lo principal") { Paso.entries.filter { it.esencial }.forEach { Renglon(it, it in listos, hacer) } }
        Tarjeta("Opcional") { Paso.entries.filterNot { it.esencial }.forEach { Renglon(it, it in listos, hacer) } }
        if (Paso.Lector !in listos || Paso.Accesibilidad !in listos) {
            TextButton(onClick = { ayuda = !ayuda }) { Text(if (ayuda) "Ocultar ayuda" else "¿El interruptor sale gris?") }
            if (ayuda) {
                Nota("Android bloquea esos dos en apps que no vienen de la Play Store. En la info de la app toca los tres puntos, elige «Permitir ajustes restringidos» y regresa.")
                FilledTonalButton(onClick = { Permisos.abrirApp(ctx) }) { Text("Abrir info de la app") }
            }
        }
    }
}

@Composable
private fun Renglon(p: Paso, listo: Boolean, hacer: (Paso) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 56.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(p.titulo, style = MaterialTheme.typography.titleSmall)
            Text(p.texto, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        if (listo) Icon(Icons.Rounded.Check, contentDescription = "Listo", tint = MaterialTheme.colorScheme.primary)
        else FilledTonalButton(onClick = { hacer(p) }) { Text(p.boton) }
    }
}
