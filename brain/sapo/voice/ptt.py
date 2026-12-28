import ctypes
import logging
import threading
import time
from collections.abc import Callable

log = logging.getLogger("sapo.ptt")

NAMED = {
    "alt derecho": 0xA5,
    "altgr": 0xA5,
    "ralt": 0xA5,
    "rmenu": 0xA5,
    "xbutton1": 0x05,
    "xbutton2": 0x06,
    "mouse4": 0x05,
    "mouse5": 0x06,
    "boton lateral 1": 0x05,
    "boton lateral 2": 0x06,
    "pausa": 0x13,
    "pause": 0x13,
    "bloq despl": 0x91,
    "scrolllock": 0x91,
    "insert": 0x2D,
    "home": 0x24,
    "inicio": 0x24,
    "end": 0x23,
    "fin": 0x23,
}


def normalize(name: str) -> str:
    text = " ".join(str(name).lower().replace("_", " ").split())
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n")):
        text = text.replace(a, b)
    return text


def key_code(name: str) -> int | None:
    text = normalize(name)
    if not text or "+" in text:
        return None
    if text in NAMED:
        return NAMED[text]
    if text[0] == "f" and text[1:].isdigit() and 1 <= int(text[1:]) <= 24:
        return 0x70 + int(text[1:]) - 1
    if len(text) == 1 and ("a" <= text <= "z" or "0" <= text <= "9"):
        return ord(text.upper())
    return None


MODS = {"ctrl": (0x11,), "alt": (0x12,), "shift": (0x10,), "win": (0x5B, 0x5C)}
ALIAS = {"control": "ctrl", "mayus": "shift", "mayusculas": "shift", "windows": "win", "super": "win"}
SPACE = {"space", "espacio"}
TAKEN = {
    (frozenset({"ctrl", "shift"}), 0x20),
    (frozenset({"ctrl", "alt"}), ord("C")),
    (frozenset({"ctrl", "alt"}), ord("S")),
    (frozenset({"ctrl", "alt"}), ord("Q")),
    (frozenset({"alt"}), 0x73),
}


def combo(name: str) -> tuple[frozenset[str], int] | None:
    parts = [p.strip() for p in normalize(name).split("+")]
    mods = [ALIAS.get(p, p) for p in parts[:-1]]
    if not parts[-1] or len(set(mods)) != len(mods) or any(m not in MODS for m in mods):
        return None
    code = 0x20 if parts[-1] in SPACE and mods else key_code(parts[-1])
    if code is None or (frozenset(mods), code) in TAKEN:
        return None
    typed = code == 0x20 or 0x30 <= code <= 0x5A
    if typed and (set(mods) <= {"shift"} or mods == ["ctrl"] or mods == ["win"]):
        return None
    return frozenset(mods), code


def is_forbidden(name: str) -> bool:
    return combo(name) is None


class WinKeys:
    def __init__(self, user32=None) -> None:
        self.user32 = user32 or ctypes.windll.user32

    def __call__(self, code: int) -> bool:
        return bool(self.user32.GetAsyncKeyState(code) & 0x8000)


class Ptt:
    def __init__(
        self,
        name: Callable[[], str],
        read: Callable[[int], bool] | None = None,
        interval: float = 0.03,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.name = name
        self.read = read
        self.interval = interval
        self.sleep = sleep
        self.down = False
        self.edge = False
        self.stop_flag = threading.Event()
        self.thread: threading.Thread | None = None

    def held(self) -> bool:
        try:
            wanted = combo(self.name())
        except Exception:
            wanted = None
        if wanted is None or self.read is None:
            self.edge = False
            return False
        mods, code = wanted
        if not self.read(code):
            return False
        if not mods or self.down:
            return all(any(map(self.read, MODS[m])) for m in mods)
        return all(any(map(self.read, codes)) == (m in mods) for m, codes in MODS.items())

    def poll(self) -> bool:
        was = self.down
        try:
            self.down = self.held()
        except Exception as e:
            log.warning("no pude leer la tecla: %r", e)
            self.down = False
        self.edge = self.edge or (self.down and not was)
        return self.down

    def pressed(self) -> bool:
        edge, self.edge = self.edge, False
        return self.down or edge

    def run(self) -> None:
        while not self.stop_flag.is_set():
            self.poll()
            self.sleep(self.interval)

    def start(self) -> None:
        if self.read is None:
            self.read = WinKeys()
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name="ptt", daemon=True)
            self.thread.start()

    def stop(self) -> None:
        self.stop_flag.set()
        self.down = False
