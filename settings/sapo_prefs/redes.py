import os
import sys

SITES = {
    "discord": ("discord", "https://discord.com/app"),
    "instagram": ("", "https://www.instagram.com/"),
    "telegram": ("tg", "https://web.telegram.org/"),
    "messenger": ("", "https://www.facebook.com/messages/"),
    "x": ("", "https://x.com/"),
}


def installed(scheme: str) -> bool:
    if sys.platform != "win32" or not scheme:
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme + r"\shell\open\command"))
        return True
    except OSError:
        return False


def enter(name: str) -> None:
    scheme, url = SITES[name]
    os.startfile(f"{scheme}://" if installed(scheme) else url)
