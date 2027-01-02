package io.github.yokyznt.sapo.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.Auto
import io.github.yokyznt.sapo.Modo
import io.github.yokyznt.sapo.Store

@Composable
fun ModoAutomatico() {
    val ctx = LocalContext.current
    val v by Store.cambios.collectAsState()
    val a = remember(v) { Store.ajustes.auto }
    val cambiar: ((Auto) -> Auto) -> Unit = { Modo.cambiar(ctx, it) }

    Tarjeta("Puede costarte el número", color = MaterialTheme.colorScheme.tertiaryContainer) {
        Text(
            "WhatsApp prohíbe la automatización y puede suspender o banear tu número. " +
                "Úsalo con muy pocos contactos de confianza y bajo tu propio riesgo. " +
                "Cada respuesta automática sale marcada con 🤖.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onTertiaryContainer
        )
    }

    Tarjeta("Contestar por ti") {
        Interruptor("Prendido", a.activo) { on ->
            if (on) Store.aceptarSolo()
            cambiar { it.copy(activo = on, pausado = false) }
        }
        if (a.activo) {
            Text(
                if (a.pausado) "En pausa. No contesto nada." else "Contesto en los chats que marques en Mensajes; en grupos, solo si te mencionan. Dinero, citas, urgencias y temas delicados te los dejo a ti.",
                style = MaterialTheme.typography.bodySmall,
                fontWeight = FontWeight.SemiBold
            )
            OutlinedButton(onClick = { Modo.pausar(ctx, !a.pausado) }) {
                Text(if (a.pausado) "Reactivar" else "Parar al sapo")
            }
        }
    }

    Tarjeta("¿Cuándo contesto?") {
        Interruptor("A toda hora", a.siempre, "Si lo apagas, solo contesto cuando estés ocupado.") { on -> cambiar { it.copy(siempre = on) } }
        Interruptor("Ocupado ya (manual)", a.manual) { on -> cambiar { it.copy(manual = on) } }
        Interruptor("Cuando tengo No molestar", a.dnd) { on -> cambiar { it.copy(dnd = on) } }
        Interruptor("Ocupado cuando juego en la PC", a.pcJuego) { on -> cambiar { it.copy(pcJuego = on) } }
        if (a.pcJuego && Store.ajustes.pc == null) Text(
            "Primero vincula tu PC en «Tu PC» para saber cuándo estás jugando.",
            style = MaterialTheme.typography.bodySmall
        )
        Interruptor("Con la pantalla apagada", a.pantalla) { on -> cambiar { it.copy(pantalla = on) } }
        if (a.pantalla) Contador("Apagada al menos", "${a.minutosPantalla} min", { cambiar { it.copy(minutosPantalla = (it.minutosPantalla - 5).coerceAtLeast(5)) } }) {
            cambiar { it.copy(minutosPantalla = (it.minutosPantalla + 5).coerceAtMost(240)) }
        }
        Interruptor("En un horario", a.horario) { on -> cambiar { it.copy(horario = on) } }
        if (a.horario) {
            Contador("Desde", hora(a.desde), { cambiar { it.copy(desde = mover(it.desde, -30)) } }) {
                cambiar { it.copy(desde = mover(it.desde, 30)) }
            }
            Contador("Hasta", hora(a.hasta), { cambiar { it.copy(hasta = mover(it.hasta, -30)) } }) {
                cambiar { it.copy(hasta = mover(it.hasta, 30)) }
            }
        }
    }

    Tarjeta("Topes") {
        Contador("Entre respuestas al mismo contacto", "${a.separacion} min", { cambiar { it.copy(separacion = (it.separacion - 5).coerceAtLeast(5)) } }) {
            cambiar { it.copy(separacion = (it.separacion + 5).coerceAtMost(180)) }
        }
        Contador("Máximo por contacto en una hora", "${a.porContacto}", { cambiar { it.copy(porContacto = (it.porContacto - 1).coerceAtLeast(1)) } }) {
            cambiar { it.copy(porContacto = (it.porContacto + 1).coerceAtMost(10)) }
        }
        Contador("Máximo total en una hora", "${a.global}", { cambiar { it.copy(global = (it.global - 1).coerceAtLeast(1)) } }) {
            cambiar { it.copy(global = (it.global + 1).coerceAtMost(40)) }
        }
    }
}

private fun mover(min: Int, delta: Int) = ((min + delta) % 1440 + 1440) % 1440

private fun hora(min: Int) = "%02d:%02d".format(min / 60, min % 60)

@Composable
private fun Contador(texto: String, valor: String, menos: () -> Unit, mas: () -> Unit) {
    Row(
        Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(texto, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
        FilledTonalIconButton(onClick = menos) { Text("−", Modifier.semantics { contentDescription = "Bajar: $texto" }) }
        Text(valor, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
        FilledTonalIconButton(onClick = mas) { Text("+", Modifier.semantics { contentDescription = "Subir: $texto" }) }
    }
}
