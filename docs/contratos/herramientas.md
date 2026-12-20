# Contrato de herramientas (fase 4) y banco de frases

Cada orden se traduce a un `Plan` = lista de pasos `{"herramienta": "<modulo.accion>", "args": {...}}`.
En `brain/tests/frases/frases.jsonl` cada línea es:

```json
{"texto": "...", "herramienta": "modulo.accion", "args": {...}, "contexto": {...}}
```

- `contexto` es opcional: `ventana` (app al frente), `ultimo` (último objeto mencionado), `musica` (true/false), `juego` (true/false).
- Órdenes compuestas: `"herramienta": "plan"` y `"args": {"pasos": [{"herramienta": ..., "args": ...}, ...]}`.
- Charla o preguntas sin acción: `"herramienta": "charla"`, `"args": {}`.
- Los valores de texto en `args` van en minúsculas y sin artículos de relleno. El banco compara sin acentos ni mayúsculas; un arg esperado coincide si el valor obtenido lo contiene o es igual. Números exactos.

## Herramientas

| herramienta | args | confirma |
|---|---|---|
| `apps.abrir` | `nombre` | no |
| `apps.cerrar` | `nombre` | no |
| `apps.minimizar` | `nombre` (opcional; `"todo"` = todas) | no |
| `apps.maximizar` | `nombre` | no |
| `apps.mostrar` | `nombre` | no |
| `sistema.volumen` | `nivel` 0-100 o `cambio` (+N/-N) | no |
| `sistema.silencio` | `on` bool | no |
| `sistema.brillo` | `nivel` 0-100 o `cambio` | no |
| `sistema.apagar` | - | sí |
| `sistema.reiniciar` | - | sí |
| `sistema.suspender` | - | no |
| `sistema.bloquear` | - | no |
| `sistema.captura` | - | no |
| `sistema.hora` | - | no |
| `musica.poner` | `busqueda`, `donde` (`spotify`/`youtube`, opcional) | no |
| `musica.control` | `accion` (`pausa`/`sigue`/`siguiente`/`anterior`/`repetir`) | no |
| `archivos.buscar` | `consulta`, `carpeta` (opcional) | no |
| `archivos.abrir` | `ruta` (o nombre/carpeta conocida: descargas, documentos, escritorio) | no |
| `archivos.mover` | `origen`, `destino` | sí |
| `archivos.copiar` | `origen`, `destino` | no |
| `archivos.renombrar` | `ruta`, `nuevo` | sí |
| `archivos.borrar` | `ruta` | sí |
| `web.buscar` | `consulta` | no |
| `web.abrir` | `url` (dominio o sitio: `youtube.com`) | no |
| `web.leer` | `url` (opcional: pestaña actual) | no |
| `obs.clip` | `segundos` (opcional) | no |
| `obs.grabar` | `on` bool | no |
| `obs.escena` | `nombre` | no |
| `hermes.escribir` | `texto` | no |
| `hermes.estado` | - | no |
| `whatsapp.enviar` | `contacto`, `texto` | sí |
| `discord.enviar` | `destino`, `texto` | sí |
| `memoria.guardar` | `texto` | no |
| `memoria.olvidar` | `tema` | no |
| `memoria.buscar` | `pregunta` | no |
| `recordatorios.crear` | `texto`, `cuando` (texto tal cual: "en 10 minutos", "mañana a las 7") | no |
| `recordatorios.listar` | - | no |
| `clima.consultar` | `ciudad` (opcional) | no |
| `pantalla.tarea` | `app`, `tarea` | no |
| `portapapeles.leer` | - | no |
| `notas.crear` | `texto` | no |
| `calcular` | `expresion` | no |
| `deshacer` | - | no |
| `cancelar` | - | no |
| `charla` | - | no |

`instalar` (cualquier instalación) también confirma.

## Despacho local: qué falta en el Toolbox

`despachar` solo traduce a herramientas que ya existen en `brain/sapo/tools.py`. Estas siguen cayendo a la IA (o al flujo propio del cerebro) hasta que alguien cree la herramienta real:

- `web.leer`.
- `recordatorios.crear` con "mañana a las N" (`set_timer` no entiende el día).
- `whatsapp.enviar`, `discord.enviar` (confirman; no hay herramienta, así que nunca se ejecutan sin confirmar).
- `memoria.*` y `hermes.*`: el cerebro ya los atiende fuera del Toolbox (`learn`, `forget`, `for_hermes`).
- `cancelar`, `deshacer` (el Toolbox ya tiene `file_undo` para mover/renombrar, pero la orden suelta no se mapea porque no dice qué deshacer), `musica.control` con `repetir`.

## Herramientas del Toolbox añadidas en la fase 4c

| orden | herramienta | notas |
|---|---|---|
| `sistema.brillo` | `brightness` (`action` up/down/set/get, `percent`) | WMI por PowerShell oculto; si no, DDC/CI (Dxva2). Un monitor sin soporte responde en texto, sin error. |
| `obs.grabar` | `obs_record` (`action` start/stop) | obs-websocket en 127.0.0.1; si OBS está cerrado lo dice. |
| `obs.escena` | `obs_scene` (`name`) | Busca la escena por nombre aproximado. |
| `archivos.buscar` | `file_search` (`query`, `folder`) | Solo Escritorio, Documentos, Descargas, Imágenes, Videos y D:. Ignora archivos privados. |
| `archivos.copiar` | `file_copy` (`source`, `dest`) | No pisa nada. |
| `archivos.mover` | `file_move` (`source`, `dest`) | Confirma. No pisa nada. |
| `archivos.renombrar` | `file_rename` (`path`, `new_name`) | Confirma. Conserva la extensión si no se da. |
| - | `file_undo` | Deshace el último mover o renombrar (solo en memoria del proceso). |
| `recordatorios.listar` | `list_timers` | Lista los pendientes de `set_timer` (también solo en memoria del proceso). |

Nunca se borra: `file_*` no tiene operación de borrado; `delete_file` sigue siendo la única y manda a la papelera con confirmación.
