# 13 · Sapo juega Roblox

Estado: primera versión en `brain/sapo/roblox.py`. Falta probarla en una partida real.

Medido con 30 cuadros sueltos: Gemini contestó 25 (el resto dio 503), eligió bien la acción en 25 y el punto en 21, con mediana de 2.6 s. El filtro de compras detuvo los 10 intentos sobre botones de Robux o la tienda.

Diferencias con el plan: decide y apunta el mismo modelo (`gemini-3.5-flash-lite`), y la cámara gira con las flechas.

## Qué se busca

«Sapo, juega Roblox» → el Sapo toma teclado y mouse, juega viendo la pantalla y cuenta lo que hace. Se detiene en cuanto tocas algo.

## Reglas de Roblox

- [Cheating and Exploiting](https://en.help.roblox.com/hc/en-us/articles/203312450-Cheating-and-Exploiting): hacer trampa lleva a borrar la cuenta.
- [Community Standards](https://about.roblox.com/community-standards): prohíben sacar ventaja injusta con exploits y «usar bots u otra automatización programada para tareas disruptivas».
- No encontramos un permiso explícito para un bot personal que solo mira y teclea. El riesgo para la cuenta no es cero.

Por eso el Sapo:

- solo mira la pantalla y manda teclas normales; nunca lee memoria, inyecta código ni modifica el cliente;
- juega en una cuenta secundaria y, de preferencia, en servidor privado;
- no farmea sin ti, no juega competitivo, no escribe en el chat, no compra ni intercambia;
- no intenta esconderse del anti-cheat. Si Roblox lo bloquea, se acaba la función.

## Cómo funciona

Un modelo por capturas es lento para reaccionar, así que se separa en dos.

| Parte | Ritmo | Hace |
|---|---|---|
| Estratega (Gemini, computer use de escritorio) | una decisión cada pocos segundos | Lee la pantalla, entiende el objetivo y da una meta corta: «ve a la puerta azul» |
| Reflejos (local, sin nube) | 15-20 veces por segundo | Mantiene teclas, gira la cámara, salta, sigue el objetivo y detecta si está atorado |
| Memoria por juego | al terminar | Guarda controles, metas y qué funcionó, para empezar mejor la próxima vez |

Se reutiliza: captura de ventana (`attention.py`), `SendInput` (`pc.py`), detección de juego (`Desktop.cs`) y `AGENT_MODELS` (`llm.py`).

## Freno

- Mover tu mouse o tocar una tecla lo pausa al instante; «Sapo, para» y una tecla fija lo terminan.
- Solo manda teclas si Roblox está al frente. Si cambia la ventana, suelta todo.
- Límite de tiempo por partida y aviso en el notch mientras tiene el control.
- Windows tiene un solo mouse: mientras juega, no puedes usar la PC para otra cosa.

## Etapas

- [ ] **A. Medir.** Capturas de tres juegos, sin tocar teclas: tiempo por decisión, cupo gastado y cuántas decisiones son correctas. Si tarda más de 4 s o acierta menos de 7 de 10, no se sigue.
- [ ] **B. Freno y manos.** Teclas, cámara, pausa y límites, probados en un mapa propio vacío.
- [ ] **C. Obby fácil.** Caminar, saltar y reaparecer. Meta: pasar 10 obstáculos seguidos en 3 de 5 intentos.
- [ ] **D. Juego tranquilo.** Tycoon o simulador en servidor privado: leer botones, juntar y comprar mejoras con dinero del juego.
- [ ] **E. Memoria y voz.** Recuerda cada juego, comenta la partida y acepta órdenes: «ve por la moneda».

## Qué esperar

- Posible: explorar, tycoons, simuladores y obbys fáciles.
- Difícil: obbys de precisión y juegos con cámara rápida.
- No viable así: shooters y PvP; la nube responde tarde.
- Costo: el cupo gratis de Gemini puede acabarse a media partida. La etapa A dice cuánto rinde.

## Aprender de cómo juega el usuario

- `tools/juego/grabar.py` guarda la ventana de Roblox a 256x144 y 15 cuadros por segundo, junto con teclas y mouse. Se prende con "aprende cómo juego" y se apaga con F8, "deja de grabar" o al cerrar Roblox.
- Solo anota con Roblox al frente. Al abrir el chat deja de grabar y borra los 2 segundos anteriores. Todo queda en `D:/Dev/juego`; nada sale de la PC.
- `tools/juego/entrenar.py <juego>` entrena un modelo por juego en la gráfica y lo exporta a ONNX. Aparta el 10 % final de cada partida para medir aciertos.
- Falta el jugador que use ese modelo.
