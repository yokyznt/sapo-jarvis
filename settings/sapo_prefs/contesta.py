import base64
import json
import time

from . import secrets, store
from .lectura import names

MODES = ("apagado", "sugerir", "solo")
WHEN = ("ocupado", "siempre")
MANY = 40


def _read(name: str) -> dict:
    blob = store.read_json(store.home() / name).get("sealed")
    if not isinstance(blob, str) or not blob:
        return {}
    try:
        data = json.loads(secrets.unprotect(base64.b64decode(blob)).decode("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(name: str, data: dict) -> None:
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    store.write_json(store.home() / name, {"sealed": base64.b64encode(secrets.protect(raw)).decode("ascii")})


def _answers() -> dict:
    d = _read("contesta.json")
    return {
        "modo": d.get("modo") if d.get("modo") in MODES else "apagado",
        "chats": names(d.get("chats"))[:MANY],
        "cuando": d.get("cuando") if d.get("cuando") in WHEN else "ocupado",
        "avisado": d.get("avisado") is True,
    }


def state() -> dict:
    d = _read("estilo.json")
    n = d.get("n")
    return {
        **_answers(),
        "aprender": d.get("aprender") is not False,
        "n": n if isinstance(n, int) and not isinstance(n, bool) else 0,
        "estilo": str(d.get("describe") or "")[:600],
    }


def update(key: str, value) -> dict:
    now = _answers()
    if key == "modo" and value in MODES:
        now["modo"] = value
        now["avisado"] = now["avisado"] or value == "solo"
    elif key == "cuando" and value in WHEN:
        now["cuando"] = value
    elif key == "chats" and isinstance(value, list):
        now["chats"] = names(value)[:MANY]
    elif key == "aprender" and isinstance(value, bool):
        _write("estilo.json", {**_read("estilo.json"), "aprender": value})
        return state()
    elif key == "olvidar" and value is True:
        _write("estilo.json", {"aprender": _read("estilo.json").get("aprender") is not False, "desde": time.time()})
        return state()
    else:
        raise ValueError(key)
    _write("contesta.json", now)
    return state()
