package io.github.yokyznt.sapo.ui

import android.text.format.DateUtils
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.Conversacion

@Composable
fun Mensajes(
    chats: List<Conversacion>,
    ayuda: Set<String>,
    leidos: Set<String>,
    solos: Set<String>,
    solo: Boolean,
    voz: Boolean,
    ayudar: (String, Boolean) -> Unit,
    leer: (String, Boolean) -> Unit,
    contestar: (String, Boolean) -> Unit,
    verHistorial: () -> Unit
) {
    var busca by rememberSaveable { mutableStateOf("") }
    var abierto by rememberSaveable { mutableStateOf("") }
    val lista = chats.filter { busca.isBlank() || it.contacto.contains(busca.trim(), ignoreCase = true) }
    Centrado {
        Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 8.dp, top = 16.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Titulo("Mensajes", Modifier.weight(1f))
            TextButton(onClick = verHistorial) { Text("Lo que contesté") }
        }
        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            if (chats.isEmpty()) item { Vacio("Aún no hay chats", "Cuando te escriban por WhatsApp, aquí eliges a quién te ayudo a contestar y de quién te leo.") }
            else item { Nota("Toca un chat para elegir qué hago con él.", Modifier.padding(horizontal = 4.dp)) }
            if (chats.size > 7) item {
                OutlinedTextField(
                    busca, { busca = it }, Modifier.fillMaxWidth(),
                    label = { Text("Buscar") }, singleLine = true, shape = MaterialTheme.shapes.medium
                )
            }
            if (chats.isNotEmpty() && lista.isEmpty()) item { Nota("No hay ningún chat con ese nombre.", Modifier.padding(16.dp)) }
            items(lista, key = { it.contacto }) { c ->
                Chat(
                    c, c.contacto in ayuda, c.contacto in leidos, c.contacto in solos, solo, voz, abierto == c.contacto,
                    abrir = { abierto = if (abierto == c.contacto) "" else c.contacto },
                    ayudar = { ayudar(c.contacto, it) },
                    leer = { leer(c.contacto, it) },
                    contestar = { contestar(c.contacto, it) }
                )
            }
        }
    }
}

@Composable
private fun Chat(
    c: Conversacion, ayuda: Boolean, lee: Boolean, responde: Boolean, solo: Boolean, voz: Boolean, abierto: Boolean,
    abrir: () -> Unit, ayudar: (Boolean) -> Unit, leer: (Boolean) -> Unit, contestar: (Boolean) -> Unit
) {
    val ctx = LocalContext.current
    val ultimo = c.mensajes.lastOrNull()
    val estado = listOfNotNull("Contesto solo".takeIf { responde && solo }, "Te ayudo".takeIf { ayuda && !(responde && solo) }, "Te leo".takeIf { lee }).joinToString(" · ")
    Surface(shape = MaterialTheme.shapes.large, color = MaterialTheme.colorScheme.surfaceContainer) {
        Column {
            Surface(
                onClick = abrir,
                color = MaterialTheme.colorScheme.surfaceContainer,
                modifier = Modifier.semantics { stateDescription = if (abierto) "Abierto" else "Cerrado" }
            ) {
                Row(
                    Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Inicial(c.contacto, ayuda || lee)
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Text(c.contacto, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        if (ultimo != null) Text(
                            (if (ultimo.mio) "Tú: " else if (c.grupo) "${ultimo.autor}: " else "") + ultimo.texto,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        if (estado.isNotEmpty()) Text(estado, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
                    }
                    Text(
                        DateUtils.getRelativeTimeSpanString(ctx, c.ultima).toString(),
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
            }
            AnimatedVisibility(abierto) {
                Column(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Interruptor(
                        "Ayúdame a contestar", ayuda,
                        if (c.grupo) "Te sugiero respuestas en este grupo." else "Te sugiero respuestas con tu forma de escribir.", cambio = ayudar
                    )
                    Interruptor(
                        "Contéstale solo", responde,
                        if (solo) "Sale marcado con un robot. Lo delicado te lo dejo a ti." else "Prende Contestar solo en Ajustes para que funcione.",
                        cambio = contestar
                    )
                    Interruptor(
                        "Léeme lo que escriba", lee,
                        if (voz) "Con tu llave, el texto pasa por Google para volverse audio. No leo códigos ni contraseñas." else "Prende mi voz en Ajustes para que funcione.",
                        cambio = leer
                    )
                }
            }
        }
    }
}
