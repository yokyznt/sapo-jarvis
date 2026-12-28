import base64
import json

from . import secrets, store

MODES = ("todos", "personas", "elegidos")
MANY = 60


def path():
    return store.home() / "lectura.json"


def names(raw) -> list:
    out = {}
    for item in raw if isinstance(raw, list) else ():
        name = " ".join(item.split())[:60] if isinstance(item, str) else ""
        if name:
            out.setdefault(name.lower(), name)
    return list(out.values())[:MANY]


def state() -> dict:
    blob = store.read_json(path()).get("sealed")
    data = {}
    if isinstance(blob, str) and blob:
        try:
            data = json.loads(secrets.unprotect(base64.b64decode(blob)).decode("utf-8"))
        except (OSError, ValueError):
            data = {}
    data = data if isinstance(data, dict) else {}
    return {"de": data.get("de") if data.get("de") in MODES else "personas", "si": names(data.get("si")), "no": names(data.get("no"))}


def update(key: str, value) -> dict:
    now = state()
    if key == "de" and value in MODES:
        now["de"] = value
    elif key in ("si", "no") and isinstance(value, list):
        now[key] = names(value)
        taken = {n.lower() for n in now[key]}
        other = "no" if key == "si" else "si"
        now[other] = [n for n in now[other] if n.lower() not in taken]
    else:
        raise ValueError(key)
    raw = json.dumps(now, ensure_ascii=False).encode("utf-8")
    store.write_json(path(), {"sealed": base64.b64encode(secrets.protect(raw)).decode("ascii")})
    return now
