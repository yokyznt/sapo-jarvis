package io.github.yokyznt.sapo.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.github.yokyznt.sapo.Cerebro
import io.github.yokyznt.sapo.Enlace
import io.github.yokyznt.sapo.R
import io.github.yokyznt.sapo.Store
import io.github.yokyznt.sapo.flotante.SapoFlotante

enum class Lugar(val padre: Lugar?) {
    Sapo(null), Mensajes(null), Ajustes(null),
    Historial(Mensajes), Sapito(Ajustes), Llave(Ajustes), Permisos(Ajustes),
    Estilo(Ajustes), Auto(Ajustes), Pc(Ajustes), Privacidad(Ajustes)
}

@Composable
fun Principal() {
    val ctx = LocalContext.current
    var lugar by rememberSaveable { mutableStateOf(Lugar.Sapo) }
    var tick by remember { mutableIntStateOf(0) }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { tick++ }
    val v by Store.cambios.collectAsStateWithLifecycle()
    val escena by Cerebro.sesion.escena.collectAsStateWithLifecycle()
    val pc by Enlace.estado.collectAsStateWithLifecycle()
    val a = remember(v) { Store.ajustes }
    val listos = remember(tick, v) { Paso.entries.filter { listo(ctx, it) }.toSet() }
    val version = remember { runCatching { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName }.getOrNull().orEmpty() }
    val guardado = rememberSaveableStateHolder()
    val atras = { lugar = lugar.padre ?: Lugar.Sapo }
    val refrescar = { tick++; Unit }
    LaunchedEffect(tick, v) { SapoFlotante.sincronizar(ctx) }
    BackHandler(enabled = lugar != Lugar.Sapo) { atras() }

    Marco(lugar, { lugar = it }) {
        guardado.SaveableStateProvider(lugar) {
            when (lugar) {
                Lugar.Sapo -> Platica(
                    escena, Paso.entries.count { it.esencial && it !in listos },
                    tocar = Cerebro.sesion::tocar,
                    escribir = Cerebro.sesion::escribir,
                    elegir = Cerebro.sesion::elegir,
                    callar = Cerebro.sesion::callar,
                    borrar = Cerebro.sesion::borrar,
                    verPasos = { lugar = Lugar.Permisos }
                )
                Lugar.Mensajes -> Mensajes(
                    remember(v) { Store.conversaciones.values.sortedByDescending { it.ultima } },
                    a.lista, a.leer, a.solos.orEmpty(), a.auto.corriendo, a.voz, Store::activar, Store::leerDe, Store::ponerSolo
                ) { lugar = Lugar.Historial }
                Lugar.Ajustes -> AjustesPantalla(a, listos, pc, remember(v) { Store.importado.chats > 0 || Store.aprendidos() > 0 }, version) { lugar = it }
                Lugar.Historial -> Historial(remember(v) { Store.historial.asReversed() }, a.auto, atras)
                Lugar.Sapito -> SapitoPagina(a, refrescar, atras)
                Lugar.Llave -> LlavePagina(a, refrescar, atras)
                Lugar.Permisos -> Preparar(ctx, listos, refrescar, { lugar = Lugar.Llave }, atras)
                Lugar.Estilo -> EstiloPantalla(atras)
                Lugar.Auto -> Pagina("Contestar solo", "", atras) { ModoAutomatico() }
                Lugar.Pc -> Pagina("Tu PC", "", atras) { TuPc() }
                Lugar.Privacidad -> PrivacidadPagina(atras)
            }
        }
    }
}

@Composable
fun Marco(lugar: Lugar, ir: (Lugar) -> Unit, contenido: @Composable () -> Unit) {
    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        bottomBar = {
            NavigationBar(containerColor = MaterialTheme.colorScheme.surfaceContainerLow, tonalElevation = 0.dp) {
                listOf(Lugar.Sapo, Lugar.Mensajes, Lugar.Ajustes).forEach { l ->
                    NavigationBarItem(
                        selected = lugar == l || lugar.padre == l,
                        onClick = { ir(l) },
                        icon = {
                            when (l) {
                                Lugar.Sapo -> Dibujo(R.drawable.ic_stat_sapo, null)
                                Lugar.Mensajes -> Dibujo(R.drawable.ic_mensajes, null)
                                else -> Icon(Icons.Rounded.Settings, contentDescription = null)
                            }
                        },
                        label = { Text(l.name) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                            indicatorColor = MaterialTheme.colorScheme.primaryContainer
                        )
                    )
                }
            }
        }
    ) { pad ->
        Box(Modifier.padding(pad).consumeWindowInsets(pad).imePadding().fillMaxSize()) { contenido() }
    }
}
