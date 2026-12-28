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
SITES = {"youtube", "facebook", "instagram", "tiktok", "twitter", "x", "reddit", "gmail", "netflix", "twitch", "chatgpt", "google", "pinterest", "wikipedia", "crunchyroll", "classroom", "mercadolibre", "amazon"}
PAGES = "Solo cuento programas, no páginas: {} se suma al navegador."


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


def match(app: str, apps: dict[str, float]) -> str:
    want = normalize(app).replace(" ", "")
    near = {a: s for a, s in apps.items() if (flat := normalize(a).replace(" ", "")) and (flat == want or min(len(flat), len(want)) > 2 and (want in flat or flat in want))}
    return max(near, key=lambda a: near[a]) if near else ""


class Dia:
    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.monotonic, today: Callable[[], date] = date.today) -> None:
        self.path = path or home_dir() / "dia.json"
        self.clock = clock
        self.today = today
        raw = load_sealed(self.path)
        self.days = parse(raw.get("days"))
        self.caps = parse(raw.get("caps"))
        self.app = ""
        self.at = clock()
        self.saved = self.at
        self.dirty = False
        self.trim()

    def trim(self) -> None:
        first = (self.today() - timedelta(days=KEEP - 1)).isoformat()
        self.days = {d: apps for d, apps in self.days.items() if d >= first}
        self.caps = {d: caps for d, caps in self.caps.items() if d == self.today().isoformat()}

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
            save_sealed(self.path, {"days": {d: {a: round(s) for a, s in apps.items() if s >= 1} for d, apps in self.days.items()}, "caps": self.caps})

    def used(self, app: str) -> tuple[str, float]:
        apps = self.on()
        if not app:
            return "la PC", sum(apps.values())
        name = match(app, apps)
        return name or app, apps.get(name, 0.0)

    def cap(self, app: str, seconds: float) -> str:
        name, now = self.used(app)
        if not now and name.lower().replace(" ", "") in SITES:
            return PAGES.format(name)
        if now >= seconds:
            return f"Hoy ya llevas {spoken(now)} en {name}."
        self.caps.setdefault(self.today().isoformat(), {})[app or "la PC"] = seconds
        self.dirty, self.saved = True, self.clock() - SAVE
        return f"Va, te aviso cuando lleves {spoken(seconds)} hoy en {name}." + (f" Vas en {spoken(now)}." if now >= 60 else "")

    def due(self) -> list[str]:
        caps, out = self.caps.get(self.today().isoformat(), {}), []
        for app, seconds in list(caps.items()):
            name, now = self.used("" if app == "la PC" else app)
            if now >= seconds:
                del caps[app]
                self.dirty = True
                out.append(f"Ya llevas {spoken(now)} en {name}")
        return out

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
            name = match(app, apps)
            if not name and app.lower().replace(" ", "") in SITES:
                return PAGES.format(app)
            return f"{day} {'estuviste' if back else 'llevas'} {spoken(apps[name])} en {name}." if name else f"{day} no te vi usar {app}."
        total, top = sum(apps.values()), self.top(back, 3)
        if total < 60 or not top:
            return f"{day} casi no {'usaste' if back else 'has usado'} la PC."
        most = [f"{a}, {spoken(s)}" for a, s in top]
        return f"{day} {'estuviste' if back else 'llevas'} {spoken(total)} en la PC. Lo que más: " + "; ".join(most) + "."
