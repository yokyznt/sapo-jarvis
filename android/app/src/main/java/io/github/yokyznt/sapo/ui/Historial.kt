package io.github.yokyznt.sapo.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.Auto
import io.github.yokyznt.sapo.Respondido
import java.text.DateFormat
import java.util.Date

@Composable
fun Historial(lista: List<Respondido>, auto: Auto, atras: () -> Unit) {
    val formato = remember { DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT) }
    Centrado {
        Barra("Lo que contesté", atras)
        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            if (lista.isEmpty()) item {
                Vacio("No he contestado solo", if (auto.corriendo) "Aquí queda todo lo que mande por ti." else "Contestar solo está apagado. Lo prendes en Ajustes.")
            }
            items(lista, key = { "${it.contacto}-${it.hora}" }) { r ->
                Tarjeta(r.contacto) {
                    Text("${formato.format(Date(r.hora))} · ${r.razon}", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Nota(r.entrante)
                    Surface(color = MaterialTheme.colorScheme.primaryContainer, shape = MaterialTheme.shapes.medium) {
                        Text(r.respuesta, Modifier.padding(horizontal = 14.dp, vertical = 10.dp), style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }
    }
}
