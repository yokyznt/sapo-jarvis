import argparse
import asyncio
import importlib
import inspect
import json
import sys
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "brain"))

FRASES = RAIZ / "brain" / "tests" / "frases" / "frases.jsonl"
VIEJO_CONTROL = {"next": "siguiente", "previous": "anterior", "stop": "pausa", "resume": "sigue"}


def plano(v):
    s = unicodedata.normalize("NFD", str(v).lower())
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())


def arg_ok(esperado, obtenido):
    if isinstance(esperado, bool) or isinstance(obtenido, bool):
        return esperado == obtenido
    if isinstance(esperado, (int, float)):
        try:
            return float(obtenido) == float(esperado)
        except (TypeError, ValueError):
            return False
    if isinstance(esperado, dict):
        return isinstance(obtenido, dict) and args_ok(esperado, obtenido)
    if isinstance(esperado, list):
        return isinstance(obtenido, list) and len(esperado) == len(obtenido) and all(arg_ok(a, b) for a, b in zip(esperado, obtenido))
    a, b = plano(esperado), plano(obtenido)
    return bool(b) and (a == b or a in b or b in a)


def args_ok(esperado, obtenido):
    obtenido = obtenido or {}
    return all(k in obtenido and arg_ok(v, obtenido[k]) for k, v in (esperado or {}).items())


def paso_ok(esperado, obtenido):
    if not obtenido or obtenido.get("herramienta") != esperado["herramienta"]:
        return False, False
    if esperado["herramienta"] == "plan":
        pe, po = esperado["args"].get("pasos", []), (obtenido.get("args") or {}).get("pasos", [])
        if len(pe) != len(po):
            return True, False
        res = [paso_ok(a, b) for a, b in zip(pe, po)]
        return all(r[0] for r in res), all(r[1] for r in res)
    return True, args_ok(esperado.get("args"), obtenido.get("args"))


def viejo(texto, contexto):
    from sapo.intents import control, music

    m = music(texto)
    if m:
        args = {"busqueda": m["query"]}
        if m["where"]:
            args["donde"] = m["where"]
        return {"herramienta": "musica.poner", "args": args}
    c = control(texto)
    if c:
        return {"herramienta": "musica.control", "args": {"accion": VIEJO_CONTROL[c]}}
    return None


def cargar(nombre):
    if nombre == "viejo":
        return viejo
    mod, _, fn = nombre.partition(":")
    return getattr(importlib.import_module(mod), fn or "interpretar")


async def correr(fn, frases):
    filas = []
    for f in frases:
        t0 = time.perf_counter()
        r = fn(f["texto"], f.get("contexto") or {})
        if inspect.isawaitable(r):
            r = await r
        ms = (time.perf_counter() - t0) * 1000
        h, a = paso_ok(f, r)
        filas.append({"texto": f["texto"], "esperado": f["herramienta"], "obtenido": (r or {}).get("herramienta"), "herramienta_ok": h, "ok": h and a, "ms": round(ms, 2)})
    return filas


def resumen(filas):
    n = len(filas)
    ms = sorted(f["ms"] for f in filas)
    accion = [f for f in filas if f["esperado"] != "charla"]
    return {
        "frases": n,
        "exactas_pct": round(100 * sum(f["ok"] for f in filas) / n, 1),
        "herramienta_pct": round(100 * sum(f["herramienta_ok"] for f in filas) / n, 1),
        "sin_respuesta_pct": round(100 * sum(f["obtenido"] is None for f in accion) / max(1, len(accion)), 1),
        "ms_p50": ms[n // 2],
        "ms_p95": ms[min(n - 1, int(n * 0.95))],
        "ms_max": ms[-1],
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--router", default="viejo")
    p.add_argument("--frases", default=str(FRASES))
    p.add_argument("--fallos", type=int, default=0)
    a = p.parse_args()
    frases = [json.loads(l) for l in open(a.frases, encoding="utf8") if l.strip()]
    filas = asyncio.run(correr(cargar(a.router), frases))
    out = {"router": a.router, **resumen(filas)}
    if a.fallos:
        out["fallos"] = [{k: f[k] for k in ("texto", "esperado", "obtenido")} for f in filas if not f["ok"]][: a.fallos]
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
