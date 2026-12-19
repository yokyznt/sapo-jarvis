import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np
from openwakeword.model import Model

AQUI = Path(__file__).resolve().parent
SINT = AQUI.parent.parent / "brain" / "tests" / "audio" / "sint"
RATE = 16000
UMBRALES = (0.5, 0.7, 0.8, 0.9, 0.95)


def leer(ruta):
    with wave.open(str(ruta), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def traza(m, x):
    m.reset()
    pad = (np.concatenate([x, np.zeros(RATE, np.float32)]) * 32767).astype(np.int16)
    sc = []
    for i in range(0, len(pad) - 1279, 1280):
        sc.append(max(m.predict(pad[i : i + 1280]).values()))
    return np.array(sc)


def eventos(sc, u):
    n, ult = 0, -99.0
    for i, v in enumerate(sc):
        t = i * 0.08
        if v >= u and t - ult >= 2.0:
            n += 1
            ult = t
    return n


def medir(modelo, split, clave):
    m = Model(wakeword_models=[str(modelo)], inference_framework="onnx")
    pos, neg, horas = [], [], 0.0
    for c, nombres in split[clave].items():
        for nom in nombres:
            x = leer(SINT / c / nom)
            sc = traza(m, x)
            if c == "positivos":
                pos.append(sc.max())
            else:
                neg.append((c, sc))
                horas += len(x) / RATE / 3600
    sal = {"positivos": len(pos), "clips_neg": len(neg), "horas_neg": round(horas, 4), "umbrales": {}}
    for u in UMBRALES:
        act = 100 * float(np.mean([p >= u for p in pos])) if pos else 0.0
        ev = sum(eventos(sc, u) for _, sc in neg)
        clips = sum(1 for _, sc in neg if sc.max() >= u)
        por = {}
        for c in ("negativos", "dificiles", "dificiles2"):
            por[c] = sum(1 for cc, sc in neg if cc == c and sc.max() >= u)
        sal["umbrales"][str(u)] = {
            "activacion_pct": round(act, 1),
            "fp_eventos": ev,
            "fp_clips": clips,
            "fp_hora": round(ev / horas, 2) if horas else None,
            "fp_clips_por_carpeta": por,
        }
    return sal


def main():
    p = argparse.ArgumentParser()
    p.add_argument("modelo")
    p.add_argument("--json", default="")
    a = p.parse_args()
    split = json.loads((AQUI / "salida" / "split.json").read_text(encoding="utf-8"))
    res = {}
    for clave in ("test", "test_voz_fuera"):
        res[clave] = medir(a.modelo, split, clave)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
