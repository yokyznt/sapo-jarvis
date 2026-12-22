from datetime import datetime, time as clock_time
from typing import Any

MODES = ("siempre", "palabra", "apagado", "ptt")
DEFAULT_PTT = "F9"


def parse_clock(text: str) -> int | None:
    h, sep, m = text.strip().partition(":")
    if not sep or not h.isdigit() or not m.isdigit() or len(h) > 2 or len(m) != 2:
        return None
    h, m = int(h), int(m)
    if h > 23 or m > 59:
        return None
    return h * 60 + m


def parse_quiet(text: Any) -> tuple[int, int] | None:
    if not isinstance(text, str):
        return None
    a, sep, b = text.replace(" ", "").partition("-")
    if not sep:
        return None
    start, end = parse_clock(a), parse_clock(b)
    if start is None or end is None or start == end:
        return None
    return start, end


def in_quiet(text: Any, now: datetime | clock_time) -> bool:
    span = parse_quiet(text)
    if span is None:
        return False
    start, end = span
    minute = now.hour * 60 + now.minute
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


def listen_state(conf: Any, now: datetime | clock_time) -> str:
    voice = conf.voice
    if in_quiet(getattr(voice, "quiet_hours", ""), now):
        return "apagado"
    mode = getattr(voice, "listen", "siempre")
    return mode if mode in MODES else "siempre"


def valid_ptt(name: Any) -> str:
    if not isinstance(name, str):
        return DEFAULT_PTT
    from .voice.ptt import key_code

    name = " ".join(name.split())
    return name if name and key_code(name) is not None else DEFAULT_PTT


def norm_quiet(text: Any) -> str:
    span = parse_quiet(text)
    if span is None:
        return ""
    return "-".join(f"{m // 60:02d}:{m % 60:02d}" for m in span)
