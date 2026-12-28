from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from typing import Any

from .avisos import join, who

AWAY = 600.0
BACK = 20.0
RECALL = 3 * 3600.0
KEEP = 80


def span(seconds: float) -> str:
    mins = max(1, round(seconds / 60))
    if mins < 60:
        return "1 minuto" if mins == 1 else f"{mins} minutos"
    hours, rest = divmod(mins, 60)
    out = "1 hora" if hours == 1 else f"{hours} horas"
    return out + (" y media" if 20 <= rest < 45 else "")


def digest(items: list[dict[str, Any]]) -> str:
    by = {k: [i for i in items if i["kind"] == k] for k in ("ask", "message", "reminder", "hermes", "notice")}
    out = []
    if by["ask"]:
        out.append("Hermes te está esperando.")
    if by["message"]:
        out.append(who(by["message"]))
    if by["reminder"]:
        names = list(dict.fromkeys(i["title"].rstrip(".") for i in by["reminder"]))
        out.append(("Sonó tu recordatorio: " if len(names) == 1 else "Sonaron tus recordatorios: ") + join(names) + ".")
    if by["hermes"]:
        n = len(by["hermes"])
        out.append("Hermes terminó una tarea." if n == 1 else f"Hermes terminó {n} tareas.")
    if by["notice"]:
        out.append("Hubo avisos de " + join(list(dict.fromkeys(i["app"] for i in by["notice"]))) + ".")
    return " ".join(out)


class Ausencia:
    def __init__(self, idle: Callable[[], float] = lambda: 0.0, clock: Callable[[], float] = time.time) -> None:
        self.idle = idle
        self.clock = clock
        self.kept: deque[tuple[float, dict[str, Any]]] = deque(maxlen=KEEP)
        self.left: float | None = None
        self.last: tuple[float, float] | None = None

    def note(self, kind: str, app: str, title: str = "") -> None:
        self.kept.append((self.clock(), {"kind": kind, "app": app, "title": title}))

    def between(self, start: float, end: float) -> list[dict[str, Any]]:
        return [i for at, i in self.kept if start < at <= end]

    def step(self) -> tuple[float, str] | None:
        now, idle = self.clock(), self.idle()
        if idle >= AWAY:
            if self.left is None:
                self.left = now - idle
            return None
        if self.left is None or idle > BACK:
            return None
        start, self.left = self.left, None
        self.last = start, now
        text = digest(self.between(start, now))
        return (now - start, text) if text else None

    def answer(self) -> str:
        now = self.clock()
        if self.left is not None:
            start, end = self.left, now
        elif self.last and now - self.last[1] < RECALL:
            start, end = self.last
        else:
            return "No te has ido, no te perdiste de nada."
        return f"Estuviste fuera {span(end - start)}. " + (digest(self.between(start, end)) or "No pasó nada.")
