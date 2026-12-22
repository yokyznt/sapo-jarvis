import json
import os
import shutil
import sqlite3
import time
from pathlib import Path

VIDEOS = {".mp4", ".mkv", ".mov"}
CAPTURES = "{EDC0FE71-98D8-4F4A-B920-C8DC133CB165}"
SHELL = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"


def shell_folder(name: str) -> Path | None:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SHELL) as key:
            value = winreg.QueryValueEx(key, name)[0]
    except (ImportError, OSError):
        return None
    return Path(os.path.expandvars(value)) if isinstance(value, str) and value.strip() else None


def jsonb_text(blob: object) -> str | None:
    if not isinstance(blob, bytes) or not blob:
        return None
    kind, size = blob[0] & 15, blob[0] >> 4
    extra = {12: 1, 13: 2, 14: 4, 15: 8}.get(size, 0)
    if extra:
        size = int.from_bytes(blob[1 : 1 + extra], "big")
    raw = blob[1 + extra : 1 + extra + size]
    if kind not in (7, 8, 9, 10) or len(raw) != size:
        return None
    try:
        text = raw.decode("utf-8")
        return json.loads(f'"{text}"') if kind in (8, 9) else text
    except ValueError:
        return None


def medal_root(base: Path | None = None) -> Path | None:
    base = base or Path(os.environ.get("APPDATA", "")) / "Medal"

    def read(name: str) -> dict:
        try:
            data = json.loads((base / "store" / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    user = base / f"medal-{read('user.json').get('userId')}.db"
    if user.is_file():
        try:
            db = sqlite3.connect(f"{user.as_uri()}?mode=ro", uri=True, timeout=1)
            try:
                row = db.execute("select value from key_values where key = 'ClipFolder'").fetchone()
            finally:
                db.close()
            found = jsonb_text(row[0]) if row else None
            if found:
                return Path(found)
        except sqlite3.Error:
            pass
    recorder = read("settings.json").get("recorder")
    found = recorder.get("clipFolder") if isinstance(recorder, dict) else None
    return Path(found) if isinstance(found, str) and found else None


def default(method: str, videos: Path | None = None, medal: Path | None = None) -> Path | None:
    if method == "medal":
        root = medal_root(medal)
        return root / "Clips" if root else None
    videos = videos or shell_folder("My Video") or Path.home() / "Videos"
    if method == "gamebar":
        return shell_folder(CAPTURES) or videos / "Captures"
    return videos / "Sapo Clips"


def listing(folder: Path) -> dict[Path, int]:
    found = {}
    for root, _, names in os.walk(folder):
        for name in names:
            path = Path(root) / name
            if path.suffix.lower() in VIDEOS:
                try:
                    found[path] = path.stat().st_size
                except OSError:
                    pass
    return found


def bring(source: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / source.name
    if target.exists():
        target = folder / f"{source.stem}_{int(time.time())}{source.suffix}"
    try:
        os.link(source, target)
    except OSError:
        part = target.with_name(target.name + ".tmp")
        try:
            shutil.copy2(source, part)
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)
    return target
