from __future__ import annotations

import ctypes
import os
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from .energia import commit, leaker, shortage

GB = 2**30
QUIET = {"system idle process", "system", "registry", "memory compression", "memcompression", ""}
SHELL = {"explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe", "sihost.exe", "sapo.exe"}
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"


def busy(pause: float = 0.7) -> tuple[float, list[tuple[str, float]]]:
    import psutil

    cores = psutil.cpu_count() or 1
    procs = []
    psutil.cpu_percent()
    for p in psutil.process_iter(["name"]):
        try:
            p.cpu_percent()
            procs.append(p)
        except psutil.Error:
            continue
    time.sleep(pause)
    total, out = psutil.cpu_percent(), {}
    for p in procs:
        name = p.info["name"] or ""
        if name.lower() in QUIET:
            continue
        try:
            key = name.removesuffix(".exe")
            out[key] = out.get(key, 0.0) + p.cpu_percent() / cores
        except psutil.Error:
            continue
    return total, sorted(out.items(), key=lambda i: -i[1])[:3]


def hung() -> list[tuple[int, str]]:
    from ctypes import wintypes

    import psutil

    user32 = ctypes.WinDLL("user32")
    user32.IsHungAppWindow.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    real = getattr(user32, "HungWindowFromGhostWindow", None)
    if real is not None:
        real.argtypes, real.restype = [wintypes.HWND], wintypes.HWND
    found: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        target = (real(hwnd) if real is not None else None) or hwnd
        if user32.IsHungAppWindow(target):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(wintypes.HWND(target), ctypes.byref(pid))
            try:
                name = psutil.Process(pid.value).name()
            except psutil.Error:
                return True
            if name.lower() not in SHELL and pid.value != os.getpid():
                found[pid.value] = name.removesuffix(".exe")
        return True

    user32.EnumWindows(visit, 0)
    return list(found.items())


def end(pid: int, name: str) -> bool:
    import psutil

    try:
        p = psutil.Process(pid)
        if p.name().removesuffix(".exe") != name:
            return False
        p.terminate()
        p.wait(5)
        return True
    except psutil.TimeoutExpired:
        return False
    except psutil.Error:
        return False


def uptime() -> float:
    ticks = ctypes.WinDLL("kernel32").GetTickCount64
    ticks.restype = ctypes.c_ulonglong
    return ticks() / 86_400_000


def startup() -> list[str]:
    import winreg

    def values(root: Any, path: str) -> dict[str, Any]:
        out = {}
        try:
            with winreg.OpenKey(root, path) as key:
                for i in range(winreg.QueryInfoKey(key)[1]):
                    name, value, _ = winreg.EnumValue(key, i)
                    out[name] = value
        except OSError:
            pass
        return out

    def on(state: Any) -> bool:
        return not (isinstance(state, bytes) and state and state[0] & 1)

    names = []
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        state = values(root, APPROVED + r"\Run")
        names += [n for n in values(root, RUN) if on(state.get(n))]
    state = values(winreg.HKEY_CURRENT_USER, APPROVED + r"\StartupFolder")
    folder = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    if folder.is_dir():
        names += [f.stem for f in folder.iterdir() if f.suffix.lower() != ".ini" and on(state.get(f.name))]
    return sorted({n.removeprefix("electron.app.") for n in names}, key=str.lower)


def scan(top: str, path: str) -> tuple[str, int, list[str]]:
    size, below = 0, []
    try:
        with os.scandir(path) as entries:
            for e in entries:
                try:
                    if e.is_symlink() or e.is_junction():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        below.append(e.path)
                    else:
                        size += e.stat(follow_symlinks=False).st_size
                except OSError:
                    continue
    except OSError:
        pass
    return top, size, below


def heavy(root: Path, seconds: float = 300.0, clock: Any = time.monotonic) -> tuple[list[tuple[str, int]], bool]:
    until, sizes = clock() + seconds, {}
    try:
        tops = list(os.scandir(root))
    except OSError:
        return [], True
    with ThreadPoolExecutor(8) as pool:
        jobs = set()
        for e in tops:
            try:
                if e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    jobs.add(pool.submit(scan, e.name, e.path))
                else:
                    sizes[e.name] = e.stat(follow_symlinks=False).st_size
            except OSError:
                continue
        while jobs and clock() <= until:
            done, jobs = wait(jobs, 0.5, FIRST_COMPLETED)
            for job in done:
                top, size, below = job.result()
                sizes[top] = sizes.get(top, 0) + size
                jobs |= {pool.submit(scan, top, path) for path in below}
        whole = not jobs
        pool.shutdown(cancel_futures=True)
    return sorted(((n, s) for n, s in sizes.items() if s), key=lambda i: -i[1])[:4], whole


class Health:
    def look(self) -> dict[str, Any]:
        import psutil

        with ThreadPoolExecutor(2) as pool:
            leak, stuck = pool.submit(leaker), pool.submit(hung)
            cpu, top = busy()
            return {"commit": commit(), "leaker": leak.result(), "cpu": cpu, "top": top, "ram": psutil.virtual_memory().percent, "hung": stuck.result(), "days": uptime()}

    hung = staticmethod(hung)
    end = staticmethod(end)
    startup = staticmethod(startup)
    heavy = staticmethod(heavy)


def verdict(seen: dict[str, Any], disks: list[tuple[str, int, int]], hog: str) -> str:
    out = []
    now, leak = seen["commit"], seen["leaker"]
    if seen["hung"]:
        names = " y ".join(n for _, n in seen["hung"][:2])
        out.append(f"{names} no responde; dime «cierra lo que no responde»")
    if now and shortage(*now, False):
        out.append("a Windows se le acaba la memoria" + (f" y {leak[0]} no la suelta: reinícialo o reinicia la PC" if leak else ""))
    elif leak:
        out.append(f"{leak[0]} lleva {leak[1] // 1000} mil recursos abiertos y no los suelta: reinícialo")
    if seen["ram"] >= 88:
        out.append(f"la RAM va al {seen['ram']:.0f}%" + (f" y lo que más usa es {hog}" if hog else ""))
    name, load = seen["top"][0] if seen["top"] else ("", 0.0)
    if seen["cpu"] >= 80 or load >= 35:
        out.append(f"el procesador va al {seen['cpu']:.0f}%" + (f" y {name} se lleva {load:.0f}" if load >= 5 else ""))
    low = [f"{d} con {free / GB:.0f} gigas libres" for d, free, total in disks if total > 20 * GB and free < max(8 * GB, total * 0.04)]
    if low:
        out.append("casi no hay espacio en " + " y ".join(low))
    if seen["days"] >= 5:
        out.append(f"llevas {seen['days']:.0f} días sin reiniciarla")
    if not out:
        return f"No le veo nada raro: procesador al {seen['cpu']:.0f}% y RAM al {seen['ram']:.0f}%. Si algo va lento, es ese programa o el internet."
    text = "; ".join(out[:3])
    return text[0].upper() + text[1:] + "."
