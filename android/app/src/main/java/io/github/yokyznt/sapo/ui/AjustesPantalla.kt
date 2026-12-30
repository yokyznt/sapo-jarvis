package io.github.yokyznt.sapo.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import io.github.yokyznt.sapo.Ajustes
import io.github.yokyznt.sapo.Enlace
import io.github.yokyznt.sapo.EstadoPc
import io.github.yokyznt.sapo.Gemini
import io.github.yokyznt.sapo.Llave
import io.github.yokyznt.sapo.Permisos
import io.github.yokyznt.sapo.Store
import io.github.yokyznt.sapo.flotante.SapoFlotante
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun AjustesPantalla(a: Ajustes, listos: Set<Paso>, pc: EstadoPc, aprendido: Boolean, version: String, abrir: (Lugar) -> Unit) {
    val faltan = Paso.entries.count { it.esencial && it !in listos }
    Centrado {
        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Titulo("Ajustes", Modifier.padding(start = 4.dp, top = 24.dp))
            Grupo {
                Entrada(
                    "Sapito y voz",
                    (if (a.flotante) "Flotando" else "Sin flotar") + if (a.voz) ", con voz" else ", sin voz"
                ) { abrir(Lugar.Sapito) }
                Raya()
                Entrada("Llave de Gemini", if (Paso.Llave in listos) "Guardada" else "Falta ponerla", Paso.Llave !in listos) { abrir(Lugar.Llave) }
                Raya()
                Entrada(
                    "Permisos",
                    when (faltan) {
                        0 -> "Todo listo"
                        1 -> "Falta 1"
                        else -> "Faltan $faltan"
                    },
                    faltan > 0
                ) { abrir(Lugar.Permisos) }
            }
            Grupo {
                Entrada("Tu forma de escribir", if (aprendido) "Ya la voy aprendiendo" else "Todavía no la conozco") { abrir(Lugar.Estilo) }
                Raya()
                Entrada(
                    "Contestar solo",
                    when {
                        !a.auto.activo -> "Apagado"
                        a.auto.pausado -> "En pausa"
                        else -> "Prendido"
                    }
                ) { abrir(Lugar.Auto) }
                Raya()
                Entrada("Tu PC", if (a.pc == null) "Sin vincular" else Enlace.texto(pc)) { abrir(Lugar.Pc) }
            }
            Grupo { Entrada("Privacidad", "Qué se queda en tu cel y qué sale") { abrir(Lugar.Privacidad) } }
            Text("Sapo $version", Modifier.padding(start = 4.dp), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun Raya() = HorizontalDivider(Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.outlineVariant)

@Composable
fun SapitoPagina(a: Ajustes, refrescar: () -> Unit, atras: () -> Unit) {
    val ctx = LocalContext.current
    val pedir = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        refrescar()
        if (!Permisos.encima(ctx)) Permisos.abrirEncima(ctx) else SapoFlotante.sincronizar(ctx)
    }
    Pagina("Sapito y voz", "", atras) {
        Tarjeta(null) {
            Interruptor("Sapito flotante", a.flotante, "Flota sobre tus apps. Tócalo para hablarle y mantenlo apretado para su menú.") { on ->
                Store.ponerFlotante(on)
                val faltan = buildList {
                    if (!Permisos.tiene(ctx, Manifest.permission.RECORD_AUDIO)) add(Manifest.permission.RECORD_AUDIO)
                    if (Build.VERSION.SDK_INT >= 33 && !Permisos.avisos(ctx)) add(Manifest.permission.POST_NOTIFICATIONS)
                }
                when {
                    !on -> SapoFlotante.sincronizar(ctx)
                    faltan.isNotEmpty() -> pedir.launch(faltan.toTypedArray())
                    !Permisos.encima(ctx) -> Permisos.abrirEncima(ctx)
                    else -> SapoFlotante.sincronizar(ctx)
                }
            }
            if (a.flotante && !Permisos.encima(ctx)) {
                Text("Falta permitir que me muestre encima de otras apps.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.tertiary)
                FilledTonalButton(onClick = { Permisos.abrirEncima(ctx) }) { Text("Dar permiso") }
            }
            Text("Tamaño", style = MaterialTheme.typography.titleSmall)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("Chico", "Mediano", "Grande").forEachIndexed { i, nombre ->
                    FilterChip(selected = a.tamano == i, onClick = { Store.ponerTamano(i) }, label = { Text(nombre) })
                }
            }
        }
        Tarjeta(null) {
            Interruptor("Hablar en voz alta", a.voz, "Si lo apagas, solo contesto por escrito. Lo que me escribes nunca lo contesto en voz alta.") { Store.ponerVoz(it) }
        }
    }
}

@Composable
fun LlavePagina(a: Ajustes, refrescar: () -> Unit, atras: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var llave by remember { mutableStateOf("") }
    var hay by remember { mutableStateOf(Llave.existe(ctx)) }
    var modelo by remember { mutableStateOf(a.modelo) }
    var mensaje by remember { mutableStateOf("") }
    var probando by remember { mutableStateOf(false) }
    Pagina("Llave de Gemini", "Se guarda cifrada en tu cel y solo se usa para hablar con Google.", atras) {
        Tarjeta(null) {
            OutlinedTextField(
                value = llave,
                onValueChange = { llave = it },
                label = { Text(if (hay) "Cambiar la llave guardada" else "Pega tu llave") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
                shape = MaterialTheme.shapes.medium,
                modifier = Modifier.fillMaxWidth()
            )
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(enabled = llave.isNotBlank(), onClick = {
                    mensaje = if (runCatching { Llave.guardar(ctx, llave.trim()) }.isSuccess) "Guardada." else "No pude guardarla. Inténtalo otra vez."
                    llave = ""
                    hay = Llave.existe(ctx)
                    refrescar()
                }) { Text("Guardar") }
                FilledTonalButton(enabled = hay && !probando, onClick = {
                    probando = true
                    mensaje = ""
                    scope.launch {
                        mensaje = runCatching {
                            val k = withContext(Dispatchers.IO) { Llave.leer(ctx) } ?: error("")
                            Gemini.generar(k, Store.ajustes.modelo, "Contesta solo: listo")
                        }.fold({ "Funciona." }, { "No funcionó. Revisa la llave y tu internet." })
                        probando = false
                    }
                }) { Text(if (probando) "Probando" else "Probar") }
                if (hay) TextButton(onClick = {
                    Llave.borrar(ctx)
                    hay = false
                    mensaje = "Borrada."
                    refrescar()
                }) { Text("Borrar", color = MaterialTheme.colorScheme.error) }
            }
            if (mensaje.isNotEmpty()) Text(mensaje, style = MaterialTheme.typography.bodyMedium)
            TextButton(onClick = { Permisos.abrirWeb(ctx, "https://aistudio.google.com/apikey") }) { Text("Sacar una llave gratis") }
        }
        Tarjeta("Modelo para sugerir respuestas") {
            OutlinedTextField(
                value = modelo, onValueChange = { modelo = it }, label = { Text("Modelo") }, singleLine = true,
                shape = MaterialTheme.shapes.medium, modifier = Modifier.fillMaxWidth()
            )
            FilledTonalButton(enabled = modelo.trim() != a.modelo, onClick = {
                Store.ponerModelo(modelo.trim())
                modelo = Store.ajustes.modelo
            }) { Text("Guardar modelo") }
        }
    }
}

@Composable
fun PrivacidadPagina(atras: () -> Unit) {
    Pagina("Privacidad", "", atras) {
        Tarjeta("Se queda en tu cel") {
            Nota("Tus chats, tu forma de escribir, tu historial, tus notas, tus recordatorios y tu llave.")
            Nota("La plática solo vive en la memoria y se me olvida a los 15 minutos.")
        }
        Tarjeta("Va a Google, con tu llave") {
            Nota("Lo que me platicas y lo que digo en voz alta, también los mensajes que me pidas leer.")
            Nota("En los chats que prendas: los últimos mensajes, cómo escribes y algunos ejemplos tuyos, para pensar la respuesta. Los códigos y contraseñas no.")
            Nota("Lo que me pidas buscar en internet y los resultados, para resumirlos.")
            Nota("Los textos de la pantalla, cuando me pides mover el cel por ti.")
        }
        Tarjeta("Va a otros sitios") {
            Nota("Clima: la ciudad va a Open-Meteo.")
            Nota("Búsquedas: tu pregunta va a Bing, Google Noticias y Wikipedia. El dólar y el euro salen de Frankfurter.")
        }
        Tarjeta("Va a tu PC, si la vinculas") { Nota("Lo que le pidas a la PC, tu forma de escribir y si estás ocupado. Tus chats no.") }
        Tarjeta("Lo que no hago") {
            Nota("No mando mensajes ni llamo sin tu sí, salvo si prendes Contestar solo.")
            Nota("No leo códigos ni contraseñas en voz alta.")
            Nota("No abro el micrófono si no me tocas o no te pregunté algo.")
        }
    }
}
