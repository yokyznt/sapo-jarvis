import argparse
import json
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


def ventanas(emb, fin_ini, fin_fin, ctx):
    sal = []
    for k in range(ctx - 1, len(emb)):
        t = INI + PASO * k
        if fin_ini <= t <= fin_fin:
            sal.append(emb[k - ctx + 1 : k + 1])
    return sal


def todas(emb, ctx, paso=1):
    return [emb[k - ctx + 1 : k + 1] for k in range(ctx - 1, len(emb), paso)]


def mezclar(voz, fondo, snr, ganancia):
    pv = np.sqrt(np.mean(voz**2)) + 1e-9
    pf = np.sqrt(np.mean(fondo**2)) + 1e-9
    f = fondo * (pv / pf) / (10 ** (snr / 20))
    return np.clip((voz + f) * ganancia, -1, 1)


def con_fondo(x, fondos, rng):
    base = np.concatenate([np.zeros(RATE, np.float32), x, np.zeros(int(1.2 * RATE), np.float32)])
    fo = fondos[rng.randrange(len(fondos))]
    if len(fo) <= len(base):
        fo = np.resize(fo, len(base) + 1)
    o = rng.randint(0, len(fo) - len(base))
    return mezclar(base, fo[o : o + len(base)], rng.uniform(0, 20), 10 ** rng.uniform(-0.8, 0.2))


def cargar_split():
    ruta = SALIDA / "split.json"
    return json.loads(ruta.read_text(encoding="utf-8"))["test"]


def listas(rng):
    test = cargar_split()
    sal = {}
    for c in ("positivos", "negativos", "dificiles", "dificiles2"):
        fuera = set(test[c])
        l = sorted(f for f in (SINT / c).glob("*.wav") if f.name not in fuera)
        rng.shuffle(l)
        k = max(1, int(len(l) * 0.15))
        sal[c] = (l[k:], l[:k])
    return sal


def construir(af, args, rng):
    ctx = args.ctx
    L = listas(rng)
    ptr, pva = L["positivos"]
    ntr, nva = L["negativos"]
    dtr = L["dificiles"][0] + L["dificiles2"][0]
    dva = L["dificiles"][1] + L["dificiles2"][1]
    fondos = [leer(f) for f in ntr]
    tr = ([], [], [])
    va = ([], [])
    negv = []

    def agregar(destino, ws, y, w):
        for v in ws:
            destino[0].append(v)
            destino[1].append(y)
            if len(destino) > 2:
                destino[2].append(w)

    def positivo(x, aug):
        ini, fin = limites_voz(x)
        base = np.concatenate([np.zeros(RATE, np.float32), x, np.zeros(int(1.2 * RATE), np.float32)])
        if aug:
            fo = fondos[rng.randrange(len(fondos))]
            o = rng.randint(0, len(fo) - len(base))
            base = mezclar(base, fo[o : o + len(base)], rng.uniform(0, 20), 10 ** rng.uniform(-0.8, 0.2))
        emb = embeber(af, base)
        fin_t = 1.0 + fin
        ini_t = 1.0 + ini
        p = ventanas(emb, fin_t - 0.05, fin_t + 0.2, ctx)
        q = ventanas(emb, ini_t + 0.15, fin_t - 0.3, ctx) if fin - ini > 0.9 else []
        return p, q

    for f in ptr:
        x = leer(f)
        for k in range(args.aug + 1):
            p, q = positivo(x, k > 0)
            agregar(tr, p, 1, 1.0)
            agregar(tr, q, 0, args.peso_neg)
    for f in pva:
        p, q = positivo(leer(f), False)
        agregar(va, p, 1, 1.0)
    for f in ntr:
        agregar(tr, todas(embeber(af, leer(f)), ctx), 0, args.peso_neg)
    peso_d = args.peso_neg * args.peso_dif
    for f in dtr:
        x = leer(f)
        for k in range(args.aug_dif + 1):
            base = np.concatenate([np.zeros(RATE, np.float32), x, np.zeros(int(1.2 * RATE), np.float32)]) if k == 0 else con_fondo(x, fondos, rng)
            agregar(tr, todas(embeber(af, base), ctx), 0, peso_d)
    for f in nva + dva:
        ws = np.stack(todas(embeber(af, leer(f)), ctx))
        negv.append(ws)
        agregar(va, ws[::2], 0, 1.0)
    xt = np.stack(tr[0]).astype(np.float32)
    yt = np.array(tr[1], np.float32)
    wt = np.array(tr[2], np.float32)
    xv = np.stack(va[0]).astype(np.float32)
    yv = np.array(va[1], np.float32)
    return xt, yt, wt, xv, yv, negv


class Cabeza(nn.Module):
    def __init__(self, ctx=16):
        super().__init__()
        self.red = nn.Sequential(
            nn.Flatten(),
            nn.Linear(ctx * 96, 128),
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


def muestrear(yt, wt, n):
    pos = np.nonzero(yt > 0)[0]
    neg = np.nonzero(yt == 0)[0]
    pn = wt[neg] / wt[neg].sum()
    ip = np.random.choice(pos, n // 2)
    ineg = np.random.choice(neg, n // 2, p=pn)
    ix = np.concatenate([ip, ineg])
    np.random.shuffle(ix)
    return torch.from_numpy(ix)


def cargar_init(m, ruta):
    import onnx
    from onnx import numpy_helper

    g = onnx.load(ruta).graph
    ini = {i.name: numpy_helper.to_array(i) for i in g.initializer}
    sd = m.state_dict()
    for k in sd:
        if k not in ini:
            raise SystemExit("init: falta " + k + " en " + str(sorted(ini)))
        sd[k] = torch.from_numpy(ini[k].copy())
    m.load_state_dict(sd)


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
    p.add_argument("--peso-dif", type=float, default=3.0)
    p.add_argument("--aug-dif", type=int, default=3)
    p.add_argument("--ctx", type=int, default=16)
    p.add_argument("--salida", default="oye_sapo_cand.onnx")
    p.add_argument("--init", default="")
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--lote-epoca", type=int, default=60000)
    p.add_argument("--wd", type=float, default=1e-3)
    p.add_argument("--ruido", type=float, default=0.03)
    p.add_argument("--semilla", type=int, default=1)
    a = p.parse_args()
    rng = random.Random(a.semilla)
    torch.manual_seed(a.semilla)
    np.random.seed(a.semilla)
    SALIDA.mkdir(exist_ok=True)
    modelos = Path(openwakeword.__file__).parent / "resources" / "models"
    if not (modelos / "embedding_model.onnx").exists():
        download_models(["alexa"])
    af = AudioFeatures(inference_framework="onnx")
    cache = SALIDA / f"feat3_{a.ctx}_{a.aug}_{a.aug_dif}_{a.semilla}.npz"
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        xt, yt, wt, xv, yv, negv = z["xt"], z["yt"], z["wt"], z["xv"], z["yv"], list(z["negv"])
    else:
        xt, yt, wt, xv, yv, negv = construir(af, a, rng)
        o = np.empty(len(negv), object)
        for i, n in enumerate(negv):
            o[i] = n
        np.savez(cache, xt=xt, yt=yt, wt=wt, xv=xv, yv=yv, negv=o)
    print("train", xt.shape, int(yt.sum()), "val", xv.shape, int(yv.sum()), flush=True)
    m = Cabeza(a.ctx)
    if a.init:
        cargar_init(m, a.init)
    opt = torch.optim.Adam(m.parameters(), a.lr, weight_decay=a.wd)
    xt_t, yt_t = torch.from_numpy(xt), torch.from_numpy(yt)
    w = torch.from_numpy(wt)
    mejor = (-1e9, None, 0)
    for ep in range(a.epocas):
        m.train()
        perm = muestrear(yt, wt, a.lote_epoca)
        tot = 0.0
        for i in range(0, len(perm), 256):
            ix = perm[i : i + 256]
            xb = xt_t[ix]
            xb = xb + a.ruido * xb.std() * torch.randn_like(xb)
            sal = m(xb).squeeze(1)
            loss = nn.functional.binary_cross_entropy(sal, yt_t[ix])
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += loss.item() * len(ix)
        act, fph, fp, h = evaluar(m, xv, yv, negv, 0.5)
        sc = act - 1.5 * min(fph, 200)
        print(ep + 1, round(tot / len(perm), 4), "act", round(act, 1), "fp/h", round(fph, 2), flush=True)
        if ep == 4 and mejor[0] <= 0 and act == 0.0:
            print("act sigue en 0 a las 5 epocas: abortando", flush=True)
            return
        if sc > mejor[0]:
            mejor = (sc, {k: v.clone() for k, v in m.state_dict().items()}, ep + 1)
    m.load_state_dict(mejor[1])
    print("mejor epoca", mejor[2])
    m.eval()
    ruta = SALIDA / a.salida
    torch.onnx.export(
        m, torch.zeros(1, a.ctx, 96), str(ruta), input_names=["input"], output_names=["output"], opset_version=13, dynamo=False
    )
    for u in (0.3, 0.5, 0.7, 0.8, 0.9):
        act, fph, fp, h = evaluar(m, xv, yv, negv, u)
        print("umbral", u, "act", round(act, 1), "fp/h", round(fph, 2), "fp", fp, "h", round(h, 3))


if __name__ == "__main__":
    main()
