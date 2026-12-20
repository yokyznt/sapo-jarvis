import ctypes
import logging
import threading
import time
from collections.abc import Callable

log = logging.getLogger("sapo.ptt")

FORBIDDEN = {"ctrl", "control", "shift", "space", "espacio"}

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


def is_forbidden(name: str) -> bool:
    parts = {p.strip() for p in normalize(name).replace("+", " ").split()}
    return bool(parts & FORBIDDEN)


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
        self.stop_flag = threading.Event()
        self.thread: threading.Thread | None = None

    def code(self) -> int | None:
        try:
            name = self.name()
        except Exception:
            return None
        if is_forbidden(name):
            return None
        return key_code(name)

    def poll(self) -> bool:
        code = self.code()
        if code is None or self.read is None:
            self.down = False
            return False
        try:
            self.down = bool(self.read(code))
        except Exception as e:
            log.warning("no pude leer la tecla: %r", e)
            self.down = False
        return self.down

    def pressed(self) -> bool:
        return self.down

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
