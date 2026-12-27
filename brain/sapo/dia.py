from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .attention import BROWSERS, IGNORED, Foreground, app_name, stem
from .config import home_dir
from .phrases import normalize
from .vault import load_sealed, save_sealed

log = logging.getLogger("sapo.dia")

KEEP = 7
STEP = 15.0
IDLE = 300.0
SCREEN = 1800.0
SAVE = 60.0
NAMES = {"msedge": "Edge", "opera_gx": "Opera GX", "windowsterminal": "Terminal", "explorer": "Explorador", "code": "VS Code"}
DAYS = "LMMJVSD"


def label(fg: Foreground) -> str:
    base = stem(fg.process)
    if base in NAMES:
        return NAMES[base]
    if base in BROWSERS:
        return base.capitalize()
    if base in ("javaw", "java") and fg.title.lower().startswith("minecraft"):
        return "Minecraft"
    return app_name(fg)[:40]


def spoken(seconds: float) -> str:
    mins = int(seconds // 60)
    if mins < 1:
        return "menos de un minuto"
    h, m = divmod(mins, 60)
    return " y ".join([f"{h} hora{'s' * (h != 1)}"] * bool(h) + [f"{m} minuto{'s' * (m != 1)}"] * bool(m))


def parse(raw: Any) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for day, apps in raw.items() if isinstance(raw, dict) else ():
        try:
            date.fromisoformat(day)
        except (TypeError, ValueError):
            continue
        if isinstance(apps, dict):
            out[day] = {str(a)[:40]: float(s) for a, s in apps.items() if isinstance(s, (int, float)) and 0 < s < 90_000}
    return out


class Dia:
    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.monotonic, today: Callable[[], date] = date.today) -> None:
        self.path = path or home_dir() / "dia.json"
        self.clock = clock
        self.today = today
        self.days = parse(load_sealed(self.path).get("days"))
        self.app = ""
        self.at = clock()
        self.saved = self.at
        self.dirty = False
        self.trim()

    def trim(self) -> None:
        first = (self.today() - timedelta(days=KEEP - 1)).isoformat()
        self.days = {d: apps for d, apps in self.days.items() if d >= first}

    def see(self, fg: Foreground | None, private: bool, idle: float) -> None:
        now = self.clock()
        passed, self.at = min(max(0.0, now - self.at), STEP), now
        if self.app:
            key = self.today().isoformat()
            if key not in self.days:
                self.days[key] = {}
                self.trim()
            apps = self.days[key]
            apps[self.app] = apps.get(self.app, 0.0) + passed
            self.dirty = True
        still = fg is None or private or idle >= (SCREEN if fg.fullscreen else IDLE)
        self.app = "" if still or stem(fg.process) in IGNORED or fg.pid == os.getpid() else label(fg)

    def flush(self) -> None:
        if self.dirty and self.clock() - self.saved >= SAVE:
            self.saved, self.dirty = self.clock(), False
            save_sealed(self.path, {"days": {d: {a: round(s) for a, s in apps.items() if s >= 1} for d, apps in self.days.items()}})

    def on(self, back: int = 0) -> dict[str, float]:
        return self.days.get((self.today() - timedelta(days=back)).isoformat(), {})

    def top(self, back: int = 0, most: int = 4) -> list[tuple[str, float]]:
        return sorted(((a, s) for a, s in self.on(back).items() if s >= 60), key=lambda i: -i[1])[:most]

    def pack(self) -> dict[str, Any] | None:
        total = sum(self.on().values())
        if total < 60:
            return None
        week = [(self.today() - timedelta(days=b), sum(self.on(b).values())) for b in range(KEEP - 1, -1, -1)]
        return {"total": int(total // 60), "apps": [[a, int(s // 60)] for a, s in self.top()], "week": [[DAYS[d.weekday()], int(s // 60)] for d, s in week]}

    def answer(self, app: str = "", back: int = 0) -> str:
        day, apps = "Ayer" if back else "Hoy", self.on(back)
        if app:
            want = normalize(app).replace(" ", "")
            near = {a: s for a, s in apps.items() if (flat := normalize(a).replace(" ", "")) and (flat == want or min(len(flat), len(want)) > 2 and (want in flat or flat in want))}
            if not near:
                return f"{day} no te vi usar {app}."
            name = max(near, key=lambda a: near[a])
            return f"{day} {'estuviste' if back else 'llevas'} {spoken(near[name])} en {name}."
        total, top = sum(apps.values()), self.top(back, 3)
        if total < 60 or not top:
            return f"{day} casi no {'usaste' if back else 'has usado'} la PC."
        most = [f"{a}, {spoken(s)}" for a, s in top]
        return f"{day} {'estuviste' if back else 'llevas'} {spoken(total)} en la PC. Lo que más: " + "; ".join(most) + "."
