import argparse
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import monitor_principal, pantalla_completa

u32 = ctypes.windll.user32
sh = ctypes.windll.shell32
u32.GetAsyncKeyState.restype = ctypes.c_short
u32.FindWindowW.restype = wintypes.HWND


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uCallbackMessage", wintypes.UINT),
                ("uEdge", wintypes.UINT), ("rc", wintypes.RECT), ("lParam", wintypes.LPARAM)]


def autohide():
    d = APPBARDATA()
    d.cbSize = ctypes.sizeof(d)
    sh.SHAppBarMessage.restype = ctypes.c_size_t
    return bool(sh.SHAppBarMessage(4, ctypes.byref(d)) & 1)


def top_barra():
    hw = u32.FindWindowW("Shell_TrayWnd", None)
    r = wintypes.RECT()
    u32.GetWindowRect(hw, ctypes.byref(r))
    return r.top


def medir():
    l, t, r, b = monitor_principal()
    if pantalla_completa():
        return {"error": "juego"}
    if (u32.GetAsyncKeyState(1) | u32.GetAsyncKeyState(2)) & 0x8000:
        return {"error": "mouse presionado"}
    p = wintypes.POINT()
    u32.GetCursorPos(ctypes.byref(p))
    try:
        u32.SetCursorPos((l + r) // 2, b - 1)
        t0 = time.perf_counter()
        aparece = False
        while (time.perf_counter() - t0) < 2.0:
            if top_barra() < b - 4:
                aparece = True
                break
            time.sleep(0.01)
        ms = int((time.perf_counter() - t0) * 1000)
    finally:
        u32.SetCursorPos(p.x, p.y)
    return {"autohide": True, "aparece": aparece, "ms": ms}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--veces", type=int, default=1)
    a = ap.parse_args()
    if not autohide():
        print(json.dumps({"autohide": False, "aparece": True, "ms": 0, "nota": "barra siempre visible"}, ensure_ascii=False))
        return
    res = []
    for _ in range(a.veces):
        r = medir()
        if "error" in r:
            print(json.dumps(r))
            return
        res.append(r)
        time.sleep(1.5)
    if a.veces == 1:
        print(json.dumps(res[0]))
        return
    ms = [r["ms"] for r in res]
    print(json.dumps({"autohide": True, "aparece": all(r["aparece"] for r in res), "ms": round(sum(ms) / len(ms)),
                      "peor_ms": max(ms), "veces": len(ms)}))


main()
