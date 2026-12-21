import argparse
import ctypes
import queue
import random
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

SR = 16000
TOMA_S = 2.5
CLIP_S = 10
META_MIN = 30
RAIZ = Path(__file__).resolve().parents[2]
SALIDA = RAIZ / "brain" / "tests" / "audio" / "real"
DISTANCIAS = ["0.5m", "1m", "2m"]
FRASES = {"oye_sapo": 0.60, "sapo": 0.25, "oye_sapito": 0.15}
TEXTO_FRASE = {"oye_sapo": "oye sapo", "sapo": "sapo", "oye_sapito": "oye sapito"}
TIPOS = ["musica", "juego", "discord", "tele", "platica"]
COMANDO = "brain/.venv/Scripts/python.exe tools/medir/bench_wake.py --motor oww:tools/wake/salida/oye_sapo.onnx"
AYUDA_MEDIR = "Con --carpeta real se mide el banco real en vez del sintetico."

NEGRO = "#000000"
PUNTO = "#1a1a1a"
ROJO = "#d71921"
BLANCO = "#ffffff"
GRIS = "#8a8a8a"
GRIS_OSC = "#2a2a2a"
F_TXT = "Space Grotesk"
F_NUM = "Space Mono"
F_TIT = "Doto"


def nombre_positivo(distancia, frase, n):
    return f"{distancia}_{frase}_{n}.wav"


def nombre_negativo(tipo, n):
    return f"{tipo}_{n}.wav"


def siguiente_indice(carpeta, prefijo):
    carpeta = Path(carpeta)
    mayor = 0
    if carpeta.exists():
        for f in carpeta.glob(f"{prefijo}*.wav"):
            resto = f.stem[len(prefijo):]
            if resto.isdigit():
                mayor = max(mayor, int(resto))
    return mayor + 1


def plan_frases(total, semilla=None):
    nombres = list(FRASES)
    cuentas = {k: int(total * p) for k, p in FRASES.items()}
    faltan = total - sum(cuentas.values())
    orden = sorted(nombres, key=lambda k: FRASES[k] * total - cuentas[k], reverse=True)
    for i in range(faltan):
        cuentas[orden[i % len(orden)]] += 1
    lista = [k for k in nombres for _ in range(cuentas[k])]
    random.Random(semilla).shuffle(lista)
    return lista


def a_int16(datos):
    a = np.asarray(datos)
    if a.dtype == np.int16:
        return a.reshape(-1)
    a = np.clip(a.reshape(-1).astype(np.float32), -1.0, 1.0)
    return (a * 32767).astype(np.int16)


def guardar_wav(ruta, datos, sr=SR):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(a_int16(datos).tobytes())
    return ruta


def leer_wav(ruta):
    with wave.open(str(ruta), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16), w.getframerate()


def dividir_clips(datos, sr=SR, segundos=CLIP_S):
    n = int(sr * segundos)
    a = a_int16(datos)
    completos = [a[i:i + n] for i in range(0, len(a) - n + 1, n)]
    resto = a[len(completos) * n:]
    return completos, resto


def nivel(datos):
    a = a_int16(datos).astype(np.float32) / 32768.0
    if a.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(a * a)))
    if rms <= 1e-5:
        return 0.0
    db = 20 * np.log10(rms)
    return float(min(1.0, max(0.0, (db + 60) / 60)))


def contar(carpeta):
    c = Path(carpeta)
    return len(list(c.glob("*.wav"))) if c.exists() else 0


def entradas():
    import sounddevice as sd
    res = []
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            res.append((i, d["name"]))
    return res


class App:
    def __init__(self, root, salida=SALIDA):
        import tkinter as tk
        self.tk = tk
        self.root = root
        self.salida = Path(salida)
        self.pos = self.salida / "positivos"
        self.neg = self.salida / "negativos"
        self.q = queue.Queue()
        self.nivel_actual = 0.0
        self.ocupado = False
        self.amb_activo = False
        self.amb_stop = threading.Event()
        self.amb_seg = 0.0
        self.plan = []
        self.idx = 0
        self.distancia = DISTANCIAS[0]
        self.ultima = None
        self.dispositivos = []
        self.minimizado = False
        W, H = 560, 640
        self.W, self.H = W, H
        root.title("Banco de voz")
        root.overrideredirect(True)
        root.configure(bg=NEGRO)
        root.geometry(f"{W}x{H}+200+100")
        self.fondo = tk.Canvas(root, width=W, height=H, bg=NEGRO, highlightthickness=0)
        self.fondo.place(x=0, y=0)
        for x in range(8, W, 16):
            for y in range(8, H, 16):
                self.fondo.create_rectangle(x, y, x + 1, y + 1, fill=PUNTO, outline=PUNTO)
        self.barra()
        self.cuerpo()
        root.bind("<space>", self.on_espacio)
        root.bind("<Map>", self.on_map)
        root.after(50, self.poner_taskbar)
        root.after(60, self.tick)
        self.refrescar_dispositivos()
        self.nuevo_plan()
        self.actualizar_conteos()

    def poner_taskbar(self):
        if sys.platform != "win32":
            return
        try:
            u = ctypes.windll.user32
            hwnd = u.GetParent(self.root.winfo_id()) or self.root.winfo_id()
            GWL = -20
            estilo = u.GetWindowLongW(hwnd, GWL)
            estilo = (estilo & ~0x80) | 0x40000
            u.SetWindowLongW(hwnd, GWL, estilo)
            self.root.withdraw()
            self.root.after(30, self.root.deiconify)
        except Exception:
            pass

    def barra(self):
        tk = self.tk
        b = tk.Frame(self.root, bg=NEGRO, height=34)
        b.place(x=0, y=0, width=self.W)
        t = tk.Label(b, text="● SAPO / BANCO DE VOZ", bg=NEGRO, fg=GRIS, font=(F_NUM, 9))
        t.pack(side="left", padx=12)
        x = tk.Label(b, text="×", bg=NEGRO, fg=BLANCO, font=(F_TXT, 16), width=3, cursor="hand2")
        x.pack(side="right")
        m = tk.Label(b, text="–", bg=NEGRO, fg=BLANCO, font=(F_TXT, 16), width=3, cursor="hand2")
        m.pack(side="right")
        x.bind("<Button-1>", lambda e: self.cerrar())
        m.bind("<Button-1>", lambda e: self.minimizar())
        x.bind("<Enter>", lambda e: x.config(bg=ROJO))
        x.bind("<Leave>", lambda e: x.config(bg=NEGRO))
        m.bind("<Enter>", lambda e: m.config(bg=GRIS_OSC))
        m.bind("<Leave>", lambda e: m.config(bg=NEGRO))
        for w in (b, t):
            w.bind("<ButtonPress-1>", self.arrastre_ini)
            w.bind("<B1-Motion>", self.arrastre)

    def arrastre_ini(self, e):
        self.dx = e.x_root - self.root.winfo_x()
        self.dy = e.y_root - self.root.winfo_y()

    def arrastre(self, e):
        self.root.geometry(f"+{e.x_root - self.dx}+{e.y_root - self.dy}")

    def minimizar(self):
        self.minimizado = True
        self.root.overrideredirect(False)
        self.root.iconify()

    def on_map(self, e):
        if self.minimizado and self.root.state() == "normal":
            self.minimizado = False
            self.root.after(20, self.restaurar)

    def restaurar(self):
        self.root.overrideredirect(True)
        self.root.after(30, self.poner_taskbar)

    def cerrar(self):
        self.amb_stop.set()
        self.root.after(150, self.root.destroy)

    def boton(self, padre, texto, cmd, rojo=False):
        tk = self.tk
        fg = BLANCO if rojo else BLANCO
        bg = ROJO if rojo else NEGRO
        b = tk.Label(padre, text=texto.upper(), bg=bg, fg=fg, font=(F_TXT, 10, "bold"),
                     padx=12, pady=6, cursor="hand2", highlightthickness=1,
                     highlightbackground=ROJO if rojo else GRIS)
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def cuerpo(self):
        tk = self.tk
        f = tk.Frame(self.root, bg=NEGRO)
        f.place(x=20, y=44, width=self.W - 40, height=self.H - 60)
        tk.Label(f, text="BANCO DE VOZ", bg=NEGRO, fg=BLANCO, font=(F_TIT, 30), anchor="w").pack(fill="x")
        fila = tk.Frame(f, bg=NEGRO)
        fila.pack(fill="x", pady=(6, 0))
        tk.Label(fila, text="MIC", bg=NEGRO, fg=GRIS, font=(F_NUM, 9)).pack(side="left")
        self.mic = tk.StringVar()
        self.menu = tk.OptionMenu(fila, self.mic, "")
        self.menu.config(bg=NEGRO, fg=BLANCO, activebackground=GRIS_OSC, activeforeground=BLANCO,
                         highlightthickness=1, highlightbackground=GRIS, bd=0, font=(F_TXT, 9), width=44, anchor="w")
        self.menu["menu"].config(bg=NEGRO, fg=BLANCO, font=(F_TXT, 9))
        self.menu.pack(side="left", padx=8)
        self.lbl_ruta = tk.Label(f, text=f"→ {self.salida}", bg=NEGRO, fg=GRIS, font=(F_NUM, 8), anchor="w")
        self.lbl_ruta.pack(fill="x", pady=(6, 0))
        self.lbl_cont = tk.Label(f, text="", bg=NEGRO, fg=GRIS, font=(F_NUM, 9), anchor="w")
        self.lbl_cont.pack(fill="x")

        tk.Label(f, text="01 POSITIVOS", bg=NEGRO, fg=ROJO, font=(F_NUM, 10), anchor="w").pack(fill="x", pady=(14, 4))
        fd = tk.Frame(f, bg=NEGRO)
        fd.pack(fill="x")
        self.dist_lbl = {}
        for d in DISTANCIAS:
            l = self.boton(fd, d, lambda d=d: self.elegir_dist(d))
            l.pack(side="left", padx=(0, 8))
            self.dist_lbl[d] = l
        tk.Label(fd, text="TOMAS", bg=NEGRO, fg=GRIS, font=(F_NUM, 9)).pack(side="left", padx=(10, 4))
        self.total = tk.StringVar(value="50")
        tk.Spinbox(fd, from_=1, to=500, width=4, textvariable=self.total, bg=NEGRO, fg=BLANCO,
                   buttonbackground=NEGRO, insertbackground=BLANCO, font=(F_NUM, 10),
                   highlightthickness=1, highlightbackground=GRIS, bd=0,
                   command=self.nuevo_plan).pack(side="left")
        self.total.trace_add("write", lambda *a: self.nuevo_plan())

        self.lbl_frase = tk.Label(f, text="", bg=NEGRO, fg=BLANCO, font=(F_TXT, 30, "bold"))
        self.lbl_frase.pack(pady=(14, 0))
        self.lbl_estado = tk.Label(f, text="ESPACIO = SIGUIENTE TOMA", bg=NEGRO, fg=GRIS, font=(F_NUM, 10))
        self.lbl_estado.pack()
        self.vu = tk.Canvas(f, width=self.W - 40, height=18, bg=NEGRO, highlightthickness=1, highlightbackground=GRIS)
        self.vu.pack(pady=8)
        self.vu_barra = self.vu.create_rectangle(0, 0, 0, 18, fill=ROJO, outline=ROJO)
        fb = tk.Frame(f, bg=NEGRO)
        fb.pack(fill="x")
        self.b_grabar = self.boton(fb, "Grabar", self.siguiente, True)
        self.b_grabar.pack(side="left", padx=(0, 8))
        self.boton(fb, "Repetir última", self.repetir).pack(side="left", padx=(0, 8))
        self.boton(fb, "Saltar", self.saltar).pack(side="left")
        self.lbl_prog = tk.Label(f, text="", bg=NEGRO, fg=GRIS, font=(F_NUM, 9), anchor="w")
        self.lbl_prog.pack(fill="x", pady=(6, 0))

        tk.Label(f, text="02 NEGATIVOS", bg=NEGRO, fg=ROJO, font=(F_NUM, 10), anchor="w").pack(fill="x", pady=(14, 4))
        fn = tk.Frame(f, bg=NEGRO)
        fn.pack(fill="x")
        self.tipo = tk.StringVar(value=TIPOS[0])
        om = tk.OptionMenu(fn, self.tipo, *TIPOS)
        om.config(bg=NEGRO, fg=BLANCO, activebackground=GRIS_OSC, activeforeground=BLANCO,
                  highlightthickness=1, highlightbackground=GRIS, bd=0, font=(F_TXT, 10), width=9)
        om["menu"].config(bg=NEGRO, fg=BLANCO)
        om.pack(side="left", padx=(0, 8))
        self.b_amb = self.boton(fn, "Grabar ambiente", self.iniciar_ambiente, True)
        self.b_amb.pack(side="left", padx=(0, 8))
        self.boton(fn, "Parar", self.parar_ambiente).pack(side="left")
        self.lbl_min = tk.Label(f, text="", bg=NEGRO, fg=BLANCO, font=(F_NUM, 16), anchor="w")
        self.lbl_min.pack(fill="x", pady=(8, 0))
        self.lbl_cmd = tk.Label(f, text="", bg=NEGRO, fg=GRIS, font=(F_NUM, 8), anchor="w",
                                justify="left", wraplength=self.W - 40)
        self.lbl_cmd.pack(fill="x", pady=(10, 0))
        self.elegir_dist(self.distancia)

    def elegir_dist(self, d):
        self.distancia = d
        for k, l in self.dist_lbl.items():
            l.config(bg=ROJO if k == d else NEGRO)
        self.nuevo_plan()

    def nuevo_plan(self):
        try:
            n = max(1, int(self.total.get()))
        except Exception:
            n = 50
        self.plan = plan_frases(n)
        self.idx = 0
        self.mostrar_frase()

    def mostrar_frase(self):
        if self.idx < len(self.plan):
            self.lbl_frase.config(text=f"“{TEXTO_FRASE[self.plan[self.idx]].upper()}”")
        else:
            self.lbl_frase.config(text="TANDA LISTA")
        self.lbl_prog.config(text=f"TOMA {min(self.idx + 1, len(self.plan))}/{len(self.plan)}  ·  {self.distancia}")

    def refrescar_dispositivos(self):
        try:
            self.dispositivos = entradas()
        except Exception as e:
            self.dispositivos = []
            self.lbl_estado.config(text=f"SIN MICRÓFONOS: {e}"[:70])
        m = self.menu["menu"]
        m.delete(0, "end")
        for i, n in self.dispositivos:
            m.add_command(label=f"{i}: {n}", command=lambda v=f"{i}: {n}": self.mic.set(v))
        if self.dispositivos:
            self.mic.set(f"{self.dispositivos[0][0]}: {self.dispositivos[0][1]}")
        else:
            self.mic.set("(ninguno)")

    def id_mic(self):
        try:
            return int(self.mic.get().split(":")[0])
        except Exception:
            return None

    def actualizar_conteos(self):
        self.lbl_cont.config(text=f"POSITIVOS {contar(self.pos)}  ·  NEGATIVOS {contar(self.neg)}")
        self.lbl_min.config(text=f"{self.minutos_total():04.1f} / {META_MIN} MIN")

    def on_espacio(self, e=None):
        if not self.amb_activo:
            self.siguiente()

    def siguiente(self):
        if self.ocupado or self.amb_activo or self.idx >= len(self.plan):
            return
        self.ocupado = True
        self.cuenta(3, self.plan[self.idx], self.distancia, True)

    def repetir(self):
        if self.ocupado or self.amb_activo or not self.ultima:
            return
        self.ocupado = True
        ruta, frase, dist = self.ultima
        self.cuenta(3, frase, dist, False, ruta)

    def saltar(self):
        if self.ocupado:
            return
        self.idx = min(self.idx + 1, len(self.plan))
        self.mostrar_frase()

    def cuenta(self, n, frase, dist, avanzar, reemplazo=None):
        if n > 0:
            self.lbl_estado.config(text=f"PREPÁRATE… {n}", fg=ROJO)
            self.root.after(500, lambda: self.cuenta(n - 1, frase, dist, avanzar, reemplazo))
            return
        self.lbl_estado.config(text="● GRABANDO — DI LA FRASE", fg=ROJO)
        threading.Thread(target=self.hilo_toma, args=(frase, dist, avanzar, reemplazo), daemon=True).start()

    def hilo_toma(self, frase, dist, avanzar, reemplazo):
        import sounddevice as sd
        bloques = []

        def cb(indata, frames, t, status):
            bloques.append(indata.copy())
            self.q.put(("nivel", nivel(indata)))

        try:
            with sd.InputStream(samplerate=SR, channels=1, dtype="int16", device=self.id_mic(), callback=cb):
                time.sleep(TOMA_S)
            datos = np.concatenate(bloques) if bloques else np.zeros(0, np.int16)
            if reemplazo:
                ruta = Path(reemplazo)
            else:
                n = siguiente_indice(self.pos, f"{dist}_{frase}_")
                ruta = self.pos / nombre_positivo(dist, frase, n)
            guardar_wav(ruta, datos)
            self.q.put(("toma", (ruta, frase, dist, avanzar, nivel(datos))))
        except Exception as e:
            self.q.put(("error", str(e)))

    def iniciar_ambiente(self):
        if self.ocupado or self.amb_activo:
            return
        self.amb_activo = True
        self.amb_stop.clear()
        self.lbl_estado.config(text=f"● AMBIENTE: {self.tipo.get().upper()}", fg=ROJO)
        threading.Thread(target=self.hilo_ambiente, args=(self.tipo.get(), self.id_mic()), daemon=True).start()

    def parar_ambiente(self):
        self.amb_stop.set()

    def hilo_ambiente(self, tipo, dev):
        import sounddevice as sd
        buf = []
        tam = [0]
        n = siguiente_indice(self.neg, f"{tipo}_")

        def cb(indata, frames, t, status):
            buf.append(indata.copy())
            tam[0] += len(indata)
            self.q.put(("nivel", nivel(indata)))

        try:
            with sd.InputStream(samplerate=SR, channels=1, dtype="int16", device=dev, callback=cb):
                while not self.amb_stop.is_set():
                    time.sleep(0.1)
                    if tam[0] >= SR * CLIP_S:
                        datos = np.concatenate(buf)
                        buf.clear()
                        clips, resto = dividir_clips(datos)
                        tam[0] = len(resto)
                        if len(resto):
                            buf.append(resto.reshape(-1, 1))
                        for c in clips:
                            guardar_wav(self.neg / nombre_negativo(tipo, n), c)
                            n += 1
                            self.q.put(("clip", None))
        except Exception as e:
            self.q.put(("error", str(e)))
        self.q.put(("fin_amb", None))

    def tick(self):
        try:
            while True:
                tipo, v = self.q.get_nowait()
                if tipo == "nivel":
                    self.nivel_actual = v
                elif tipo == "toma":
                    ruta, frase, dist, avanzar, nv = v
                    self.ultima = (ruta, frase, dist)
                    if avanzar:
                        self.idx += 1
                    self.ocupado = False
                    self.nivel_actual = nv
                    self.lbl_estado.config(text=f"GUARDADO {Path(ruta).name}  ·  ESPACIO = SIGUIENTE", fg=GRIS)
                    self.mostrar_frase()
                    self.actualizar_conteos()
                    if self.idx >= len(self.plan):
                        self.mostrar_comando()
                elif tipo == "clip":
                    self.amb_seg += CLIP_S
                    self.actualizar_conteos()
                    if self.minutos_total() >= META_MIN:
                        self.amb_stop.set()
                elif tipo == "fin_amb":
                    self.amb_activo = False
                    self.lbl_estado.config(text="AMBIENTE DETENIDO", fg=GRIS)
                    self.actualizar_conteos()
                    self.mostrar_comando()
                elif tipo == "error":
                    self.ocupado = False
                    self.amb_activo = False
                    self.lbl_estado.config(text=f"ERROR: {v}"[:70], fg=ROJO)
        except queue.Empty:
            pass
        self.nivel_actual *= 0.85
        self.vu.coords(self.vu_barra, 0, 0, int((self.W - 40) * self.nivel_actual), 18)
        self.root.after(60, self.tick)

    def minutos_total(self):
        return contar(self.neg) * CLIP_S / 60

    def mostrar_comando(self):
        self.lbl_cmd.config(text=f"MEDIR:\n{COMANDO}\n{AYUDA_MEDIR}")


def prueba():
    import tkinter as tk
    root = tk.Tk()
    root.attributes("-topmost", False)
    app = App(root, salida=SALIDA)
    app.mostrar_comando()
    root.geometry(f"{app.W}x{app.H}+100+-900")
    root.update()
    t0 = time.time()
    while time.time() - t0 < 1.5:
        root.update()
        time.sleep(0.02)
    try:
        from PIL import ImageGrab
        x, y = root.winfo_rootx(), root.winfo_rooty()
        img = ImageGrab.grab(all_screens=True)
        ox, oy = 0, 0
        try:
            ox = ctypes.windll.user32.GetSystemMetrics(76)
            oy = ctypes.windll.user32.GetSystemMetrics(77)
        except Exception:
            pass
        caja = (x - ox, y - oy, x - ox + app.W, y - oy + app.H)
        destino = Path("C:/Users/yokis/AppData/Local/hermes/cache/scratch/grabar_banco.png")
        destino.parent.mkdir(parents=True, exist_ok=True)
        img.crop(caja).save(destino)
        print(f"captura {destino}")
    except ImportError:
        print("PIL no disponible, sin captura")
    root.destroy()
    return 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--prueba", action="store_true")
    a = p.parse_args()
    if a.prueba:
        return prueba()
    import tkinter as tk
    root = tk.Tk()
    App(root)
    root.focus_force()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
