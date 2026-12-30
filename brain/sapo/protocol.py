import itertools
import json
from typing import Any

VERSION = 1
MOODS = ("sarcastic", "happy", "annoyed", "sleepy", "curious", "angry", "sad", "laugh", "scared")
ACTIONS = ("dance", "jump", "sleep", "look_around", "steal_cursor", "none")
EVENTS = frozenset(
    {"petted", "thrown", "ignored", "woke", "game_on", "game_off", "dancing", "stole_cursor", "moved_window", "file_drop", "win", "fed"}
)
HUMORS = ("angry", "sad", "scared", "love")
WIN_EVENTS = frozenset(
    {"maximized", "minimized", "moved", "notification", "battery_low", "offline", "online", "muted", "screenshot", "clipboard", "hour"}
)
NOTCH_ACTIONS = ("play", "next", "prev", "seek", "notice_drop", "notice_clear", "reminder_add", "reminder_del", "weather", "clip_copy", "clip_paste", "clip_drop", "clip_clear", "app_volume", "app_mute", "app_output", "hermes_open", "note_add", "note_save", "note_del", "note_copy", "note_open", "mic", "bright")
NOTICE_SOURCES = ("hermes", "permiso", "mensajes", "ia", "recordatorios", "bateria", "otras")
CLIP_STATES = ("saved", "error", "recording")
MAX_PATH = 1024
MAX_SAY = 280
MAX_CHAT = 2000
MAX_DROPS = 200
FILE_ACTIONS = ("open", "ask", "convert", "send", "share", "show", "close")


class ProtocolError(ValueError):
    pass


def decode(raw: str | bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as e:
        raise ProtocolError(f"json inválido: {e}") from e
    if not isinstance(data, dict):
        raise ProtocolError("se esperaba un objeto")
    kind = data.get("type")
    if kind == "hello":
        version = data.get("version")
        if not isinstance(version, int):
            raise ProtocolError("hello sin version")
        return {"type": "hello", "version": version}
    if kind == "chat":
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ProtocolError("chat sin texto")
        said = {"type": "chat", "text": text.strip()[:MAX_CHAT]}
        return {**said, "follow": True} if data.get("follow") is True else said
    if kind == "hand":
        spot = (data.get("x"), data.get("y"))
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not -100000 < v < 100000 for v in spot):
            raise ProtocolError("hand necesita x y y")
        return {"type": "hand", "x": float(spot[0]), "y": float(spot[1])}
    if kind == "event":
        name = data.get("name")
        if not isinstance(name, str) or name not in EVENTS:
            raise ProtocolError(f"evento desconocido: {name!r}")
        boredom = data.get("boredom", 0.0)
        if isinstance(boredom, bool) or not isinstance(boredom, (int, float)):
            raise ProtocolError("boredom debe ser número")
        msg = {"type": "event", "name": name, "boredom": float(min(1.0, max(0.0, boredom)))}
        if name == "file_drop":
            path = data.get("path")
            if not isinstance(path, str) or not path.strip() or len(path) > MAX_PATH or "\x00" in path:
                raise ProtocolError("file_drop necesita path")
            msg["path"] = path.strip()
        elif name == "win":
            what = data.get("what")
            if not isinstance(what, str) or what not in WIN_EVENTS:
                raise ProtocolError(f"evento win desconocido: {what!r}")
            msg["what"] = what
        return msg
    if kind == "confirm_reply":
        cid = data.get("id")
        ok = data.get("ok")
        if not isinstance(cid, str) or not cid or not isinstance(ok, bool):
            raise ProtocolError("confirm_reply necesita id y ok")
        reply = {"type": "confirm_reply", "id": cid[:64], "ok": ok}
        text = data.get("text")
        if text is None:
            return reply
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHAT:
            raise ProtocolError("confirm_reply con un texto que no sirve")
        return {**reply, "text": text}
    if kind == "confirm_edit":
        cid, on = data.get("id"), data.get("on")
        if not isinstance(cid, str) or not cid or not isinstance(on, bool):
            raise ProtocolError("confirm_edit necesita id y on")
        return {"type": "confirm_edit", "id": cid[:64], "on": on}
    if kind == "file":
        do, paths = data.get("do"), data.get("paths")
        if do not in FILE_ACTIONS:
            raise ProtocolError(f"acción de archivo desconocida: {do!r}")
        if do == "open":
            if not isinstance(paths, list) or not 0 < len(paths) <= MAX_DROPS or not all(isinstance(p, str) and p.strip() and len(p) <= MAX_PATH and "\x00" not in p for p in paths):
                raise ProtocolError("file open necesita paths")
            return {"type": "file", "do": do, "paths": [p.strip() for p in paths]}
        return {"type": "file", "do": do, "id": str(data.get("id") or "")[:64], "to": str(data.get("to") or "")[:300], "net": str(data.get("net") or "")[:20]}
    if kind == "notch":
        do = data.get("do")
        if not isinstance(do, str) or do not in NOTCH_ACTIONS:
            raise ProtocolError(f"acción de notch desconocida: {do!r}")
        value = data.get("value", 0)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            value = 0
        return {"type": "notch", "do": do, "id": str(data.get("id") or "")[:160], "value": float(value), "text": str(data.get("text") or "")[: MAX_CHAT if do.startswith("note_") else 120]}
    if kind == "try_voice":
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ProtocolError("try_voice sin texto")
        return {"type": "try_voice", "text": " ".join(text.split())[:160]}
    if kind == "hush":
        return hush()
    if kind == "cursor":
        return {"type": "cursor"}
    if kind == "heard":
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ProtocolError("heard sin texto")
        return {"type": "heard", "text": " ".join(text.split())[:MAX_CHAT]}
    if kind == "hermes_done":
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ProtocolError("hermes_done sin texto")
        seconds = data.get("seconds", 0)
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            seconds = 0
        return {"type": "hermes_done", "text": text[:20000], "seconds": float(max(0.0, seconds)), "focused": bool(data.get("focused", False)), "title": str(data.get("title") or "")[:120], "session": str(data.get("session") or "")[:96], "failed": data.get("failed") is True}
    if kind == "hermes_ask":
        return {"type": "hermes_ask", "title": str(data.get("title") or "")[:120], "session": str(data.get("session") or "")[:96]}
    if kind == "try_notice":
        if data.get("source") not in NOTICE_SOURCES:
            raise ProtocolError("try_notice con aviso desconocido")
        return {"type": "try_notice", "source": data["source"]}
    if kind == "hermes_status":
        status = {"type": "hermes_status", "composer": bool(data.get("composer", False)), "sent": data.get("sent") if isinstance(data.get("sent"), bool) else None}
        if isinstance(data.get("rid"), str) and data["rid"]:
            status["rid"] = data["rid"][:32]
        return status
    raise ProtocolError(f"tipo desconocido: {kind!r}")


def confirm(cid: str, text: str, aloud: str = "", card: dict[str, Any] | None = None) -> dict[str, Any]:
    msg = {"type": "confirm", "id": cid, "text": text[:MAX_SAY]}
    if aloud:
        msg["say"] = aloud
    if card:
        msg["note"] = card
    return msg


def confirm_done(cid: str) -> dict[str, Any]:
    return {"type": "confirm_done", "id": cid}


def say(text: str, mood: str = "sarcastic", urgent: bool = False, private: bool = False, listen: bool = False) -> dict[str, Any]:
    msg = {"type": "say", "text": text[:MAX_SAY], "mood": mood if mood in MOODS else "sarcastic"}
    if urgent:
        msg["urgent"] = True
    if private:
        msg["private"] = True
    if listen:
        msg["listen"] = True
    return msg


def hermes_write(text: str) -> dict[str, Any]:
    return {"type": "hermes_write", "text": text[:MAX_CHAT]}


def hermes_order(op: str, rid: str, session: str = "", text: str = "") -> dict[str, Any]:
    return {"type": "hermes_order", "op": op, "rid": rid, "session": session, "text": text}


SAY_IDS = itertools.count(1)


def next_id() -> str:
    return str(next(SAY_IDS))


def say_start(sid: str, mood: str = "sarcastic") -> dict[str, Any]:
    return {"type": "say_start", "id": str(sid)[:32], "mood": mood if mood in MOODS else "sarcastic"}


def say_part(sid: str, text: str) -> dict[str, Any]:
    return {"type": "say_part", "id": str(sid)[:32], "text": " ".join(str(text).split())[:MAX_SAY]}


def say_end(sid: str, name: str = "none") -> dict[str, Any]:
    return {"type": "say_end", "id": str(sid)[:32], "action": name if name in ACTIONS else "none"}


def hush() -> dict[str, Any]:
    return {"type": "hush"}


def unlisten() -> dict[str, Any]:
    return {"type": "unlisten"}


def calla() -> dict[str, Any]:
    return {"type": "calla"}


def action(name: str) -> dict[str, Any]:
    return {"type": "action", "name": name if name in ACTIONS else "none"}


def feed() -> dict[str, Any]:
    return {"type": "feed"}


def humor(name: str, seconds: float = 0.0) -> dict[str, Any]:
    known = name if name in HUMORS else ""
    return {"type": "humor", "name": known, "seconds": round(max(0.0, seconds), 1) if known else 0.0}


def thinking(on: bool) -> dict[str, Any]:
    return {"type": "thinking", "on": bool(on)}


def clip(state: str, path: str | None = None, seconds: float | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {"type": "clip", "state": state if state in CLIP_STATES else "error"}
    if path:
        msg["path"] = str(path)
    if seconds is not None:
        msg["seconds"] = round(float(seconds), 1)
    return msg


QUIET_REASONS = ("game", "call", "fullscreen")
CROAKS = ("corto", "doble", "grunon", "feliz", "sueno", "sorpresa", "aterrizaje", "plop")
RELAYED = frozenset({"listening", "speaking", "mouth", "quiet", "croak", "hush", "caption", "unlisten"})


def quiet(on: bool, reason: str) -> dict[str, Any]:
    return {"type": "quiet", "on": bool(on), "reason": reason if reason in QUIET_REASONS else "game"}


def croak(kind: str) -> dict[str, Any]:
    return {"type": "croak", "kind": kind if kind in CROAKS else "corto"}


def speaking(on: bool) -> dict[str, Any]:
    return {"type": "speaking", "on": bool(on)}


def mouth(level: float) -> dict[str, Any]:
    return {"type": "mouth", "level": round(float(min(1.0, max(0.0, level))), 3)}


def caption(text: str, seconds: float) -> dict[str, Any]:
    return {"type": "caption", "text": " ".join(str(text).split())[:MAX_SAY], "seconds": round(float(min(120.0, max(0.0, seconds))), 2)}


def relayed(data: Any) -> dict[str, Any] | None:
    if not isinstance(data, dict) or not isinstance(data.get("type"), str) or data["type"] not in RELAYED:
        return None
    kind = data["type"]
    if kind == "listening" and data.get("soft") is True:
        return {"type": kind, "on": bool(data.get("on")), "soft": True}
    if kind in ("listening", "speaking"):
        return {"type": kind, "on": bool(data.get("on"))}
    if kind == "mouth":
        level = data.get("level")
        if isinstance(level, bool) or not isinstance(level, (int, float)):
            return None
        return mouth(level)
    if kind == "quiet":
        return quiet(bool(data.get("on")), str(data.get("reason")))
    if kind == "hush":
        return hush()
    if kind == "unlisten":
        return unlisten()
    if kind == "caption":
        text, seconds = data.get("text"), data.get("seconds")
        if not isinstance(text, str) or not text.strip() or isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds != seconds:
            return None
        return caption(text, seconds)
    return croak(str(data.get("kind")))


def encode(msg: dict[str, Any]) -> str:
    return json.dumps(msg, ensure_ascii=False)
