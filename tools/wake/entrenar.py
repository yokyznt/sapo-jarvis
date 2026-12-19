import argparse
import random
import wave
from pathlib import Path

import numpy as np
import openwakeword
import torch
from openwakeword.utils import AudioFeatures, download_models
from torch import nn

RAIZ = Path(__file__).resolve().parents[2]
SINT = RAIZ / "brain" / "tests" / "audio" / "sint"
SALIDA = Path(__file__).resolve().parent / "salida"
RATE = 16000
INI = 0.775
PASO = 0.08


def leer(ruta):
    with wave.open(str(ruta), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def limites_voz(x):
    e = np.sqrt(np.convolve(x * x, np.ones(320) / 320, "same"))
    v = np.nonzero(e > max(0.01, e.max() * 0.1))[0]
    return (v[0] / RATE, v[-1] / RATE) if len(v) else (0.0, len(x) / RATE)


def a_int16(x):
    return (np.clip(x, -1, 1) * 32767).astype(np.int16)


def embeber(af, x):
    y = a_int16(x)
    y = np.pad(y, (0, max(48000, len(y) + (-len(y)) % 1280) - len(y)))
    return af.embed_clips(np.stack([y, y]), batch_size=2)[0]


def ventanas(emb, fin_ini, fin_fin):
    n = len(emb)
    sal = []
    for k in range(15, n):
        t = INI + PASO * k
        if fin_ini <= t <= fin_fin:
            sal.append(emb[k - 15 : k + 1])
    return sal


def mezclar(voz, fondo, snr, ganancia, rng):
    pv = np.sqrt(np.mean(voz**2)) + 1e-9
    pf = np.sqrt(np.mean(fondo**2)) + 1e-9
    f = fondo * (pv / pf) / (10 ** (snr / 20))
    return np.clip((voz + f) * ganancia, -1, 1)


def construir(af, args, rng):
    pos = sorted((SINT / "positivos").glob("*.wav"))
    neg = sorted((SINT / "negativos").glob("*.wav"))
    dif = sorted((SINT / "dificiles").glob("*.wav"))
    for l in (pos, neg, dif):
        rng.shuffle(l)

    def corte(l):
        k = max(1, int(len(l) * 0.15))
        return l[k:], l[:k]

    ptr, pva = corte(pos)
    ntr, nva = corte(neg)
    dtr, dva = corte(dif)
    fondos = [leer(f) for f in ntr]
    d = {"xt": [], "yt": [], "xv": [], "yv": [], "negv": []}

    def neg_ventanas(x, paso_f=1):
        emb = embeber(af, x)
        return emb[15::paso_f] if False else [emb[k - 15 : k + 1] for k in range(15, len(emb), paso_f)]

    def positivo(x, fondo_f, destino, aug):
        ini, fin = limites_voz(x)
        z = np.zeros(int(1.0 * RATE), np.float32)
        base = np.concatenate([z, x, np.zeros(int(1.2 * RATE), np.float32)])
        if aug:
            n = len(base)
            fo = fondos[fondo_f]
            o = rng.randint(0, len(fo) - n)
            base = mezclar(base, fo[o : o + n], rng.uniform(0, 20), 10 ** rng.uniform(-0.8, 0.2), rng)
        emb = embeber(af, base)
        fin_t = 1.0 + fin
        ini_t = 1.0 + ini
        p = ventanas(emb, fin_t - 0.05, fin_t + 0.2)
        q = ventanas(emb, ini_t + 0.15, fin_t - 0.3) if fin - ini > 0.9 else []
        for w in p:
            destino[0].append(w)
            destino[1].append(1)
        for w in q:
            destino[0].append(w)
            destino[1].append(0)

    tr = ([], [])
    for f in ptr:
        x = leer(f)
        positivo(x, 0, tr, False)
        for _ in range(args.aug):
            positivo(x, rng.randrange(len(fondos)), tr, True)
    va = ([], [])
    for f in pva:
        positivo(leer(f), 0, va, False)
    for f in ntr + dtr:
        for w in neg_ventanas(leer(f)):
            tr[0].append(w)
            tr[1].append(0)
    for f in dtr:
        x = leer(f)
        for k in range(args.aug * 3 + 1):
            base = np.concatenate([np.zeros(RATE, np.float32), x, np.zeros(int(1.2 * RATE), np.float32)])
            if k:
                fo = fondos[rng.randrange(len(fondos))]
                o = rng.randint(0, len(fo) - len(base))
                base = mezclar(base, fo[o : o + len(base)], rng.uniform(0, 20), 10 ** rng.uniform(-0.8, 0.2), rng)
            for w in neg_ventanas(base):
                tr[0].append(w)
                tr[1].append(0)
    for f in nva + dva:
        x = leer(f)
        emb = embeber(af, x)
        ws = np.stack([emb[k - 15 : k + 1] for k in range(15, len(emb))])
        d["negv"].append(ws)
        for w in ws[::2]:
            va[0].append(w)
            va[1].append(0)
    xt = np.stack(tr[0]).astype(np.float32)
    yt = np.array(tr[1], np.float32)
    xv = np.stack(va[0]).astype(np.float32)
    yv = np.array(va[1], np.float32)
    return xt, yt, xv, yv, d["negv"]


class Cabeza(nn.Module):
    def __init__(self):
        super().__init__()
        self.red = nn.Sequential(
            nn.Flatten(),
            nn.Linear(1536, 128),
            nn.LayerNorm(128),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(128, 128),
            nn.LayerNorm(128),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(128, 1),
            nn.Sigmoid(),
        )

    def forward(self, x):
        return self.red(x)


def evaluar(m, xv, yv, negv, umbral):
    m.eval()
    with torch.no_grad():
        s = m(torch.from_numpy(xv)).squeeze(1).numpy()
        act = float((s[yv == 1] >= umbral).mean() * 100)
        fp, horas = 0, 0.0
        for ws in negv:
            sc = m(torch.from_numpy(ws)).squeeze(1).numpy()
            horas += (len(ws) * PASO + 1.0) / 3600
            ult = -99.0
            for i, v in enumerate(sc):
                if v >= umbral and i * PASO - ult >= 2.0:
                    fp += 1
                    ult = i * PASO
    return act, fp / max(horas, 1e-9), fp, horas


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--epocas", type=int, default=40)
    p.add_argument("--aug", type=int, default=3)
    p.add_argument("--peso-neg", type=float, default=10.0)
    p.add_argument("--wd", type=float, default=1e-3)
    p.add_argument("--ruido", type=float, default=0.03)
    p.add_argument("--semilla", type=int, default=1)
    a = p.parse_args()
    rng = random.Random(a.semilla)
    torch.manual_seed(a.semilla)
    SALIDA.mkdir(exist_ok=True)
    modelos = Path(openwakeword.__file__).parent / "resources" / "models"
    if not (modelos / "embedding_model.onnx").exists():
        download_models(["alexa"])
    af = AudioFeatures(inference_framework="onnx")
    cache = SALIDA / f"feat2_{a.aug}_{a.semilla}.npz"
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        xt, yt, xv, yv, negv = z["xt"], z["yt"], z["xv"], z["yv"], list(z["negv"])
    else:
        xt, yt, xv, yv, negv = construir(af, a, rng)
        o = np.empty(len(negv), object)
        for i, n in enumerate(negv):
            o[i] = n
        np.savez(cache, xt=xt, yt=yt, xv=xv, yv=yv, negv=o)
    print("train", xt.shape, int(yt.sum()), "val", xv.shape, int(yv.sum()), flush=True)
    m = Cabeza()
    opt = torch.optim.Adam(m.parameters(), 1e-3, weight_decay=a.wd)
    xt_t, yt_t = torch.from_numpy(xt), torch.from_numpy(yt)
    w = torch.where(yt_t > 0, torch.tensor(1.0), torch.tensor(a.peso_neg))
    mejor = (-1e9, None, 0)
    for ep in range(a.epocas):
        m.train()
        perm = torch.randperm(len(xt_t))
        tot = 0.0
        for i in range(0, len(perm), 256):
            ix = perm[i : i + 256]
            xb = xt_t[ix]
            xb = xb + a.ruido * xb.std() * torch.randn_like(xb)
            sal = m(xb).squeeze(1)
            loss = nn.functional.binary_cross_entropy(sal, yt_t[ix], weight=w[ix])
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += loss.item() * len(ix)
        act, fph, fp, h = evaluar(m, xv, yv, negv, 0.5)
        sc = act - 0.5 * min(fph, 200)
        print(ep + 1, round(tot / len(perm), 4), "act", round(act, 1), "fp/h", round(fph, 2), flush=True)
        if sc > mejor[0]:
            mejor = (sc, {k: v.clone() for k, v in m.state_dict().items()}, ep + 1)
    m.load_state_dict(mejor[1])
    print("mejor epoca", mejor[2])
    m.eval()
    ruta = SALIDA / "oye_sapo.onnx"
    torch.onnx.export(
        m, torch.zeros(1, 16, 96), str(ruta), input_names=["input"], output_names=["output"], opset_version=13, dynamo=False
    )
    for u in (0.3, 0.5, 0.7, 0.8, 0.9):
        act, fph, fp, h = evaluar(m, xv, yv, negv, u)
        print("umbral", u, "act", round(act, 1), "fp/h", round(fph, 2), "fp", fp, "h", round(h, 3))


if __name__ == "__main__":
    main()
