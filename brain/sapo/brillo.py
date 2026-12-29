import ctypes
import logging
import subprocess
import threading
import time
from ctypes import wintypes

log = logging.getLogger("sapo.brillo")

NO_WINDOW = 0x08000000
RECHECK = 600.0
REST = 0.06
RANGES: dict[int, tuple[int, int]] = {}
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


def insist(ask, tries: int = 4) -> bool:
    for i in range(tries):
        if ask():
            return True
        if i < tries - 1:
            time.sleep(REST)
    return False


def levels(m: PhysicalMonitor, tries: int = 4) -> tuple[int, int, int] | None:
    lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
    ask = ctypes.windll.dxva2.GetMonitorBrightness
    ok = insist(lambda: ask(wintypes.HANDLE(m.handle), ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)), tries)
    return (lo.value, cur.value, hi.value) if ok and hi.value > lo.value else None


def ddc_get() -> int | None:
    monitors = physical_monitors()
    try:
        for tries in (1, 4):
            for m in monitors:
                seen = levels(m, tries)
                if seen:
                    lo, cur, hi = seen
                    return round((cur - lo) * 100 / (hi - lo))
        return None
    finally:
        release(monitors)


def put_level(m: PhysicalMonitor, value: int) -> bool:
    if not ctypes.windll.dxva2.SetMonitorBrightness(wintypes.HANDLE(m.handle), value):
        return False
    time.sleep(REST)
    seen = levels(m)
    return seen is not None and abs(seen[1] - value) <= 2


def ddc_set(percent: int) -> bool:
    done = False
    monitors = physical_monitors()
    try:
        for i, m in enumerate(monitors):
            if i not in RANGES:
                seen = levels(m, 1 if done else 4)
                if not seen:
                    continue
                RANGES[i] = (seen[0], seen[2])
            lo, hi = RANGES[i]
            value = lo + round(percent * (hi - lo) / 100)
            if insist(lambda: put_level(m, value)):
                done = True
            else:
                RANGES.pop(i, None)
        return done
    finally:
        release(monitors)


class Brillo:
    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.level: int | None = None
        self.read_at: float | None = None
        self.want: int | None = None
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
        percent = self.want = max(0, min(100, int(percent)))
        with self.lock:
            if self.want != percent:
                return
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
