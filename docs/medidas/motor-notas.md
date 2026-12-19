# Notas de motor: ventana chica del sapo (Godot 4 C# vs WinUI 3 + Win2D)

Estado: investigación documental. NO se ejecutó ni instaló nada. Lo marcado **[verificar]** son inferencias o cosas que hay que medir.

## 1) Godot 4 (C#)

### Cómo crea la transparencia en Windows
- Fuente (`platform/windows/display_server_windows.cpp`, 4.6-stable y master): con `WINDOW_FLAG_TRANSPARENT` llama `DwmEnableBlurBehindWindow` con `DWM_BB_BLURREGION` y una región vacía (`CreateRectRgn(0,0,-1,-1)`), y marca `layered_window = true`.
  Es decir: **DWM blur-behind trick**, no `WS_EX_LAYERED` ni DirectComposition ni `DwmExtendFrameIntoClientArea`.
  https://raw.githubusercontent.com/godotengine/godot/master/platform/windows/display_server_windows.cpp
- Godot 3.2.1 usaba `WS_EX_LAYERED`. Cambió en 3.2.2-beta3 al truco DWM por rendimiento (godot#38629, godot#39914). Fuente: https://github.com/godotengine/godot-proposals/issues/15121
- Consecuencia: el alfa viene del swapchain del renderer. Hay que pedir swapchain con alfa; en D3D12/Vulkan el soporte de alfa en Windows es el punto frágil **[verificar]**.

### Renderer
- Recomendación: `gl_compatibility` (OpenGL/ANGLE-free en Windows) para transparencia por píxel. Es lo más probado y barato en GPU para un sprite 2D. Forward+/Mobile (Vulkan/D3D12) funcionan pero con más reportes de glitches de transparencia **[verificar en 4.7 con A/B]**.
- Ajustes: `display/window/per_pixel_transparency/allowed=true`, `display/window/size/transparent=true`, `borderless=true`, `no_focus` (Window.UnfocusableFlag), `always_on_top`, `rendering/viewport/transparent_background=true`, `Viewport.TransparentBg=true`, `Environment`/clear color `(0,0,0,0)`.
- Splash: el boot splash transparente sale NEGRO sólido (godot#100541). Desactivar `application/boot_splash/show_image=false` y usar ventana inicial oculta/minúscula. https://github.com/godotengine/godot/issues/100541

### Mover por frame sin parpadeo
- `DisplayServer.WindowSetPosition` llama `SetWindowPos` internamente; sirve para 256x256 a 60 Hz. No hay API de flags (NOACTIVATE/ASYNCWINDOWPOS). **[verificar]** qué flags exactos usa en 4.7 (revisar `window_set_position` en el .cpp enlazado).
- Si se quiere control fino: P/Invoke `SetWindowPos(hwnd, 0, x, y, 0, 0, SWP_NOACTIVATE|SWP_NOZORDER|SWP_NOSIZE|SWP_ASYNCWINDOWPOS)`. `ASYNCWINDOWPOS` evita bloquear el hilo de render si el proceso destino se cuelga, pero puede dar un frame de desfase entre el contenido y la posición **[verificar]**.
- HWND: `DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle)`.
- No cambiar el tamaño en caliente: redimensionar con transparencia por píxel es la causa típica de parpadeos (godot#120113, Linux, pero mismo patrón de swapchain). https://github.com/godotengine/godot/issues/120113 Fijar 256x256 y mover el sprite dentro si hace falta.

### Click-through
- `DisplayServer.WindowSetMousePassthrough(polygon)` en Windows se implementa con `SetWindowRgn`: **lo de fuera del polígono tampoco se dibuja** (godot#57835, citado en proposals#15121). Sirve solo si el polígono = silueta del sapo y no hay nada visible fuera. Cambiarlo por frame recrea una región GDI: costoso y puede parpadear.
- `Window.MousePassthrough` (flag) usa `WM_NCHITTEST`/`HTTRANSPARENT`: no es fiable hacia otros procesos (godot#120881). https://github.com/godotengine/godot/issues/120881
- Alternativa al plan del usuario: P/Invoke `SetWindowLongPtr(GWL_EXSTYLE, ex | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)`; ambos LAYERED+TRANSPARENT juntos (0x80020). Referencia: https://github.com/hubacekjakub/Godot-WinMousePassthrough
  Riesgo: el motor puede reescribir el estilo y borrar flags (proposals#15121). Reaplicar el estilo tras cada cambio de flag de ventana o cada N frames.
- Ojo: `WS_EX_LAYERED` sobre una ventana ya con swapchain del truco DWM puede cambiar el modo de presentación **[verificar]** que no aparezca fondo negro/blanco.
- Lógica: cada ~30–60 ms leer `GetCursorPos`, comparar con el rect/silueta del sapo y alternar `WS_EX_TRANSPARENT` solo al cambiar de estado. Sin hooks globales.

### Flashes blancos/negros conocidos
- Splash negro (godot#100541). Resize con transparencia (godot#120113). Base: godot#18009 (feature transparente). Los flashes de hoy casi seguro vienen de cubrir todos los monitores (swapchain enorme + cambios de tamaño). Ventana 256x256 los reduce.
- Mitigación: crear la ventana oculta (`Visible=false`/minimizada vía flag) y mostrarla tras el primer frame limpio con alfa 0; `SetWindowPos(... SWP_NOACTIVATE)` en lugar de `ShowWindow` con activación.

### 0 GPU en reposo
- `OS.LowProcessorUsageMode = true` + `OS.LowProcessorUsageModeSleepUsec` reduce frecuencia de redibujo pero sigue habiendo frames.
- `RenderingServer.RenderLoopEnabled = false` detiene el render por completo (la ventana conserva el último frame). Reactivar antes de animar. Es lo más cercano a 0 GPU. **[verificar]** que la ventana transparente no se vea negra/vacía al deshabilitarlo.
- `SetProcess(false)` / `SetPhysicsProcess(false)` quita CPU de scripts, no GPU.
- `Engine.MaxFps` bajo (p. ej. 15–30) en estados idle como paso intermedio.
- `Viewport.RenderTargetUpdateMode = Disabled`/`UpdateMode.WhenVisible` en SubViewports no usados.

## 2) WinUI 3 + Win2D

### Ventana transparente sin marco
- WinUI 3 NO soporta ventana transparente de primera mano. Propuesta abierta desde 2019: https://github.com/microsoft/microsoft-ui-xaml/issues/1247 (el comentario clave: con `WS_EX_NOREDIRECTIONBITMAP` Windows da ventana transparente y se pone DirectComposition con alfa encima).
- `AppWindow` + `OverlappedPresenter`: `presenter.SetBorderAndTitleBar(false,false)`, `IsResizable=false`, `IsAlwaysOnTop=true`, `IsMaximizable/IsMinimizable=false`. Esto quita marco pero NO da transparencia; el fondo XAML sigue siendo opaco.
- DesktopAcrylic/Mica: son materiales (difuminan), no transparencia por píxel. Descartar.
- Receta con transparencia real (todo vía P/Invoke):
  1. Estilos `WS_EX_NOREDIRECTIONBITMAP | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW` (+ `WS_EX_TRANSPARENT` condicional).
  2. Contenido en un `SwapChainPanel`/swapchain de composición con `DXGI_ALPHA_MODE_PREMULTIPLIED` (Win2D `CanvasSwapChain`, o D3D11 + D2D propio), alfa premultiplicado.
  3. Ejemplo de referencia (con problemas en Win11: borde/sombra, arreglado en su repo): https://github.com/castorix/WinUI3_SwapChainPanel_Layered. Indica que la transparencia con SwapChainPanel estuvo rota desde Windows App SDK 1.1.0 (fondo negro/blanco).
  4. Alternativa: `Windows.UI.Composition` `DesktopWindowTarget` (interop `ICompositorDesktopInterop`) sobre un HWND propio sin XAML.
- `SetLayeredWindowAttributes` con LWA_COLORKEY no funciona en ventanas WinUI 3 (microsoft-ui-xaml#8469). https://github.com/microsoft/microsoft-ui-xaml/issues/8469
- Honesto: esto es hackeo sobre un framework que no lo soporta. XAML añade runtime (~decenas de MB RAM) solo para un sprite. **[verificar]**

### Evitar flash blanco inicial
- Crear la ventana y NO activarla (`AppWindow.Show(false)` / `ShowWindow(SW_SHOWNOACTIVATE)`). Poner estilos antes del primer show. Dejar `NOREDIRECTIONBITMAP` desde la creación (no se puede añadir luego sin recrear) y pintar el primer frame con alfa 0 antes de mostrar.
- Fondo del `Window`/`Page` transparente en XAML **[verificar]**.

### Paquetes / modo unpackaged
- `Microsoft.WindowsAppSDK` (versión estable actual: consultar https://www.nuget.org/packages/Microsoft.WindowsAppSDK , no fijé versión para no inventarla) y `Microsoft.Graphics.Win2D` (viene como dependencia del SDK; ver https://www.nuget.org/packages/Microsoft.Graphics.Win2D). Mejor fijar las versiones al restaurar y registrar el número en este doc.
- csproj: `<WindowsPackageType>None</WindowsPackageType>` + `<TargetFramework>net8.0-windows10.0.19041.0</TargetFramework>`; opcional `<WindowsAppSDKSelfContained>true</WindowsAppSDKSelfContained>` para no requerir runtime instalado (carpeta más grande; sin admin). Single-file posible solo self-contained. https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/unpackage-winui-app
- Framework-dependent exige instalar el runtime WinAppSDK (no hay que ser admin si ya está; instalarlo sí puede pedir permisos) → preferir self-contained.
- Consumo típico: no hay cifra citable; medir. Esperable decenas de MB RAM por XAML/WinRT y CPU ~0 en reposo si no hay render loop **[verificar]**.

## 3) Alternativa mínima: Win32 puro en C# (.NET 8)

- `CreateWindowEx(WS_EX_LAYERED|WS_EX_TOPMOST|WS_EX_TOOLWINDOW|WS_EX_NOACTIVATE, WS_POPUP)` + `UpdateLayeredWindow` con DIB ARGB premultiplicado (`ULW_ALPHA`, `BLENDFUNCTION` AC_SRC_ALPHA).
  - Pros: sin flashes (la ventana no pinta nada hasta el primer `UpdateLayeredWindow`), alfa real, hit-test por píxel gratis (alfa 0 deja pasar clics en ventanas layered, sin tocar `WS_EX_TRANSPARENT`), sin runtime pesado, funciona sin admin, posición+bitmap en una llamada.
  - Contras: render en CPU (GDI/DIB; sprites ya prerrenderizados o SkiaSharp/ImageSharp), cada frame copia 256×256×4 = 256 KiB (trivial); sin GPU. Animaciones complejas/efectos cuestan más CPU.
  - CPU esperada: a 30–60 fps con frames precomputados, probablemente <1–2 % de un núcleo **[verificar]**; en reposo 0 si no se llama (solo timer lento).
- DirectComposition + D2D (`WS_EX_NOREDIRECTIONBITMAP`, swapchain premultiplicado): GPU, escala mejor con efectos, pero más código COM/interop y dependencia de drivers; para un sapo 256×256 probablemente sobra.
- Click-through: con layered por píxel alfa 0 ya es transparente al mouse; solo hace falta `WS_EX_TRANSPARENT` si se quiere pasar también sobre el sapo.

## 4) Recomendación para medir A (Godot ventana chica) vs B (WinUI/Win32)

1. Misma escena en ambos: sapo 256×256 idle (parpadeo lento) + caminando a 30 fps, 10 min cada una, sin tocar otras apps.
2. Métricas: CPU% y GPU% (Task Manager / `typeperf`/PresentMon), working set, y conteo de flashes con grabación a 60 fps de la zona de arranque y de mover/mostrar.
3. Pruebas funcionales: barra de tareas auto-ocultar sigue funcionando, el foco de la app activa no cambia (probar escribiendo en otra app), clic-through fuera del sapo, multi-monitor y DPI distinto.
4. Variantes de A: `gl_compatibility` vs Mobile; idle con `RenderLoopEnabled=false` vs `MaxFps=15`; click-through por estilo `WS_EX_TRANSPARENT` P/Invoke vs polígono.
5. Si A cumple (sin flash, GPU≈0 en idle, foco intacto) quedarse con Godot; si no, prototipo Win32 `UpdateLayeredWindow` (B-mínimo) antes que WinUI 3, que no soporta transparencia oficialmente.
