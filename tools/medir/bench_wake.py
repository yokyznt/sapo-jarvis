import argparse
import json
import random
import sys
import time
import wave
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "brain"))
SINT = RAIZ / "brain" / "tests" / "audio" / "sint"
RATE = 16000
BLOQUE = 1600


def leer(ruta):
    with wave.open(str(ruta), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    return x


def fin_voz(x):
    e = np.sqrt(np.convolve(x * x, np.ones(320) / 320, "same"))
    v = np.nonzero(e > max(0.01, e.max() * 0.1))[0]
    return (v[-1] if len(v) else len(x)) / RATE


class Viejo:
    def __init__(self):
        from sapo.voice.client import Listener
        from sapo.voice.engine import Stt, Vad, WakeMatcher

        self.vad, self.stt, self.wm, self.L = Vad, Stt(), WakeMatcher, Listener
        self.reloj = [0.0]

    def detectar(self, x, tiempo_real=False):
        self.reloj[0] = 0.0
        lis = self.L(self.vad(), self.stt, self.wm("oye sapo"), clock=lambda: self.reloj[0])
        pad = np.concatenate([x, np.zeros(RATE, np.float32)])
        for i in range(0, len(pad), BLOQUE):
            self.reloj[0] = (i + BLOQUE) / RATE
            msgs = lis.feed(pad[i : i + BLOQUE])
            if tiempo_real:
                time.sleep(BLOQUE / RATE)
            if any(m.get("type") == "listening" and m.get("on") for m in msgs):
                return self.reloj[0]
        msgs = lis.flush()
        if any(m.get("type") == "listening" and m.get("on") for m in msgs):
            return len(pad) / RATE
        return None


class Oww:
    def __init__(self, modelo, umbral):
        import onnxruntime as ort
        from openwakeword.model import Model

        self.m = Model(wakeword_models=[modelo], inference_framework="onnx")
        self.umbral = umbral

    def detectar(self, x, tiempo_real=False):
        self.m.reset()
        pad = (np.concatenate([x, np.zeros(RATE, np.float32)]) * 32767).astype(np.int16)
        for i in range(0, len(pad) - 1279, 1280):
            s = self.m.predict(pad[i : i + 1280])
            if max(s.values()) >= self.umbral:
                return (i + 1280) / RATE
        return None


def motor(nombre, umbral):
    if nombre == "viejo":
        return Viejo()
    if nombre.startswith("oww:"):
        return Oww(nombre[4:], umbral)
    raise SystemExit("motor desconocido")


def archivos(carpeta, maximo, rng):
    l = sorted((SINT / carpeta).glob("*.wav"))
    rng.shuffle(l)
    return l[:maximo] if maximo else l


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--motor", default="viejo")
    p.add_argument("--umbral", type=float, default=0.5)
    p.add_argument("--max", type=int, default=0)
    p.add_argument("--max-neg", type=int, default=0)
    p.add_argument("--tiempo-real", action="store_true")
    a = p.parse_args()
    rng = random.Random(7)
    m = motor(a.motor, a.umbral)
    pos = archivos("positivos", a.max, rng)
    lat, aciertos = [], 0
    t0 = time.perf_counter()
    for f in pos:
        x = leer(f)
        t = m.detectar(x, a.tiempo_real)
        if t is not None:
            aciertos += 1
            lat.append(max(0.0, t - fin_voz(x)) * 1000)
    fp, horas = 0, 0.0
    for carpeta in ("negativos", "dificiles"):
        for f in archivos(carpeta, a.max_neg, rng):
            x = leer(f)
            horas += len(x) / RATE / 3600
            if m.detectar(x) is not None:
                fp += 1
    lat.sort()
    print(json.dumps({
        "motor": a.motor,
        "positivos": len(pos),
        "activacion_pct": round(100 * aciertos / max(1, len(pos)), 1),
        "fp": fp,
        "horas_neg": round(horas, 3),
        "fp_hora": round(fp / horas, 2) if horas else None,
        "lat_ms_p50": round(lat[len(lat) // 2]) if lat else None,
        "lat_ms_p95": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))]) if lat else None,
        "s": round(time.perf_counter() - t0, 1),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
