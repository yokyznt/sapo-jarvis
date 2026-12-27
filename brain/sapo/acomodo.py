from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from .attention import Foreground, blocked
from .config import home_dir
from .pc import norm
from .vault import load_sealed, save_sealed

log = logging.getLogger("sapo.acomodo")

LIMIT = 12
WAIT = 25.0
SETTLE = 2.0
OWN = {"sapo", "sapo-brain", "sapo-voice", "sapo-prefs", "seelen-ui", "textinputhost", "dwm", "applicationframehost", "systemsettings"}
KEEP = 0x0004 | 0x0010 | 0x4000

Rect = tuple[int, int, int, int]


def stem(process: str) -> str:
    return Path(process).stem.lower()


def ours(process: str) -> bool:
    return stem(process) in OWN or stem(process).startswith("godot")


def fit(rect: Rect, areas: list[Rect]) -> Rect:
    x, y, w, h = rect
    if not areas or any(x < ax + aw - 60 and x + w > ax + 60 and y < ay + ah - 40 and y + h > ay for ax, ay, aw, ah in areas):
        return rect
    ax, ay, aw, ah = areas[0]
    w, h = min(w, aw), min(h, ah)
    return ax + (aw - w) // 2, ay + (ah - h) // 2, w, h


class Stage:
    def __init__(self) -> None:
        from ctypes import wintypes

        self.user32 = ctypes.WinDLL("user32")
        self.user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
        self.user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
        self.user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        for name in ("IsZoomed", "IsIconic", "IsHungAppWindow"):
            getattr(self.user32, name).argtypes = [wintypes.HWND]

    def state(self, hwnd: int) -> str:
        return "min" if self.user32.IsIconic(hwnd) else "max" if self.user32.IsZoomed(hwnd) else "normal"

    def rect(self, hwnd: int) -> Rect:
        from ctypes import wintypes

        r = wintypes.RECT()
        self.user32.GetWindowRect(hwnd, ctypes.byref(r))
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def exe(self, hwnd: int) -> str:
        import psutil

        pid = ctypes.c_ulong()
        self.user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        try:
            return psutil.Process(pid.value).exe()
        except (psutil.Error, OSError):
            return ""

    def place(self, hwnd: int, rect: Rect, state: str) -> bool:
        if self.user32.IsHungAppWindow(hwnd):
            return False
        if state == "min":
            return bool(self.user32.ShowWindowAsync(hwnd, 7))
        now = self.state(hwnd)
        if now == state and (state == "max" and self.same_screen(hwnd, rect) or self.rect(hwnd) == rect):
            return True
        if now != "normal":
            self.user32.ShowWindowAsync(hwnd, 9 if now == "max" else 4)
        done = bool(self.user32.SetWindowPos(hwnd, None, *rect, KEEP))
        if state == "max":
            self.user32.ShowWindowAsync(hwnd, 3)
        return done

    def same_screen(self, hwnd: int, rect: Rect) -> bool:
        x, y, w, h = self.rect(hwnd)
        return abs(x + w // 2 - rect[0] - rect[2] // 2) < 80 and abs(y + h // 2 - rect[1] - rect[3] // 2) < 80

    def launch(self, exe: str) -> None:
        os.startfile(exe, cwd=str(Path(exe).parent))


class Acomodos:
    def __init__(self, pc: Any, areas: Callable[[], list[Rect]], blacklist: Callable[[], Iterable[str]] = tuple, path: Path | None = None, stage: Any = None, sleep: Any = asyncio.sleep) -> None:
        self.pc = pc
        self.areas = areas
        self.blacklist = blacklist
        self.path = path or home_dir() / "acomodos.json"
        self.stage = stage or Stage()
        self.sleep = sleep
        self.waiting: set[asyncio.Task] = set()

    def load(self) -> dict[str, list[dict]]:
        raw = load_sealed(self.path)
        return {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, list)}

    def names(self) -> list[str]:
        return list(self.load())

    def visible(self) -> list[Any]:
        words = tuple(self.blacklist())
        return [w for w in self.pc.windows() if w.process and not ours(w.process) and not blocked(Foreground(w.process, w.title), words)]

    def key(self, name: str) -> str | None:
        saved = self.load()
        want = norm(name)
        if not want:
            return "normal" if "normal" in saved else next(iter(saved)) if len(saved) == 1 else None
        return next((k for k in saved if norm(k) == want), None) or next((k for k in saved if want in norm(k).split() or norm(k) in want.split()), None)

    def save(self, name: str) -> tuple[list[str], list[dict] | None]:
        shot = []
        for w in self.visible():
            state = self.stage.state(w.hwnd)
            if state != "min":
                shot.append({"app": w.process, "exe": self.stage.exe(w.hwnd), "rect": list(self.stage.rect(w.hwnd)), "state": state})
        if not shot:
            raise LookupError("no hay ventanas abiertas que guardar")
        saved = self.load()
        old = saved.pop(name, None)
        if len(saved) >= LIMIT:
            raise LookupError(f"ya tienes {LIMIT} acomodos; borra uno")
        save_sealed(self.path, {**saved, name: shot})
        return sorted({Path(s["app"]).stem for s in shot}, key=str.lower), old

    def put(self, name: str, shot: list[dict] | None) -> None:
        saved = self.load()
        saved.pop(name, None)
        save_sealed(self.path, {**saved, name: shot} if shot else saved)

    def arrange(self, name: str) -> tuple[int, list[dict], list[str], list[tuple[int, Rect, str]]]:
        shot, areas = self.load()[name], self.areas()
        free: dict[str, list[Any]] = {}
        for w in self.visible():
            free.setdefault(w.process.lower(), []).append(w)
        moved, missing, stuck, before = 0, [], [], []
        for item in shot:
            mine = free.get(item["app"].lower())
            if mine is None:
                missing.append(item)
            elif mine:
                w = mine.pop(0)
                old = (w.hwnd, self.stage.rect(w.hwnd), self.stage.state(w.hwnd))
                if self.stage.place(w.hwnd, fit(tuple(item["rect"]), areas), item["state"]):
                    moved += 1
                    before.append(old)
                else:
                    stuck.append(Path(item["app"]).stem)
        return moved, missing, stuck, before

    def restore(self, before: list[tuple[int, Rect, str]]) -> None:
        for hwnd, rect, state in before:
            self.stage.place(hwnd, rect, state)

    def open(self, item: dict) -> bool:
        exe = item.get("exe") or ""
        try:
            if exe and Path(exe).is_file():
                self.stage.launch(exe)
            else:
                self.pc.open_app(Path(item["app"]).stem)
            return True
        except (LookupError, OSError) as e:
            log.info("no abrió una app del acomodo (%s)", type(e).__name__)
            return False

    def later(self, items: list[dict]) -> None:
        task = asyncio.create_task(self.settle(items))
        self.waiting.add(task)
        task.add_done_callback(self.waiting.discard)

    async def settle(self, items: list[dict]) -> None:
        left, areas, spent = list(items), await asyncio.to_thread(self.areas), 0.0
        while left and spent < WAIT:
            await self.sleep(1.0)
            spent += 1.0
            now = await asyncio.to_thread(self.visible)
            for item in list(left):
                w = next((w for w in now if w.process.lower() == item["app"].lower()), None)
                if w is not None:
                    left.remove(item)
                    await self.sleep(SETTLE)
                    await asyncio.to_thread(self.stage.place, w.hwnd, fit(tuple(item["rect"]), areas), item["state"])


NAME = r"(?P<name>[a-z0-9][a-z0-9 ]{0,28})"
LAYOUT = r"(?:acomodo|acomodado|a comodo)"
SAVE = re.compile(
    rf"(?:guarda|guardame|memoriza|recuerda|graba)(?: como)? (?:este|mi|el) {LAYOUT}(?: de (?:mis |las )?ventanas)?(?: (?:como|para|de|del|con el nombre(?: de)?|llamado|se llama) (?:la |el |mi )?{NAME})?"
    rf"|(?:guarda|guardame|memoriza|recuerda|graba)(?: como (?:estan|tengo))? (?:mis|las|estas) ventanas(?: (?:como|para|con el nombre(?: de)?) (?:la |el |mi )?{NAME.replace('name', 'name2')})?"
)
USE = re.compile(
    rf"(?:pon|ponme|usa|carga|abre|abreme|regresa|regresame|activa|restaura|dame)(?: a)? (?:mi|el) {LAYOUT}(?: de (?:mis |las )?ventanas)?(?: (?:de|del|para) (?:la |el |mi )?{NAME})?"
    rf"|(?:acomoda|acomodame|ordena|ordename) (?:mis|las) ventanas(?: (?:como|para|de) (?:la |el |mi )?{NAME.replace('name', 'name2')})?"
)
DROP = re.compile(rf"(?:borra|elimina|quita|olvida)(?:me)? (?:el|mi) {LAYOUT}(?: (?:de|del|para) (?:la |el |mi )?{NAME})?")
LIST = re.compile(rf"(?:que|cuales|cuantos) {LAYOUT}s (?:tengo|hay|guarde)(?: guardados)?|(?:cuales son|dime|ensename) mis {LAYOUT}s")


def wants(t: str) -> tuple[str, dict[str, Any]] | None:
    for rx, do in ((SAVE, "guarda"), (USE, "pon"), (DROP, "borra")):
        if m := rx.fullmatch(t):
            found = m.groupdict()
            return "quick_pc", {"kind": "acomodo", "do": do, "name": (found.get("name") or found.get("name2") or "").strip()}
    return ("quick", {"kind": "acomodo", "do": "lista", "name": ""}) if LIST.fullmatch(t) else None
