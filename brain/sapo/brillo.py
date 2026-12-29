import ctypes
import logging
import subprocess
import threading
import time
from ctypes import wintypes

log = logging.getLogger("sapo.brillo")

NO_WINDOW = 0x08000000
RECHECK = 600.0
GET_WMI = "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness"
SET_WMI = "$m = @(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods); if ($m.Count -eq 0) { exit 3 }; $m | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=1;Brightness=%d} | Out-Null"


class BrilloError(Exception):
    pass


def powershell(script: str, timeout: float = 15.0) -> str:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise BrilloError("no pude hablar con el monitor") from e
    if r.returncode != 0:
        raise BrilloError((r.stderr or "falló").strip()[:120])
    return r.stdout.strip()


class PhysicalMonitor(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("description", wintypes.WCHAR * 128)]


def physical_monitors() -> list[PhysicalMonitor]:
    user32 = ctypes.windll.user32
    dxva2 = ctypes.windll.dxva2
    found: list[PhysicalMonitor] = []
    proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def visit(hmon, _hdc, _rect, _data):
        count = wintypes.DWORD()
        if dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(count)) and count.value:
            arr = (PhysicalMonitor * count.value)()
            if dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, count, arr):
                found.extend(arr)
        return True

    user32.EnumDisplayMonitors(None, None, proc_t(visit), 0)
    return found


def release(monitors: list[PhysicalMonitor]) -> None:
    for m in monitors:
        ctypes.windll.dxva2.DestroyPhysicalMonitor(wintypes.HANDLE(m.handle))


def ddc_get() -> int | None:
    dxva2 = ctypes.windll.dxva2
    monitors = physical_monitors()
    try:
        for m in monitors:
            lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            if dxva2.GetMonitorBrightness(wintypes.HANDLE(m.handle), ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) and hi.value > lo.value:
                return round((cur.value - lo.value) * 100 / (hi.value - lo.value))
        return None
    finally:
        release(monitors)


def ddc_set(percent: int) -> bool:
    dxva2 = ctypes.windll.dxva2
    done = False
    monitors = physical_monitors()
    try:
        for m in monitors:
            lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            if dxva2.GetMonitorBrightness(wintypes.HANDLE(m.handle), ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) and hi.value > lo.value:
                value = lo.value + round(percent * (hi.value - lo.value) / 100)
                done = bool(dxva2.SetMonitorBrightness(wintypes.HANDLE(m.handle), value)) or done
        return done
    finally:
        release(monitors)


class Brillo:
    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.level: int | None = None
        self.read_at: float | None = None
        self.lock = threading.Lock()

    def note(self, level: int | None) -> None:
        self.level, self.read_at = level, self.clock()

    def glance(self) -> int | None:
        if self.read_at is None or self.clock() - self.read_at > RECHECK:
            try:
                self.get()
            except BrilloError:
                self.note(None)
        return self.level

    def get(self) -> int:
        with self.lock:
            try:
                level = ddc_get()
            except (OSError, AttributeError):
                level = None
            if level is None:
                try:
                    out = powershell(GET_WMI)
                    level = int(out) if out.isdigit() else None
                except BrilloError:
                    log.info("WMI sin brillo")
            if level is None:
                raise BrilloError("este monitor no deja controlar el brillo desde aquí")
            self.note(level)
            return level

    def set(self, percent: int) -> None:
        percent = max(0, min(100, int(percent)))
        with self.lock:
            try:
                ok = ddc_set(percent)
            except (OSError, AttributeError):
                ok = False
            if not ok:
                try:
                    powershell(SET_WMI % percent)
                except BrilloError as e:
                    raise BrilloError("este monitor no deja controlar el brillo desde aquí") from e
            self.note(percent)
