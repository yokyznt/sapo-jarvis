import ctypes
import time
from pathlib import Path
from ctypes import wintypes

WM_GETMINMAXINFO = 0x0024
WM_NCDESTROY = 0x0082
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_EX_APPWINDOW = 0x00040000
SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
MOVE_FLAGS = 0x0004 | 0x0010 | 0x0200 | 0x4000
EDGES = ("caption", "left", "right", "top", "topleft", "topright", "bottom", "bottomleft", "bottomright")
MIN_SIZE = (820, 560)

LRESULT = ctypes.c_ssize_t
SUBCLASSPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t)


class MINMAXINFO(ctypes.Structure):
    _fields_ = [
        ("ptReserved", wintypes.POINT),
        ("ptMaxSize", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("ptMinTrackSize", wintypes.POINT),
        ("ptMaxTrackSize", wintypes.POINT),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def _libs():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.IsZoomed.argtypes = [wintypes.HWND]
    comctl32 = ctypes.WinDLL("comctl32")
    comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t]
    comctl32.RemoveWindowSubclass.argtypes = [wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t]
    comctl32.DefSubclassProc.restype = LRESULT
    comctl32.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    dwmapi = ctypes.WinDLL("dwmapi")
    return user32, comctl32, dwmapi


USER32, COMCTL32, DWMAPI = _libs()


def fit_to_work_area(info: MINMAXINFO, monitor: wintypes.RECT, work: wintypes.RECT) -> None:
    info.ptMaxPosition.x = work.left - monitor.left
    info.ptMaxPosition.y = work.top - monitor.top
    info.ptMaxSize.x = work.right - work.left
    info.ptMaxSize.y = work.bottom - work.top


def cursor() -> tuple[int, int]:
    pt = wintypes.POINT()
    USER32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def pressed() -> bool:
    return bool(USER32.GetAsyncKeyState(2 if USER32.GetSystemMetrics(23) else 1) & 0x8000)


def moved(edge: str, rect: tuple[int, int, int, int], dx: int, dy: int, least: tuple[int, int]) -> tuple[int, int, int, int]:
    left, top, right, bottom = rect
    if edge == "caption":
        return left + dx, top + dy, right + dx, bottom + dy
    if "left" in edge:
        left = min(left + dx, right - least[0])
    if "right" in edge:
        right = max(right + dx, left + least[0])
    if "top" in edge:
        top = min(top + dy, bottom - least[1])
    if "bottom" in edge:
        bottom = max(bottom + dy, top + least[1])
    return left, top, right, bottom


class Frame:
    def __init__(self, window):
        self.window = window
        self.hwnd = None
        self.moving = False
        self._proc = None

    def attach(self) -> None:
        native = getattr(self.window, "native", None)
        if native is None:
            return
        self.hwnd = int(native.Handle.ToInt64())
        from System import Action

        native.Invoke(Action(self._install))

    def _install(self) -> None:
        user32, hwnd = USER32, self.hwnd
        style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, (style | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX) & ~WS_CAPTION)
        ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | WS_EX_APPWINDOW)
        for attr, value in ((33, 2), (34, 0x00222222)):
            v = ctypes.c_int(value)
            DWMAPI.DwmSetWindowAttribute(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))
        icon = Path(__file__).resolve().parent / "ui" / "icon.ico"
        if icon.exists():
            for which, size in ((1, 256), (0, 32)):
                h = user32.LoadImageW(None, str(icon), 1, size, size, 0x10)
                if h:
                    user32.SendMessageW(hwnd, 0x80, which, h)
        self._proc = SUBCLASSPROC(self._subclass)
        COMCTL32.SetWindowSubclass(hwnd, self._proc, 1, 0)
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FLAGS)

    def _subclass(self, hwnd, msg, wparam, lparam, uid, data):
        result = COMCTL32.DefSubclassProc(hwnd, msg, wparam, lparam)
        if msg == WM_GETMINMAXINFO and lparam:
            mon = USER32.MonitorFromWindow(hwnd, 2)
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if mon and USER32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                fit_to_work_area(MINMAXINFO.from_address(lparam), mi.rcMonitor, mi.rcWork)
            return 0
        if msg == WM_NCDESTROY:
            COMCTL32.RemoveWindowSubclass(hwnd, self._proc, 1)
        return result

    def pick_folder(self, start: str) -> str | None:
        from webview import FileDialog

        chosen = self.window.create_file_dialog(FileDialog.FOLDER, directory=start)
        if isinstance(chosen, (list, tuple)):
            chosen = chosen[0] if chosen else None
        return chosen or None

    def maximized(self) -> bool:
        return bool(self.hwnd and USER32.IsZoomed(self.hwnd))

    def rect(self) -> tuple[int, int, int, int]:
        r = wintypes.RECT()
        USER32.GetWindowRect(self.hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def loosen(self, x: int, y: int) -> None:
        wide = self.rect()
        self.window.restore()
        for _ in range(50):
            if not self.maximized():
                break
            time.sleep(0.01)
        left, top, right, bottom = self.rect()
        share = (x - wide[0]) / max(1, wide[2] - wide[0])
        USER32.SetWindowPos(self.hwnd, None, round(x - (right - left) * share), wide[1], 0, 0, 0x0001 | 0x0004 | 0x0010)

    def drag(self, edge: str = "caption") -> bool:
        if not self.hwnd or self.moving or edge not in EDGES or (edge != "caption" and self.maximized()):
            return False
        self.moving = True
        try:
            x, y = cursor()
            if self.maximized():
                self.loosen(x, y)
            start = last = self.rect()
            scale = (USER32.GetDpiForWindow(self.hwnd) or 96) / 96
            least = round(MIN_SIZE[0] * scale), round(MIN_SIZE[1] * scale)
            while pressed():
                cx, cy = cursor()
                now = moved(edge, start, cx - x, cy - y, least)
                if now != last:
                    last = now
                    USER32.SetWindowPos(self.hwnd, None, now[0], now[1], now[2] - now[0], now[3] - now[1], MOVE_FLAGS | (0x0001 if edge == "caption" else 0))
                time.sleep(0.006)
        finally:
            self.moving = False
        return True

    def act(self, action: str) -> bool:
        if action == "min":
            self.window.minimize()
        elif action == "max":
            if self.maximized():
                self.window.restore()
            else:
                self.window.maximize()
        elif action == "close":
            self.window.destroy()
        return self.maximized()
