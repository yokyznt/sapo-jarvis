import asyncio
import base64
import json
import logging
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .config import home_dir
from .pc import norm
from .vault import load_json, protect, save_json, unprotect

log = logging.getLogger("sapo.whatsapp")

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SEND_TIMEOUT = 25.0
LINK_TIMEOUT = 180.0
ROOM = 270
SESSION = "sesion.db"
SEALED = "sesion.sello"
FRESH = 120
LINE_LIMIT = 32 * 1024 * 1024
FATAL = {
    "out": "WhatsApp cerró la sesión desde el teléfono. Vuelve a vincularla.",
    "ban": "WhatsApp limitó la cuenta por un tiempo. Apagué la conexión.",
    "old": "WhatsApp pide una versión más nueva del Sapo.",
}


class WhatsAppError(Exception):
    pass


def folder() -> Path:
    return home_dir() / "whatsapp"


MYSELF = re.compile(r"(?:mi|yo|mi mismo|yo mismo|mi (?:mismo |propio )?(?:numero|chat|whatsapp)(?: (?:mismo|propio|personal|de notas))?|(?:mi |mis |el chat de |las )?notas(?: (?:personales|mias))?|(?:el )?chat conmigo(?: mismo)?|conmigo(?: mismo)?)")


def is_group(jid: str) -> bool:
    return jid.endswith("@g.us")


class Chats:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS chats(jid TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', ts INTEGER NOT NULL DEFAULT 0, unread INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS people(jid TEXT PRIMARY KEY, name TEXT NOT NULL, saved INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS lids(lid TEXT PRIMARY KEY, jid TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS msgs(chat TEXT NOT NULL, id TEXT NOT NULL, sender TEXT NOT NULL, mine INTEGER NOT NULL, ts INTEGER NOT NULL, text TEXT NOT NULL, PRIMARY KEY(chat, id));
            CREATE INDEX IF NOT EXISTS msgs_ts ON msgs(chat, ts);
            """
        )

    def close(self) -> None:
        self.db.close()

    def real(self, jid: str) -> str:
        if not jid.endswith("@lid"):
            return jid
        row = self.db.execute("SELECT jid FROM lids WHERE lid=?", (jid,)).fetchone()
        return row[0] if row else jid

    def link(self, pairs: list) -> None:
        for lid, jid in pairs:
            if not lid.endswith("@lid") or not jid.endswith("@s.whatsapp.net"):
                continue
            self.db.execute("INSERT OR REPLACE INTO lids VALUES(?,?)", (lid, jid))
            self.db.execute("UPDATE OR IGNORE msgs SET chat=? WHERE chat=?", (jid, lid))
            self.db.execute("DELETE FROM msgs WHERE chat=?", (lid,))
            old = self.db.execute("SELECT name, ts, unread FROM chats WHERE jid=?", (lid,)).fetchone()
            if old:
                self.chat(jid, *old)
                self.db.execute("DELETE FROM chats WHERE jid=?", (lid,))
            person = self.db.execute("SELECT name, saved FROM people WHERE jid=?", (lid,)).fetchone()
            if person:
                self.person(jid, person[0], bool(person[1]))
        self.db.commit()

    def person(self, jid: str, name: str, saved: bool = False) -> None:
        if jid and name:
            self.db.execute(
                "INSERT INTO people VALUES(?,?,?) ON CONFLICT(jid) DO UPDATE SET name=excluded.name, saved=excluded.saved WHERE excluded.saved>=people.saved",
                (self.real(jid), name, int(saved)),
            )

    def chat(self, jid: str, name: str = "", ts: int = 0, unread: int = -1) -> None:
        self.db.execute(
            "INSERT INTO chats VALUES(?,?,?,?) ON CONFLICT(jid) DO UPDATE SET name=CASE WHEN excluded.name='' THEN chats.name ELSE excluded.name END, ts=MAX(chats.ts, excluded.ts), unread=CASE WHEN ?<0 THEN chats.unread ELSE excluded.unread END",
            (self.real(jid), name or "", ts, max(0, unread), unread),
        )

    def add(self, items: list[dict[str, Any]], live: bool = False) -> list[dict[str, Any]]:
        fresh = []
        for m in items:
            if m.get("alt") and m["chat"].endswith("@lid"):
                self.link([[m["chat"], m["alt"]]])
            chat = self.real(m["chat"])
            new = self.db.execute("INSERT OR IGNORE INTO msgs VALUES(?,?,?,?,?,?)", (chat, m["id"], self.real(m["sender"]), int(m["mine"]), m["ts"], m["text"])).rowcount
            if m.get("name") and not m["mine"]:
                self.person(m["sender"] or chat, m["name"])
            self.chat(chat, ts=m["ts"])
            if live and new:
                self.db.execute("UPDATE chats SET unread=CASE WHEN ? THEN 0 ELSE unread+1 END WHERE jid=?", (int(m["mine"]), chat))
                if not m["mine"]:
                    fresh.append(m)
        self.db.commit()
        return fresh

    def notice(self, m: dict[str, Any]) -> dict[str, Any]:
        chat, group = self.real(m["chat"]), is_group(m["chat"])
        who = self.name(m["sender"] or chat)
        who = "Un número sin guardar" if who.startswith("+") else who
        where = self.name(chat) if group else ""
        return {"app": "WhatsApp", "title": f"{who} en {where}" if group else who, "text": m["text"], "at": datetime.fromtimestamp(m["ts"]).isoformat(), "group": group, "chat": where}

    def name(self, jid: str) -> str:
        jid = self.real(jid)
        table = "chats" if is_group(jid) else "people"
        row = self.db.execute(f"SELECT name FROM {table} WHERE jid=?", (jid,)).fetchone()
        if row and row[0]:
            return row[0]
        return "grupo sin nombre" if is_group(jid) else ("+" + jid.split("@")[0] if jid.endswith("@s.whatsapp.net") else "alguien")

    def recent(self, limit: int = 10, unread: bool = False) -> list[dict[str, Any]]:
        rows = self.db.execute(f"SELECT jid, ts, unread FROM chats WHERE ts>0 {'AND unread>0' if unread else ''} ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        return [{"jid": j, "name": self.name(j), "ts": ts, "unread": n, "last": self.messages(j, 1)} for j, ts, n in rows]

    def messages(self, jid: str, limit: int = 15) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT sender, mine, ts, text FROM msgs WHERE chat=? ORDER BY ts DESC, rowid DESC LIMIT ?", (self.real(jid), limit)).fetchall()
        return [{"who": "yo" if mine else self.name(sender or jid), "mine": bool(mine), "ts": ts, "text": text} for sender, mine, ts, text in reversed(rows)]

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        like = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = self.db.execute("SELECT chat, sender, mine, ts, text FROM msgs WHERE text LIKE ? ESCAPE '\\' ORDER BY ts DESC LIMIT ?", (like, limit)).fetchall()
        return [{"chat": self.name(c), "who": "yo" if mine else self.name(s or c), "ts": ts, "text": t} for c, s, mine, ts, t in rows]

    def groups(self) -> list[str]:
        return [n for (n,) in self.db.execute("SELECT name FROM chats WHERE jid LIKE '%@g.us' AND name<>''")]

    def find(self, query: str) -> list[tuple[str, str]]:
        digits = "".join(c for c in query if c.isdigit())
        if len(digits) >= 10 and not any(c.isalpha() for c in query):
            hits = [j for (j,) in self.db.execute("SELECT jid FROM people UNION SELECT jid FROM chats") if j.endswith("@s.whatsapp.net") and j.split("@")[0].endswith(digits[-10:])]
            return [(j, self.name(j)) for j in hits]
        whole = norm(query)
        only = whole.startswith("grupo ")
        whole = whole.removeprefix("grupo ")
        q = re.sub(r"^(?:(?:mi|mis|la|las|el|los|al|del|de|grupo) )+(?=.)", "", whole)
        if not q:
            return []
        seen: dict[str, tuple[int, int, str]] = {}
        rows = self.db.execute(
            "SELECT p.jid, p.name, p.saved, COALESCE(c.ts,0) FROM people p LEFT JOIN chats c ON c.jid=p.jid UNION ALL SELECT jid, name, 1, ts FROM chats WHERE jid LIKE '%@g.us' AND name<>''"
        ).fetchall()
        if only:
            rows = [r for r in rows if is_group(r[0])]
        for jid, name, saved, ts in rows:
            n = norm(name)
            words = n.split()
            score = 5 if n == whole else 4 if n == q else 3 if words[: len(q.split())] == q.split() else 2 if set(q.split()) <= set(words) else 1 if len(q) >= 3 and q in n else 0
            if score:
                seen[jid] = (score * 2 + int(saved), ts, name)
        if not seen and len(q) >= 4:
            near = {jid: (max(SequenceMatcher(None, x, norm(name)).ratio() for x in {q, whole}), ts, name) for jid, name, _, ts in rows}
            seen = {jid: (1, ts, name) for jid, (r, ts, name) in near.items() if r >= 0.8}
        if not seen:
            return []
        top = max(s for s, _, _ in seen.values())
        best = [(ts, jid, name) for jid, (s, ts, name) in seen.items() if s == top]
        return [(jid, name) for _, jid, name in sorted(best, reverse=True)]

    def seen(self, jid: str) -> None:
        self.db.execute("UPDATE chats SET unread=0 WHERE jid=?", (self.real(jid),))
        self.db.commit()


def command(path: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--whatsapp", str(path)]
    return [sys.executable, "-m", "sapo.wa_worker", str(path)]


Spawn = Callable[..., Awaitable[Any]]


class WhatsApp:
    def __init__(self, path: Path | None = None, spawn: Spawn = asyncio.create_subprocess_exec, clock: Callable[[], float] = time.monotonic):
        self.path = path or folder()
        self.spawn = spawn
        self.clock = clock
        self.status = "off"
        self.error = ""
        self.me = ""
        self.mine = ""
        self.qr = ""
        self.proc: Any = None
        self.store: Chats | None = None
        self.waiting: dict[str, asyncio.Future] = {}
        self.reader: asyncio.Task | None = None
        self.notify: Callable[[str, str], Awaitable[Any]] | None = None
        self.on_change: Callable[[], None] | None = None
        self.on_mail: Callable[[list[dict[str, Any]]], None] | None = None
        self.on_lost: Callable[[], Awaitable[Any]] | None = None
        self.on_live: Callable[[list[dict[str, Any]]], None] | None = None
        self.last_order = load_json(self.order_path).get("id")
        self.since = 0.0
        self.retry = 5.0
        self.next = 0.0

    @property
    def order_path(self) -> Path:
        return self.path / "orden.json"

    @property
    def linked(self) -> bool:
        return (self.path / "vinculada").exists()

    @property
    def ready(self) -> bool:
        return self.status == "on"

    def publish(self) -> None:
        if self.path.exists():
            save_json(self.path / "estado.json", {"status": self.status, "error": self.error, "qr": protect(self.qr) if self.qr else "", "linked": self.linked, "at": time.time()})

    def set(self, status: str, error: str = "") -> None:
        self.status, self.error = status, error
        if status != "qr":
            self.qr = ""
        self.publish()
        if self.on_change is not None:
            self.on_change()

    def seal(self) -> None:
        files = [p for p in self.path.glob(SESSION + "*") if p.is_file()]
        if not files:
            return
        try:
            pack = {p.name: base64.b64encode(p.read_bytes()).decode("ascii") for p in files}
            tmp = self.path / (SEALED + ".tmp")
            tmp.write_text(protect(json.dumps(pack)), encoding="ascii")
            tmp.replace(self.path / SEALED)
            for p in files:
                p.unlink()
        except OSError as e:
            log.warning("no pude cifrar la sesión de WhatsApp: %s", type(e).__name__)

    def unseal(self) -> None:
        sealed = self.path / SEALED
        if (self.path / SESSION).exists() or not sealed.exists():
            return
        pack = json.loads(unprotect(sealed.read_text(encoding="ascii")))
        for name, data in pack.items():
            if Path(name).name == name and name.startswith(SESSION):
                (self.path / name).write_bytes(base64.b64decode(data))

    async def start(self) -> None:
        if self.proc is not None:
            return
        self.path.mkdir(parents=True, exist_ok=True)
        if self.store is None:
            self.store = Chats()
        self.set("starting")
        self.since = self.clock()
        try:
            self.unseal()
        except (OSError, ValueError):
            self.set("error", "No pude abrir la sesión guardada. Desvincula y vuelve a conectar.")
            return
        try:
            self.proc = await self.spawn(
                *command(self.path), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, creationflags=HIDDEN, limit=LINE_LIMIT
            )
        except OSError as e:
            log.warning("no pude abrir WhatsApp: %r", e)
            self.set("error", "No pude iniciar la conexión con WhatsApp.")
            return
        self.reader = asyncio.create_task(self.read(self.proc))

    async def read(self, proc) -> None:
        try:
            async for raw in proc.stdout:
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                try:
                    await self.on(msg)
                except Exception as e:
                    log.warning("evento de WhatsApp ignorado: %s", type(e).__name__)
        finally:
            if self.proc is proc:
                await proc.wait()
                self.seal()
                self.proc = None
                for f in self.waiting.values():
                    if not f.done():
                        f.set_result({"ok": False, "error": "desconectado"})
                self.next = self.clock() + self.retry
                self.retry = min(300.0, self.retry * 2)
                if self.status not in ("error", "off"):
                    self.set("reconnecting" if self.linked else "off")

    async def on(self, msg: dict[str, Any]) -> None:
        ev, items = msg.get("ev"), msg.get("items") or []
        store = self.store
        if ev == "qr" and self.linked:
            log.warning("WhatsApp pide vincularse otra vez")
            await self.lose()
        elif ev == "qr":
            self.qr = str(msg.get("svg") or "")
            self.set("qr")
        elif ev == "on":
            (self.path / "vinculada").touch()
            self.me = str(msg.get("me") or self.me)
            self.retry = 5.0
            self.set("on")
        elif ev == "me":
            self.mine = str(msg.get("jid") or self.mine)
        elif ev == "off" and self.status == "on":
            self.set("reconnecting")
        elif ev in FATAL:
            if ev == "out":
                await self.lose()
            else:
                await self.stop()
                self.set("error", FATAL[ev])
        elif ev == "fail":
            log.warning("WhatsApp falló: %s", msg.get("error"))
        elif ev == "sent":
            f = self.waiting.pop(str(msg.get("op")), None)
            if f is not None and not f.done():
                f.set_result(msg)
        elif store is not None and ev == "lids":
            store.link(items)
        elif store is not None and ev in ("names", "contacts"):
            for it in items:
                store.person(it[0], it[1], bool(it[2]) if len(it) > 2 else False)
            store.db.commit()
        elif store is not None and ev == "chats":
            for c in items:
                store.chat(c["jid"], c["name"], c["ts"], c["unread"])
            store.db.commit()
        elif store is not None and ev == "msgs":
            added = store.add(items, live=bool(msg.get("live")))
            fresh = [m for m in added if time.time() - m["ts"] < FRESH]
            if fresh and self.on_mail is not None:
                self.on_mail([store.notice(m) for m in fresh])
            if msg.get("live") and self.on_live is not None:
                self.on_live([*fresh, *(m for m in items if m.get("mine"))])

    async def lose(self) -> None:
        await self.unlink(FATAL["out"], tell=False)
        if self.on_lost is not None:
            await self.on_lost()

    async def write(self, op: dict[str, Any]) -> None:
        if self.proc is None:
            raise WhatsAppError("WhatsApp no está conectado")
        self.proc.stdin.write((json.dumps(op, ensure_ascii=False) + "\n").encode("utf-8"))
        await self.proc.stdin.drain()

    async def send(self, jid: str, text: str) -> None:
        await self.post({"op": "send", "jid": jid, "text": text}, text, SEND_TIMEOUT)

    async def send_file(self, jid: str, path: Path) -> None:
        patience = SEND_TIMEOUT + 60 + path.stat().st_size / 200_000
        await self.post({"op": "file", "jid": jid, "path": str(path)}, f"[archivo] {path.name}", patience)

    async def post(self, op: dict[str, Any], text: str, patience: float) -> None:
        if not self.ready:
            raise WhatsAppError("WhatsApp no está conectado")
        oid = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self.waiting[oid] = future
        try:
            await self.write({**op, "id": oid})
            res = await asyncio.wait_for(future, patience)
        except TimeoutError:
            raise WhatsAppError("WhatsApp no confirmó el envío; revisa el chat antes de repetirlo") from None
        finally:
            self.waiting.pop(oid, None)
        if not res.get("ok"):
            raise WhatsAppError("WhatsApp no pudo enviar el mensaje")
        if self.store is not None:
            self.store.add([{"id": res.get("mid") or oid, "chat": op["jid"], "sender": "", "mine": True, "ts": int(res.get("ts") or time.time()), "text": text}], live=True)

    async def stop(self, forget: bool = False) -> None:
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            proc.stdin.write((json.dumps({"op": "logout" if forget else "stop"}) + "\n").encode())
            await proc.stdin.drain()
            await asyncio.wait_for(proc.wait(), 12 if forget else 4)
        except (TimeoutError, OSError):
            try:
                proc.kill()
                await proc.wait()
            except OSError:
                pass
        if not forget:
            self.seal()

    async def unlink(self, error: str = "", tell: bool = True) -> None:
        await self.stop(forget=tell)
        if self.store is not None:
            self.store.close()
            self.store = None
        self.me = self.mine = ""
        for _ in range(20):
            shutil.rmtree(self.path, ignore_errors=True)
            if not self.path.exists():
                break
            await asyncio.sleep(0.1)
        self.path.mkdir(parents=True, exist_ok=True)
        self.set("error" if error else "off", error)

    async def tick(self) -> None:
        order = load_json(self.order_path)
        if order.get("id") and order["id"] != self.last_order:
            self.last_order = order["id"]
            if order.get("op") == "link":
                await self.start()
            elif order.get("op") == "unlink":
                await self.unlink()
            elif order.get("op") == "cancel" and not self.linked:
                await self.stop()
                self.set("off")
        if self.proc is not None and not self.linked and self.clock() - self.since > LINK_TIMEOUT:
            await self.stop()
            self.set("error", "El código venció. Vuelve a intentarlo.")
        if self.proc is None and self.linked and self.status != "error" and self.clock() >= self.next:
            await self.start()

    async def run(self, every: float = 1.0) -> None:
        try:
            if self.path.exists():
                self.publish()
            while True:
                try:
                    await self.tick()
                except Exception as e:
                    log.warning("WhatsApp: %s", type(e).__name__)
                await asyncio.sleep(every)
        finally:
            await self.stop()

    def need(self) -> Chats:
        if self.store is None or not self.linked:
            raise WhatsAppError("WhatsApp no está vinculado. Se conecta en Preferencias, WhatsApp")
        return self.store

    def overview(self, unread: bool = False) -> str:
        chats = self.need().recent(8, unread)
        if not chats:
            return "no tienes mensajes sin leer en WhatsApp" if unread else "todavía no me llegan chats de WhatsApp"
        lines = []
        for c in chats:
            last = c["last"][-1] if c["last"] else None
            count = f" ({c['unread']})" if c["unread"] else ""
            lines.append(f"{c['name']}{count}" + (f": {short(last['text'], 60)}" if last else ""))
        return fit(lines)

    def conversation(self, who: str) -> str:
        jid, name = self.pick(who)
        msgs = self.need().messages(jid, 12)
        if not msgs:
            return f"no tengo mensajes de {name} desde que me conecté"
        lines = [f"{'Tú' if m['mine'] else m['who']} ({when(m['ts'])}): {short(m['text'], 160)}" for m in reversed(msgs)]
        return fit(lines, reverse=True)

    def lookup(self, query: str) -> str:
        if len(query) < 2:
            raise WhatsAppError("dime qué busco")
        hits = self.need().search(query)
        if not hits:
            return f"no encontré «{query}» en tus chats"
        return fit([f"{h['chat']} ({when(h['ts'])}): {short(h['text'], 80)}" for h in hits])

    def pick(self, who: str) -> tuple[str, str]:
        store = self.need()
        if MYSELF.fullmatch(norm(who)):
            if not self.mine:
                raise WhatsAppError("todavía no sé cuál es tu número; pídemelo otra vez en un momento")
            return self.mine, "tu propio chat"
        hits = store.find(who)
        if not hits:
            raise WhatsAppError(f"no encontré a {who} en tus chats ni contactos")
        if len(hits) > 1:
            names = list(dict.fromkeys(n for _, n in hits))
            if len(names) == 1:
                names = [f"{n} ({'grupo' if is_group(j) else 'termina en ' + j.split('@')[0][-4:]})" for j, n in hits]
            raise WhatsAppError(f"hay varios que coinciden con {who}: {', '.join(names[:5])}. Dime cuál")
        return hits[0]


def short(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def fit(lines: list[str], reverse: bool = False) -> str:
    out: list[str] = []
    for line in lines:
        if out and len(" · ".join([*out, line])) > ROOM:
            break
        out.append(line)
    return " · ".join(reversed(out) if reverse else out)


APP = r"(?:whatsapp|whats|wasap|guasap|wa)"
UNREAD = re.compile(r"\b(?:nuevos?|sin leer|pendientes)\b")
LIST = re.compile(rf"(?:que|cuales|cuantos|tengo|hay|lee|leeme|dime|revisa|checa|muestrame|ensename|ver)\b.*\b(?:mensajes|chats|mensaje|chat|{APP})\b.*")
WROTE = re.compile(rf"que (?:me )?(?:dijo|escribio|mando|puso|contesto|respondio) (.+?) (?:por|en|al) (?:el |mi )?{APP}")
WROTE_ME = re.compile(r"que me (?:escribio|mando|puso|contesto|respondio) (.+)")
READ = re.compile(rf"(?:lee|leeme|muestrame|ensename|revisa|checa|dime|ver) (?:el |mi |los |la |mis )?(?:ultimos? )?(?:chat|conversacion|mensajes?|{APP}) (?:de|con|del) (?:la |el |mi )?(.+?)(?: (?:por|en|de) (?:el |mi )?{APP})?")
SEARCH = re.compile(rf"busca(?:me)? (?:en (?:el |mi |mis )?(?:chats de )?{APP} (.+)|(.+) en (?:el |mi |mis )?(?:chats de )?{APP})")
ALL = re.compile(rf"(?:lee|leeme|muestrame|ensename|revisa|checa|dime|ver) (?:el |mi |los |la |mis )?(?:ultimos? )?(?:chats?|mensajes?)(?: nuevos| sin leer| pendientes)? (?:de|en) (?:el |mi )?{APP}")


def understand(sentence: str) -> tuple[str, dict[str, Any]] | None:
    t = norm(sentence)
    if re.search(r"\b(?:hermes|claude|discord|telegram|correo)\b", t):
        return None
    m = SEARCH.fullmatch(t)
    if m:
        return "whatsapp_search", {"query": m.group(1) or m.group(2)}
    if ALL.fullmatch(t):
        return "whatsapp_chats", {"unread": bool(UNREAD.search(t))}
    m = WROTE.fullmatch(t) or WROTE_ME.fullmatch(t) or READ.fullmatch(t)
    if m:
        return "whatsapp_read", {"who": m.group(1)}
    if LIST.fullmatch(t) and (re.search(rf"\b{APP}\b", t) or (UNREAD.search(t) and "mensaje" in t)):
        return "whatsapp_chats", {"unread": bool(UNREAD.search(t))}
    return None


def when(ts: int, now: datetime | None = None) -> str:
    d, now = datetime.fromtimestamp(ts), now or datetime.now()
    days = (now.date() - d.date()).days
    hour = f"{d:%H:%M}"
    return hour if days == 0 else f"ayer {hour}" if days == 1 else f"{d:%d/%m} {hour}"
