import base64
import time
import uuid

from . import secrets, store

STALE = 60
BUSY = ("starting", "qr")


def folder():
    return store.home() / "whatsapp"


def _qr(blob) -> str:
    if not isinstance(blob, str) or not blob:
        return ""
    try:
        svg = secrets.unprotect(base64.b64decode(blob))
    except (OSError, ValueError):
        return ""
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


def state() -> dict:
    data = store.read_json(folder() / "estado.json")
    status = data.get("status") if isinstance(data.get("status"), str) else "off"
    at = data.get("at") if isinstance(data.get("at"), (int, float)) else 0
    if status in BUSY and time.time() - at > STALE:
        status = "off"
    return {
        "status": status,
        "error": str(data.get("error") or ""),
        "linked": (folder() / "vinculada").exists(),
        "qr": _qr(data.get("qr")) if status == "qr" else "",
    }


def order(op: str) -> None:
    if op not in ("link", "unlink", "cancel"):
        raise ValueError(op)
    store.write_json(folder() / "orden.json", {"id": uuid.uuid4().hex, "op": op})
