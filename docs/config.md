# Configuración compartida

Archivo: `%APPDATA%\Sapo\config.json` (o `%SAPO_HOME%\config.json`). JSON UTF-8, se escribe atómico (`.tmp` + rename). Cada programa solo toca su sección y conserva las demás. Cambios en vivo: el sapo y el cerebro releen el archivo cuando cambia su fecha de modificación (sondeo cada 1 s).

```json
{
  "pc": {
    "skin": "clasico",
    "energy": "Zen | Normal | Travieso",
    "size": 0,
    "monitor": "auto | <índice>",
    "notch": "principal | arriba | apagado",
    "sounds": true,
    "volume": 0.6
  },
  "brain": {
    "provider": "gemini | ollama",
    "gemini_model": "gemini-flash-latest",
    "gemini_lite_model": "gemini-flash-lite-latest",
    "ollama_model": "qwen3.5:4b",
    "ollama_game_model": "qwen3.5:2b",
    "personality": "sarcastico | tierno | tranquilo",
    "chatty": false,
    "comment_minutes": 10,
    "ambient": true,
    "attention": true,
    "vision": true,
    "hermes": true,
    "clip_history": true,
    "blacklist": ["keepass", "1password", "bitwarden", "bbva", "banamex", "santander", "banorte", "whatsapp", "outlook", "gmail", "inprivate", "incógnito", "hermes"]
  },
  "voice": {
    "enabled": true,
    "listen": "siempre | palabra | apagado | ptt",
    "ptt_key": "F9",
    "wake": "oye sapo",
    "wake_engine": "texto | oww",
    "wake_threshold": 0.9,
    "quiet_hours": "23:00-07:00",
    "stt": "preciso | rapido",
    "engine": "gemini | local",
    "voice": "Zephyr",
    "gemini_speed": 1.0,
    "pitch": 2.5,
    "speed": 1.08,
    "mic": "",
    "speaker": ""
  },
  "clips": {
    "enabled": false,
    "method": "obs | native | medal | gamebar",
    "seconds": 30,
    "buffer": 120,
    "fps": 30,
    "folder": "",
    "monitor": 0,
    "medal_hotkey": "F8",
    "audio": true
  },
  "startup": { "autostart": false, "command": "" },
  "phone": { "enabled": false, "name": "" },
  "macros": [
    { "frase": "modo trabajo", "pasos": ["abre spotify", "pon el volumen al 30"] }
  ],
  "apps": [
    { "proceso": "obs64.exe", "accion": "callado" }
  ]
}
```

`size`: 0 chico, 1 mediano, 2 grande. Valores faltantes o inválidos = default.

## Migración de configs viejas

Preferencias aplica `store.migrate` al cargar (y reescribe el archivo al abrir si cambió algo). Es idempotente y conserva las claves que no conoce:

- Claves sueltas en la raíz (`skin`, `volume`, `provider`, `engine`, `mic`, `autostart`...) pasan a su sección si esa sección no las tiene ya.
- Sin `voice.listen`, se deduce de `brain.ambient` (`siempre` / `palabra`); `brain.ambient` se conserva.
- `brain.persona: "como_yo"` pasa a `brain.personality`.
- Voces Kokoro (`ef_dora`, `em_alex`...) con motor `gemini` pasan a `voice.gemini_voice` si es válida, o a `Zephyr`; los nombres de Gemini se normalizan a su mayúscula (`zephyr` -> `Zephyr`).
- `voice.voice` por defecto es `Zephyr` (motor `gemini`); con motor `local` es `ef_dora`. Preferencias ofrece las cuatro más parejas (`Zephyr`, `Leda`, `Iapetus`, `Achird`); si ya tenías otra, se conserva.
- `voice.gemini_speed` (0.7 a 1.5) es la velocidad de la voz de Gemini; `voice.pitch` y `voice.speed` son solo de la voz local. `voice.gemini_pitch` ya no se usa.

## Escucha, charla y notch

- `voice.listen` (default `"siempre"`): modo de escucha que elige Preferencias. `siempre` = oye todo y decide cuándo meterse (`brain.ambient: true`); `palabra` = solo despierta con la palabra clave (`brain.ambient: false`); `apagado` = no usa el micrófono (`brain.ambient: false`); `ptt` = «Mantén una tecla para hablar»: solo oye mientras `voice.ptt_key` está presionada y todo lo que dices con ella es una orden directa, sin palabra clave (`brain.ambient: false`). El proceso de voz y el cerebro releen el modo en caliente (sin reiniciar): `apagado` descarta el audio del micrófono, `palabra` no manda `heard`, y el cerebro ignora cualquier `heard` si el modo no es `siempre`. Lo que se oye en ambiente (`heard`) nunca ejecuta herramientas. Preferencias escribe `voice.listen` y `brain.ambient` juntos en una sola escritura atómica. Si falta `voice.listen` se deduce de `brain.ambient`. El archivo `oido_apagado` (lo que crea «deja de escucharme») sigue mandando sobre `ambient`.
- `voice.wake_engine` (default `"texto"`): `texto` busca la frase en la transcripción; `oww` usa el modelo de palabra clave (openWakeWord).
- `voice.wake_threshold` (default `0.9`, rango 0.5–0.99): umbral del modelo `oww`. Más bajo despierta más fácil; más alto da menos falsas alarmas. Con `texto` se ignora.
- `voice.quiet_hours` (default `""` = sin horario): `"HH:MM-HH:MM"` en hora local, 24 h; puede cruzar medianoche (`23:00-07:00`). Dentro del horario el sapo se comporta como `apagado` (también con `ptt`). Inicio inclusivo, fin exclusivo: con `23:00-07:00` a las 06:59 no escucha y a las 07:00 sí. Inicio y fin no pueden ser iguales.
- `voice.ptt_key` (default `"F9"`): una sola tecla para el modo `ptt`: `F1`–`F24`, una letra o dígito, `Alt derecho`, `XBUTTON1`/`XBUTTON2` (botones laterales del mouse), `Pausa`, `Insert`, `Home`, `End`. Se sondea con `GetAsyncKeyState` cada ~30 ms (sin hooks). No se acepta `Ctrl+Shift+Espacio` (lo usa el sapo), combinaciones ni la barra espaciadora; un valor inválido se trata como `F9`.
- `brain.chatty` (default `false`): «hablar por su cuenta». En `true` comenta solo cada `comment_minutes`; en `false` solo habla cuando le hablan.
- `pc.notch` (default `"principal"`): dónde va la isla del sapo: `principal` = monitor principal, `arriba` = monitor de arriba, `apagado` = sin isla.

`brain.personality: "como_yo"` (también se acepta `brain.persona: "como_yo"`): el sapo habla como escribe el usuario usando el `describe` que mandó el celular (`phone_style.json`). Sin estilo guardado habla neutral.

## Avisos (`avisos`)

| Clave | Valores | Default |
|---|---|---|
| `hermes`, `permiso`, `ia` | `voz`, `notch`, `no` | `voz` |
| `mensajes` | `leer`, `quien`, `notch`, `no` | `notch` |
| `recordatorios` | `voz`, `notch` | `voz` |
| `bateria`, `otras` | `voz`, `notch`, `no` | `notch` |
| `jugando` | `voz` (igual), `notch` (sin voz), `no` | `voz` |
| `ia_limite` | 50 a 95 | `80` |
| `segundos` | 3 a 20; recordatorios y permisos duran el doble | `6` |
| `silencio` | nombres de aplicaciones en minúsculas | `[]` |

En llamada, en silencio o en horario de silencio no habla. Lo de Hermes, los recordatorios y el uso de IA lo dice después.

## Comandos propios (`macros`) y reglas por app (`apps`)

Las dos son listas en la raíz del archivo (no secciones con claves). Las escribe Preferencias (pestaña Comandos) y el cerebro las relee en caliente junto con el resto del archivo. Entradas inválidas se ignoran sin tirar el resto.

- `macros`: lista de `{"frase": "...", "pasos": ["orden", ...]}`. Máx. 20 macros; frase de 3 a 60 caracteres; de 1 a 8 pasos (texto de orden, máx. 200 caracteres, los pasos vacíos se descartan). No puede haber frases repetidas: se comparan normalizadas (minúsculas, sin acentos ni signos, espacios colapsados). Preferencias rechaza la lista completa si algo falla; el cerebro se queda con las entradas válidas.
- Ejecución: cuando una orden directa (`chat`, es decir, tecleada, de voz con palabra clave o de `ptt`) coincide normalizada con la frase de una macro, el cerebro corre cada paso en orden por el mismo camino que una orden normal (`on_chat`: confirmaciones, herramientas, respuesta). También acepta la frase precedida por «sapo» u «oye sapo». Los pasos no vuelven a expandir macros (sin recursión). Lo que se oye en ambiente (`heard`) nunca dispara macros.
- `apps`: lista de `{"proceso": "obs64.exe", "accion": "callado | sin_comentarios | ocultar"}`. `proceso` es el nombre del ejecutable (sin ruta, minúsculas; se acepta sin `.exe`); una sola regla por proceso, máx. 50.
  - `callado`: con esa app en primer plano el sapo no habla por su cuenta (comentarios, eventos, charla ambiente, avisos de Hermes —que se guardan y se dicen al salir de la app—); sigue contestando a las órdenes que le das.
  - `sin_comentarios`: no comenta lo que ve de esa app (atención/visión); lo demás sigue igual.
  - `ocultar`: lo lee el sapo (Godot) en una versión posterior: se esconde mientras esa app está en primer plano. El cerebro no hace nada con esta acción.
  - Las reglas usan el primer plano que observa la atención, así que con `brain.attention: false` no se aplican.

## Enlace con el celular (etapa 9)

- `phone.enabled` (default `false`): el cerebro abre `ws://0.0.0.0:8766` y el descubrimiento UDP en `8767` solo mientras esté en `true`; se enciende y apaga en vivo (revisión cada 1 s). Al apagarlo cierra las conexiones (código 1001). `phone.name`: nombre que responde el descubrimiento; vacío = nombre del equipo.
- Descubrimiento: el cel manda `SAPO?` por UDP a 8767; respuesta `{"sapo":1,"port":8766,"name":"<equipo>"}`.
- Windows puede pedir permiso de firewall la primera vez (sin admin; el usuario acepta "Redes privadas").
- Límites: mensajes de texto ≤ 64 KB (más grande cierra con 1009), máx. 3 conexiones (la 4.ª cierra con 1013), el primer mensaje debe ser `hello` o `pair` en ≤ 10 s; si no, `{"type":"error","why":...}` y cierre 1008. Conexiones con `Origin` (navegadores) se rechazan.
- Tras `hello` válido: `{"type":"ok"}` y luego `{"type":"pc",...}`; tras `pair` válido: `{"type":"paired","token":...}` y luego `pc` (la conexión queda autenticada). `pc` se reenvía cuando cambia: `gaming` = el sapo está en modo juego, `app` = nombre del ejecutable en primer plano solo si `gaming` (y no está en la lista negra), `away` = sin teclado/ratón ≥ 5 min según la atención (false si la atención está apagada).
- `why` posibles: `no_code`, `bad_code`, `expired`, `too_many`, `bad_token`, `need_hello`, `bad_msg`, `bad_style`, `bad_phone`, `unknown`, `unavailable`.
- `style` → se guarda en `%APPDATA%\Sapo\phone_style.json` `{"profile":{...},"describe":"...","device":"...","at":"..."}` (describe limpio, máx. 2000 caracteres). `phone` → se guarda en memoria del cerebro (`busy`, `auto`).

### Código de vinculación

Lo genera Preferencias (botón "Vincular celular"): 6 dígitos con `SystemRandom`, vale 5 min. Se guarda **cifrado** en `secrets.json` como `"phone_pair": base64(DPAPI(json {"code":"123456","expires":<epoch s>,"tries":0}))`. El cerebro lo lee en cada `pair`: si vence o llega a 5 intentos fallidos lo borra; cada fallo incrementa `tries` (persistido); al acertar lo borra y agrega el token. Comparación con `hmac.compare_digest`.

### Tokens

`secrets.json` → `"phone_tokens": [{"id":"<8 hex>","device":"Nothing A059","date":"2026-10-31T12:00:00","token":"<base64 DPAPI del token de 64 hex>"}]` (máx. 20). Preferencias lista `device`/`date` y revoca borrando la entrada; el cerebro relee el archivo cuando cambia y cierra (1008) las conexiones de tokens revocados.

## Secretos

`%APPDATA%\Sapo\secrets.json`: `{"gemini_api_key": "<base64 de CryptProtectData(utf-8, scope usuario)>", "phone_pair": "...", "phone_tokens": [...]}` (ver arriba). Nunca en `config.json`, nunca en el repo, nunca en logs. Lo escribe Preferencias (el cerebro solo toca `phone_pair` y `phone_tokens`); lo lee el cerebro con `CryptUnprotectData`. Variable de entorno `GEMINI_API_KEY` tiene prioridad (desarrollo).
