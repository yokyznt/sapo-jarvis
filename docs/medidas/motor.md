# Motor de la ventana del sapo

Decisión: se queda Godot 4.7.2 + C#, con ventana propia de 256 px que sigue al sapo.

| Opción | Resultado |
|---|---|
| A. Godot, ventana chica | Barra auto-ocultar aparece en 0 ms (5/5), CPU Godot 0.52 % en reposo, sin cambios de foco |
| B. WinUI 3 + Win2D | Descartada: sin transparencia por píxel en ventanas de escritorio (microsoft-ui-xaml #1247) |
| Plan B. Win32 puro con UpdateLayeredWindow | Solo si Godot vuelve a dar parpadeos; reusa el dibujo exportado a bitmap |

Medidas en `docs/medidas/motor-notas.md` y `Documents/sapo-noche/f1-recursos.json`.

Pendiente: `WS_EX_LAYERED` no se activa porque Godot dibuja con DwmBlurBehind y con LAYERED la ventana puede quedar invisible; el click-through va por región (`UpdateRegion`).
