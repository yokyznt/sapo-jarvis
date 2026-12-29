import csv
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from . import escribe
from .clips import find_ffmpeg
from .files import PRIVATE_KEY, decode_text, looks_text, sensitive
from .mano import plain

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FRESH = 900.0
MAX_FILES = 30
MAX_READ = 32 * 1024 * 1024
MAX_CHARS = 1_500_000
MAX_PAGES = 400
MAX_ENTRY = 60 * 1024 * 1024
MAX_UNPACKED = 8 * 1024**3
MAX_CLOUD = 14 * 1024 * 1024
MAX_WHATSAPP = 200 * 1024 * 1024
SHOWN = 12000
PIECE = 1500

EXTS = {
    "image": "png jpg jpeg jfif gif webp bmp tif tiff avif heic heif ico jp2 psd tga qoi dds pcx ppm icns",
    "video": "mp4 mkv mov avi webm wmv flv m4v mpg mpeg 3gp ts mts m2ts vob ogv",
    "audio": "mp3 wav ogg opus m4a flac aac wma aiff aif amr mka oga",
    "pdf": "pdf",
    "word": "docx doc docm odt rtf dotx",
    "sheet": "xlsx xls xlsm ods xlsb",
    "slides": "pptx ppt pptm odp ppsx",
    "table": "csv tsv",
    "json": "json",
    "web": "html htm",
    "archive": "zip 7z rar tar gz tgz bz2 xz cbz jar apk",
    "book": "epub",
    "text": "txt md markdown rst log srt vtt tex ini cfg toml yaml yml xml",
}
KIND = {ext: kind for kind, exts in EXTS.items() for ext in exts.split()}
FORMATS = {
    "image": ("png", "jpg", "webp", "pdf", "avif", "gif", "bmp", "tiff", "ico"),
    "video": ("mp4", "gif", "mp3", "webm", "mov", "mkv", "avi", "wav", "m4a"),
    "audio": ("mp3", "wav", "m4a", "ogg", "flac", "opus", "aac"),
    "pdf": ("docx", "txt", "png", "jpg"),
    "word": ("pdf", "docx", "txt", "html", "odt", "rtf"),
    "sheet": ("pdf", "xlsx", "csv", "ods"),
    "slides": ("pdf", "txt", "pptx", "odp"),
    "table": ("xlsx", "json", "pdf"),
    "json": ("csv", "txt"),
    "web": ("pdf", "docx", "txt"),
    "archive": ("carpeta", "zip"),
    "book": ("txt",),
    "text": ("pdf", "docx", "txt", "html"),
}
OFFICE = {"word": "WINWORD.EXE", "sheet": "EXCEL.EXE", "slides": "POWERPNT.EXE"}
LABELS = {
    "image": "imagen", "video": "video", "audio": "audio", "pdf": "PDF", "word": "documento", "sheet": "hoja de cálculo", "slides": "presentación",
    "table": "tabla", "json": "datos", "web": "página web", "archive": "comprimido", "book": "libro", "text": "texto", "folder": "carpeta", "other": "archivo",
}
SPOKEN = {"jpeg": "jpg", "word": "docx", "excel": "xlsx", "powerpoint": "pptx", "texto": "txt", "comprimido": "zip", "folder": "carpeta", "tif": "tiff", "htm": "html", "icono": "ico", "tabla": "csv"}
CODECS = {
    "mp4": "-c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -vf scale=trunc(iw/2)*2:trunc(ih/2)*2 -c:a aac -b:a 160k -movflags +faststart",
    "mov": "-c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -vf scale=trunc(iw/2)*2:trunc(ih/2)*2 -c:a aac -b:a 160k",
    "mkv": "-c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -vf scale=trunc(iw/2)*2:trunc(ih/2)*2 -c:a aac -b:a 160k",
    "avi": "-c:v mpeg4 -q:v 4 -c:a libmp3lame -q:a 3",
    "webm": "-c:v libvpx-vp9 -deadline realtime -cpu-used 6 -row-mt 1 -crf 33 -b:v 0 -c:a libopus -b:a 128k",
    "gif": "-t 30 -vf fps=12,scale='min(480,iw)':-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse -an",
    "mp3": "-vn -c:a libmp3lame -q:a 2",
    "wav": "-vn -c:a pcm_s16le",
    "m4a": "-vn -c:a aac -b:a 192k",
    "aac": "-vn -c:a aac -b:a 192k",
    "ogg": "-vn -c:a libvorbis -q:a 5",
    "opus": "-vn -c:a libopus -b:a 128k",
    "flac": "-vn -c:a flac",
}
WORD_AS = {"pdf": 17, "docx": 16, "txt": 7, "html": 10, "odt": 23, "rtf": 6}
EXCEL_AS = {"xlsx": 51, "csv": 62, "ods": 60}
SLIDES_AS = {"pdf": 32, "pptx": 24, "odp": 35}
SCRIPTS = {
    "word": """
$a = New-Object -ComObject Word.Application
try {
  $a.Visible = $false; $a.DisplayAlerts = 0; $a.AutomationSecurity = 3
  $d = $a.Documents.Open($env:SAPO_IN, $false, $true, $false)
  $a.ActiveWindow.View.Type = 3
  if ($env:SAPO_AS -eq '7') { $d.SaveAs2($env:SAPO_OUT, 7, $false, '', $false, '', $false, $false, $false, $false, $false, 65001) }
  else { $d.SaveAs2($env:SAPO_OUT, [int]$env:SAPO_AS) }
  $d.Close([ref]0)
} finally { $a.Quit([ref]0) }
""",
    "sheet": """
$a = New-Object -ComObject Excel.Application
try {
  $a.Visible = $false; $a.DisplayAlerts = $false; $a.AutomationSecurity = 3
  $b = $a.Workbooks.Open($env:SAPO_IN, 0, $true)
  if ($env:SAPO_AS -eq 'pdf') { $b.ExportAsFixedFormat(0, $env:SAPO_OUT) }
  else { $b.SaveAs($env:SAPO_OUT, [int]$env:SAPO_AS) }
  $b.Close($false)
} finally { $a.Quit() }
""",
    "slides": """
$a = New-Object -ComObject PowerPoint.Application
try {
  $a.AutomationSecurity = 3
  $p = $a.Presentations.Open($env:SAPO_IN, -1, 0, 0)
  $p.SaveAs($env:SAPO_OUT, [int]$env:SAPO_AS)
  $p.Close()
} finally { if ($a.Presentations.Count -eq 0) { $a.Quit() } }
""",
}

THING = r"(?:archivos?|documentos?|pdf|fotos?|imagen(?:es)?|videos?|audios?|cancion|word|excel|presentacion|carpeta|zip|texto|tabla|hoja)"
PRE = r"^(?:(?:oye|sapo|a ver|por favor|porfa|q|que|me|puedes|podrias|quiero|necesito|ocupo)\s+)*"
NETS = r"whatsapp|wasap|whats|wa|discord|instagram|insta|ig|telegram|tele|messenger|face|facebook|x|twitter"
CONVERT = re.compile(PRE + rf"(?:convi[ea]rt|convert|pas|cambi|transform|export|vuelv|haz)\w*(?:\s+(?:el|la|los|las|este|esta|ese|esa|estos|estas|mi|a|{THING}))*\s+(?:a|en|como)\s+(?:un\s+|una\s+)?(?:formato\s+)?(?P<to>\w+)(?:\s+(?:porfa|por favor|plis|sapo))*$")
UNPACK = re.compile(PRE + r"(?:descomprim|extrae|extraer|extrai)\w*\b.{0,30}$")
PACK = re.compile(PRE + rf"(?:comprim)\w*(?:\s+(?:el|la|los|las|este|esta|ese|esa|estos|estas|{THING}))*$")
SEND = re.compile(
    PRE + rf"(?:(?:mand|envi|pas|compart)\w*?(?:selo|sela|selos|selas|lo|la|los|las)|(?:mand|envi|pas|compart)\w*\s+(?:el|la|los|las|este|esta|ese|esa|estos|estas)\s+{THING})"
    rf"(?:\s+(?:por|en)\s+(?P<net1>{NETS}))?\s+(?:a|al|con)\s+(?P<to>.+?)(?:\s+(?:por|en)\s+(?:el\s+)?(?P<net>{NETS}))?(?:\s+(?:porfa|por favor|plis|sapo))*$"
)
SHARE = re.compile(PRE + rf"(?:mand|envi|pas|compart|sub)\w*?(?:lo|la|los|las|\s+(?:el|la|este|esta|ese|esa)\s+{THING})\s+(?:por|en|a)\s+(?:el\s+)?(?P<net>{NETS})$")
INSIDE = re.compile(rf"\b(?:dentro|adentro|{THING}|lo que (?:te )?(?:solte|pase|di|puse))\b")
ASKS = re.compile(r"\b(?:que|cual|cuales|cuanto|cuantos|cuanta|cuantas|quien|quienes|donde|cuando|como|dice|trata|resum\w*|explic\w*|describ\w*|busca|lee|leeme|traduc\w*|analiz\w*|revis\w*|hay|menciona|aparece)\b")
DROP_IT = re.compile(PRE + rf"(?:quita|suelta|olvida|cierra|saca)\w*\s+(?:el|la|ese|esa|este|esta|los|las)\s+{THING}$")
SOLD = re.compile(r"\w{3,}")


class TrayError(Exception):
    pass


class PrivateError(TrayError):
    pass


def size_text(n: int) -> str:
    for unit in ("B", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit != "MB" or n >= 100 else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def kind_of(path: Path) -> str:
    if path.is_dir():
        return "folder"
    kind = KIND.get(path.suffix.lower().lstrip("."))
    if kind:
        return kind
    try:
        with path.open("rb") as f:
            head = f.read(4096)
    except OSError:
        return "other"
    return "text" if head and looks_text(head) else "other"


def office(kind: str) -> bool:
    if sys.platform != "win32" or not escribe.licensed():
        return False
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        for version in ("root/Office16", "Office16", "Office15"):
            if base and (Path(base) / "Microsoft Office" / version / OFFICE[kind]).is_file():
                return True
    return False


def needs(path: Path, to: str) -> str:
    kind = kind_of(path)
    if kind in ("video", "audio"):
        return "ffmpeg"
    if kind in ("word", "sheet", "slides"):
        return "" if to in ("txt", "csv", "zip") and zipfile.is_zipfile(path) and path.suffix.lower() != ".xlsb" else kind
    return "word" if kind == "pdf" and to == "docx" else ""


def formats(paths: list[Path], has: Callable[[str], bool] | None = None) -> list[str]:
    has = has or (lambda tool: bool(find_ffmpeg()) if tool == "ffmpeg" else office(tool))
    kinds = {kind_of(p) for p in paths}
    out: list[str] = []
    if len(kinds) == 1:
        kind = next(iter(kinds))
        same = {p.suffix.lower().lstrip(".").replace("jpeg", "jpg").replace("jfif", "jpg") for p in paths}
        known: dict[str, bool] = {"": True}
        for to in FORMATS.get(kind, ()):
            tool = next((t for t in (needs(p, to) for p in paths) if t), "")
            if tool not in known:
                known[tool] = has(tool)
            if known[tool] and same != {to}:
                out.append(to)
    if "zip" not in out and {p.suffix.lower() for p in paths} != {".zip"}:
        out.append("zip")
    return out


@dataclass
class Tray:
    paths: list[Path]
    id: str
    born: float
    private: bool = False
    made: bool = False
    formats: list[str] = field(default_factory=list)
    text: str | None = None

    @property
    def kind(self) -> str:
        kinds = {kind_of(p) for p in self.paths}
        return kinds.pop() if len(kinds) == 1 else "other"

    @property
    def size(self) -> int:
        return sum(p.stat().st_size for p in self.paths if p.is_file())

    @property
    def name(self) -> str:
        return self.paths[0].name if len(self.paths) == 1 else f"{len(self.paths)} archivos"

    def card(self) -> dict[str, Any]:
        kind = self.kind
        about = LABELS[kind].capitalize() if len(self.paths) == 1 else self.paths[0].name + " y más"
        size = self.size
        return {
            "id": self.id, "name": self.name[:120], "kind": kind, "about": f"{about} · {size_text(size)}" if size else about,
            "formats": self.formats, "private": self.private, "made": self.made,
        }


def take(raw: list[str], blacklist: list[str] | tuple[str, ...], ident: str, now: float, made: bool = False) -> Tray:
    paths: list[Path] = []
    private = False
    for one in raw[:MAX_FILES]:
        text = one.strip().strip('"')
        if text.startswith(("\\\\", "//")):
            raise TrayError("No abro archivos de la red; cópialo a tu PC y me lo pasas.")
        path = Path(text)
        try:
            if not path.is_absolute() or not path.exists():
                continue
            real = path.resolve()
        except OSError:
            continue
        if str(real).startswith(("\\\\", "//")):
            raise TrayError("No abro archivos de la red; cópialo a tu PC y me lo pasas.")
        private = private or sensitive(path, blacklist) or sensitive(real, blacklist)
        paths.append(real)
    if not paths:
        raise TrayError("No encontré ese archivo.")
    return Tray(paths, ident, now, private, made, formats(paths))


def order(text: str, tray: Tray) -> tuple[str, str, str] | None:
    said = plain(text)
    if DROP_IT.match(said):
        return "close", "", ""
    if UNPACK.match(said) and tray.kind == "archive":
        return "convert", "carpeta", ""
    if PACK.match(said):
        return "convert", "zip", ""
    m = CONVERT.match(said)
    if m:
        to = SPOKEN.get(m["to"], m["to"])
        if to in tray.formats:
            return "convert", to, ""
        if any(to in group for group in FORMATS.values()):
            return "cant", to, ""
    m = SHARE.match(said)
    if m:
        return "share", "", m["net"]
    m = SEND.match(said)
    if m:
        return "send", m["to"], m["net"] or m["net1"] or "whatsapp"
    if INSIDE.search(said) and ASKS.search(said):
        return "ask", text.strip(), ""
    return None


def free(path: Path) -> Path:
    if not path.exists():
        return path
    for n in range(2, 1000):
        other = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not other.exists():
            return other
    raise TrayError("Ya hay demasiadas copias de ese archivo.")


def home_for(path: Path) -> Path:
    folder = path.parent
    try:
        with tempfile.TemporaryFile(dir=folder):
            return folder
    except OSError:
        return Path.home() / "Downloads"


def run(cmd: list[str], patience: float, env: dict[str, str] | None = None) -> None:
    try:
        done = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=patience, env=env, creationflags=HIDDEN)
    except subprocess.TimeoutExpired:
        raise TrayError("Tardó demasiado y lo cancelé.") from None
    except OSError:
        raise TrayError("No pude abrir el programa que lo convierte.") from None
    if done.returncode != 0:
        raise TrayError("No se dejó convertir; puede estar dañado o protegido.")


def powershell(script: str, patience: float, **extra: str) -> None:
    exe = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = {**os.environ, **extra}
    run([str(exe), "-NoProfile", "-NonInteractive", "-Sta", "-Command", "$ErrorActionPreference = 'Stop'\n" + script], patience, env)


def with_office(app: str, src: Path, out: Path, code: str) -> None:
    powershell(SCRIPTS[app], 180, SAPO_IN=str(src), SAPO_OUT=str(out), SAPO_AS=code)


def open_image(path: Path):
    from PIL import Image

    if path.suffix.lower() in (".heic", ".heif"):
        import pillow_heif

        pillow_heif.register_heif_opener()
    return Image.open(path)


def flat(img):
    from PIL import Image

    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        img = img.convert("RGBA")
        paper = Image.new("RGB", img.size, "white")
        paper.paste(img, mask=img.getchannel("A"))
        return paper
    return img.convert("RGB")


def image_to(src: Path, out: Path, to: str) -> None:
    from PIL import ImageOps

    with open_image(src) as img:
        moving = getattr(img, "n_frames", 1) > 1 and to in ("gif", "webp") and src.suffix.lower() in (".gif", ".webp")
        if moving:
            img.save(out, save_all=True)
            return
        img.seek(0)
        img = ImageOps.exif_transpose(img)
        if to == "ico":
            img = ImageOps.pad(img.convert("RGBA"), (256, 256), color=(0, 0, 0, 0))
            img.save(out, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
        elif to in ("jpg", "pdf", "bmp"):
            flat(img).save(out, {"jpg": "JPEG", "pdf": "PDF", "bmp": "BMP"}[to], **({"quality": 93} if to == "jpg" else {}))
        elif to in ("webp", "avif"):
            (img if img.mode in ("RGB", "RGBA") else img.convert("RGBA")).save(out, quality=88)
        else:
            (img if img.mode in ("RGB", "RGBA", "L", "P") else img.convert("RGBA")).save(out)


def media_to(src: Path, out: Path, to: str) -> None:
    exe = find_ffmpeg()
    if exe is None:
        raise TrayError("Para eso necesito ffmpeg y no lo encontré.")
    run([exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), *(["-map_metadata", "0"] if to != "gif" else []), *CODECS[to].split(), str(out)], 3600)


def pdf_pages(src: Path, folder: Path, to: str) -> None:
    import pypdfium2

    doc = pypdfium2.PdfDocument(str(src))
    try:
        for n in range(min(len(doc), MAX_PAGES)):
            flat(doc[n].render(scale=2.2).to_pil()).save(folder / f"{src.stem} {n + 1}.{to}", **({"quality": 92} if to == "jpg" else {}))
    finally:
        doc.close()


def pdf_count(src: Path) -> int:
    import pypdfium2

    doc = pypdfium2.PdfDocument(str(src))
    try:
        return len(doc)
    finally:
        doc.close()


def rows_of(path: Path) -> list[list[str]]:
    text = decode_text(path.read_bytes())
    try:
        dialect: Any = csv.Sniffer().sniff(text[:8000], ",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel
    return list(csv.reader(io.StringIO(text), dialect))


def table_json(src: Path, out: Path) -> None:
    rows = rows_of(src)
    if not rows:
        raise TrayError("Esa tabla está vacía.")
    head = [h.strip() or f"columna {i + 1}" for i, h in enumerate(rows[0])]
    items = [dict(zip(head, row, strict=False)) for row in rows[1:] if any(row)]
    out.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def json_table(src: Path, out: Path) -> None:
    try:
        data = json.loads(decode_text(src.read_bytes()))
    except ValueError:
        raise TrayError("Ese JSON está mal escrito.") from None
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list) and v and isinstance(v[0], dict)), [data])
    if not isinstance(data, list) or not data or not all(isinstance(row, dict) for row in data):
        raise TrayError("Ese JSON no tiene forma de tabla.")
    head = list(dict.fromkeys(k for row in data for k in row))
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        for row in data:
            w.writerow([v if isinstance(v := row.get(k, ""), str | int | float) else json.dumps(v, ensure_ascii=False) for k in head])


def zip_up(paths: list[Path], out: Path) -> None:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        used: set[str] = set()
        for path in paths:
            if path.is_dir():
                for child in sorted(path.rglob("*")):
                    if child.is_file() and not child.is_symlink():
                        z.write(child, Path(path.name) / child.relative_to(path))
                continue
            name, n = path.name, 2
            while name in used:
                name, n = f"{path.stem} ({n}){path.suffix}", n + 1
            used.add(name)
            z.write(path, name)


def unpack(src: Path, folder: Path) -> None:
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise TrayError("Descomprimido pesa más de 8 GB; mejor hazlo tú.")
            if any(i.flag_bits & 1 for i in z.infolist()):
                raise TrayError("Ese comprimido tiene contraseña.")
            z.extractall(folder)
        return
    kind, exe = opener()
    run([exe, "x", "-y", "-p", f"-o{folder}", str(src)] if kind == "7z" else [exe, "-xf", str(src), "-C", str(folder)], 900)


def opener() -> tuple[str, str]:
    exe = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/tar.exe"
    if exe.is_file():
        return "tar", str(exe)
    hit = shutil.which("7z") or shutil.which("tar")
    if hit is None:
        raise TrayError("Ese comprimido no lo sé abrir en esta PC.")
    return "7z" if "7z" in Path(hit).name.lower() else "tar", hit


def as_page(src: Path) -> str:
    text = decode_text(src.read_bytes())
    return f"<!doctype html><html lang='es'><meta charset='utf-8'><title>{html.escape(src.stem)}</title><body><pre style='white-space:pre-wrap;font:15px/1.5 Consolas,monospace'>{html.escape(text)}</pre></body></html>"


def convert_one(src: Path, to: str) -> Path:
    kind = kind_of(src)
    if to not in FORMATS.get(kind, ()):
        raise TrayError(f"No sé pasar eso a {to}.")
    base = home_for(src)
    pages = book_of(src) if kind == "sheet" and to == "csv" and not needs(src, to) else []
    if len(pages) > 1:
        final = free(base / f"{src.stem} hojas")
        with tempfile.TemporaryDirectory(prefix=".sapo-", dir=base, ignore_cleanup_errors=True) as tmp:
            made = Path(tmp) / "listo"
            made.mkdir()
            for title, rows in pages:
                write_csv(free(made / f"{re.sub(r'[^\w \-]', '_', title).strip() or 'hoja'}.csv"), rows)
            made.rename(final)
        return final
    if to == "carpeta" or kind == "pdf" and to in ("png", "jpg") and pdf_count(src) > 1:
        final = free(base / (src.stem if to == "carpeta" else f"{src.stem} páginas"))
        with tempfile.TemporaryDirectory(prefix=".sapo-", dir=base, ignore_cleanup_errors=True) as tmp:
            made = Path(tmp) / "listo"
            made.mkdir()
            unpack(src, made) if to == "carpeta" else pdf_pages(src, made, to)
            if not any(made.iterdir()):
                raise TrayError("No salió nada de ahí adentro.")
            made.rename(final)
        return final
    final = free(base / f"{src.stem}.{to}")
    with tempfile.TemporaryDirectory(prefix=".sapo-", dir=base, ignore_cleanup_errors=True) as tmp:
        out = Path(tmp) / f"listo.{to}"
        if to == "zip":
            inner = Path(tmp) / "dentro"
            inner.mkdir()
            unpack(src, inner)
            zip_up(sorted(inner.iterdir()), out)
        elif kind == "image":
            image_to(src, out, to)
        elif kind in ("video", "audio"):
            media_to(src, out, to)
        elif to == "txt":
            words = read_text(src)
            if not words.strip():
                raise TrayError("No trae texto que sacar; parecen puras imágenes.")
            out.write_text(words, encoding="utf-8")
        elif kind == "pdf" and to != "docx":
            made = Path(tmp) / "hojas"
            made.mkdir()
            pdf_pages(src, made, to)
            next(made.iterdir()).rename(out)
        elif kind == "table" and to == "json":
            table_json(src, out)
        elif kind == "json":
            json_table(src, out)
        elif kind == "text" and to == "html":
            out.write_text(as_page(src), encoding="utf-8")
        elif pages:
            write_csv(out, pages[0][1])
        elif kind == "table":
            rows = rows_of(src)
            escribe.xlsx(rows, out) if to == "xlsx" else escribe.pdf(escribe.grid(rows, escribe.width(True)), out, True)
        elif kind in ("text", "web"):
            words = read_text(src)
            escribe.docx(words, out) if to == "docx" else escribe.pdf(words, out)
        elif kind == "sheet":
            with_office("sheet", src, out, "pdf" if to == "pdf" else str(EXCEL_AS[to]))
        elif kind == "slides":
            with_office("slides", src, out, str(SLIDES_AS[to]))
        else:
            with_office("word", src, out, str(WORD_AS[to]))
        if not out.is_file() or out.stat().st_size == 0:
            raise TrayError("No salió bien, así que no guardé nada.")
        out.rename(final)
    return final


def convert(paths: list[Path], to: str) -> list[Path]:
    try:
        if to == "zip" and (len(paths) > 1 or kind_of(paths[0]) != "archive"):
            base = home_for(paths[0])
            final = free(base / f"{paths[0].stem if len(paths) == 1 else paths[0].parent.name or 'archivos'}.zip")
            with tempfile.TemporaryDirectory(prefix=".sapo-", dir=base, ignore_cleanup_errors=True) as tmp:
                out = Path(tmp) / "listo.zip"
                zip_up(paths, out)
                out.rename(final)
            return [final]
        return [convert_one(p, to) for p in paths]
    except TrayError:
        raise
    except Exception as e:
        raise TrayError("No se dejó convertir; puede estar dañado o protegido.") from e


def tags(raw: bytes, breaks: tuple[str, ...]) -> str:
    out: list[str] = []
    for _, el in ElementTree.iterparse(io.BytesIO(raw), events=("end",)):
        name = el.tag.rsplit("}", 1)[-1]
        if name in ("t", "span", "a", "h", "p") and el.text and name != "p":
            out.append(el.text)
        elif name == "p" and el.text:
            out.append(el.text)
        if name in breaks:
            out.append("\n")
        elif name == "tab":
            out.append("\t")
    return "".join(out)


def inner(z: zipfile.ZipFile, name: str) -> bytes:
    if z.getinfo(name).file_size > MAX_ENTRY:
        raise TrayError("Es demasiado grande por dentro para leerlo.")
    return z.read(name)


def number(name: str) -> int:
    return int((re.findall(r"\d+", name) or ["0"])[-1])


def book_of(path: Path) -> list[tuple[str, list[list[str]]]]:
    with zipfile.ZipFile(path) as z:
        return escribe.sheets(z, inner, 200_000_000)


def write_csv(out: Path, rows: list[list[str]]) -> None:
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)


def sheet_text(z: zipfile.ZipFile) -> str:
    return "\n".join(f"## Hoja {name}\n" + "\n".join(line for row in rows if (line := "\t".join(row).rstrip())) for name, rows in escribe.sheets(z, inner, MAX_CHARS))


def strip_page(text: str) -> str:
    text = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", text)
    text = re.sub(r"(?i)<(?:br|/p|/div|/li|/tr|/h\d)[^>]*>", "\n", text)
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))).strip()


def listing(path: Path) -> str:
    rows: list[tuple[str, int]] = []
    if path.is_dir():
        for child in path.rglob("*"):
            if child.is_file():
                rows.append((str(child.relative_to(path)), child.stat().st_size))
            if len(rows) >= 2000:
                break
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            rows = [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]
    else:
        kind, exe = opener()
        try:
            done = subprocess.run([exe, "l", "-ba", "-slt", "-p", str(path)] if kind == "7z" else [exe, "-tf", str(path)], stdin=subprocess.DEVNULL, capture_output=True, timeout=60, creationflags=HIDDEN)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        lines = [line.strip() for line in done.stdout.decode("utf-8", "replace").splitlines() if line.strip()]
        rows = [(line.removeprefix("Path = "), 0) for line in lines if kind == "tar" or line.startswith("Path = ")]
    if not rows:
        return ""
    total = sum(size for _, size in rows)
    head = f"{len(rows)} archivos" + (f", {size_text(total)} en total" if total else "")
    return head + ":\n" + "\n".join(name + (f" ({size_text(size)})" if size else "") for name, size in rows[:300])


def read_text(path: Path) -> str:
    kind, ext = kind_of(path), path.suffix.lower()
    if kind in ("folder", "archive"):
        return listing(path)
    if kind == "pdf":
        import pypdfium2

        doc = pypdfium2.PdfDocument(str(path))
        out, size = [], 0
        try:
            for n in range(min(len(doc), MAX_PAGES)):
                part = doc[n].get_textpage().get_text_range().replace("\xa0", " ").replace("\r\n", "\n")
                if part.strip():
                    out.append(f"[Página {n + 1}]\n{part}")
                size += len(part)
                if size > MAX_CHARS:
                    break
        finally:
            doc.close()
        return "\n".join(out)
    if kind in ("word", "sheet", "slides", "book") and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "word/document.xml" in names:
                return tags(inner(z, "word/document.xml"), ("p", "br"))
            if "xl/workbook.xml" in names:
                return sheet_text(z)
            slides = sorted((n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=number)
            if slides:
                return "\n".join(f"[Diapositiva {i + 1}]\n{tags(inner(z, n), ('p',))}" for i, n in enumerate(slides))
            if "content.xml" in names:
                return strip_page(decode_text(inner(z, "content.xml")).replace("</text:p>", "</p>").replace("</text:h>", "</p>"))
            if kind == "book":
                return "\n\n".join(strip_page(decode_text(inner(z, n))) for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))[:MAX_CHARS]
    if kind in ("word", "sheet", "slides"):
        with tempfile.TemporaryDirectory(prefix="sapo-", ignore_cleanup_errors=True) as tmp:
            to = {"word": "docx", "sheet": "xlsx", "slides": "pptx"}[kind]
            if ext == f".{to}" or not office(kind):
                return ""
            out = Path(tmp) / f"leer.{to}"
            with_office(kind, path, out, str({"word": WORD_AS, "sheet": EXCEL_AS, "slides": SLIDES_AS}[kind][to]))
            return read_text(out)
    if kind in ("image", "video", "audio", "other"):
        return ""
    with path.open("rb") as f:
        raw = f.read(MAX_READ)
    if PRIVATE_KEY.search(raw):
        raise PrivateError("Ahí hay una llave privada. Ni la leo.")
    text = decode_text(raw)
    return strip_page(text) if kind == "web" else text


def jpeg(img, side: int = 1600) -> bytes:
    img = flat(img)
    img.thumbnail((side, side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def looks(path: Path) -> list[tuple[str, bytes]]:
    kind = kind_of(path)
    if kind == "image":
        from PIL import ImageOps

        with open_image(path) as img:
            img.seek(0)
            return [("image/jpeg", jpeg(ImageOps.exif_transpose(img)))]
    if kind == "pdf":
        import pypdfium2

        doc = pypdfium2.PdfDocument(str(path))
        try:
            return [("image/jpeg", jpeg(doc[n].render(scale=2).to_pil())) for n in range(min(len(doc), 6))]
        finally:
            doc.close()
    if kind not in ("video", "audio"):
        return []
    exe = find_ffmpeg()
    if exe is None:
        raise TrayError("Para eso necesito ffmpeg y no lo encontré.")
    with tempfile.TemporaryDirectory(prefix="sapo-", ignore_cleanup_errors=True) as tmp:
        out = Path(tmp) / ("ver.mp4" if kind == "video" else "oir.mp3")
        light = "-t 480 -vf fps=2,scale=-2:360 -c:v libx264 -preset veryfast -crf 33 -pix_fmt yuv420p -c:a aac -ac 1 -b:a 32k" if kind == "video" else "-t 2400 -vn -ac 1 -ar 16000 -c:a libmp3lame -b:a 32k"
        run([exe, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(path), *light.split(), "-fs", str(MAX_CLOUD), str(out)], 240)
        return [("video/mp4" if kind == "video" else "audio/mp3", out.read_bytes())]


def excerpt(text: str, question: str, whole: bool = True) -> str:
    if len(text) <= SHOWN and whole:
        return text
    return "[Son fragmentos de un archivo más largo. Si aquí no viene lo que preguntan, di que no lo encontraste en lo que leíste; no asegures que no está.]\n" + relevant(text, question)


def relevant(text: str, question: str, limit: int = SHOWN) -> str:
    if len(text) <= limit:
        return text
    pieces = [text[i : i + PIECE] for i in range(0, len(text), PIECE)]
    wanted = {w for w in SOLD.findall(plain(question)) if not INSIDE.fullmatch(w)}
    scores = []
    for i, piece in enumerate(pieces):
        said = plain(piece)
        scores.append((sum(w in said for w in wanted), -i))
    room = limit // PIECE
    best = {0, *(-i for score, i in sorted(scores, reverse=True)[: room - 1] if score)}
    for i in range(len(pieces)):
        if len(best) >= room:
            break
        best.add(i)
    out, last = [], -1
    for i in sorted(best):
        out.append(("\n[...]\n" if i != last + 1 else "") + pieces[i])
        last = i
    return "".join(out)


def copy_files(paths: list[Path]) -> None:
    powershell("Set-Clipboard -LiteralPath ($env:SAPO_IN -split '\\|')", 20, SAPO_IN="|".join(map(str, paths)))


def reveal(path: Path) -> None:
    subprocess.Popen(f'explorer.exe /select,"{path}"')


def fresh(tray: Tray | None, now: float | None = None) -> bool:
    return tray is not None and (time.monotonic() if now is None else now) - tray.born < FRESH and all(p.exists() for p in tray.paths)
