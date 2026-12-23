import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "brain"))

import sapo
import numpy as np

from sapo.energia import full_speed
from sapo.voice import engine
from sapo.voice.client import Listener

FRASES = [
    "sapo, pausa la música",
    "sapo, siguiente canción",
    "sapo, sube el volumen",
    "sapo, abre la calculadora",
    "sapo, qué hora es",
    "sapo, toma una captura de pantalla",
    "sapo, cuéntame un chiste de gatos",
    "sapo, cuál es la capital de Australia",
    "sapo, recuérdame en diez minutos sacar la basura",
    "sapo, pon música de Luis Miguel en Spotify",
]


def voces(carpeta: Path) -> list[tuple[str, np.ndarray]]:
    carpeta.mkdir(parents=True, exist_ok=True)
    tts = None
    out = []
    for i, frase in enumerate(FRASES):
        ruta = carpeta / f"{i:02d}.npy"
        if not ruta.exists():
            tts = tts or engine.Tts(pitch=0.0, speed=1.0)
            samples, rate = tts.synth(frase)
            np.save(ruta, engine.resample(samples, rate))
        audio = np.load(ruta)
        fuerte = np.flatnonzero(np.abs(audio) > 0.01)
        out.append((frase, audio[: fuerte[-1] + 1]))
    return out


def oye(listener: Listener, audio: np.ndarray, eventos: list, bloque: float = 0.1) -> tuple[float, str]:
    paso = int(engine.RATE * bloque)
    ruido = np.random.default_rng(1).normal(0, 0.0008, len(audio) + engine.RATE * 6).astype(np.float32)
    ruido[engine.RATE // 2 : engine.RATE // 2 + len(audio)] += audio
    fin = engine.RATE // 2 + len(audio)
    inicio = time.perf_counter()
    for i in range(0, len(ruido) - paso, paso):
        falta = inicio + (i + paso) / engine.RATE - time.perf_counter()
        if falta > 0:
            time.sleep(falta)
        for msg in listener.feed(ruido[i : i + paso]):
            if msg["type"] == "chat":
                return time.perf_counter() - inicio - fin / engine.RATE, msg["text"]
    return float("nan"), ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Mide cuánto tarda desde que dejas de hablar hasta que la orden sale al cerebro")
    parser.add_argument("--voces", type=Path, default=Path(os.environ.get("TEMP", ".")) / "sapo-voces")
    parser.add_argument("--vueltas", type=int, default=1)
    parser.add_argument("--rapido", action="store_true")
    args = parser.parse_args()
    print("sin ahorro de energía:", full_speed(), flush=True)
    audios = voces(args.voces)
    vad, stt = engine.Vad(), engine.Stt()
    precise = None if args.rapido else engine.WhisperStt()
    listener = Listener(vad, stt, engine.WakeMatcher("sapo"), precise=precise.transcribe if precise else None)
    if precise:
        limite = time.perf_counter() + 60
        while not precise.ready and time.perf_counter() < limite:
            time.sleep(0.1)
        print("preciso:", precise.name if precise.ready else precise.failed, flush=True)
    tiempos = []
    for v in range(args.vueltas):
        for frase, audio in audios:
            listener.reset()
            listener.armed_until = None
            listener.prefix = ""
            espera, texto = oye(listener, audio, [])
            tiempos.append(espera)
            print(f"{espera * 1000:6.0f} ms  {frase!r} -> {texto!r}", flush=True)
    buenos = sorted(t for t in tiempos if t == t)
    if buenos:
        print(f"mediana {buenos[len(buenos) // 2] * 1000:.0f} ms, peor {buenos[-1] * 1000:.0f} ms, oídas {len(buenos)}/{len(tiempos)}")


if __name__ == "__main__":
    main()
