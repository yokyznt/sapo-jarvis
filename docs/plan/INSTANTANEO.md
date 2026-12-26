# Plan: sapo instantáneo, ilimitado y coherente

Metas (medidas en la PC del usuario, RTX 5060 Ti 8 GB):

| Métrica | Hoy | Meta |
|---|---|---|
| Texto empieza a aparecer | 1–15 s (Gemini primero, espera 14 s si está saturado) | < 0.3 s |
| Primer sonido de voz | 3–8 s (espera el audio completo) | < 0.8 s (Gemini Live en streaming) |
| Límite diario | Gemini TTS 10 frases/modelo, Gemini Flash ~20 peticiones | Sin límite (todo local) |
| Coherencia (quiz 15 preguntas) | variable | ≥ 14/15, cuentas 100 % |
| Herramientas (10 órdenes) | 5/10 con personalidad | 10/10 |
| Sin internet | se calla | contesta por texto (cerebro local); la voz necesita internet |

Fuentes: `docs/research/07-tts-voz-humana.md`, `docs/research/08-cerebro-instantaneo.md` y la medición de latencias del 31-oct (Gemini Live ~1 s a primer audio, flash-lite ~0.8 s a primer token, qwen3.5:4b local 68–133 ms a primer token y ~92 tok/s).

## Arquitectura

```
voz (VAD+STT local) ─┐
chat / evento ───────┼─► router ─┬─ acción  → pasada de herramientas (prompt neutral, qwen3.5:4b) → ejecuta → frase
                     │           ├─ cuenta  → calcular (Python, exacto)
                     │           └─ charla  → chat con personalidad (qwen3.5:4b, streaming)
                     │                         └─ si no sabe / actualidad / jugando → nube (Gemma 4 26B → Groq → flash-lite)
                     └─► reacción inmediata (< 100 ms): animación + "mmm" pregrabado + burbuja "..."
tokens ──► cortador de frases ──► TTS local por frase (cola) ──► bocina + boca, mientras se genera la siguiente
```

- Todo lo normal corre local: ilimitado, sin cuotas, funciona sin internet.
- La nube es respaldo, nunca camino obligatorio, con tiempo máximo de 2 s antes de volver a local.
- El texto se muestra en la burbuja palabra por palabra mientras se genera.

## Etapas

### Etapa 11 · Cerebro instantáneo (local primero)
1. `Router` en `llm.py`: Ollama local primero; Gemini/Groq solo como respaldo o cuando `game` está activo. Sin espera de 14 s.
2. Streaming de tokens de Ollama hasta Godot (`say_part` en el protocolo, burbuja que crece).
3. Modelo siempre cargado: `keep_alive:-1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`, `num_ctx 4096`; arranque y vigilancia de Ollama desde el cerebro (hoy se apaga y nadie lo levanta).
4. Prompt de charla < 800 tokens; historial resumido; JSON quitado del chat (texto plano + etiquetas cortas para ánimo/acción).
5. Router de intención: herramientas con prompt neutral (10/10), `calcular` para cuentas, charla con personalidad.
6. Respaldo nube en orden: `gemma-4-26b-a4b-it` (Gemini API) → Groq `gpt-oss-20b` → `gemini-3.5-flash-lite`; key de Groq opcional en Preferencias.
7. Banco de pruebas `scripts/bench-cerebro/` en CI local: latencia, quiz 15 preguntas, 10 órdenes.

### Etapa 12 · Voz humana instantánea (decisión del 31-oct: Gemini Live)
El usuario descartó las voces locales (Pocket, Chatterbox, Qwen3-TTS) por calidad. Medido con sesión Live abierta de antemano y reproducción en streaming: primer audio 450–800 ms (una vez 1.3 s), lectura exacta del texto (similitud 1.00 en 8/8), sin tope diario observado (> 80 frases en un día).
1. Sesión `gemini-3.8-live` siempre abierta y precalentada (reconexión antes de los 10 min, reanudación de sesión); lector con instrucción fija.
2. Reproducción en streaming: cada bloque de audio se toca en cuanto llega, con la boca sincronizada.
3. Primera frase corta enviada en cuanto el LLM la termina; el resto encadenado.
4. Caché de frases y frases fijas prerenderizadas con la misma voz (0 ms).
5. Respaldo: Gemini TTS (rotando modelos), después silencio con burbuja; nunca voz robótica.
6. ElevenLabs Flash v2.5 opcional con key del usuario (primer audio ~0.2 s, pero gratis solo 10 000 créditos/mes ≈ 250 frases); no es ilimitado.

### Etapa 13 · Tubería en streaming de punta a punta
1. Cortador de frases (puntuación, máx. ~12 palabras para la primera) y cola LLM → TTS → bocina, con la boca sincronizada por bloque.
2. Reacción inmediata al escuchar o recibir chat (< 100 ms).
3. Interrupción: si el usuario habla o hace clic, se corta la voz.
4. STT: medir y bajar el silencio de fin de frase (VAD) a ~0.5 s; reconocimiento parcial mientras hablas.

### Etapa 14 · Modo juego, calidad y memoria
1. Al detectar juego: sacar modelos de la GPU, chat por nube corto, voz Pocket TTS en CPU; al salir, recargar en segundo plano.
2. Coherencia: memoria de hechos del usuario recuperada por similitud (sin pasar el historial entero), detector de "no sé" → nube.
3. Presupuesto de VRAM vigilado (qwen 4b + TTS ≤ 7 GB); si no cabe, TTS a CPU.
4. Pruebas de regresión de latencia en cada PR (falla si el primer audio > 0.8 s en el banco).

## Fase 0 · Spike (antes de programar)
- Medir en la PC: Chatterbox es-mx fp16 por frases, Pocket TTS CPU y Qwen3-TTS con qwen3.5:4b cargado: primer audio, RTF, VRAM pico y calidad (10 frases del sapo, escucha del usuario).
- Medir STT actual (NeMo CTC int8): tiempo desde fin de voz a texto.
- Resultado: tabla en `docs/research/09-spike-voz.md` y decisión de motor.

## Riesgos
- torch para Blackwell (RTX 50) necesita CUDA 12.8+: Chatterbox fija `torch==2.6.0`; forzar torch ≥ 2.8 cu128.
- VRAM justa con juego + modelos: de ahí el modo juego.
- qwen3.5:4b inventa en cosas de actualidad: router a nube o "no sé".
- Instalador más pesado (+0.7–3.5 GB de modelos): descarga en el primer arranque, sin admin.

## Estado (31-oct)
Etapas 11 y 12 hechas en la rama `etapa-11`. Medido de punta a punta con el cerebro, la voz y Ollama reales (5 preguntas):

| | Medido |
|---|---|
| Texto empieza (charla, local) | 0.41 s |
| Texto empieza (preguntas, nube flash-lite) | 0.77–0.93 s |
| Voz empieza | 1.0–1.76 s (antes 3–8 s) |
| Respuestas | 5/5 correctas (Leonardo, Nilo, 1969, Cervantes) |
| Pruebas | 311 ×3 |

Decisiones tomadas en el camino:
- Preguntas de datos (¿, qué, quién, cuánto, cómo, dime…) van a la nube primero (gemini-3.5-flash-lite → gemma-4-26b → flash-lite-latest) y la charla al local: el 4b inventaba (dijo que la Mona Lisa era de Van Gogh).
- Frases enteras hasta 32 palabras: cortar a media frase hacía que Gemini Live releyera la frase anterior.
- Una respuesta nueva corta la voz de la anterior.

| Fecha | Bug | Estado |
|---|---|---|
| 2026-10-31 | El 4b local inventaba datos ("Van Gogh pintó la Mona Lisa") | Arreglado: preguntas a la nube primero; 5/5 correctas |
| 2026-10-31 | Live repetía la frase anterior cuando se le mandaba un pedazo | Arreglado: sin cortes a media frase y lector que lee cada mensaje aislado |
| 2026-10-31 | Una respuesta esperaba a que acabara de hablar la anterior (hasta 9 s) | Arreglado: say_start corta la voz anterior |

## Reposo de los modelos (23-dic)

La voz con Parakeet ocupa 1,290 MB con todo cargado: 33 son Python y el resto modelos. Pasarla a Rust no la baja; soltar lo que no se usa sí.

| Voz, RAM propia | Antes | Ahora |
|---|---|---|
| En reposo (Parakeet) | 892 MB | 203 MB |
| Usando oído y voz local | 1,290 MB | 1,290 MB |
| Con Whisper en la GPU | 794 MB | 795 MB |

- Parakeet y Kokoro se cargan al decir "sapo" y se sueltan tras 30 min sin uso, o 5 min si la memoria pasa del 75 %.
- Despertar tarda unos 2.4 s; mientras, las órdenes claras salen con el modelo rápido.
- Whisper no se suelta: volver tarda 5 s.
- Pausa de 0.35 y 0.6 s tras el verbo, 20 casos: Parakeet pasa de 7 a 16 bien y Whisper de 7 a 17. 16 frases sin "sapo": ninguna orden falsa.
- Los tres que fallaban ("abre… Discord", "cierra… Spotify", "abre YouTube… en Chrome") con pausas de 0.3 a 1.2 s: 12 de 12 en los dos oídos. Si el nombre no tiene sentido, se vuelve a oír pegado a su verbo; si la página ya se abrió, "en Chrome" la abre también ahí.
