import os
import shlex
import shutil
import sys
import winreg
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Sapo"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
ALLOWED = b"\x02" + bytes(11)


def switch(key: str) -> str:
    return APPROVED if key == RUN_KEY else f"{key}Approved"


def blocked(key: str = RUN_KEY, name: str = NAME) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, switch(key)) as k:
            value, _ = winreg.QueryValueEx(k, name)
            return bool(value) and bool(value[0] & 1)
    except OSError:
        return False


def get(key: str = RUN_KEY, name: str = NAME) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            value, _ = winreg.QueryValueEx(k, name)
            return str(value)
    except OSError:
        return None


def set(command: str, key: str = RUN_KEY, name: str = NAME) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, command)
    if blocked(key, name):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, switch(key), 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_BINARY, ALLOWED)


def remove(key: str = RUN_KEY, name: str = NAME) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
    except FileNotFoundError:
        pass


def program(command: str) -> Path | None:
    command = command.strip()
    if not command:
        return None
    try:
        parts = shlex.split(command, posix=False)
    except ValueError:
        return None
    return Path(parts[0].strip('"')) if parts else None


def resolve(exe: Path) -> Path | None:
    if exe.is_file():
        return exe
    if not exe.is_absolute() and len(exe.parts) == 1:
        found = shutil.which(str(exe))
        return Path(found) if found else None
    return None


def command_ok(command: str) -> bool:
    exe = program(command)
    if exe is None or resolve(exe) is None:
        return False
    if exe.name.lower() in ("wscript.exe", "wscript"):
        try:
            parts = shlex.split(command.strip(), posix=False)
        except ValueError:
            return False
        return len(parts) > 1 and Path(parts[-1].strip('"')).is_file()
    return True


def launcher_script() -> Path | None:
    roaming = os.environ.get("APPDATA")
    if not roaming:
        return None
    vbs = Path(roaming) / "Sapo" / "iniciar.vbs"
    return vbs if vbs.is_file() else None


def find_sapo_exe() -> Path | None:
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
    candidates = []
    if base:
        candidates += [base / "Sapo.exe", base.parent / "Sapo.exe", base.parent / "Sapo" / "Sapo.exe"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "Programs" / "Sapo" / "Sapo.exe")
    return next((c for c in candidates if c.is_file()), None)


def default_command() -> str:
    exe = find_sapo_exe()
    if exe:
        return f'"{exe}"'
    vbs = launcher_script()
    return f'wscript.exe "{vbs}"' if vbs else ""


def found() -> bool:
    return find_sapo_exe() is not None or launcher_script() is not None
