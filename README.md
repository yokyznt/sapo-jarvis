<div align="center">

<img src="pc/icon.png" width="96" alt="Sapo">

# Sapo-Jarvis

**Un sapito con IA que vive en tu escritorio de Windows.**
Brinca sobre tus ventanas, platica contigo por voz o texto, controla tu PC y se actualiza solo.

[![Última versión](https://img.shields.io/github/v/release/yokyznt/sapo-jarvis?label=versi%C3%B3n&color=4caf50)](https://github.com/yokyznt/sapo-jarvis/releases/latest)
[![Descargas](https://img.shields.io/github/downloads/yokyznt/sapo-jarvis/total?color=4caf50)](https://github.com/yokyznt/sapo-jarvis/releases)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078d4)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-lightgrey)](LICENSE)

### [⬇ Descargar para Windows](https://github.com/yokyznt/sapo-jarvis/releases/latest)

![El sapo en el escritorio](assets/readme/escritorio.png)

</div>

## Qué hace

| | |
|---|---|
| 🐸 **Mascota viva** | Vive encima de todo en una ventana transparente; solo el sapo recibe clics. Lo arrastras entre monitores, lo avientas y rebota como gelatina. Se sienta en tus ventanas y reacciona si las mueves, maximizas o minimizas. |
| 🎙️ **Te escucha y te contesta** | Di *"Oye sapo"* y te responde con voz (Gemini o 100 % local). Si le cuesta oírte, sube la sensibilidad en Preferencias; también puedes llamarlo con una tecla o combinación. Después de contestarte te escucha 8 s más para que sigas la plática sin repetir su nombre. Clic derecho → **Hablarle** para escribirle. |
| 🖥️ **Controla tu PC** | Abre apps y páginas, sube el volumen, pone música, te recuerda cosas, toma notas y acomoda ventanas. Lo irreversible (apagar, borrar) siempre te lo pregunta. |
| 📄 **Archivos** | Suelta uno en el notch: te dice qué hay dentro, lo convierte a otro formato, lo comprime o lo manda por WhatsApp. Fotos, videos, audio, PDF, Word, Excel, PowerPoint, ZIP y más. |
| 👀 **Ve tu pantalla** | *"¿Cuál es la respuesta?"*, *"¿por qué sale este error?"*, *"recuérdame esta entrega"*, *"¿dónde le pico?"*, *"avísame cuando termine la descarga"*. Lee la ventana, razona y contesta sobre eso. También compara el precio de lo que ves con Amazon, Walmart y Liverpool: *"¿está caro esto?"*. |
| 🎬 **Clips** | *"Sapo, clipea eso"* guarda los últimos 30 s con audio, también en juegos de pantalla completa exclusiva (vía OBS). |
| 🏝️ **Notch** | Una isla arriba de la pantalla con hora, uso de IA (Claude/Codex), CPU, RAM, temporizador y la letra de la canción que suena, iluminada al ritmo y con el color de la portada. Tú eliges qué va en cada lado. Antes de mandar un mensaje te enseña para quién es y qué dice: contestas sí, no, o lo modificas ahí mismo. Si le pides mandar un saludo, él lo redacta. |
| 📨 **Lee tus mensajes** | Te lee en voz alta lo que te mandan. Tú eliges de quién: personas, grupos o solo los que digas. Con «cállate» se calla al instante. |
| 👋 **¿Qué me perdí?** | Si dejas la PC más de 10 minutos, al volver te enseña en el notch quién te escribió y qué pasó. También se lo puedes preguntar. |
| ⏳ **Tu día** | En el notch ves cuánto llevas hoy en la PC, en qué apps y cómo fue tu semana. O pregúntale: *"¿cuánto llevo en Minecraft?"*, *"¿en qué se me fue el día?"*, *"avísame cuando lleve 2 horas en Minecraft"* |
| 🪟 **Acomodos** | Pon tus ventanas como te gustan y di *"guarda este acomodo como tarea"*. Luego, con *"pon mi acomodo de tarea"* las regresa a su lugar y abre las que falten. |
| 🩺 **¿Por qué va lenta?** | Revisa memoria, procesador, disco y programas trabados, y te dice la causa. También *"cierra lo que no responde"*, *"¿qué ocupa más en el disco D?"* y *"¿qué se abre con Windows?"*. Si a Windows se le acaba la memoria, te avisa en el notch. |
| 💚 **Tiene humor** | Verde si todo va bien. Si lo insultas se pone rojo y grosero, triste se pone azul y si lo ignoras horas se va apagando. Dale de comer o discúlpate y vuelve al verde. |
| 🎨 **A tu gusto** | 9 accesorios, 3 tamaños, 3 niveles de energía y croacs propios. Se guarda en el notch cuando no lo quieres ver. |
| 🔄 **Se actualiza solo** | Revisa GitHub cada media hora y se instala en silencio cuando no estás jugando. |
| 🤫 **Sabe cuándo callarse** | Comenta lo que haces como mucho una vez cada 10 minutos y se calla en juegos, llamadas y pantalla completa. |

<p align="center">
  <img src="assets/readme/notch.png" width="49%" alt="Notch abierto">
  <img src="assets/readme/preferencias.png" width="49%" alt="Preferencias: accesorios">
</p>
<p align="center">
  <img src="assets/readme/notch-editor.png" width="70%" alt="Editor del notch">
</p>

## Instalar

1. Descarga **`Sapo-Setup-<versión>.exe`** de [la última versión](https://github.com/yokyznt/sapo-jarvis/releases/latest) y ábrelo. No pide permisos de administrador.
2. Si sale *"Windows protegió tu PC"* (el instalador no está firmado): **Más información → Ejecutar de todas formas**.
3. Listo: el sapo aparece en tu escritorio. Para configurarlo, clic derecho → **Ajustes**, o abre **Sapo Preferencias** desde el menú Inicio.

Desde ahí en adelante **se actualiza solo**. Si prefieres actualizar a mano, apágalo en Preferencias → General → *Actualizarse solo*.

Al abrirlo por primera vez sale una guía: qué sabe hacer, cómo se maneja y cómo activarlo (llave de Gemini, cuándo te escucha y modelos de voz, 433 MB). Puedes saltarla con **Saltar guía**.

## Cerebro: Gemini o local

- **Gemini (recomendado):** saca una key gratis en [aistudio.google.com/apikey](https://aistudio.google.com/apikey) y pégala en Preferencias → Cerebro. Se guarda cifrada con DPAPI de Windows, nunca en texto plano. En el plan gratis Google puede usar lo que le mandes para mejorar sus productos.
- **Local:** sin key usa [Ollama](https://ollama.com) (`qwen3.5:4b`) y voz local. Si Gemini falla o se acaba el cupo, piensa con Ollama solo.
- **Lo de diario no gasta cupo:** timers, ventanas, pestañas, volumen, batería, RAM, disco o «apaga la compu en 30 minutos» se resuelven en tu PC al instante. Si Gemini tarda, el modelo local empieza a pensar al mismo tiempo y contesta el que acabe primero.
- **Su voz no cambia:** siempre usa la que elegiste. Si Gemini no contesta, lo intenta otra vez con la misma y, si no puede, te lo deja escrito en el globo.

## Clips

Actívalos en Preferencias → Clips.

| Método | Pantalla completa exclusiva | Notas |
|---|---|---|
| OBS (por defecto si lo tienes) | Sí | Usa tu OBS escondido con Game Capture; compatible con anti-cheat |
| Sapo (FFmpeg) | No | Ligero, usa NVENC/AMF/QSV |
| Medal / Game Bar | Depende | Simula su atajo; algunos anti-cheat lo ven mal |

## Privacidad

- Sin cuenta, servidor propio ni telemetría. Con Ollama y la voz local, las respuestas y la voz se hacen en tu PC; con Gemini, lo que le pides se procesa en Google.
- Tus pláticas, lo que se oye y tus chats de WhatsApp viven en memoria y se pierden al cerrar.
- Llaves, recuerdos, recordatorios y sesiones se cifran con DPAPI de Windows.
- Lista negra editable: nunca comenta ni captura bancos, gestores de contraseñas, WhatsApp, correo ni ventanas de incógnito.
- No lee archivos `.env`, llaves ni carpetas `.ssh`.
- El cerebro solo escucha en `127.0.0.1` y rechaza conexiones desde páginas web.

[SECURITY.md](SECURITY.md) detalla cada archivo que guarda y cada servidor con el que se conecta, con pruebas que lo comparan con el código.

## Controles

| Acción | Qué hace |
|---|---|
| Arrastrar / aventar | Lo mueves; rebota en las orillas |
| Clic derecho en el sapo | Hablarle, Cursor, Comida, Ajustes y Salir |
| Ctrl+Alt+C | Llama a su cursor: te pregunta qué hacer; otra vez, lo detiene |
| Ctrl+Alt+S | Calmar / despertar |
| Ctrl+Alt+Q | Cerrar |

## Preguntas frecuentes

**¿Es gratis?** Sí, y de código abierto (MIT). Sin cuentas, anuncios ni telemetría.

**¿Consume mucho?** En reposo usa poca CPU; el cerebro local (Ollama) es lo más pesado. Con Gemini casi todo corre en la nube.

**¿Cómo lo desinstalo?** Configuración de Windows → Aplicaciones → Sapo → Desinstalar. También se borran tus ajustes, recuerdos, modelos y sesiones. Tus clips y notas se quedan.

## Desarrollo

| Carpeta | Qué es |
|---|---|
| `pc/` | El sapo: Godot 4.7 .NET (C#) |
| `brain/` | Cerebro, voz y clips: Python 3.12 con uv ([brain/README.md](brain/README.md)) |
| `settings/` | Preferencias: pywebview ([settings/README.md](settings/README.md)) |
| `installer/` | Inno Setup y empaquetado PyInstaller |
| `docs/` | Plan por etapas, decisiones y configuración ([docs/config.md](docs/config.md)) |

```
cd pc && dotnet build
Godot_v4.7.2-stable_mono_win64.exe --path pc -- --point=960,540
cd brain && uv run sapo-brain
cd brain && uv run pytest
python scripts/build_release.py
```

`build_release.py` necesita Godot 4.7 mono con export templates, uv e Inno Setup 6. Guía para contribuir: [CONTRIBUTING.md](CONTRIBUTING.md).

### Publicar una versión

Cada cambio que llega a `main` se publica solo: GitHub corre las pruebas, construye el instalador, lo prueba en una Windows limpia (instalar, abrir, actualizar, desinstalar) y saca la versión `2.1.<n>`. Los Sapos instalados la bajan en menos de media hora. Los cambios que solo tocan documentación o Android no publican versión.

El flujo está en [publicar.yml](.github/workflows/publicar.yml). Para construir a mano: `python scripts/build_release.py --version 2.1.0`.

## Licencia

MIT. Componentes de terceros y sus licencias: [docs/CREDITOS.md](docs/CREDITOS.md).

## English

Sapo is a free, open-source AI desktop frog for Windows. It hops on your windows, talks (Gemini or fully local with Ollama and sherpa-onnx voices), comments on what you're doing with strict privacy rules, controls your PC with confirmation for irreversible actions, summarizes dropped files, clips your last 30 seconds (including exclusive fullscreen games via OBS), shows a customizable notch at the top of the screen, and updates itself from GitHub Releases. [Download the installer](https://github.com/yokyznt/sapo-jarvis/releases/latest); no admin rights needed.
