import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
comctl32 = ctypes.WinDLL("comctl32")
dwmapi = ctypes.WinDLL("dwmapi")

LRESULT = ctypes.c_ssize_t
SUBCLASSPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_size_t, ctypes.c_size_t)
comctl32.SetWindowSubclass.argtypes = [wintypes.HWND, SUBCLASSPROC, ctypes.c_size_t, ctypes.c_size_t]
comctl32.DefSubclassProc.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
comctl32.DefSubclassProc.restype = LRESULT
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
WM_GETMINMAXINFO = 0x0024
WM_NCLBUTTONDOWN = 0x00A1
SWP_FRAME = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
HIT = {"move": 2, "l": 10, "r": 11, "t": 12, "tl": 13, "tr": 14, "b": 15, "bl": 16, "br": 17}


class MINMAXINFO(ctypes.Structure):
    _fields_ = [("reserved", wintypes.POINT), ("max_size", wintypes.POINT), ("max_pos", wintypes.POINT), ("min_track", wintypes.POINT), ("max_track", wintypes.POINT)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


def style(hwnd: int) -> tuple[int, int]:
    return user32.GetWindowLongPtrW(hwnd, GWL_STYLE) & 0xFFFFFFFF, user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF


def work_area(hwnd: int) -> tuple[wintypes.RECT, wintypes.RECT]:
    info = MONITORINFO()
    info.size = ctypes.sizeof(info)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    return info.monitor, info.work


class Frame:
    def __init__(self, window):
        self.window = window
        self.hwnd = 0
        self._proc = SUBCLASSPROC(self._wndproc)

    def attach(self) -> None:
        native = self.window.native
        self.hwnd = int(native.Handle.ToInt64())
        from System import Func, Type

        native.Invoke(Func[Type](self._setup))

    def _setup(self):
        hwnd = self.hwnd
        st, ex = style(hwnd)
        user32.SetWindowLongPtrW(hwnd, GWL_STYLE, (st & ~WS_CAPTION) | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
        corner = ctypes.c_int(2)
        dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(corner), 4)
        comctl32.SetWindowSubclass(hwnd, self._proc, 1, 0)
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAME)
        return None

    def _wndproc(self, hwnd, msg, wparam, lparam, uid, data):
        if msg == WM_GETMINMAXINFO and lparam:
            result = comctl32.DefSubclassProc(hwnd, msg, wparam, lparam)
            mon, work = work_area(hwnd)
            mmi = MINMAXINFO.from_address(lparam)
            mmi.max_pos.x = work.left - mon.left
            mmi.max_pos.y = work.top - mon.top
            mmi.max_size.x = work.right - work.left
            mmi.max_size.y = work.bottom - work.top
            return result
        return comctl32.DefSubclassProc(hwnd, msg, wparam, lparam)

    def maximized(self) -> bool:
        return bool(self.hwnd and user32.IsZoomed(self.hwnd))

    def minimize(self) -> None:
        self.window.minimize()

    def toggle(self) -> bool:
        if self.maximized():
            self.window.restore()
            return False
        self.window.maximize()
        return True

    def close(self) -> None:
        self.window.destroy()

    def grab(self, edge: str) -> bool:
        hit = HIT.get(edge)
        if not self.hwnd or hit is None or (hit != 2 and self.maximized()):
            return False
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.ReleaseCapture()
        user32.PostMessageW(self.hwnd, WM_NCLBUTTONDOWN, hit, (point.y & 0xFFFF) << 16 | (point.x & 0xFFFF))
        return True
