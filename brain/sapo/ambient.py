import re
import time
import unicodedata
from collections import deque
from datetime import datetime
from pathlib import Path

LAUGH = re.compile(r"\b(?:(?:ja|je|ji|js|ka){2,}\w*|(?:ja |je ){2,}|xd+|jsjs\w*|lol)\b")
OFF = re.compile(r"\b(deja de escuchar(me)?( todo)?|ya no me escuches|no me escuches|deja de oir(me)?|apaga (el|tu) oido|no escuches lo que digo)\b")
ON = re.compile(r"\b(escuchame siempre|vuelve a escuchar(me)?|escucha todo|prende (el|tu) oido|escuchame todo el tiempo)\b")
HERMES = re.compile(
    r"^(?:oye\s+)?(?:sapo\s*,?\s*)?(?:porfa\s+)?(?:dile|escribele|escribe|mandale|manda|pidele|preguntale|pregunta|ponle|pon)\s+(?:a|en|al)\s+(?:el\s+)?(?:chat\s+de\s+)?hermes\s*(?:que\s+|en\s+el\s+chat\s+|esto\s*:?\s*|lo\s+siguiente\s*:?\s*|:\s*|,\s*)?(.+)$",
    re.I,
)
PROJECT = re.compile(r"(?:proyectos|repos?|projects)[\\/]+([a-z0-9][\w.-]{1,40})|github\.com/[\w-]+/([\w.-]{2,40})", re.I)
FAILED = re.compile(r"\b(fallo|fallaron|fallando|no se pudo|no pude|bloquead\w*|pendiente|quedo algo|errores?|no funciona)\b")
DETAIL = re.compile(r"\b(que (?:hizo|termino|dijo|paso con|hay de|onda con)|como (?:le )?(?:fue|quedo)|resumeme lo de|que fue lo de)\s+(?:el\s+|lo de\s+)?hermes\b")
SKIP = {"proyectos", "trabajos", "src", "docs", "scratch", "cache", "brain", "pc"}
MD = re.compile(r"(\*\*|__|`+|^#+\s*|^\s*[-*]\s+|^\s*\d+\.\s+|\[([^\]]*)\]\([^)]*\)|::\w+\{[^}]*\}|MEDIA:\S+)", re.M)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def laughing(text: str) -> bool:
    return bool(LAUGH.search(fold(text)))


def toggle(text: str) -> bool | None:
    s = " ".join(re.sub(r"[^\w\s]", " ", fold(text)).split())
    if OFF.search(s):
        return False
    if ON.search(s):
        return True
    return None


def for_hermes(text: str) -> str | None:
    clean = " ".join(text.split())
    plain = fold(clean)
    found = HERMES.match(plain)
    if not found:
        return None
    body = clean[len(clean) - len(found.group(1)):].strip(" .,:")
    if len(body) < 2:
        return None
    return body[0].upper() + body[1:]


def flat(text: str) -> str:
    out = MD.sub(lambda m: m.group(2) or "", text)
    out = re.sub(r"https?://\S+", "", out)
    out = re.sub(r"\|", " ", out)
    return " ".join(out.split())


def gist(text: str, limit: int = 220) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for l in lines:
        low = fold(l)
        if low.startswith("result:") or low.startswith("**result"):
            return flat(l.split(":", 1)[1])[:limit]
    body = flat(" ".join(lines[:4]))
    cut = re.split(r"(?<=[.!?])\s", body)
    out = ""
    for part in cut:
        if len(out) + len(part) > limit:
            break
        out = f"{out} {part}".strip()
    return out or body[:limit]


class Ambient:
    def __init__(self, folder: Path | None, clock=time.monotonic, roast_gap: float = 240.0, laugh_gap: float = 45.0):
        self.folder = folder
        self.clock = clock
        self.roast_gap = roast_gap
        self.laugh_gap = laugh_gap
        self.lines: deque[tuple[float, str]] = deque(maxlen=40)
        self.last_roast = float("-inf")
        self.last_laugh = float("-inf")

    def note(self, text: str, now: datetime | None = None) -> None:
        now = now or datetime.now()
        self.lines.append((self.clock(), text))
        if self.folder is None:
            return
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            day = self.folder / f"{now:%Y-%m-%d}.md"
            new = not day.exists()
            with day.open("a", encoding="utf-8") as f:
                if new:
                    f.write(f"# Lo que te oí el {now:%d/%m/%Y}\n\n")
                f.write(f"- {now:%H:%M} {text}\n")
        except OSError:
            pass

    def recent(self, seconds: float = 900.0, n: int = 8) -> list[str]:
        now = self.clock()
        return [t for at, t in self.lines if now - at <= seconds][-n:]

    def roast_due(self) -> bool:
        return self.clock() - self.last_roast >= self.roast_gap

    def laugh_due(self) -> bool:
        return self.clock() - self.last_laugh >= self.laugh_gap

    def roasted(self) -> None:
        self.last_roast = self.clock()

    def laughed(self) -> None:
        self.last_laugh = self.clock()


def plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", fold(text)).split())


def asks_hermes_detail(text: str) -> bool:
    return bool(DETAIL.search(plain(text)))


def known_projects(roots) -> list[str]:
    out: list[str] = []
    for root in roots:
        try:
            out += [p.name for p in Path(root).expanduser().iterdir() if p.is_dir() and not p.name.startswith(".")]
        except OSError:
            continue
    return sorted(set(out), key=len, reverse=True)


def short_name(text: str, words: int = 4) -> str:
    out = " ".join(re.sub(r"[`*_#\[\]()\"]", " ", text).split()[:words]).strip(" .,:;-")
    return out


def project_of(text: str, title: str = "", known=()) -> str:
    for m in PROJECT.finditer(text):
        name = (m.group(1) or m.group(2) or "").strip(".-")
        if name and name.lower() not in SKIP:
            return name.removesuffix(".git")
    low = fold(text)
    for k in known:
        if len(k) > 2 and re.search(rf"(?<![\w-]){re.escape(fold(k))}(?![\w-])", low):
            return k
    return short_name(title)


def failed(text: str) -> bool:
    lines = [l for l in text.splitlines() if l.strip()]
    tail = " ".join(l for l in lines if fold(l).lstrip("*").startswith("result")) or " ".join(lines[-3:])
    return bool(FAILED.search(plain(tail)))


def join_names(names: list[str]) -> str:
    names = list(dict.fromkeys(n for n in names if n))
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " y " + names[-1]
