package io.github.yokyznt.sapo.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.rounded.Send
import androidx.compose.material3.Button
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.R
import io.github.yokyznt.sapo.core.Animo
import io.github.yokyznt.sapo.core.Escena
import io.github.yokyznt.sapo.core.Linea
import io.github.yokyznt.sapo.core.Opcion
import io.github.yokyznt.sapo.core.Pregunta

private val ideas = listOf("Mándale un saludo a mi mamá", "Pon música", "¿Qué me recomiendas cenar?")

@Composable
fun Platica(
    e: Escena,
    faltan: Int,
    tocar: () -> Unit,
    escribir: (String) -> Unit,
    elegir: (Opcion) -> Unit,
    callar: () -> Unit,
    borrar: () -> Unit,
    verPasos: () -> Unit
) {
    Centrado {
        if (e.lineas.isEmpty()) Bienvenida(e.animo, faltan, escribir, verPasos, Modifier.weight(1f))
        else {
            Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp, top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Sapito(Modifier.size(56.dp), e.animo)
                Text("Sapo", Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.titleLarge)
                TextButton(onClick = borrar) { Text("Borrar plática") }
            }
            Lineas(e.lineas, e.pregunta, elegir, Modifier.weight(1f))
        }
        Estado(e)
        Escribir(e, tocar, escribir, callar)
    }
}

@Composable
private fun Bienvenida(animo: Animo, faltan: Int, escribir: (String) -> Unit, verPasos: () -> Unit, modifier: Modifier) {
    Column(
        modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp, vertical = 24.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.CenterVertically)
    ) {
        Sapito(Modifier.size(176.dp), animo)
        Titulo("¿Qué hacemos?")
        Nota("Háblame con el micrófono o escríbeme.")
        Column(Modifier.fillMaxWidth().padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            ideas.forEach { idea ->
                Surface(
                    onClick = { escribir(idea) },
                    shape = MaterialTheme.shapes.medium,
                    color = MaterialTheme.colorScheme.surfaceContainer,
                    modifier = Modifier.fillMaxWidth()
                ) { Text(idea, Modifier.padding(horizontal = 16.dp, vertical = 14.dp), style = MaterialTheme.typography.bodyLarge) }
            }
        }
        if (faltan > 0) TextButton(onClick = verPasos) {
            Text(if (faltan == 1) "Falta 1 permiso" else "Faltan $faltan permisos")
            Icon(Icons.AutoMirrored.Rounded.KeyboardArrowRight, contentDescription = null)
        }
    }
}

@Composable
private fun Lineas(lineas: List<Linea>, pregunta: Pregunta?, elegir: (Opcion) -> Unit, modifier: Modifier) {
    val lista = rememberLazyListState()
    LaunchedEffect(lineas.size, pregunta) { lista.scrollToItem(0) }
    LazyColumn(
        modifier.fillMaxWidth(),
        state = lista,
        reverseLayout = true,
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        if (pregunta != null) item(key = "pregunta") { Confirmar(pregunta, elegir) }
        items(lineas.asReversed(), key = { it.id }) { l ->
            Box(Modifier.fillMaxWidth(), contentAlignment = if (l.mio) Alignment.CenterEnd else Alignment.CenterStart) {
                Surface(
                    shape = if (l.mio) RoundedCornerShape(18.dp, 18.dp, 4.dp, 18.dp) else RoundedCornerShape(18.dp, 18.dp, 18.dp, 4.dp),
                    color = if (l.mio) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainer,
                    modifier = Modifier.widthIn(max = 320.dp)
                ) { Text(l.texto, Modifier.padding(horizontal = 14.dp, vertical = 10.dp), style = MaterialTheme.typography.bodyLarge) }
            }
        }
    }
}

@Composable
private fun Estado(e: Escena) {
    val texto = when (e.animo) {
        Animo.Escuchando -> e.oyo.ifEmpty { "Te escucho" }
        Animo.Pensando -> e.nota.ifEmpty { "Déjame ver" }
        else -> return
    }
    Text(
        texto,
        Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 8.dp).semantics { liveRegion = LiveRegionMode.Polite },
        style = MaterialTheme.typography.bodyLarge,
        color = MaterialTheme.colorScheme.primary,
        textAlign = TextAlign.Center
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Confirmar(p: Pregunta, elegir: (Opcion) -> Unit) {
    Tarjeta(p.texto, Modifier, MaterialTheme.colorScheme.surfaceContainerHigh) {
        if (p.borrador.isNotEmpty()) Text(p.borrador, style = MaterialTheme.typography.bodyLarge)
        if (p.detalle.isNotEmpty()) Text(p.detalle, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            p.opciones.forEach { o ->
                val m = Modifier.heightIn(min = 48.dp).widthIn(min = 88.dp)
                val aire = PaddingValues(horizontal = 16.dp)
                if (o == Opcion.Si) Button(onClick = { elegir(o) }, modifier = m, contentPadding = aire) { Text(o.nombre, maxLines = 1) }
                else FilledTonalButton(onClick = { elegir(o) }, modifier = m, contentPadding = aire) { Text(o.nombre, maxLines = 1) }
            }
        }
    }
}

@Composable
private fun Escribir(e: Escena, tocar: () -> Unit, escribir: (String) -> Unit, callar: () -> Unit) {
    var texto by rememberSaveable { mutableStateOf("") }
    val mandar = {
        if (texto.isNotBlank()) {
            escribir(texto)
            texto = ""
        }
    }
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.Bottom,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        TextField(
            value = texto,
            onValueChange = { texto = it },
            placeholder = { Text("Escríbele al Sapo") },
            modifier = Modifier.weight(1f),
            maxLines = 4,
            shape = MaterialTheme.shapes.extraLarge,
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { mandar() }),
            colors = TextFieldDefaults.colors(
                focusedContainerColor = MaterialTheme.colorScheme.surfaceContainer,
                unfocusedContainerColor = MaterialTheme.colorScheme.surfaceContainer,
                focusedIndicatorColor = Color.Transparent,
                unfocusedIndicatorColor = Color.Transparent
            )
        )
        FilledIconButton(
            onClick = {
                when {
                    texto.isNotBlank() -> mandar()
                    e.ocupada -> callar()
                    else -> tocar()
                }
            },
            modifier = Modifier.size(56.dp)
        ) {
            when {
                texto.isNotBlank() -> Icon(Icons.AutoMirrored.Rounded.Send, contentDescription = "Mandar")
                e.ocupada -> Dibujo(R.drawable.ic_alto, "Callar al Sapo")
                else -> Dibujo(R.drawable.ic_micro, "Hablarle al Sapo")
            }
        }
    }
}
