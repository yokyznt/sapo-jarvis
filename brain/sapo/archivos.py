import os
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .files import sensitive
from .pc import norm

STOP = {"de", "del", "la", "el", "los", "las", "mi", "mis", "un", "una", "y", "en"}
SKIP_DIRS = {"node_modules", ".git", "__pycache__", "$recycle.bin", "system volume information", "appdata"}
DISCOS = {"d", "disco d", "unidad d", "el disco d"}
KEYS = ("desktop", "documents", "downloads", "pictures", "videos")


class ArchivoError(Exception):
    pass


def tokens(text: str) -> list[str]:
    words = norm(text).split()
    return [w for w in words if w not in STOP] or words


class Archivos:
    def __init__(self, folder: Callable[[str], Path], known: dict[str, str], extra: list[Path] | None = None, max_seconds: float = 4.0, max_visited: int = 60000):
        self.folder = folder
        self.known = known
        self.extra = [Path("D:/")] if extra is None and Path("D:/").exists() else list(extra or [])
        self.max_seconds = max_seconds
        self.max_visited = max_visited
        self.ultimo: dict[str, Any] | None = None

    def roots(self) -> list[Path]:
        return [self.folder(k) for k in KEYS] + self.extra

    def inside(self, path: Path) -> bool:
        p = path.resolve()
        return any(p == r.resolve() or r.resolve() in p.parents for r in self.roots())

    def is_root(self, path: Path) -> bool:
        p = path.resolve()
        return p.parent == p or any(p == r.resolve() for r in self.roots()) or p == self.folder("home").resolve()

    def known_folder(self, name: str) -> Path | None:
        key = norm(name)
        if key in DISCOS:
            return self.extra[0] if self.extra else None
        k = self.known.get(key)
        if k in KEYS:
            return self.folder(k)
        return None

    def walk(self, bases: list[Path], want_dirs: bool = False):
        start = time.monotonic()
        seen = 0
        for base in bases:
            for dirpath, dirs, files in os.walk(base):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
                names = (dirs if want_dirs else []) + (files if not want_dirs else [])
                for n in names:
                    seen += 1
                    yield Path(dirpath) / n
                if seen > self.max_visited or time.monotonic() - start > self.max_seconds:
                    return

    def find(self, query: str, bases: list[Path] | None = None, limit: int = 8, want_dirs: bool | None = None) -> list[Path]:
        words = tokens(query)
        if not words:
            return []
        bases = bases or self.roots()
        hits: list[tuple[tuple[int, int, float], Path]] = []
        for dirs in ([True, False] if want_dirs is None else [want_dirs]):
            for p in self.walk(bases, dirs):
                n = norm(p.stem if not dirs else p.name)
                if all(w in n for w in words) and not sensitive(p):
                    try:
                        m = -p.stat().st_mtime
                    except OSError:
                        continue
                    hits.append(((0 if n == " ".join(words) else 1, len(n), m), p))
        hits.sort(key=lambda h: h[0])
        out: list[Path] = []
        for _, p in hits:
            if p not in out:
                out.append(p)
        return out[:limit]

    def origen(self, name: str) -> Path:
        name = (name or "").strip()
        if not name:
            raise ArchivoError("falta decir qué archivo")
        p = Path(name).expanduser()
        if p.is_absolute():
            if not p.exists():
                raise ArchivoError(f"no encontré {name}")
            if not self.inside(p):
                raise ArchivoError("solo toco archivos de tus carpetas (Escritorio, Documentos, Descargas, Imágenes, Videos y D:)")
            return p
        for k in KEYS:
            c = self.folder(k) / name
            if c.exists():
                return c
        found = self.find(name, limit=1)
        if found:
            return found[0]
        direct = self.known_folder(name)
        if direct is not None:
            return direct
        raise ArchivoError(f"no encontré «{name}» en tus carpetas")

    def destino(self, name: str) -> Path:
        name = (name or "").strip()
        if not name:
            raise ArchivoError("falta decir a qué carpeta")
        known = self.known_folder(name)
        if known is not None:
            return known
        p = Path(name).expanduser()
        if p.is_absolute():
            if not (p.is_dir() and self.inside(p)):
                raise ArchivoError(f"no existe la carpeta {name} entre tus carpetas")
            return p
        found = self.find(name, limit=1, want_dirs=True)
        if not found:
            raise ArchivoError(f"no encontré la carpeta «{name}»")
        return found[0]

    def check_source(self, src: Path) -> None:
        if not self.inside(src) or self.is_root(src):
            raise ArchivoError("esa ruta no la toco")
        if sensitive(src):
            raise ArchivoError("ese archivo parece privado, no lo toco")

    def buscar(self, query: str, carpeta: str = "") -> list[Path]:
        bases = None
        if carpeta:
            base = self.known_folder(carpeta)
            if base is None:
                raise ArchivoError(f"no conozco la carpeta «{carpeta}»")
            bases = [base]
        return self.find(query, bases, limit=5)

    def copiar(self, origen: str, destino: str) -> tuple[Path, Path]:
        src = self.origen(origen)
        self.check_source(src)
        folder = self.destino(destino)
        dst = folder / src.name
        if dst.exists():
            raise ArchivoError(f"ya hay algo llamado {src.name} en {folder.name}")
        if src.is_dir():
            if folder.resolve() == src.resolve() or src.resolve() in folder.resolve().parents:
                raise ArchivoError("no puedo copiar una carpeta dentro de sí misma")
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
        return src, dst

    def plan_mover(self, origen: str, destino: str) -> tuple[Path, Path]:
        src = self.origen(origen)
        self.check_source(src)
        folder = self.destino(destino)
        dst = folder / src.name
        if dst.exists():
            raise ArchivoError(f"ya hay algo llamado {src.name} en {folder.name}")
        if src.is_dir() and (folder.resolve() == src.resolve() or src.resolve() in folder.resolve().parents):
            raise ArchivoError("no puedo mover una carpeta dentro de sí misma")
        return src, dst

    def mover(self, src: Path, dst: Path) -> None:
        if dst.exists():
            raise ArchivoError(f"ya hay algo llamado {dst.name} en {dst.parent.name}")
        shutil.move(str(src), str(dst))
        self.ultimo = {"op": "mover", "de": src, "a": dst}

    def plan_renombrar(self, ruta: str, nuevo: str) -> tuple[Path, Path]:
        src = self.origen(ruta)
        self.check_source(src)
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(nuevo or "")).strip().strip(".")
        if not name:
            raise ArchivoError("falta el nombre nuevo")
        if src.is_file() and not Path(name).suffix and src.suffix:
            name += src.suffix
        dst = src.with_name(name)
        if dst.exists() and dst.resolve() != src.resolve():
            raise ArchivoError(f"ya hay algo llamado {name}")
        return src, dst

    def renombrar(self, src: Path, dst: Path) -> None:
        if dst.exists() and dst.resolve() != src.resolve():
            raise ArchivoError(f"ya hay algo llamado {dst.name}")
        src.rename(dst)
        self.ultimo = {"op": "renombrar", "de": src, "a": dst}

    def deshacer(self) -> str:
        u = self.ultimo
        if not u:
            raise ArchivoError("no tengo nada que deshacer")
        src, dst = u["de"], u["a"]
        if not dst.exists():
            self.ultimo = None
            raise ArchivoError(f"{dst.name} ya no está donde lo dejé")
        if src.exists():
            raise ArchivoError(f"ya hay algo en {src}, no lo piso")
        src.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(dst), str(src))
        self.ultimo = None
        return f"{'moví de regreso' if u['op'] == 'mover' else 'le devolví su nombre a'} {src.name}"
