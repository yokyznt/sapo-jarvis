import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

SHOWN = 30
MAX_NOTE = 2000


class NoteError(Exception):
    pass


class Apuntes:
    def __init__(self, folder: Callable[[], Path], trash: Callable[[Path], None], copy: Callable[[str], Any], now: Callable[[], datetime] = datetime.now) -> None:
        self.folder = folder
        self.trash = trash
        self.clip = copy
        self.now = now
        self.seen: dict[str, tuple[tuple[int, int], dict]] = {}

    def files(self) -> list[tuple[int, Path, int]]:
        out = []
        try:
            with os.scandir(self.folder()) as found:
                for it in found:
                    if it.name.lower().endswith(".txt") and it.is_file(follow_symlinks=False):
                        info = it.stat(follow_symlinks=False)
                        out.append((info.st_mtime_ns, Path(it.path), info.st_size))
        except OSError:
            return []
        return sorted(out, key=lambda f: f[0], reverse=True)[:SHOWN]

    def read(self) -> list[dict]:
        rows, seen = [], {}
        for stamp, path, size in self.files():
            mark, kept = (stamp, size), self.seen.get(path.name)
            if kept is None or kept[0] != mark:
                try:
                    with path.open(encoding="utf-8-sig", errors="replace") as f:
                        text = f.read(MAX_NOTE + 2).strip()
                except OSError:
                    continue
                kept = (mark, {"id": path.name, "text": text[:MAX_NOTE], "long": len(text) > MAX_NOTE, "at": stamp // 1_000_000_000})
            seen[path.name] = kept
            rows.append(kept[1])
        self.seen = seen
        return rows

    def find(self, name: str) -> Path:
        for _, path, _ in self.files():
            if path.name == name:
                return path
        raise NoteError("Esa nota ya no está")

    def text(self, body: str) -> str:
        body = body.strip()
        if not body:
            raise NoteError("La nota está vacía")
        return body + "\n"

    def add(self, body: str) -> Path:
        body = self.text(body)
        folder = self.folder()
        title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", " ".join(body.split()[:5]))[:40].strip(" .") or "nota"
        base = f"{self.now():%Y-%m-%d %H%M} {title}"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for i in range(1, 100):
                path = folder / (f"{base}.txt" if i == 1 else f"{base} {i}.txt")
                try:
                    with path.open("x", encoding="utf-8") as f:
                        f.write(body)
                    return path
                except FileExistsError:
                    continue
        except OSError as e:
            raise NoteError("No pude guardar la nota") from e
        raise NoteError("No pude guardar la nota")

    def save(self, name: str, body: str) -> None:
        body, path = self.text(body), self.find(name)
        fresh = path.with_suffix(".tmp")
        try:
            fresh.write_text(body, encoding="utf-8")
            fresh.replace(path)
        except OSError as e:
            fresh.unlink(missing_ok=True)
            raise NoteError("No pude guardar la nota") from e

    def drop(self, name: str) -> None:
        path = self.find(name)
        try:
            self.trash(path)
        except Exception as e:
            raise NoteError("No pude mandarla a la papelera") from e

    def copy(self, name: str) -> None:
        try:
            self.clip(self.find(name).read_text("utf-8-sig", "replace").strip())
        except OSError as e:
            raise NoteError("No pude copiar la nota") from e

    def open(self, name: str) -> None:
        try:
            os.startfile(self.find(name))
        except OSError as e:
            raise NoteError("No pude abrir la nota") from e
