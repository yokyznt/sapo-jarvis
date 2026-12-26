import ctypes
import ctypes.wintypes as wt
import os
import re
import struct
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

FPS = 15
WIDE, TALL = 256, 144
HOME = Path(os.environ.get("SAPO_JUEGO", "D:/Dev/juego"))
LOGS = Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox/logs"
KEYS = {
    **{k: ord(k) for k in "WASDQERFGZXCVT"},
    "SPACE": 0x20,
    "SHIFT": 0x10,
    "CTRL": 0x11,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    **{str(i): 0x30 + i for i in range(10)},
    "LMB": 0x01,
    "RMB": 0x02,
}
NAMES = list(KEYS)
BITS = {vk: 1 << i for i, vk in enumerate(KEYS.values())}
STEP = np.dtype([("t", "<f8"), ("at", "<u8"), ("size", "<u4"), ("keys", "<u8"), ("dx", "<i4"), ("dy", "<i4"), ("wheel", "<i2"), ("x", "<f4"), ("y", "<f4")])
ENTER, ESC, F8, SHIFT, SEVEN, SLASH = 0x0D, 0x1B, 0x77, 0x10, 0x37, 0x35
LETTERS = {*range(0x41, 0x5B), 0xC0, 0xBC, 0xBE} - set(KEYS.values())
TYPING_QUIET = 10.0
WALK = 0.4
MOVES = {KEYS[k] for k in "WASD"}
PLACE = re.compile(r"Joining game '[^']*' place (\d+)")


def camera(steps: np.ndarray) -> np.ndarray:
    moved = (np.abs(np.diff(steps["x"])) > 0.001) | (np.abs(np.diff(steps["y"])) > 0.002)
    out = steps.copy()
    out["dx"][1:][moved] = 0
    out["dy"][1:][moved] = 0
    return out


class Inputs:
    def __init__(self, focused: Callable[[], bool], clock: Callable[[], float] = time.monotonic):
        self.focused, self.clock = focused, clock
        self.lock = threading.Lock()
        self.held: set[int] = set()
        self.since: dict[int, float] = {}
        self.tapped: set[int] = set()
        self.dx = self.dy = self.wheel = 0
        self.typing = self.wipe = self.stop = False
        self.typed = 0.0
        self.odd = -9.0
        self.touched = -9.0

    def write(self) -> None:
        self.typing = self.wipe = True
        self.typed = self.clock()
        self.held.clear()
        self.tapped.clear()
        self.since.clear()

    def walking(self) -> bool:
        return any(self.clock() - t > WALK for t in self.since.values())

    def key(self, vk: int, scan: int, extended: bool, down: bool) -> None:
        with self.lock:
            now = self.clock()
            self.touched = now
            if not self.focused():
                self.held.clear()
                self.since.clear()
                return
            if vk in MOVES and down:
                self.since.setdefault(vk, now)
            elif vk in MOVES:
                self.since.pop(vk, None)
            if down and vk == F8:
                self.stop = True
            elif self.typing:
                self.typed = now if down else self.typed
                if down and vk in (ENTER, ESC):
                    self.typing = False
            elif down and ((scan == SLASH and not extended) or (vk == SEVEN and SHIFT in self.held and not self.walking())):
                self.write()
            elif down and vk in LETTERS:
                if now - self.odd < 1.5 and not self.walking():
                    self.write()
                self.odd = now
            elif vk in BITS:
                self.press(vk, down)

    def press(self, vk: int, down: bool) -> None:
        if down:
            self.held.add(vk)
            self.tapped.add(vk)
        else:
            self.held.discard(vk)

    def mouse(self, flags: int, buttons: int, data: int, x: int, y: int) -> None:
        with self.lock:
            self.touched = self.clock()
            if not self.focused():
                self.held.clear()
                return
            if buttons & 5:
                self.typing = False
            for bit, vk, down in ((1, 1, True), (2, 1, False), (4, 2, True), (8, 2, False)):
                if buttons & bit:
                    self.press(vk, down)
            if buttons & 0x400:
                self.wheel += data // 120
            if not flags & 1:
                self.dx += x
                self.dy += y

    def take(self) -> tuple[int, int, int, int]:
        with self.lock:
            if self.typing and self.clock() - self.typed > TYPING_QUIET:
                self.typing = False
            if self.typing and self.walking():
                self.typing = False
                self.held.update(self.since)
            mask = 0
            for vk in self.held | self.tapped:
                mask |= BITS[vk]
            out = mask, self.dx, self.dy, self.wheel
            self.tapped.clear()
            self.dx = self.dy = self.wheel = 0
            return out

    def raw(self, data: bytes) -> None:
        kind, _, device, _ = struct.unpack_from("<IIQQ", data)
        if not device:
            return
        if kind == 0:
            flags, _, buttons, extra, _, x, y, _ = struct.unpack_from("<HHHhIiiI", data, 24)
            self.mouse(flags, buttons, extra, x, y)
        elif kind == 1:
            scan, flags, _, vk = struct.unpack_from("<HHHH", data, 24)
            self.key(vk, scan, bool(flags & 2), not flags & 1)

    def listen(self) -> None:
        threading.Thread(target=self.pump, daemon=True).start()

    def pump(self) -> None:
        user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32")
        proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class Class(ctypes.Structure):
            _fields_ = [("style", wt.UINT), ("proc", proc), ("extra", ctypes.c_int), ("more", ctypes.c_int), ("module", wt.HINSTANCE), ("icon", wt.HANDLE), ("cursor", wt.HANDLE), ("brush", wt.HANDLE), ("menu", wt.LPCWSTR), ("name", wt.LPCWSTR)]

        class Device(ctypes.Structure):
            _fields_ = [("page", wt.USHORT), ("usage", wt.USHORT), ("flags", wt.DWORD), ("target", wt.HWND)]

        user.DefWindowProcW.argtypes = (wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        user.DefWindowProcW.restype = ctypes.c_ssize_t
        user.GetRawInputData.argtypes = (wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT)
        user.CreateWindowExW.restype = wt.HWND
        user.CreateWindowExW.argtypes = (wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, *(ctypes.c_int,) * 4, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
        kernel.GetModuleHandleW.restype = wt.HMODULE
        kernel.GetModuleHandleW.argtypes = (wt.LPCWSTR,)
        buf = ctypes.create_string_buffer(256)

        def on(hwnd: int, msg: int, w: int, param: int) -> int:
            if msg == 0xFF:
                size = wt.UINT(256)
                if 0 < user.GetRawInputData(param, 0x10000003, buf, ctypes.byref(size), 24) <= 256:
                    self.raw(buf.raw)
            return user.DefWindowProcW(hwnd, msg, w, param)

        self.proc = proc(on)
        module = kernel.GetModuleHandleW(None)
        user.RegisterClassW(ctypes.byref(Class(proc=self.proc, module=module, name="SapoJuego")))
        hwnd = user.CreateWindowExW(0, "SapoJuego", None, 0, 0, 0, 0, 0, wt.HWND(-3), None, module, None)
        both = (Device * 2)(Device(1, 6, 0x100, hwnd), Device(1, 2, 0x100, hwnd))
        self.ready = bool(user.RegisterRawInputDevices(both, 2, ctypes.sizeof(Device)))
        msg = wt.MSG()
        while user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user.DispatchMessageW(ctypes.byref(msg))


class Screen:
    def __init__(self) -> None:
        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        self.dwm = ctypes.WinDLL("dwmapi")
        self.user.GetForegroundWindow.restype = wt.HWND
        self.dwm.DwmGetWindowAttribute.argtypes = (wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD)
        for fn, args in (("GetClientRect", (wt.HWND, ctypes.POINTER(wt.RECT))), ("ClientToScreen", (wt.HWND, ctypes.POINTER(wt.POINT))), ("IsWindow", (wt.HWND,)), ("GetWindowThreadProcessId", (wt.HWND, ctypes.POINTER(wt.DWORD))), ("IsWindowVisible", (wt.HWND,))):
            getattr(self.user, fn).argtypes = args

    def front(self) -> int:
        return int(self.user.GetForegroundWindow() or 0)

    def alive(self, hwnd: int) -> bool:
        return bool(self.user.IsWindow(hwnd))

    def client(self, hwnd: int) -> tuple[int, int, int, int]:
        r, p = wt.RECT(), wt.POINT(0, 0)
        self.user.GetClientRect(hwnd, ctypes.byref(r))
        self.user.ClientToScreen(hwnd, ctypes.byref(p))
        return p.x, p.y, r.right, r.bottom

    def crop(self, hwnd: int) -> tuple[int, int, int, int]:
        x, y, w, h = self.client(hwnd)
        r = wt.RECT()
        self.dwm.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
        return max(0, x - r.left), max(0, y - r.top), w, h

    def cursor(self, hwnd: int) -> tuple[float, float]:
        p = wt.POINT()
        self.user.GetCursorPos(ctypes.byref(p))
        x, y, w, h = self.client(hwnd)
        return (p.x - x) / max(1, w), (p.y - y) / max(1, h)

    def roblox(self) -> int:
        import psutil

        pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower().startswith("robloxplayer")}
        found: list[int] = []

        def each(hwnd: int, _: int) -> bool:
            pid = wt.DWORD()
            self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids and self.user.IsWindowVisible(hwnd) and self.client(hwnd)[2] > 300:
                found.append(int(hwnd))
            return True

        if pids:
            self.user.EnumWindows(ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(each), 0)
        return found[0] if found else 0


def shrink(frame: np.ndarray, crop: tuple[int, int, int, int]) -> np.ndarray:
    from PIL import Image

    x, y, w, h = crop
    part = frame[y : y + h, x : x + w, :3]
    skip = max(1, min(part.shape[1] // (WIDE * 2), part.shape[0] // (TALL * 2)))
    part = np.ascontiguousarray(part[::skip, ::skip, ::-1])
    return np.asarray(Image.fromarray(part).resize((WIDE, TALL), Image.Resampling.BILINEAR))


def place(logs: Path = LOGS) -> str:
    try:
        for log in sorted(logs.glob("*Player*.log"), key=lambda f: f.stat().st_mtime, reverse=True)[:4]:
            if found := PLACE.findall(log.read_text(encoding="utf-8", errors="ignore")):
                return found[-1]
    except OSError:
        pass
    return "0"
