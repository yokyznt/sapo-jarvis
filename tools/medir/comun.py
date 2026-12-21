import ctypes
from ctypes import wintypes

u32 = ctypes.windll.user32
u32.GetForegroundWindow.restype = wintypes.HWND


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def monitor_principal():
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    u32.MonitorFromPoint.restype = wintypes.HMONITOR
    h = u32.MonitorFromPoint(wintypes.POINT(0, 0), 1)
    u32.GetMonitorInfoW(h, ctypes.byref(mi))
    r = mi.rcMonitor
    return r.left, r.top, r.right, r.bottom


def pantalla_completa():
    hw = u32.GetForegroundWindow()
    if not hw:
        return False
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hw, buf, 256)
    if buf.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
        return False
    q = ctypes.c_int()
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(q))
    if q.value in (3, 4):
        return True
    if u32.IsZoomed(hw):
        return False
    r = wintypes.RECT()
    u32.GetWindowRect(hw, ctypes.byref(r))
    l, t, rr, b = monitor_principal()
    return all(abs(x - y) <= 2 for x, y in ((r.left, l), (r.top, t), (r.right, rr), (r.bottom, b)))
