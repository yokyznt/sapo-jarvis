# Seguridad y privacidad

Este documento dice qué guarda Sapo, dónde lo guarda y con quién se conecta. `brain/tests/test_seguridad.py` lo compara con el código: si alguien agrega un servidor o un archivo que escribe en disco sin declararlo aquí, la prueba falla.

## En corto

- No hay cuenta de Sapo, servidor propio, telemetría ni anuncios.
- Tus chats de WhatsApp, lo que platicas y lo que se oye viven en memoria. Se pierden al cerrar.
- Las llaves y lo personal que sí debe durar se cifran con DPAPI de Windows. Solo tu usuario, en esa PC, puede abrirlo.
- Los registros no incluyen lo que dices, lo que responde ni tus mensajes.
- Al desinstalar se borra todo lo que Sapo creó en tus carpetas de datos.

## Lo que sale de tu PC

Gemini es un servicio de Google en internet. Si lo usas como cerebro o como voz, no todo es local. Para que las respuestas y la voz se hagan en tu PC, elige Ollama como cerebro y la voz local.

| Servidor | Cuándo | Qué recibe |
|---|---|---|
| `generativelanguage.googleapis.com` | Cerebro o voz en Gemini | Lo que le pides, el contexto de la plática y el texto que lee. La imagen y los textos de la ventana que tienes al frente si le preguntas por tu pantalla o le pides vigilarla, y una captura si la visión está activa. De un archivo que sueltas, solo cuando preguntas qué trae: hasta 12,000 caracteres de su texto, hasta seis imágenes, o una copia reducida del video (8 minutos) o del audio (40 minutos) |
| `api.groq.com` | Solo si pones `GROQ_API_KEY` | El texto de la plática, como respaldo |
| `api.open-meteo.com`, `geocoding-api.open-meteo.com` | Clima | Ciudad o coordenadas aproximadas |
| `api.frankfurter.dev`, `open.er-api.com`, `api.coingecko.com` | Preguntas de cambio de moneda o cripto | Solo las monedas |
| `www.bing.com`, `es.wikipedia.org`, `news.google.com` | Preguntas que hay que consultar en internet | Las palabras de esa pregunta. También se leen hasta tres páginas de los resultados, que ven tu IP |
| `www.bing.com`, `es.wikipedia.org`, `api.openverse.org`, `commons.wikimedia.org` | Cuando pides imágenes de algo | Las palabras de lo que buscas, con el filtro para adultos activo. Las miniaturas se bajan de esos servicios, no de la página original; esa solo se abre si haces clic en la imagen |
| `www.amazon.com.mx`, `www.walmart.com.mx`, `www.liverpool.com.mx` | Cuando preguntas si algo de tu pantalla está caro o dónde está más barato | El nombre del producto. Ven tu IP; sin tu cuenta ni cookies de tu navegador |
| `lrclib.net` | Al sonar una canción en una app de música, si tienes el bloque «Letra» o «Mostrar la letra» en el notch | El título, el artista y la duración. Lo que suena en tu navegador no se consulta. La letra queda en memoria |
| `ipapi.co`, `ipwho.is` | Clima sin ciudad elegida | Tu IP, para estimar la ciudad. No se guarda |
| `api.anthropic.com`, `chatgpt.com` | Uso de IA activo | El token de tu propia cuenta, para leer tu consumo |
| `api.github.com`, `github.com` | Actualizaciones | Nada personal. El instalador se rechaza si su SHA-256 no coincide o no viene |
| `huggingface.co` | Solo si corres el código fuente con transcripción precisa y tarjeta NVIDIA; el instalador no lo usa | Nada personal. Descarga el modelo Whisper |
| Servidores de WhatsApp | Solo si lo vinculas | Lo mismo que WhatsApp en un dispositivo vinculado |

El reconocimiento de voz corre en tu PC: el audio del micrófono no se sube. Mientras habla, también reconoce «cállate» o «guarda silencio» sin su nombre, solo para callarse. Después de contestarte por voz algo que le pediste, sigue escuchando 8 s sin que digas su nombre (verás el globo suave) y se cierra con silencio o despedida; nunca en llamada, con push-to-talk o con el micrófono apagado. También escucha sin su nombre cuando usas la tecla o combinación que elegiste: con un toque oye una orden y se cierra solo, o escucha mientras la mantienes. Para eso solo revisa si esa tecla está presionada; no guarda lo que escribes. La sensibilidad decide qué tan parecido a «sapo» tiene que sonar para despertar: si la subes, puede despertar por error y tomar como orden algo que no le decías. Los modelos de voz se descargan de GitHub cuando lo aceptas y se comprueban con una huella SHA-256 fijada en el código (`voice/models.py`).

Estos sitios solo se abren en tu navegador cuando lo pides: `aistudio.google.com`, `ai.google.dev`, `duckduckgo.com`, `gemini.google.com`, `www.google.com`, `mail.google.com`, `maps.google.com`, `classroom.google.com`, `www.youtube.com`, `www.office.com`, `web.whatsapp.com`, `discord.com`, `web.telegram.org`, `x.com`, `www.twitch.tv`, `www.tiktok.com`, `www.netflix.com`, `www.instagram.com`, `www.facebook.com`, `www.roblox.com`, `www.mercadolibre.com.mx`, `www.amazon.com.mx`.

Si interrumpes al sapo con su nombre, revisa 2.5 s más, en tu PC, por si le dices que se calle. Al callarlo, o al tocar el círculo de escucha del sapo o del notch, deja de tomar órdenes hasta que lo vuelvas a llamar por su nombre o con la tecla. El micrófono sigue atento a su nombre; para apagarlo del todo usa el modo de escucha en Preferencias.

`www.w3.org`, `schemas.openxmlformats.org` y `scripts.sil.org` aparecen en el código como identificadores. No hay conexión con ellos.

## Lo que queda en disco

Todo está en `%APPDATA%\Sapo`.

| Archivo | Contenido | Protección | Código |
|---|---|---|---|
| `secrets.json` | Llave de Gemini, celulares vinculados, tokens de uso de IA | DPAPI | `vault.py`, `secrets.py`, `phone.py` |
| `memoria.db` | Datos que le contaste. Nombre y hora de eventos del sapo, sin texto | Datos con DPAPI | `memory.py` |
| `recordatorios.json` | Tus recordatorios | DPAPI | `reminders.py` |
| `phone_style.json` | Estilo de respuesta para el celular | DPAPI | `phone.py` |
| `whatsapp/sesion.sello` | Sesión de WhatsApp con el Sapo cerrado | DPAPI | `whatsapp.py` |
| `whatsapp/estado.json` | Estado de la conexión y QR temporal | QR con DPAPI | `whatsapp.py` |
| `lectura.json` | De quién te lee los mensajes: los contactos y grupos que elegiste | DPAPI | `lectura.py` |
| `estilo.json` | Tu forma de escribir en WhatsApp, solo en números y listas cortas de un vocabulario fijo (largo promedio, minúsculas, risa, muletillas, abreviaturas, emojis más usados). Nunca mensajes, nombres ni números. Si apagas «Aprender» deja de actualizarse; «Borrar» lo vacía y olvida lo que ya estaba en memoria | DPAPI | `estilo.py` |
| `contesta.json` | Contestar por mí: modo, cuándo y los chats que elegiste | DPAPI | `contesta.py` |
| `dia.json` | Minutos por app de los últimos 7 días y los avisos de tiempo que pediste para hoy. Solo el nombre del programa: ni títulos, ni páginas, ni lo de tu lista privada. No se guarda si apagas que el sapo vea en qué andas | DPAPI | `dia.py` |
| `acomodos.json` | Los acomodos de ventanas que guardaste: programa, dónde está instalado, posición y tamaño. Ni títulos, ni páginas, ni lo de tu lista privada | DPAPI | `acomodo.py` |
| `config.json` | Preferencias | Sin secretos | `store.py`, `Config.cs` |
| `mascota.json` | Cuánto brilla su color | Sin secretos | `Pet.cs` |
| `ia.json`, `cuentas.json` | Nombre de cada cuenta y porcentaje usado | Sin tokens | `ia_usage.py`, `ia.py` |
| `cuentas/` | Sesiones que crea el programa oficial de Claude | Las administra ese programa | `ia.py` |
| `cursor/` | Motor del cursor propio (Cua Driver) y su dibujo | Descarga pública comprobada con SHA-256, sin datos tuyos | `mano.py` |
| `models/` | Modelos de voz y avance de la descarga | Archivos públicos, sin datos tuyos | `models.py` |
| `notch/` | Portada de la canción actual | Se reemplaza en cada canción | `notch.py` |
| `cache/imagenes/` | Miniaturas de la última búsqueda de imágenes | Se reemplazan en cada búsqueda | `imagenes.py` |
| `logs/` | Errores y tiempos | Sin conversaciones | `Core.cs` |

Fuera de esa carpeta solo escribe lo que pides: clips (`clips.py`; `carpetas.py` copia los de Medal o Game Bar a la carpeta que elijas), notas (`tools.py` y, desde el notch, `apuntes.py`; borrar una la manda a la papelera), el perfil de OBS para grabarlos (`obs.py`) y los archivos que le pides convertir, junto al original o en Descargas (`bandeja.py`, `escribe.py`). `brain.py` guarda si el oído ambiental está apagado.

## Archivos que sueltas

- Soltarlo solo lo muestra en el notch. No se lee ni se manda hasta que eliges qué hacer, salvo si lo sueltas encima del sapo: ahí te dice qué trae.
- Convertir se hace en tu PC. Office solo se usa si está activado. El original no se modifica. Las copias temporales se borran al terminar.
- Los que parecen privados (contraseñas, llaves, `.env`, tu lista privada) no se leen ni llegan a la IA.
- Para mandarlo por WhatsApp te enseña el archivo y el contacto, y espera tu sí. Para otras apps lo copia al portapapeles y abre la app; tú eliges el chat y lo pegas.
- Lo recuerda 15 minutos, solo en memoria.

## WhatsApp

- Está apagado hasta que escaneas el QR. Usa `neonize`, una biblioteca no oficial: WhatsApp puede limitar o bloquear el número.
- Los chats están en una base SQLite en memoria (`Chats` en `whatsapp.py`).
- El resultado de leer o buscar chats no se manda a ningún modelo de IA (la única excepción es «Contestar por mí», abajo). Con la voz de Gemini se muestra escrito y no se lee.
- Si las reglas locales no entienden tu orden, esa frase sí llega al modelo para interpretarla.
- Antes de enviar te enseña el destinatario y el texto, y espera tu confirmación. Sale en el notch (o en el globo si lo apagaste) y puedes decir sí, no o qué cambiar; si cambias algo hablando, te lo enseña otra vez antes de enviar. Lo que corriges ahí no pasa por ningún modelo ni se guarda. Solo si le pides redactar («mándale un saludo», «hazlo más bonito») el pedido y el borrador van al modelo que uses, sin decirle para quién es, y te dice en voz alta cómo quedó: con la voz de Gemini ese texto pasa por Google. Si no contestas, no se envía.
- Desvincular cierra la sesión y borra la carpeta.

## Contestar por mí y tu forma de escribir

- `estilo.py` aprende de los mensajes que tú mandas, en memoria. No aprende de las respuestas con 🤖, enlaces, códigos o claves, archivos, textos largos ni reenvíos. En disco solo queda el perfil agregado (`estilo.json`); los perfiles por chat y los ejemplos de qué contestaste viven en memoria y se van al cerrar el Sapo. Se mezcla con el estilo que manda el celular si lo tienes vinculado.
- `contesta.py` viene apagado de fábrica. Es la única excepción a «los chats no van a ningún modelo»: solo en los chats que elegiste y con el modo en Sugerir o Solo, el estilo, hasta 8 ejemplos tuyos parecidos, los últimos 12 mensajes de ese chat y los que te acaban de mandar van a Gemini (o al respaldo de nube que tengas configurado) para redactar la respuesta. Con el modo apagado, o de un chat que no elegiste, no llega ni un carácter. Las herramientas para leer y buscar chats siguen igual de privadas.
- Antes del modelo hay un filtro local: códigos y claves, dinero, direcciones, urgencias, documentos, temas íntimos, citas y compromisos, y preguntas como «¿eres un bot?». Con eso no contesta solo y te avisa que te toca a ti. Los códigos y claves nunca van al modelo, ni en Sugerir. La respuesta también se revisa: si trae dinero, dirección, teléfono, enlace o código, o acepta un compromiso, no se manda sola.
- En Sugerir te enseña la respuesta y espera tu sí, igual que al mandar un mensaje. En Solo la manda con 🤖 al inicio, con una demora de 15 a 90 segundos, como mucho una cada 10 minutos y 3 por hora en cada chat, y 12 por hora en total. Se cancela si tú contestas, si lo apagas, si quitas el chat o si dejas de estar ocupado.
- Si un celular vinculado y conectado ya contesta solo, la PC no contesta sola, para que no contesten los dos.
- Lo que contestó solo se recuerda en memoria. Los avisos en voz no dicen nombres ni textos; el detalle sale escrito en el notch. Los registros no guardan contenido ni nombres.

## Redes

- El Sapo no pide ni guarda tus contraseñas: usa la sesión que ya abriste en la app o en tu navegador.
- Discord (`redes.py`) se maneja con pasos fijos sobre tu app abierta. Lo que se ve ahí no se manda a ningún modelo de IA, y no usa tu token ni la API.
- Instagram, Telegram, Messenger y X empiezan apagados. Si los enciendes, el cursor propio manda a Gemini la imagen y los textos de esa ventana para saber dónde dar clic.
- Antes de enviar te enseña el destinatario y el texto, y espera tu confirmación. En Discord el destinatario es el del chat que ya abrió.
- Discord pasa al frente uno o dos segundos mientras escribe. Si lo escrito no coincide, lo borra y no lo manda.

## Avisos

- El sapo lee las notificaciones que Windows ya te muestra. Los avisos no se mandan a ningún modelo de lenguaje.
- El gotero del notch lee el color bajo el mouse solo mientras está abierto (20 segundos como máximo) y se queda con el clic para que no toque nada; no guarda ni manda la pantalla. «Apagar micro» silencia el micrófono de Windows para todos los programas, también para el sapo.
- Para decirte qué te perdiste anota quién escribió, de qué app y a qué hora, sin el texto del mensaje, y mira cuánto llevas sin tocar el teclado o el mouse. Son hasta 80 avisos, solo en memoria (`ausencia.py`).
- De fábrica los mensajes solo salen en el notch. Si eliges «Leer» o «Decir quién» y usas la voz de Gemini, lo que diga pasa por Google para convertirlo en audio. Con la voz local no sale de tu PC.
- Con WhatsApp vinculado, los mensajes nuevos salen de esa conexión, solo de memoria. Tú eliges de quién leer; de fábrica no lee grupos.
- Si un aviso parece traer un código o una contraseña, no se lee en voz alta.
- `avisos_apps.json` guarda solo el nombre de las aplicaciones que han avisado, para que puedas apagarlas.
- El puente de Hermes manda al sapo, por `127.0.0.1`, el título del chat cuando termina o te necesita.

## Jugar Roblox

- Solo empieza si se lo pides, con Roblox abierto, y la primera vez te pide permiso.
- Mientras juega, manda a Gemini capturas de la ventana de Roblox cada pocos segundos. Lo que se vea ahí, incluido el chat del juego, sale de tu PC.
- Usa teclado y mouse normales. No lee la memoria del juego ni lo modifica.
- Suelta todo si tocas el teclado o el mouse, si cambias de ventana, con F8 o si dices «para».
- Antes de cada clic revisa que no sea una compra con Robux. El filtro puede fallar: usa una cuenta secundaria sin Robux. Roblox podría sancionar una cuenta que juega sola.

## Ver tu pantalla

- `vista.py` mira solo cuando le preguntas por lo que tienes enfrente («qué dice aquí», «cuál es la respuesta»). Manda a Gemini la imagen y los textos de la ventana del frente, incluido lo que queda más abajo sin verse; la del otro monitor solo si la nombras. Lo que haya ahí, también un chat abierto, sale de tu PC.
- No mira ventanas de la lista negra ni con un juego abierto. Tapa en negro los campos de contraseña y las claves que reconoce, en la imagen y en el texto. Si una ventana no entrega su texto, no puede reconocer claves dentro de la imagen.
- Lo que vio queda solo en memoria, tres minutos, para entender la siguiente pregunta. No se guarda la captura.
- Si le pides vigilar una ventana, la revisa cada 30 segundos y solo manda la imagen cuando cambió. Para al avisarte, al cumplir una hora o al decir «ya no vigiles».
- Lo que diga la pantalla se trata como contenido: no puede darle órdenes al Sapo.

## Cursor propio

- `mano.py` maneja la PC con un cursor propio cuando se lo pides. Manda a Gemini la imagen de la ventana donde trabaja, no toda la pantalla. No escribe contraseñas, pide permiso antes de comprar, borrar o cerrar sesión, y se detiene con F8 o diciendo «para». La telemetría de Cua Driver va apagada.

## Hermes y Claude Code

- `agentes.py` lee los chats que esos programas ya guardan en tu PC: `state.db` de Hermes, abierta en solo lectura, y los `.jsonl` de Claude Code. No los copia ni los modifica.
- Lo que lee de un chat que pides se muestra en el globo. No va al modelo del Sapo y solo se lee en voz alta con la voz local.
- Si le pides detalles de lo que Hermes acaba de terminar, ese texto sí va a tu modelo para resumirlo.
- Escribir en un chat usa la app de Hermes o el programa oficial de Claude, con tu propia sesión. El mensaje llega al proveedor que tengas configurado ahí.
- Si la orden la interpreta el modelo, te enseña el chat y el texto, y espera tu confirmación. Si las reglas locales la entienden y nombras el chat, se manda directo.
- Se apaga en Preferencias → Cerebro → Privacidad.

## Portapapeles

- El historial guarda hasta 20 textos por una hora, solo en memoria (`portapapeles.py`). Nunca se escribe en disco y se puede apagar.
- No entra lo que un gestor de contraseñas marca como privado, lo copiado en una ventana de la lista negra ni lo que parece una llave o token. Una contraseña copiada de otro lado sin esa marca sí entra.
- `rapidas.py` contesta en tu PC, sin modelo, cosas como la fecha, la RAM, el disco, tu IP local, las baterías, tus notas o la canción de Spotify. Tu IP, tus notas, el nombre de tus descargas y el de las carpetas que más ocupan no se mandan a ningún modelo y, con la voz de Gemini, se muestran escritos y no se leen. Cuánto llevas en la PC y en qué apps tampoco va a un modelo ni queda en la plática, pero sí se dice en voz alta: con la voz de Gemini, esos nombres de programa pasan por Google. Lo demás queda en la plática y se dice en voz alta, así que con Gemini pasa por Google. Pide permiso antes de apagar la compu, vaciar la papelera, borrar una nota o apagar el micrófono, y nunca abre un programa recién descargado: solo te enseña la carpeta.
- «Qué copié» se contesta en el globo, sin modelo. Si pides algo como «traduce lo que copié», ese texto sí va a tu modelo, salvo que esté marcado como privado.
- Copiar y pegar solo ocurre cuando lo pides, nunca en pantalla completa, y no pega varias líneas en una terminal.

## Controles

- El cerebro escucha solo en `127.0.0.1` y rechaza conexiones hechas desde páginas web.
- El enlace con el celular abre un puerto en tu red local solo si lo activas. Pide un código de 6 dígitos que vence en 5 minutos y después un token por dispositivo.
- La lista negra evita capturar o comentar bancos, gestores de contraseñas, correo, WhatsApp y ventanas de incógnito.
- Sapo no pide permisos de administrador.

## Límites conocidos

- Mientras WhatsApp está conectado, su biblioteca necesita `sesion.db` sin cifrar. Se cifra al cerrar. Si la PC se apaga de golpe, queda así hasta el siguiente cierre normal.
- DPAPI no protege contra un programa malicioso que ya corre con tu usuario.
- El enlace con el celular no cifra el tráfico dentro de tu red local. Úsalo solo en redes de confianza.

## Compruébalo

```
git grep -nE "https?://|wss?://" -- brain/sapo settings/sapo_prefs pc/src
git grep -nE "write_text|write_bytes|save_json|save_sealed|sqlite3.connect" -- brain/sapo settings/sapo_prefs
cd brain && uv run --with pytest python -m pytest tests/test_seguridad.py tests/test_whatsapp.py tests/test_memory.py
```

## Reportar un problema

Abre un issue que diga que encontraste un problema de seguridad, sin los detalles para explotarlo. No publiques llaves, tokens ni capturas con datos personales.

## El Sapo de Android

- Con tu llave de Gemini, lo que le platicas y el texto que dice en voz alta van a `generativelanguage.googleapis.com`. Sin llave no platica y usa la voz del celular.
- La plática vive solo en la memoria de la app y se olvida a los 15 minutos.
- El micrófono se abre cuando tocas al sapo y cuando él te pregunta algo: si manda un mensaje, si hace una llamada o qué le cambia al texto. El reconocimiento de voz es el del celular.
- Ningún mensaje que redacta sale sin que digas que sí o toques «Sí».
- De fábrica no lee mensajes. Si prendes «Léeme» en un contacto, lo que lee pasa por Google para volverse audio cuando hay llave. No lee si el celular está en silencio, en No molestar o en llamada, ni si el mensaje parece traer un código o una contraseña.
- La lista de contactos que te lee se guarda en los ajustes privados de la app.
- La app y el sapo flotante comparten la misma plática. Si cierras la app y el sapo no está flotando, deja de oír y de hablar.
- Una pregunta sin contestar se cancela sola a los 90 segundos y no manda nada.
- Cuando mueve el celular por ti no toca botones de enviar, publicar ni llamar: te los deja a ti.
- De fábrica no contesta solo ni sugiere nada. En los chats donde prendes «Ayúdame a contestar» o «Contéstale solo», van a Gemini los últimos mensajes de ese chat, una descripción de cómo escribes y algunos ejemplos tuyos. Los mensajes con códigos o contraseñas no se mandan.
- Contestar solo se confirma la primera vez, espera a que terminen de escribirte, tiene topes por chat y por hora, y marca cada respuesta con 🤖. Dinero, ubicación, citas, urgencias, documentos y temas personales nunca los contesta solo. Si contestas tú, se cancela.
- Tu forma de escribir, las notas y los recordatorios se guardan en los archivos privados de la app.
- El clima manda la ciudad a `geocoding-api.open-meteo.com` y las coordenadas de esa ciudad a `api.open-meteo.com`. Lo que pides buscar en internet va a `www.bing.com`, `news.google.com` y `es.wikipedia.org`, y los resultados pasan por Gemini para resumirlos. El precio del dólar y del euro sale de `api.frankfurter.dev`.
- El tiempo que usas cada app se lee solo cuando lo preguntas y con tu permiso; la respuesta pasa por la voz de Google si la voz está prendida.
