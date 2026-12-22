import asyncio
import hashlib
import logging
import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from .ambient import fold, gist
from .attention import Foreground, blocked, stem

log = logging.getLogger("sapo.portapapeles")

KEEP = 20
KEEP_SECONDS = 3600
MAX_TEXT = 100_000
CTRL, SHIFT, INSERT = 0x11, 0x10, 0x2D
TERMINALS = {"windowsterminal", "cmd", "powershell", "pwsh", "conhost", "openconsole", "mintty", "alacritty", "wezterm-gui"}
MINE = ("godot", "sapo")
SECRET = re.compile(r"\b(?:AIza[\w-]{30}|sk-[\w-]{16}|gh[pousr]_\w{20}|github_pat_\w{20}|xox[abprs]-[\w-]{10}|AKIA[A-Z0-9]{16}|eyJ[\w-]{10,}\.[\w-]{10})|-----BEGIN [A-Z ]*PRIVATE KEY")
ORDINALS = {"anterior": 2, "penultimo": 2, "segundo": 2, "tercero": 3, "tercer": 3, "cuarto": 4, "quinto": 5}

HEAD = r"^(?:oye\s+)?(?:sapo\s*,?\s*)?(?:porfa\s+|por favor\s+)?"
END = r"(?:\s+(?:porfa|por favor))?[\s.!?]*$"
HERE = r"(?:\s+(?:aqui|ahi))?"
TEXT = r"(?:\s*:\s*|\s+(?:aqui\s+)?(?:el texto|lo siguiente)\s*:?\s+)(?P<body>.+)$"
COPIED = r"(?:que\s+)?(?:copie|he copiado|tengo copiado)"

RULES = [
    ("copy_all", re.compile(HEAD + r"(?:selecciona\s+todo\s+y\s+copialo|copia(?:me)?\s+todo(?:\s+el\s+texto)?)" + END)),
    ("copy", re.compile(HEAD + r"copia(?:me|lo|melo)?(?:\s+(?:esto|eso|la seleccion|lo seleccionado|lo que (?:seleccione|tengo seleccionado|esta seleccionado)))?" + END)),
    ("paste_text", re.compile(HEAD + r"copia\s+y\s+pega(?:\s*:\s*|\s+)(?!esto\b|eso\b)(?P<body>.+)$")),
    ("paste_text", re.compile(HEAD + r"pega" + TEXT)),
    ("copy_text", re.compile(HEAD + r"copia" + TEXT)),
    ("paste_nth", re.compile(HEAD + r"pega(?:me)?\s+(?:lo|el|la)\s+(?P<nth>anterior|penultimo|segundo|tercero?|cuarto|quinto)(?:\s+" + COPIED + r")?" + HERE + END)),
    ("paste_nth", re.compile(HEAD + r"pega(?:me)?\s+lo\s+(?:que\s+(?:copie|habia copiado)\s+antes|de antes)" + HERE + END)),
    ("paste_match", re.compile(HEAD + r"pega(?:me)?\s+lo\s+que\s+copie\s+(?:de|del|sobre|con)\s+(?P<body>.+?)" + END)),
    ("paste", re.compile(HEAD + r"pega(?:lo|me|melo)?(?:\s+(?:esto|eso|lo copiado|lo que (?:copie|tengo copiado)))?" + HERE + END)),
    ("clear", re.compile(HEAD + r"(?:borra|limpia|vacia)\s+(?:el\s+)?(?:historial\s+(?:del\s+)?)?portapapeles" + END)),
    ("list", re.compile(HEAD + r"(?:(?:ver|muestrame|ensename|dame|abre)\s+)?(?:el\s+)?historial\s+del\s+portapapeles" + END)),
    ("list", re.compile(HEAD + r"(?:que\s+cosas\s+|que\s+)(?:he copiado|tengo en el portapapeles)" + END)),
    ("show", re.compile(HEAD + r"(?:que\s+(?:copie|tengo copiado|acabo de copiar)|(?:lee|leeme|muestrame|ensename)\s+lo\s+que\s+copie|avientame lo que copie)" + END)),
]


class ClipError(Exception):
    pass


@dataclass
class Order:
    op: str
    text: str = ""
    nth: int = 1


@dataclass
class Clip:
    text: str
    at: float

    @property
    def id(self) -> str:
        return hashlib.sha1(self.text.encode("utf-8", "replace")).hexdigest()[:12]


def understand(text: str) -> Order | None:
    clean = " ".join(text.split()).lstrip("¿¡ ")
    plain = fold(clean)
    for op, rule in RULES:
        m = rule.match(plain)
        if not m:
            continue
        groups = m.groupdict()
        body = clean[m.start("body"):m.end("body")].strip() if groups.get("body") and len(clean) == len(plain) else (groups.get("body") or "")
        return Order(op, body, ORDINALS.get(groups.get("nth") or "", 2) if op == "paste_nth" else 1)
    return None


class Clips:
    def __init__(
        self,
        pc: Any,
        read: Callable[[], Foreground | None],
        blacklist: Callable[[], Iterable[str]] = tuple,
        keep: Callable[[], bool] = lambda: True,
        clock: Callable[[], float] = time.time,
        pause: Callable[[float], None] = time.sleep,
    ) -> None:
        self.pc = pc
        self.read = read
        self.blacklist = blacklist
        self.keep = keep
        self.clock = clock
        self.pause = pause
        self.lock = threading.RLock()
        self.seq: int | None = None
        self.private = False
        self.clips: list[Clip] = []

    async def watch(self, every: float = 0.5) -> None:
        while True:
            try:
                await asyncio.to_thread(self.sync)
            except Exception as e:
                log.warning("no pude ver el portapapeles: %s", type(e).__name__)
            await asyncio.sleep(every)

    def sync(self) -> None:
        with self.lock:
            now = self.clock()
            self.clips = [c for c in self.clips if now - c.at < KEEP_SECONDS] if self.keep() else []
            seq = self.pc.clipboard_seq()
            if seq == self.seq:
                return
            fg = self.read()
            self.private = self.pc.clipboard_private() or bool(fg and blocked(fg, self.blacklist()))
            text = "" if self.private else self.pc.clipboard()
            self.seq = seq
            if SECRET.search(text):
                self.private = True
            if self.private or not self.keep() or not text.strip() or len(text) > MAX_TEXT:
                return
            self.clips = [Clip(text, now), *(c for c in self.clips if c.text != text)][:KEEP]

    def current(self) -> str:
        self.sync()
        if self.private:
            raise ClipError("lo último que copiaste parece privado, así que no lo leo. Sí lo puedo pegar")
        return self.pc.clipboard()

    def target(self) -> Foreground:
        for _ in range(12):
            fg = self.read()
            if fg is not None and not stem(fg.process).startswith(MINE):
                if fg.fullscreen:
                    raise ClipError("estás en pantalla completa, ahí no toco el teclado")
                if not self.pc.held():
                    return fg
            self.pause(0.1)
        raise ClipError("no veo dónde hacerlo. Haz clic en la ventana, suelta las teclas y repítelo")

    def copy(self, everything: bool = False) -> str:
        with self.lock:
            fg = self.target()
            terminal = stem(fg.process) in TERMINALS
            if everything:
                if terminal:
                    raise ClipError("en una terminal copia solo lo seleccionado")
                self.pc.combo(CTRL, 0x41)
                self.pause(0.1)
            before = self.pc.clipboard_seq()
            self.pc.combo(CTRL, INSERT if terminal else 0x43)
            for _ in range(10):
                self.pause(0.1)
                if self.pc.clipboard_seq() != before:
                    self.sync()
                    return "ok: copiado"
        raise ClipError("no hay nada seleccionado")

    def paste(self, text: str | None = None) -> str:
        with self.lock:
            fg = self.target()
            terminal = stem(fg.process) in TERMINALS
            if terminal and re.search(r"[\r\n]", self.pc.clipboard() if text is None else text):
                raise ClipError("tiene varias líneas y en una terminal se ejecutarían solas. Pégalo tú")
            if text is not None:
                self.pc.set_clipboard(text)
            elif not self.pc.clipboard_any():
                raise ClipError("no has copiado nada")
            self.sync()
            self.pc.combo(*((SHIFT, INSERT) if stem(fg.process) == "mintty" else (CTRL, 0x56)))
        return "ok: pegado"

    def recent(self) -> list[dict] | None:
        if not self.keep():
            return None
        with self.lock:
            return [{"id": c.id, "text": " ".join(c.text[:400].split())[:160], "size": len(c.text), "at": int(c.at)} for c in self.clips]

    def by_id(self, cid: str) -> str:
        hit = next((c.text for c in self.clips if c.id == cid), None)
        if hit is None:
            raise ClipError("eso ya no está en el historial")
        return hit

    def reuse(self, cid: str) -> None:
        self.pc.set_clipboard(self.by_id(cid))
        self.sync()

    def drop(self, cid: str) -> None:
        with self.lock:
            self.clips = [c for c in self.clips if c.id != cid]

    def nth(self, n: int) -> str:
        self.sync()
        if len(self.clips) < n:
            raise ClipError("no tengo tantas cosas en el historial")
        return self.clips[n - 1].text

    def match(self, words: str) -> str:
        self.sync()
        want = fold(words).split()
        hit = next((c.text for c in self.clips if all(w in fold(c.text) for w in want)), None)
        if hit is None:
            raise ClipError(f"no encontré «{words}» en lo que copiaste")
        return hit

    def run(self, order: Order) -> str:
        if order.op in ("copy", "copy_all"):
            self.copy(order.op == "copy_all")
            return "Copiado."
        if order.op == "copy_text":
            self.pc.set_clipboard(order.text)
            return "Copiado."
        if order.op == "paste":
            self.paste()
            return "Pegado."
        if order.op == "paste_text":
            self.paste(order.text)
            return "Pegado."
        if order.op == "paste_nth":
            self.paste(self.nth(order.nth))
            return "Pegado."
        if order.op == "paste_match":
            self.paste(self.match(order.text))
            return "Pegado."
        if order.op == "clear":
            with self.lock:
                self.pc.clear_clipboard()
                self.clips = []
                self.sync()
            return "Listo, portapapeles vacío."
        if order.op == "show":
            text = self.current()
            return f"Copiaste: {gist(text)}" if text.strip() else "El portapapeles no tiene texto."
        self.sync()
        if not self.keep():
            raise ClipError("el historial está apagado en Preferencias")
        if not self.clips:
            return "No has copiado texto en la última hora."
        return "Copiaste: " + "; ".join(f"{i}. {' '.join(c.text.split())[:48]}" for i, c in enumerate(self.clips[:5], 1))
