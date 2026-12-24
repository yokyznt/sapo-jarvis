import ctypes
import json
import sys
import winreg
from ctypes import wintypes
from pathlib import Path

from . import mic

LOCAL_VOICES = ["ef_dora", "em_alex", "em_santa"]
STEADY_VOICES = ["Zephyr", "Leda", "Iapetus", "Achird"]
GEMINI_VOICES = ["Puck", "Zephyr", "Kore", "Charon", "Leda", "Aoede", "Fenrir", "Orus", "Callirrhoe", "Autonoe", "Achernar", "Achird", "Algenib", "Algieba", "Alnilam", "Despina", "Enceladus", "Erinome", "Gacrux", "Iapetus", "Laomedeia", "Pulcherrima", "Rasalgethi", "Sadachbia", "Sadaltager", "Schedar", "Sulafat", "Umbriel", "Vindemiatrix", "Zubenelgenubi"]


def resource_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "data"
    return Path(__file__).resolve().parents[2]


def accessories() -> list[dict]:
    root = resource_root()
    try:
        items = json.loads((root / "pc" / "accessories.json").read_text("utf-8-sig"))
    except (OSError, ValueError):
        items = []
    out = []
    for s in items:
        if not isinstance(s, dict) or "id" not in s:
            continue
        svg = root / "assets" / "accessories" / f"{s['id']}.svg"
        try:
            art = svg.read_text("utf-8")
        except OSError:
            art = ""
        out.append({"id": s["id"], "name": s.get("name", s["id"]), "svg": art})
    return out


def notch_widgets() -> list[dict]:
    try:
        items = json.loads((resource_root() / "pc" / "notch_widgets.json").read_text("utf-8-sig"))
    except (OSError, ValueError):
        return []
    out = []
    for w in items if isinstance(items, list) else []:
        if isinstance(w, dict) and isinstance(w.get("id"), str):
            out.append({"id": w["id"], "name": str(w.get("name", w["id"])), "desc": str(w.get("desc", "")), **{k: w[k] for k in ("page", "icon") if isinstance(w.get(k), str)}})
    return out


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def monitors() -> list[dict]:
    user32 = ctypes.windll.user32
    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(hmon, hdc, rect, data):
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(_MonitorInfo)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            found.append({"x": r.left, "y": r.top, "w": r.right - r.left, "h": r.bottom - r.top, "primary": bool(info.dwFlags & 1)})
        return True

    try:
        user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    except OSError:
        return []
    primary = next((m for m in found if m["primary"]), None)
    for i, m in enumerate(found):
        m["index"] = i
        where = ""
        if primary and not m["primary"]:
            dx, dy = m["x"] - primary["x"], m["y"] - primary["y"]
            if abs(dy) >= abs(dx):
                where = "arriba" if dy < 0 else "abajo"
            else:
                where = "a la izquierda" if dx < 0 else "a la derecha"
        m["label"] = f"Pantalla {i + 1} · {m['w']}×{m['h']}" + (" · principal" if m["primary"] else f" · {where}" if where else "")
    return found


def audio_devices() -> dict:
    try:
        import sounddevice as sd
        api = sd.default.hostapi
        devs = [dict(d) for d in sd.query_devices()]
        inputs = [d["name"] for d in mic.input_devices(sd)]
    except Exception:
        return {"inputs": [], "outputs": []}
    outputs = []
    for d in devs:
        if d.get("hostapi") != api:
            continue
        name = str(d.get("name", ""))
        low = name.lower()
        if not name.strip() or any(s in low for s in mic.SKIP):
            continue
        if d.get("max_output_channels", 0) > 0 and name not in outputs:
            outputs.append(name)
    return {"inputs": inputs, "outputs": outputs}


def dark_mode() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False
