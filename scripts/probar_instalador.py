import ctypes
import json
import os
import subprocess
import sys
import time
import winreg
from ctypes import wintypes
from pathlib import Path

from PIL import ImageGrab

SETUP = Path(sys.argv[1]).resolve()
SHOTS = Path(sys.argv[2]).resolve()
APP = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Sapo"
HOME = Path(os.environ["APPDATA"]) / "Sapo"
QUIET = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
user32 = ctypes.windll.user32
user32.GetWindowLongW.restype = wintypes.LONG
bad = []


def check(ok, what):
    print("BIEN" if ok else "MAL ", what, flush=True)
    if not ok:
        bad.append(what)


def shot(name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    try:
        ImageGrab.grab().save(SHOTS / f"{name}.png")
    except OSError as e:
        print("sin captura:", e)


def alive(name):
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace").stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"')}


def windows(pids):
    seen = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd):
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            style = user32.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
            seen.append((hwnd, (r.left, r.top, r.right, r.bottom), style))
        return True

    user32.EnumWindows(each, 0)
    return seen


def wait(test, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return True
        time.sleep(0.25)
    return False


def autostart():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
            return winreg.QueryValueEx(k, "Sapo")[0]
    except OSError:
        return ""


def main():
    if HOME.exists() or APP.exists():
        sys.exit("Aquí ya hay un Sapo: esta prueba lo borraría. Solo corre en una máquina limpia.")
    wizard = subprocess.Popen([str(SETUP)])
    time.sleep(6)
    shot("1-instalador")
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(wizard.pid)], capture_output=True)

    code = subprocess.run([str(SETUP), *QUIET], timeout=600).returncode
    check(code == 0 and (APP / "Sapo.exe").is_file(), f"instala (código {code})")
    check("Sapo.exe" in autostart(), "arranca con Windows")

    sapo = subprocess.Popen([str(APP / "Sapo.exe")], cwd=APP)
    stray = set()
    end = time.time() + 12
    while time.time() < end:
        for hwnd, r, style in windows({sapo.pid}):
            if style & 0x40000 or not style & 0x80:
                stray.add((r, hex(style)))
        time.sleep(0.004)
    check(sapo.poll() is None, "el Sapo sigue abierto")
    check(not stray, f"sin ventana de más al arrancar {sorted(stray)}")
    check(wait(lambda: alive("sapo-brain.exe"), 40), "el cerebro arranca")
    check(wait(lambda: windows(alive("SapoPreferencias.exe")), 60), "la guía se abre sola")
    time.sleep(6)
    shot("2-guia")
    wide, tall = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    guide = max((r for _, r, _ in windows(alive("SapoPreferencias.exe"))), key=lambda r: (r[2] - r[0]) * (r[3] - r[1]), default=(-1, 0, 0, 0))
    check(guide[0] >= 0 and guide[1] >= 0 and guide[2] <= wide and guide[3] <= tall, f"la guía cabe en la pantalla {guide}")
    tour = json.loads((HOME / "config.json").read_text("utf-8")).get("startup", {}).get("tour", "pendiente")
    check(tour != "listo", f"la guía queda pendiente ({tour})")

    code = subprocess.run([str(SETUP), *QUIET, "/UPDATE=1"], timeout=600).returncode
    check(code == 0 and wait(lambda: alive("Sapo.exe") - {sapo.pid}, 30), "al actualizar se vuelve a abrir solo")
    check((HOME / "config.json").is_file(), "al actualizar conserva la configuración")

    subprocess.run([str(APP / "unins000.exe"), *QUIET], timeout=300)
    check(wait(lambda: not (APP / "Sapo.exe").exists() and not alive("Sapo.exe"), 60), "desinstala")
    check(not autostart(), "quita el arranque con Windows")
    if bad:
        sys.exit(f"{len(bad)} fallas")


if __name__ == "__main__":
    main()
