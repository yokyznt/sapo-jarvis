import asyncio
import difflib
import json
import logging
import os
import re
import sqlite3
import subprocess
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from .ambient import fold, gist
from .ia_usage import claude_cli

log = logging.getLogger("sapo.agentes")

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NAMES = {"hermes": "Hermes", "claude": "Claude"}
MAX_TEXT = 4000
MAX_CHATS = 60
CLAUDE_LIMIT = 1800
CLAUDE_BUSY = 20
INHERITED = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")

APP = r"(?P<app>hermes|claude)(?:\s+code)?"
HEAD = r"^(?:oye\s+)?(?:sapo\s*,?\s*)?(?:porfa\s+|por favor\s+)?"
VERB = r"(?:dile|diles|escribele|escribe|mandale|manda|pidele|pide|preguntale|pregunta|ponle|pon|pasale|contestale|contesta|respondele|responde)"
CHAT = r"(?:chat|conversacion|sesion|charla)\s+(?:llamad[oa]\s+|que se llama\s+|del\s+|de\s+|sobre\s+)?(?:el\s+|la\s+|los\s+|las\s+)?"
NAME = r"(?P<name>(?!hermes\b|claude\b).+?)"
THAT = r"(?:que\s+|esto\s*:?\s*|lo siguiente\s*:?\s*)?"
BODY = r"(?P<body>.+)$"
END = r"[\s.?!]*$"

WRITE = [
    re.compile(HEAD + VERB + r"\s+(?:al|(?:a|en)(?:\s+(?:el|la))?)\s+" + CHAT + NAME + r"\s+(?:de|en)\s+" + APP + r"(?:\s*[:,]\s*|\s+)" + THAT + BODY),
    re.compile(HEAD + VERB + r"\s+a\s+" + APP + r"\s+en\s+(?:el|la)\s+" + CHAT + NAME + r"(?:\s*[:,]\s*" + THAT + r"|\s+que\s+)" + BODY),
    re.compile(HEAD + r"en\s+(?:el|la)\s+" + CHAT + NAME + r"\s+(?:de|en)\s+" + APP + r"\s*,?\s+" + VERB + r"\s*[:,]?\s*" + THAT + BODY),
    re.compile(HEAD + VERB + r"\s+a\s+(?P<app>claude)(?:\s+code)?(?:\s*[:,]\s*|\s+)" + THAT + BODY),
]
READ = re.compile(
    HEAD
    + r"(?:que\s+(?:dice|dijo|hay|paso|hizo|onda)|lee(?:me)?|muestra(?:me)?|ensena(?:me)?|como va|en que va|ver|checa|revisa)\s+(?:lo ultimo\s+)?(?:(?:en|con|de)\s+)?(?:el|la|del)\s+"
    + CHAT + NAME + r"\s+(?:de|en)\s+" + APP + END
)
LIST = re.compile(
    HEAD
    + r"(?:(?:que|cuales|son|muestrame|ensename|lista|listame|dime|ver|dame|mis|los|las|ultimos|ultimas)\s+)+(?:chats|conversaciones|sesiones)\s+(?:(?:tengo|hay|abiertos|abiertas|recientes)\s+)*(?:de\s+|en\s+|con\s+)"
    + APP + END
)
STOP = re.compile(HEAD + r"(?:deten|para|frena|cancela)\s+(?:(?:el|la|al)\s+" + CHAT + NAME + r"\s+(?:de|en)\s+)?(?:a\s+)?" + APP + END)
OPEN = re.compile(HEAD + r"(?:abre|abreme|llevame al|cambia al|ve al)\s+(?:el\s+|la\s+)?" + CHAT + NAME + r"\s+(?:de|en)\s+" + APP + END)
COMMON = {"el", "la", "los", "las", "de", "del", "un", "una", "y", "en", "a", "mi"}


class AgentError(Exception):
    pass


@dataclass
class Order:
    op: str
    app: str
    name: str = ""
    body: str = ""


@dataclass
class Chat:
    app: str
    id: str
    title: str
    at: float
    cwd: str = ""


def understand(text: str) -> Order | None:
    clean = " ".join(text.split()).lstrip("¿¡ ")
    plain = fold(clean)
    for rule in WRITE:
        m = rule.match(plain)
        if m:
            body = clean[len(clean) - len(m["body"]):].strip()
            if len(body) < 2:
                return None
            return Order("write", m["app"], (m.groupdict().get("name") or "").strip(" ,:"), body[0].upper() + body[1:])
    for op, rule in (("list", LIST), ("read", READ), ("stop", STOP), ("open", OPEN)):
        m = rule.match(plain)
        if m:
            return Order(op, m["app"], (m.groupdict().get("name") or "").strip(" ,:"))
    return None


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", fold(text)) if w not in COMMON]


def pick(chats: list[Chat], name: str) -> Chat:
    want = words(name)
    if not want:
        raise AgentError("dime el nombre del chat")
    exact = [c for c in chats if words(c.title) == want]
    if exact:
        return exact[0]
    found = [c for c in chats if all(any(t.startswith(w) for t in words(c.title)) for w in want)]
    if not found:
        titles = {" ".join(words(c.title)): c for c in reversed(chats)}
        found = [titles[t] for t in difflib.get_close_matches(" ".join(want), titles, n=3, cutoff=0.72)]
    if not found:
        raise AgentError(f"no encontré un chat que se llame «{name}»")
    if len(found) > 1:
        raise AgentError("hay varios: " + ", ".join(f"«{c.title}»" for c in found[:3]) + ". Dime cuál")
    return found[0]


def ago(seconds: float) -> str:
    minutes = int(max(0, seconds) // 60)
    if minutes < 1:
        return "ahora"
    if minutes < 60:
        return f"hace {minutes} min"
    if minutes < 1440:
        return f"hace {minutes // 60} h"
    return f"hace {minutes // 1440} d"


def plain_text(content: object) -> str:
    if isinstance(content, str) and content[:1] in "[{":
        try:
            content = json.loads(content)
        except ValueError:
            pass
    if isinstance(content, dict):
        content = [content]
    if isinstance(content, list):
        return "\n".join(p["text"] for p in content if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str)).strip()
    return content.strip() if isinstance(content, str) else ""


def headline(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 48 else line[:47].rstrip() + "…"


class HermesChats:
    def __init__(self, path: Path | None = None) -> None:
        base = os.environ.get("HERMES_HOME") or Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "hermes"
        self.path = path or Path(base) / "state.db"

    def query(self, sql: str, args: tuple = ()) -> list[tuple]:
        if not self.path.is_file():
            raise AgentError("no encontré los chats de Hermes en esta PC")
        try:
            db = sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True, timeout=2)
            try:
                return db.execute(sql, args).fetchall()
            finally:
                db.close()
        except sqlite3.Error as e:
            log.warning("no pude leer los chats de Hermes: %s", type(e).__name__)
            raise AgentError("no pude leer los chats de Hermes") from None

    def chats(self) -> list[Chat]:
        rows = self.query(
            "SELECT id, COALESCE(NULLIF(title, ''), (SELECT content FROM messages m WHERE m.session_id = s.id AND m.role = 'user' ORDER BY m.id LIMIT 1), ''),"
            " COALESCE(last_activity_at, started_at) FROM sessions s"
            " WHERE source != 'subagent' AND COALESCE(hidden, 0) = 0 AND COALESCE(archived, 0) = 0 AND message_count > 0 ORDER BY 3 DESC LIMIT ?",
            (MAX_CHATS,),
        )
        return [Chat("hermes", i, headline(plain_text(t)) or "Sin título", float(at or 0)) for i, t, at in rows]

    def last(self, chat: Chat) -> tuple[str, str]:
        rows = self.query(
            "SELECT role, content FROM messages WHERE session_id = ? AND role IN ('user', 'assistant') AND active = 1 AND display_kind IS NULL ORDER BY id DESC LIMIT 40",
            (chat.id,),
        )
        return next(((role, text) for role, content in rows if (text := plain_text(content))), ("", ""))


class ClaudeChats:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path.home() / ".claude" / "projects"
        self.cache: dict[Path, tuple[tuple[int, int], Chat | None, tuple[str, str]]] = {}

    def parse(self, path: Path, at: float) -> tuple[Chat | None, tuple[str, str]]:
        title = first = cwd = entry = ""
        last = ("", "")
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                kind = data.get("type")
                if kind in ("custom-title", "ai-title"):
                    title = str(data.get("customTitle") or data.get("aiTitle") or title)
                if kind not in ("user", "assistant") or data.get("isMeta") or data.get("isSidechain"):
                    continue
                entry = entry or str(data.get("entrypoint") or "")
                cwd = cwd or str(data.get("cwd") or "")
                message = data.get("message")
                text = plain_text(message.get("content")) if isinstance(message, dict) else ""
                if not text or text.startswith("<"):
                    continue
                first = first or (text if kind == "user" else "")
                last = (kind, text)
        if entry == "sdk-cli" or not last[1]:
            return None, last
        return Chat("claude", path.stem, headline(title or first) or "Sin título", at, cwd), last

    def scan(self) -> list[tuple[Chat, tuple[str, str]]]:
        out = []
        for path in self.root.glob("*/*.jsonl"):
            try:
                info = path.stat()
                stamp = (info.st_mtime_ns, info.st_size)
                hit = self.cache.get(path)
                if hit is None or hit[0] != stamp:
                    hit = (stamp, *self.parse(path, info.st_mtime))
                    self.cache[path] = hit
            except OSError:
                continue
            if hit[1] is not None:
                out.append((hit[1], hit[2]))
        return sorted(out, key=lambda x: x[0].at, reverse=True)[:MAX_CHATS]

    def chats(self) -> list[Chat]:
        return [c for c, _ in self.scan()]

    def last(self, chat: Chat) -> tuple[str, str]:
        return next((last for c, last in self.scan() if c.id == chat.id), ("", ""))


def run_claude(chat: Chat, text: str) -> str:
    cli = claude_cli()
    if not cli:
        raise AgentError("no encontré Claude Code en esta PC")
    if not Path(chat.cwd or "?").is_dir():
        raise AgentError("ya no existe la carpeta de ese chat")
    env = {k: v for k, v in os.environ.items() if k not in INHERITED}
    try:
        done = subprocess.run(
            [cli, "-p", "--resume", chat.id], input=text.encode("utf-8"), cwd=chat.cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=CLAUDE_LIMIT, creationflags=HIDDEN
        )
    except subprocess.TimeoutExpired:
        raise AgentError("Claude tardó demasiado") from None
    except OSError:
        raise AgentError("no pude abrir Claude Code") from None
    if done.returncode:
        raise AgentError("Claude no pudo contestar. Revisa tu sesión o tu límite de uso")
    return done.stdout.decode("utf-8", "replace").strip()


HermesOrder = Callable[[str, str, str], Awaitable[None]]


class Agents:
    def __init__(self, hermes: HermesChats | None = None, claude: ClaudeChats | None = None, run=run_claude, clock=time.time) -> None:
        self.sources = {"hermes": hermes or HermesChats(), "claude": claude or ClaudeChats()}
        self.run = run
        self.clock = clock
        self.hermes_order: HermesOrder | None = None
        self.announce: Callable[[str, bool], Awaitable[None]] | None = None
        self.working: dict[str, asyncio.Task] = {}

    async def chats(self, app: str) -> list[Chat]:
        if app not in self.sources:
            raise AgentError("solo conozco Hermes y Claude")
        return await asyncio.to_thread(self.sources[app].chats)

    async def find(self, app: str, name: str) -> Chat:
        return pick(await self.chats(app), name)

    async def overview(self, app: str) -> str:
        chats = await self.chats(app)
        if not chats:
            return f"No hay chats de {NAMES[app]}."
        return f"{NAMES[app]}: " + "; ".join(f"{c.title} ({ago(self.clock() - c.at)})" for c in chats[:5])

    async def read(self, app: str, name: str) -> str:
        chat = await self.find(app, name)
        role, text = await asyncio.to_thread(self.sources[app].last, chat)
        if not text:
            return f"«{chat.title}» no tiene mensajes."
        who = NAMES[app] if role == "assistant" else "Tú"
        return f"«{chat.title}», {ago(self.clock() - chat.at)}. {who}: {gist(text)}"

    async def write(self, app: str, chat: Chat, text: str) -> str:
        text = text[:MAX_TEXT]
        if app == "hermes":
            await self.order("write", chat.id, text)
            return f"Listo, se lo escribí a Hermes en «{chat.title}»."
        task = self.working.get(chat.id)
        if (task and not task.done()) or self.clock() - chat.at < CLAUDE_BUSY:
            raise AgentError(f"Claude sigue trabajando en «{chat.title}». Espera a que acabe")
        self.working[chat.id] = asyncio.create_task(self.work(chat, text))
        return f"Listo, Claude ya está con eso en «{chat.title}». Te aviso cuando acabe."

    async def work(self, chat: Chat, text: str) -> None:
        try:
            line, ok = f"Claude en «{chat.title}»: {gist(await asyncio.to_thread(self.run, chat, text))}", True
        except AgentError as e:
            line, ok = f"{e}.", False
        except Exception as e:
            log.warning("claude falló: %s", type(e).__name__)
            line, ok = "Claude no pudo contestar.", False
        self.working.pop(chat.id, None)
        if self.announce:
            await self.announce(line[:1].upper() + line[1:], ok)

    async def order(self, op: str, session: str, text: str = "") -> None:
        if self.hermes_order is None:
            raise AgentError("no veo a Hermes abierto")
        await self.hermes_order(op, session, text)

    async def stop(self, app: str, name: str) -> str:
        if app != "hermes":
            raise AgentError("solo puedo detener chats de Hermes")
        chat = await self.find(app, name) if name else None
        await self.order("stop", chat.id if chat else "")
        return f"Listo, detuve «{chat.title}»." if chat else "Listo, detuve a Hermes."

    async def open(self, app: str, name: str) -> str:
        if app != "hermes":
            raise AgentError("solo puedo abrir chats de Hermes")
        chat = await self.find(app, name)
        await self.order("open", chat.id)
        return f"Listo, abrí «{chat.title}»."
