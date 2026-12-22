import ctypes
import logging
import subprocess
from ctypes import wintypes

log = logging.getLogger("sapo.brillo")

NO_WINDOW = 0x08000000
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


def ddc_get() -> int | None:
    dxva2 = ctypes.windll.dxva2
    for m in physical_monitors():
        lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        if dxva2.GetMonitorBrightness(m.handle, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) and hi.value > lo.value:
            return round((cur.value - lo.value) * 100 / (hi.value - lo.value))
    return None


def ddc_set(percent: int) -> bool:
    dxva2 = ctypes.windll.dxva2
    done = False
    for m in physical_monitors():
        lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
        if dxva2.GetMonitorBrightness(m.handle, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)) and hi.value > lo.value:
            value = lo.value + round(percent * (hi.value - lo.value) / 100)
            done = bool(dxva2.SetMonitorBrightness(m.handle, value)) or done
    return done


class Brillo:
    def get(self) -> int:
        try:
            out = powershell(GET_WMI)
            if out.isdigit():
                return int(out)
        except BrilloError:
            log.info("WMI sin brillo")
        try:
            level = ddc_get()
        except (OSError, AttributeError):
            level = None
        if level is None:
            raise BrilloError("este monitor no deja controlar el brillo desde aquí")
        return level

    def set(self, percent: int) -> None:
        percent = max(0, min(100, int(percent)))
        try:
            powershell(SET_WMI % percent)
            return
        except BrilloError:
            log.info("WMI no pudo poner brillo")
        try:
            ok = ddc_set(percent)
        except (OSError, AttributeError):
            ok = False
        if not ok:
            raise BrilloError("este monitor no deja controlar el brillo desde aquí")
