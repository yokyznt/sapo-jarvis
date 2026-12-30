import asyncio
import json
import logging
import random
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import datetime
from typing import Any

from .animo import Feeling, Giggle, Temper, feeds, unwey
from .attention import Attention, Foreground, stem
from .config import PROMPTS, LiveConfig, Macro, norm_phrase, static_config
from .facts import arithmetic, asks_fact, verified
from .gemini import GeminiError
from .llm import LLM
from .memory import Memory
from .personality import Persona, Reply, Sentences, clip, parse_reply, personal, settle
from .phrases import RecentPhrases
from .agent import Agent, es_alto
from .contexto import Ctx
from .despacho import despachar
from .intents import control, library_question, music, platform
from .listen import in_quiet, listen_state
from .recall import crutches, forget, learn, memo, relevant, stamp
from pathlib import Path

from .ambient import Ambient, asks_hermes_detail, failed, for_hermes, gist, join_names, laughing, project_of, short_name, toggle
from . import borrador, contesta, imagenes, lectura, linea, portapapeles, rapidas, recado, roblox, silencio, vista
from .avisos import lowered, sample
from .agentes import AgentError, Agents, Order, understand
from .ordenes import al_mando, es_platica, llama_cursor, sigue_cursor, suelta_cursor, te_toca
from .sinrepetir import Once, once
from .soltados import Dropped
from .protocol import MAX_SAY, action, calla, confirm, confirm_done, croak, feed, hermes_order, hermes_write, humor, next_id, quiet, say, say_end, say_part, say_start, thinking
from .ratelimit import RateLimiter
from .tools import EXACT, FOUND, SEEN, Result, Toolbox, clip_seconds, parse_yes_no, small_talk, wants_clip, wants_tools

log = logging.getLogger("sapo.brain")

Send = Callable[[dict[str, Any]], Awaitable[None]]
Capture = Callable[[Foreground], bytes]
Done = list[tuple[dict[str, Any], Result]]
INTERACTIONS = {"petted", "thrown"}
SPONTANEOUS = {"ignored"}
QUIET_CROAKS = {"petted": "feliz", "thrown": "sorpresa", "woke": "corto", "stole_cursor": "grunon", "moved_window": "doble"}
URGENT_WIN = {"battery_low", "offline"}
HERMES_WAIT = 40
MOVES = ("contesta", "sigue", "toca")
DRAFT_LIFE = 60.0
EDITING = 240.0
SHUT = 1800.0
WRITING = 3.5
ALOUD = 260
DROPPED = recado.Letter(net="")


class Spoken:
    def __init__(self) -> None:
        self.sid = ""
        self.parts: list[str] = []
        self.full = False
        self.gag = False
        self.once = Once()

    @property
    def text(self) -> str:
        return " ".join(self.parts)


def pieces(text: str, limit: int) -> list[str]:
    out: list[str] = []
    for part in re.split(r"(?<=[.!?…]) +", text):
        while len(part) > limit:
            cut = part.rfind(" ", 0, limit)
            cut = cut if cut > 0 else limit
            out.append(part[:cut])
            part = part[cut:].strip()
        if part:
            out.append(part)
    return out


TALKING = 60.0
POINTS_BACK = re.compile(r"\b(?:eso|esa|ese|esos|esas)\b")
SILENT_TOOLS = {"play_music", "media"}
BRACKETS = str.maketrans("[]", "()")
ACTION_TOOLS = {
    "play_music", "media", "open_app", "open_url", "web_search", "open_folder", "create_note", "clipboard_write",
    "window", "move_window", "undo", "minimize_all", "close_window", "take_screenshot", "lock_pc", "set_timer", "volume", "app_volume", "audio_output", "control_pc", "play_roblox",
}

class Brain:
    def __init__(
        self,
        llm: LLM,
        memory: Memory,
        persona: Persona,
        send: Send,
        rng: random.Random | None = None,
        history: int = 12,
        event_limiter: RateLimiter | None = None,
        auto_limiter: RateLimiter | None = None,
        llm_timeout: float = 60.0,
        min_delay: float = 120.0,
        max_delay: float = 360.0,
        tools: Toolbox | None = None,
        confirm_timeout: float = 30.0,
        max_calls: int = 12,
        config: LiveConfig | None = None,
        attention: Attention | None = None,
        capture: Capture | None = None,
        clock: Callable[[], float] = time.monotonic,
        style: Callable[[], str] | None = None,
        ambient: Ambient | None = None,
        ambient_state: Path | None = None,
        projects: list[str] | None = None,
    ):
        self.llm = llm
        self.ambient = ambient or Ambient(clock=clock)
        self.ambient_state = ambient_state
        self.shut_until = 0.0
        self.asked = ""
        self.ambient_off = bool(ambient_state is not None and ambient_state.is_file())
        self.hermes_seen = float("-inf")
        self.hermes_orders: dict[str, asyncio.Future] = {}
        self.away: Any = None
        self.dia: Any = None
        self.agents = Agents()
        self.agents.hermes_order = self.order_hermes
        self.agents.announce = self.agent_done
        self.clips: portapapeles.Clips | None = None
        self.learner: Any = None
        self.hermes_pending: list[str] = []
        self.projects = projects or []
        self.hermes_batch: list[tuple[str, bool]] = []
        self.hermes_texts: list[str] = []
        self.hermes_first = 0.0
        self.hermes_last = 0.0
        self.hermes_gap = 8.0
        self.hermes_window = 25.0
        self.hermes_task: asyncio.Task | None = None
        self.hermes_timer: Callable[[], float] = time.monotonic
        self.last_heard_chat = float("-inf")
        self.memory = memory
        self.persona = persona
        self.send = send
        self.rng = rng or random.Random()
        self.history = history
        self.event_limiter = event_limiter or RateLimiter(per_key=25, max_hits=4, window=60)
        self.auto_limiter = auto_limiter or RateLimiter(per_key=60, max_hits=12, window=3600)
        self.llm_timeout = llm_timeout
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.boredom = 0.0
        self.game = False
        self.lock = asyncio.Lock()
        self.tools = tools
        self.drops = Dropped(self)
        self.confirm_timeout = confirm_timeout
        self.max_calls = max_calls
        self.ctx = Ctx()
        self.agent = Agent(self.run_call, self.announce, lambda: self.clock(), max_pasos=max_calls)
        self.pending: dict[str, asyncio.Future] = {}
        self.draft: tuple[recado.Letter | None, float] = (None, 0.0)
        self.notes: dict[str, borrador.Note] = {}
        self.config = config or static_config()
        self.attention = attention
        self.capture = capture
        self.clock = clock
        self.temper = Temper(clock=lambda: self.clock())
        self.giggle = Giggle()
        self.humor = ("", 0.0)
        self.aside = False
        self.told_at = float("-inf")
        self.known = ""
        self.feeling = Feeling()
        self.recent = RecentPhrases(seed=memory.recent_said(50))
        self.last_spontaneous = float("-inf")
        self.gap = 0.0
        self.awaiting = False
        self.quiet_reason: str | None = None
        self.style = style
        self.estilo: Any = None
        self.contesta: Any = None
        self.on_change: list[Callable[[], None]] = []
        self.streaming: asyncio.Task | None = None
        self.silenced: asyncio.Task | None = None
        self.chat_history = 6
        self.chat_chars = 1200
        self.fact_chars = 700
        neutral = PROMPTS / f"{persona.lang}_tools.md"
        self.tools_prompt = neutral.read_text(encoding="utf-8") if neutral.is_file() else ""
        if tools is not None:
            tools.notify = self.remind
            tools.emit = self.relay

    async def handle(self, msg: dict[str, Any]) -> None:
        kind = msg["type"]
        if kind == "hello":
            await self.show_humor(True)
            return
        elif kind == "chat":
            await self.on_chat(msg["text"], follow=msg.get("follow", False))
        elif kind == "hand":
            hand = getattr(self.tools, "hand", None)
            if hand is not None:
                hand.at(msg["x"], msg["y"])
        elif kind == "cursor":
            await self.on_cursor()
        elif kind == "event" and msg["name"] == "file_drop":
            await self.on_file_drop(msg["path"])
        elif kind == "event" and msg["name"] == "win":
            await self.on_win(msg["what"])
        elif kind == "event":
            await self.on_event(msg["name"], msg.get("boredom", 0.0))
        elif kind == "file":
            await self.drops.handle(msg)
        elif kind == "confirm_reply":
            self.interacted()
            self.settle(msg["ok"], msg["id"], msg.get("text"))
        elif kind == "confirm_edit":
            self.hold(msg["id"], msg["on"])
        elif kind == "hush":
            self.hush()
        elif kind == "heard":
            await self.on_heard(msg["text"])
        elif kind == "hermes_status":
            self.hermes_seen = self.clock()
            waiting = self.hermes_orders.get(msg.get("rid", ""))
            if waiting is not None and not waiting.done():
                waiting.set_result(bool(msg.get("sent")))
        elif kind == "hermes_done":
            self.hermes_seen = self.clock()
            await self.on_hermes_done(msg["text"], msg.get("seconds", 0.0), msg.get("focused", False), msg.get("title", ""), msg.get("session", ""), msg.get("failed", False))
        elif kind == "hermes_ask":
            self.hermes_seen = self.clock()
            await self.on_hermes_ask(msg["title"], msg["session"])
        elif kind == "try_notice":
            alert, level, line = sample(msg["source"], self.config.avisos)
            await self.give_notice(alert, level, line, force=True)

    def listening_all(self) -> bool:
        return self.config.brain.ambient and not self.ambient_off

    def set_ambient(self, on: bool) -> None:
        self.ambient_off = not on
        if self.ambient_state is None:
            return
        try:
            if on:
                self.ambient_state.unlink(missing_ok=True)
            else:
                self.ambient_state.parent.mkdir(parents=True, exist_ok=True)
                self.ambient_state.write_text("off", encoding="utf-8")
        except OSError as e:
            log.info("no pude guardar el oído: %r", e)

    def hears_ambient(self) -> bool:
        return listen_state(self.config, datetime.now()) == "siempre"

    async def on_heard(self, text: str) -> None:
        if not self.listening_all() or not self.hears_ambient():
            return
        if silencio.calla(text):
            await self.shut_up(text)
        if self.shut():
            return
        text = " ".join(text.split())
        laugh = laughing(text)
        if len(text) < 6 and not laugh:
            return
        self.memory.add_heard(text)
        self.ambient.note(text)
        if self.quiet() or self.lock.locked() or self.pending or self.clock() - self.last_heard_chat < 25:
            return
        if laugh and self.ambient.laugh_due():
            self.ambient.laughed()
            await self.send(croak("feliz"))
            if self.config.brain.chatty and self.ambient.roast_due() and self.rng.random() < 0.5:
                await self.roast(text, laugh=True)
            return
        if not laugh and self.config.brain.chatty and self.ambient.roast_due() and len(text.split()) >= 4:
            await self.roast(text)

    async def roast(self, text: str, laugh: bool = False) -> bool:
        self.ambient.roast_gap = self.config.brain.roast_minutes * 60 * self.rng.uniform(0.8, 1.4)
        self.ambient.roasted()
        context = " | ".join(f"«{t}»" for t in self.ambient.recent(600, 6)[:-1])
        key = "ambient_laugh" if laugh else "ambient_roast"
        instruction = self.persona.strings[key].replace("{dijo}", text).replace("{antes}", context or "-")
        async with self.lock:
            reply = await self.think(self.build(instruction), lite=True, strict=True)
        if reply is None or not reply.say or reply.say.strip().lower().strip(".") in ("nada", "-", "pasa"):
            return False
        await self.deliver(reply)
        return True

    def hermes_alive(self) -> bool:
        return self.clock() - self.hermes_seen < 75

    async def on_hermes_done(self, text: str, seconds: float, focused: bool, title: str = "", session: str = "", broke: bool = False) -> None:
        if not self.config.brain.hermes:
            return
        if focused and seconds < 25:
            return
        self.hermes_texts = (self.hermes_texts + [text])[-5:]
        level = self.notice_level(self.config.avisos.hermes)
        broke = broke or failed(text)
        known = project_of(text, title, self.projects) or title
        done = "Quedó algo pendiente" if broke else "Terminó"
        await self.give_notice({"kind": "hermes", "app": "Hermes", "title": f"{done}: {known}" if known else done, "text": gist(text), "ref": session}, "no" if level == "no" else "notch")
        if level != "voz":
            return
        name = await self.hermes_project(text, title)
        now = self.hermes_timer()
        if not self.hermes_batch:
            self.hermes_first = now
        self.hermes_last = now
        self.hermes_batch.append((name, broke))
        if self.hermes_task is None or self.hermes_task.done():
            self.hermes_task = asyncio.create_task(self.hermes_wait())

    async def hermes_wait(self) -> None:
        while self.hermes_batch:
            due = min(self.hermes_last + self.hermes_gap, self.hermes_first + self.hermes_window)
            left = due - self.hermes_timer()
            if left <= 0:
                break
            await asyncio.sleep(min(left, 1.0))
        await self.hermes_flush()

    async def hermes_flush(self) -> None:
        batch, self.hermes_batch = self.hermes_batch, []
        if not batch:
            return
        names = join_names([n for n, _ in batch])
        key = "hermes_done_pending" if any(f for _, f in batch) else "hermes_done"
        line = self.persona.strings[key].replace("{proyecto}", names)
        line = " ".join(line.replace(" ,", ",").replace(" .", ".").split())
        if self.hushed():
            self.hermes_pending = (self.hermes_pending + [line])[-3:]
            return
        await self.say_hermes(line)

    async def on_hermes_ask(self, title: str, session: str) -> None:
        if not self.config.brain.hermes:
            return
        alert = {"kind": "ask", "app": "Hermes", "title": "Te está esperando", "text": title or "necesita que le contestes", "ref": session}
        await self.give_notice(alert, self.config.avisos.permiso, f"Hermes necesita que le contestes en {title}." if title else "Hermes necesita que le contestes.", "curious", keep=True)

    def hushed(self) -> bool:
        return self.quiet_cause() == "call" or self.callado() or in_quiet(self.config.voice.quiet_hours, datetime.now())

    def notice_level(self, level: str) -> str:
        return lowered(level, self.config.avisos.jugando) if self.quiet_cause() in ("game", "fullscreen") else level

    async def give_notice(self, alert: dict[str, Any], level: str, line: str = "", mood: str = "happy", keep: bool = False, force: bool = False) -> None:
        if not force:
            level = self.notice_level(level)
        if alert["kind"] == "reminder" and level == "no":
            level = "notch"
        if level == "no":
            return
        if self.away and not force and alert["kind"] in ("hermes", "ask"):
            self.away.note(alert["kind"], alert["app"])
        await self.send({"type": "notch_alert", "id": 0, "secs": self.config.avisos.segundos, **alert})
        if level == "notch" or not line:
            return
        if (self.hushed() or self.shut() and alert["kind"] != "reminder") and not force:
            if keep:
                self.hermes_pending = (self.hermes_pending + [clip(line, MAX_SAY)])[-3:]
            return
        await self.send(say(clip(line, MAX_SAY), mood, urgent=True))

    async def say_hermes(self, line: str) -> None:
        self.remember(Reply(line, "happy"))
        await self.send(say(line, "happy", urgent=True))

    async def hermes_project(self, text: str, title: str) -> str:
        name = project_of(text, title, self.projects)
        if name:
            return name
        try:
            raw = await asyncio.wait_for(self.llm.complete([{"role": "system", "content": self.persona.strings["hermes_summary"]}, {"role": "user", "content": text[:4000]}], lite=True), 8)
            return short_name(parse_reply(raw).say.strip('"'), 3)
        except Exception as e:
            log.info("no pude sacar el tema de Hermes: %r", e)
            return ""

    async def hermes_detail(self) -> Reply:
        if not self.hermes_texts:
            return Reply(self.persona.strings["hermes_nothing"], "neutral")
        body = "\n\n---\n\n".join(self.hermes_texts[-3:])
        short = gist(self.hermes_texts[-1])
        try:
            raw = await asyncio.wait_for(self.llm.complete([{"role": "system", "content": self.persona.strings["hermes_detail"]}, {"role": "user", "content": body[:8000]}], lite=True), 12)
            out = " ".join(parse_reply(raw).say.split()).strip('"')
            if out:
                short = out
        except Exception as e:
            log.info("no pude resumir a Hermes: %r", e)
        return Reply(clip(short, MAX_SAY), "happy")

    async def tell_hermes(self, body: str) -> Reply:
        if not self.hermes_alive():
            return Reply(self.persona.strings["hermes_offline"], "annoyed")
        await self.send(hermes_write(body))
        return Reply(self.persona.strings["hermes_sent"], "happy", "jump")

    async def order_hermes(self, op: str, session: str, text: str) -> None:
        if not self.hermes_alive():
            raise AgentError("no veo a Hermes abierto. Abre la app y vuelve a decírmelo")
        rid = uuid.uuid4().hex[:12]
        waiting = asyncio.get_running_loop().create_future()
        self.hermes_orders[rid] = waiting
        try:
            await self.send(hermes_order(op, rid, session, text))
            ok = await asyncio.wait_for(waiting, HERMES_WAIT)
        except TimeoutError:
            raise AgentError("Hermes no me contestó. Revisa ahí si llegó antes de repetirlo") from None
        finally:
            self.hermes_orders.pop(rid, None)
        if not ok:
            raise AgentError("Hermes no pudo hacerlo")

    async def agent_done(self, line: str, ok: bool) -> None:
        await self.send(say(line, "happy" if ok else "annoyed", private=True))

    async def on_clips(self, order: portapapeles.Order) -> Reply:
        assert self.clips is not None
        if self.game and order.op not in ("show", "list", "clear", "copy_text"):
            return self.canned("game_block")
        try:
            line, mood = await asyncio.to_thread(self.clips.run, order), "happy"
        except portapapeles.ClipError as e:
            line, mood = f"{e}"[:1].upper() + f"{e}"[1:] + ".", "annoyed"
        except OSError:
            line, mood = "El portapapeles está ocupado. Inténtalo otra vez.", "annoyed"
        return Reply(clip(line, MAX_SAY), mood, private=True)

    async def on_agents(self, order: Order) -> Reply:
        agents = self.agents
        try:
            if order.op == "list":
                line = await agents.overview(order.app)
            elif order.op == "read":
                line = await agents.read(order.app, order.name)
            elif order.op == "stop":
                line = await agents.stop(order.app, order.name)
            elif order.op == "open":
                line = await agents.open(order.app, order.name)
            elif order.name:
                line = await agents.write(order.app, await agents.find(order.app, order.name), order.body)
            else:
                chats = await agents.chats(order.app)
                if not chats:
                    raise AgentError("no hay chats de Claude en esta PC")
                if not await self.ask(f"¿Se lo escribo a Claude en «{chats[0].title}»?"):
                    return Reply("Va, no escribí nada.", "happy", private=True)
                line = await agents.write(order.app, chats[0], order.body)
        except AgentError as e:
            line = f"{e}"
            return Reply(clip(line[:1].upper() + line[1:] + ".", MAX_SAY), "annoyed", private=True)
        return Reply(clip(line, MAX_SAY), "happy", private=True)

    def hush(self) -> bool:
        task = self.streaming
        if task is None or task.done() or self.silenced is task:
            return False
        self.silenced = task
        task.cancel()
        return True

    def app_action(self) -> str | None:
        rules = getattr(self.config, "apps", ())
        att = self.attention
        if not rules or att is None or att.current is None or not self.config.brain.attention:
            return None
        process = att.current.process.replace("\\", "/").rsplit("/", 1)[-1].lower()
        for rule in rules:
            if rule.process in (process, stem(process)):
                return rule.action
        return None

    def shut(self) -> bool:
        return self.clock() < self.shut_until

    async def shut_up(self, text: str) -> None:
        self.shut_until = self.clock() + SHUT
        self.draft = (None, 0.0)
        self.hush()
        self.answer(False)
        await self.send(calla())
        await self.send(thinking(False))
        if toggle(text) is False:
            self.set_ambient(False)

    def callado(self) -> bool:
        return self.app_action() == "callado"

    def quiet(self) -> bool:
        return self.game or self.shut() or self.callado() or (self.attention is not None and self.config.brain.attention and self.attention.quiet)

    def quiet_cause(self) -> str | None:
        if self.game:
            return "game"
        if self.attention is None or not self.config.brain.attention:
            return None
        if self.attention.call:
            return "call"
        if self.attention.fullscreen:
            return "fullscreen"
        return None

    def heard_notes(self, query: str) -> list[str]:
        if not self.listening_all():
            return []
        out: list[str] = []
        recent = self.ambient.recent(3 * 3600, 8)
        if recent:
            out.append(self.persona.strings["heard_recent"].replace("{frases}", " | ".join(f"«{t}»" for t in recent)))
        if query:
            old = self.memory.search_heard(query, 4, skip_after=time.time() - 3 * 3600)
            if old:
                out.append(self.persona.strings["heard_old"].replace("{frases}", " | ".join(f"{stamp(datetime.fromtimestamp(ts))} «{t}»" for ts, t in old)))
        return out

    async def sync_quiet(self) -> None:
        cause = self.quiet_cause()
        if cause == "game" and self.attention is not None and self.config.brain.attention and self.attention.call:
            cause = "call"
        if self.hermes_pending and not self.hushed() and not self.shut():
            pending, self.hermes_pending = self.hermes_pending, []
            for line in pending:
                await self.say_hermes(line)
        if cause == self.quiet_reason:
            return
        if cause is None:
            await self.send(quiet(False, self.quiet_reason or "game"))
        else:
            await self.send(quiet(True, cause))
        self.quiet_reason = cause
        self.changed()

    def changed(self) -> None:
        for listener in list(self.on_change):
            try:
                listener()
            except Exception as e:
                log.warning("aviso de cambio falló: %r", e)

    def interacted(self) -> None:
        self.awaiting = False

    def spontaneous_ok(self) -> bool:
        if not self.config.brain.chatty or self.quiet() or self.awaiting:
            return False
        return self.clock() - self.last_spontaneous >= self.gap

    def spoke(self) -> None:
        self.last_spontaneous = self.clock()
        self.gap = self.config.brain.comment_minutes * 60 * self.rng.uniform(0.85, 1.5)
        self.awaiting = True

    def activity(self) -> str:
        if self.attention is None or not self.config.brain.attention:
            return ""
        return self.persona.activity_text(self.attention.describe())

    def build(self, instruction: str | None = None) -> list[dict[str, Any]]:
        personality = self.config.brain.personality
        style = self.style() if personality == "como_yo" and self.style is not None else ""
        system = self.persona.system_prompt(self.memory.facts(20) + self.heard_notes(instruction or ""), datetime.now(), personality, self.activity(), style, self.config.brain.accent)
        messages = [{"role": "system", "content": system}]
        for role, text in self.memory.recent_messages(self.history):
            if role == "user":
                messages.append({"role": "user", "content": text})
            elif role == "sapo":
                messages.append({"role": "assistant", "content": json.dumps({"say": unwey(text)}, ensure_ascii=False)})
        if instruction:
            messages.append({"role": "user", "content": instruction})
        return messages

    def chat_messages(self, instruction: str) -> list[dict[str, Any]]:
        personality = self.config.brain.personality
        style = self.style() if personality == "como_yo" and self.style is not None else ""
        known = [f for f in self.memory.all_facts() if not instruction.startswith(f.split(") ", 1)[-1])]
        picked = relevant(instruction, known) + list(reversed(known))
        facts: list[str] = []
        used = 0
        for fact in picked:
            if fact in facts:
                continue
            if used + len(fact) > self.fact_chars:
                break
            facts.append(fact)
            used += len(fact)
        names = self.spotify_names()
        if names:
            facts.append(f"En su Spotify tiene (dilo completo si te pregunta): {names[:2500]}")
        facts.extend(self.heard_notes(instruction))
        system = self.persona.chat_prompt(facts, datetime.now(), personality, self.activity(), style, self.avoid(), self.config.brain.accent)
        past: list[dict[str, Any]] = []
        used = 0
        for role, text in reversed(self.memory.recent_messages(self.chat_history)):
            if role not in ("user", "sapo"):
                continue
            text = clip(text if role == "user" else unwey(text) or "Ajá.", 300)
            if used + len(text) > self.chat_chars:
                break
            past.append({"role": "user" if role == "user" else "assistant", "content": text})
            used += len(text)
        return [{"role": "system", "content": system}, *reversed(past), {"role": "user", "content": instruction}]

    def avoid(self) -> str:
        said = [t for r, t in self.memory.recent_messages(20) if r == "sapo"]
        return ", ".join(c for c in crutches(said) if c != "wey")

    @staticmethod
    def noted(text: str) -> str:
        note = verified(text)
        return text if note is None else f"{text}\n\n[{note}]"

    async def ask_llm(self, messages: list[dict[str, Any]], lite: bool) -> Reply:
        raw = await asyncio.wait_for(self.llm.complete(messages, lite=lite), self.llm_timeout)
        return parse_reply(raw)

    async def fresh(self, messages: list[dict[str, Any]], lite: bool = False, strict: bool = False) -> Reply:
        reply = await self.ask_llm(messages, lite)
        seen = self.recent.match(reply.say) if reply.say else None
        if seen is None:
            return reply
        log.info("frase repetida, regenero")
        again = await self.ask_llm(messages + [{"role": "user", "content": self.persona.retry_prompt(seen)}], lite)
        if again.say and not self.recent.repeats(again.say):
            return again
        if strict:
            return Reply("", reply.mood, reply.action)
        return again if again.say else reply

    async def think(self, messages: list[dict[str, Any]], lite: bool = False, strict: bool = False) -> Reply | None:
        await self.send(thinking(True))
        try:
            return await self.fresh(messages, lite, strict)
        except Exception as e:
            log.warning("el LLM falló: %r", e)
            return None
        finally:
            await self.send(thinking(False))

    def learn(self, text: str) -> str:
        gone = forget(text)
        if gone:
            n = self.memory.forget(gone)
            return self.persona.strings["forgot"].replace("{n}", str(n)).replace("{que}", gone)
        fact = learn(text, datetime.now())
        if fact and self.memory.add_fact(fact):
            log.info("memoria nueva")
            if memo(text):
                return self.persona.strings["saved"].replace("{dato}", fact)
        return ""

    def fast(self, text: str) -> list[dict[str, Any]] | None:
        names = getattr(self.tools, "tools", None)
        if not self.config.brain.router or names is None:
            return None
        return despachar(text, names, self.ctx)

    def instant(self, text: str) -> list[dict[str, Any]] | None:
        call = rapidas.wants(text) if self.config.brain.router else None
        return [{"function": {"name": call[0], "arguments": call[1]}}] if call and call[0] in getattr(self.tools, "tools", {}) else None

    def plays(self, text: str) -> dict[str, Any] | None:
        return roblox.wants(text) if getattr(self.tools, "player", None) is not None else None

    def sees(self, text: str) -> vista.Look | None:
        eyes = getattr(self.tools, "vista", None)
        if eyes is None:
            return None
        look = vista.wants(text, eyes.fresh)
        if look is None or look.mode == "dejar" and not eyes.watching:
            return None
        if self.aside and not look.named:
            return None
        if not look.named and POINTS_BACK.search(vista.flat(text)) and self.clock() - self.told_at < TALKING:
            return None
        return look

    async def watch_notice(self, text: str) -> None:
        await self.give_notice({"kind": "notice", "app": "Sapo", "title": "Ya pasó", "text": text}, "notch" if self.hushed() else "voz", text, force=True)

    async def disk_notice(self, text: str) -> None:
        await self.give_notice({"kind": "notice", "app": "Sapo", "title": "Ya revisé el disco", "text": text}, "notch" if self.hushed() else "voz", "Ya revisé el disco; te dejé el resultado en el notch.", force=True)

    async def game_notice(self, title: str, text: str, aloud: bool) -> None:
        await self.give_notice({"kind": "notice", "app": "Roblox", "title": title, "text": text}, "voz" if aloud and not self.hushed() else "notch", text, force=True)

    def looks(self, text: str) -> str:
        if "look_up" not in (getattr(self.tools, "tools", None) or {}):
            return ""
        query = linea.wants(text)
        if query:
            return query
        last = [(who, said) for who, said in self.memory.recent_messages(5) if said != text]
        asked = next((said for who, said in reversed(last) if who == "user"), "")
        if asked and linea.repeats(text, last[-1][1] if last[-1][0] == "sapo" else ""):
            return linea.wants(asked) or linea.flat(asked)
        return ""

    def pictures(self, text: str) -> dict[str, Any] | None:
        if "show_images" not in (getattr(self.tools, "tools", None) or {}):
            return None
        asked = imagenes.wants(text)
        return None if asked is None else {"query": asked[0], "more": asked[1]}

    def steers(self, text: str) -> str:
        hand = getattr(self.tools, "hand", None)
        if hand is None or hand.busy:
            return ""
        asked = hand.waiting()
        if asked is not None:
            if suelta_cursor(text, not asked.goal):
                return "suelta"
            if llama_cursor(text):
                return "llama"
            aside = "?" in text or es_platica(text) or asked.goal and (self.fast(text) is not None or self.pictures(text) is not None or bool(self.looks(text)))
            if not aside:
                return "contesta"
        if hand.unfinished() is not None and sigue_cursor(text):
            return "sigue"
        if te_toca(text):
            return "toca" if self.owed(text) else "llama"
        return "llama" if llama_cursor(text) else ""

    def owed(self, text: str) -> str:
        return next((said for who, said in reversed(self.memory.recent_messages(6)) if who == "user" and said != text and not te_toca(said)), "")

    async def steer(self, move: str, text: str) -> Done:
        hand = self.tools.hand
        goal, app = text, ""
        if move == "contesta":
            goal, app = hand.answered(al_mando(text) or text)
        elif move == "sigue":
            goal, app = hand.again() or (text, "")
        elif move == "toca":
            goal = f"{self.owed(text)} (te pide que lo hagas tú en su compu)"
        return await self.agent.correr([{"function": {"name": "control_pc", "arguments": {"goal": goal, "app": app}}}])

    async def on_cursor(self) -> None:
        self.interacted()
        hand = getattr(self.tools, "hand", None)
        if hand is None:
            await self.deliver(Reply("Ahorita no tengo mi cursor a la mano.", "annoyed"))
            return
        if hand.stop():
            self.agent.cancelar()
            return
        self.last_heard_chat = self.clock()
        await self.deliver(Reply(hand.wonder(), "curious", listen=True))

    def route(self, text: str) -> str:
        if self.steers(text) in MOVES or self.instant(text) is not None:
            return "tools"
        if self.sees(text) is not None:
            return "tools"
        if memo(text) or forget(text) or library_question(text):
            return "chat"
        if self.pictures(text) is not None:
            return "tools"
        if self.tools is not None and wants_clip(text):
            return "clip"
        if arithmetic(text) is not None:
            return "calc"
        if self.looks(text):
            return "tools"
        if self.tools is not None and (self.plays(text) or self.fast(text) is not None):
            return "tools"
        if self.tools is not None and wants_tools(text, self.persona.strings["tool_words"]) and not small_talk(text):
            return "tools"
        return "chat"

    def spotify_names(self) -> str:
        sp = getattr(self.tools, "spotify", None) if self.tools is not None else None
        try:
            return sp.names() if sp is not None else ""
        except Exception:
            return ""

    def neutral(self, text: str) -> list[dict[str, Any]]:
        names = self.spotify_names()
        system = self.tools_prompt + (f"\nBiblioteca de Spotify del usuario (para play_music usa el nombre tal cual): {names}" if names else "")
        return [{"role": "system", "content": system}, {"role": "user", "content": text}]

    async def act(self, text: str) -> Done:
        assert self.tools is not None
        self.agent.motivo = None
        move = self.steers(text)
        if move in MOVES:
            return await self.steer(move, text)
        quick = self.instant(text)
        if quick is not None:
            return await self.agent.correr(quick)
        look = self.sees(text)
        if look is not None:
            return await self.agent.correr([{"function": {"name": "screen", "arguments": {"question": text, "mode": look.mode}}}])
        shown = self.pictures(text)
        if shown is not None:
            return await self.agent.correr([{"function": {"name": "show_images", "arguments": shown}}])
        play = self.plays(text)
        if play is not None:
            return await self.agent.correr([{"function": {"name": "play_roblox", "arguments": play}}])
        query = self.looks(text)
        if query:
            return await self.agent.correr([{"function": {"name": "look_up", "arguments": {"query": query}}}])
        song = music(text)
        knob = control(text)
        fast = None if song is not None or knob is not None else self.fast(text)
        if fast is not None:
            calls = fast
        elif song is not None:
            calls = [{"function": {"name": "play_music", "arguments": song}}]
        elif knob is not None:
            calls = [{"function": {"name": "media", "arguments": {"action": knob}}}]
        else:
            msg = await asyncio.wait_for(self.llm.chat_tools(self.neutral(text), self.tools.specs()), self.llm_timeout)
            calls = [c for c in msg.get("tool_calls") or [] if (c.get("function") or {}).get("name") in self.tools.tools]
        said = platform(text)
        for c in calls:
            fn = c["function"]
            if fn["name"] == "play_music":
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        args = {}
                args["where"] = said
                fn["arguments"] = args
        return await self.agent.correr(calls)

    async def run_call(self, call: dict[str, Any]) -> Result:
        assert self.tools is not None
        fn = call["function"]
        result = await self.tools.run(fn["name"], fn.get("arguments") or {}, game=self.game, ask=self.ask)
        log.info("herramienta %s: %s", fn["name"], "ok" if result.ok else "falló")
        self.ctx.tras(fn["name"], fn.get("arguments"), result.ok)
        return result

    async def announce(self, line: str) -> None:
        await self.send(say(line, "happy"))

    async def attempt(self, text: str) -> Done:
        try:
            return await self.act(text)
        except Exception as e:
            log.warning("la pasada de herramientas falló: %r", e)
            return []

    def secret(self, done: Done) -> Reply | None:
        tools = getattr(self.tools, "tools", {})
        if not any(getattr(tools.get(c["function"]["name"]), "private", False) for c, _ in done):
            return None
        if any(r.blocked for _, r in done):
            return self.canned("game_block")
        text = "; ".join(r.text.removeprefix("ok:").removeprefix("error:").strip() for _, r in done)
        return Reply(clip(text[:1].upper() + text[1:]), "happy" if all(r.ok for _, r in done) else "annoyed", private=True, aloud=all(rapidas.aloud(c) for c, _ in done))

    def verdict(self, done: Done) -> Reply | None:
        secret = self.secret(done)
        if secret is not None:
            return secret
        stop = {"cancelado": "Va, me detengo.", "pasos": "Hasta aquí llegué, ya fueron demasiados pasos.", "tiempo": "Ya me tardé demasiado, lo dejo ahí."}.get(self.agent.motivo or "")
        if stop is not None:
            return Reply(stop, "happy" if self.agent.motivo == "cancelado" else "annoyed")
        if any(r.blocked for _, r in done):
            return self.canned("game_block")
        if done and all(r.ok and r.text.startswith(SEEN) for _, r in done):
            return Reply(clip(" ".join(r.text.removeprefix(SEEN) for _, r in done), vista.MAX_ANSWER), "curious")
        if done and all(r.ok and r.text.startswith(EXACT) for _, r in done):
            hand = getattr(self.tools, "hand", None)
            wonders = hand is not None and done[-1][0]["function"]["name"] == "control_pc" and hand.waiting() is not None
            return Reply(clip(" ".join(r.text.removeprefix(EXACT) for _, r in done)), "curious" if wonders else "happy", listen=wonders)
        if done and not any(r.ok for _, r in done):
            reason = done[0][1].text.removeprefix("error: ").strip()
            return self.canned("tool_failed", motivo=reason or "algo falló")
        return None

    def confirm(self, done: Done) -> Reply | None:
        if not done or not all(r.ok for _, r in done) or not all(c["function"]["name"] in ACTION_TOOLS for c, _ in done):
            return None
        bits = []
        for _, r in done:
            t = r.text.removeprefix("ok:").strip().rstrip(".")
            if t:
                bits.append(t)
        if all(c["function"]["name"] in SILENT_TOOLS for c, _ in done):
            return Reply("", "happy", "dance")
        start = self.rng.choice(self.persona.strings["done"])
        return Reply(clip(f"{start} {'; '.join(bits)}." if bits else start), "happy")

    def tool_note(self, done: Done) -> str:
        if not done:
            return self.persona.strings["tool_none"]
        if all(r.ok and r.text.startswith(FOUND) for _, r in done):
            found = " | ".join(r.text.removeprefix(FOUND) for _, r in done)
            return self.persona.strings["tool_web"].replace("{hoy}", datetime.now().date().isoformat()).replace("{resultados}", found.translate(BRACKETS))
        lines = [f"{c['function']['name']}: {r.text}" if r.ok else f"{c['function']['name']}: NO SE PUDO ({r.text})" for c, r in done]
        return self.persona.strings["tool_said"].replace("{resultados}", "; ".join(lines))

    async def think_tools(self, text: str, messages: list[dict[str, Any]]) -> Reply | None:
        await self.send(thinking(True))
        try:
            done = await self.attempt(text)
            verdict = self.verdict(done)
            if verdict is not None:
                return verdict
            if not done:
                return await self.fresh(messages[:-1] + [{"role": "user", "content": f"{messages[-1]['content']}\n\n[{self.tool_note(done)}]"}])
            calls = [c for c, _ in done]
            messages = messages + [{"role": "assistant", "content": "", "tool_calls": calls}]
            messages += [{"role": "tool", "tool_name": c["function"]["name"], "content": r.text} for c, r in done]
            messages.append({"role": "user", "content": self.persona.strings["tool_wrap"]})
            reply = await self.fresh(messages)
            return reply if reply.say else self.canned("done")
        except Exception as e:
            log.warning("el LLM con herramientas falló: %r", e)
            return None
        finally:
            await self.send(thinking(False))

    def mailing(self, text: str) -> recado.Letter | None:
        if "whatsapp_send" not in getattr(self.tools, "tools", {}):
            return None
        letter = recado.wants(text)
        draft, at = self.draft
        if letter is not None or draft is None:
            return letter
        self.draft = (None, 0.0)
        if self.clock() - at > DRAFT_LIFE or self.fast(text) is not None:
            return None
        return recado.fill(draft, text) or DROPPED

    async def mail(self, letter: recado.Letter) -> Reply:
        self.draft = (None, 0.0)
        if letter is DROPPED:
            return Reply("Va, no mando nada.", "happy")
        wa = self.tools.whatsapp if letter.net == "whatsapp" else None
        if wa is not None and not wa.linked:
            await self.tools.open_prefs("whatsapp")
            return Reply("WhatsApp no está vinculado. Te abrí Preferencias: escanea el código con tu celular y me lo vuelves a pedir.", "annoyed")
        if wa is not None and wa.store is not None:
            letter = recado.unglue(letter, wa.store.groups())
        if letter.lacks:
            self.draft = (letter, self.clock())
            if letter.lacks == "to":
                return Reply("¿A qué grupo?" if letter.group else "¿A quién se lo mando?", "curious", listen=True)
            return Reply("¿Qué les digo?" if letter.group else "¿Qué le digo?", "curious", listen=True)
        await self.send(thinking(True))
        if letter.write:
            text = await self.pen(letter.write, letter.group)
            if self.shut():
                return Reply("", "happy")
            letter = replace(letter, text=text or letter.text, write="")
            if not letter.text:
                await self.send(thinking(False))
                self.draft = (letter, self.clock())
                return Reply("¿Qué les digo?" if letter.group else "¿Qué le digo?", "curious", listen=True)
        name, args = letter.call()
        try:
            async with self.lock:
                done = await self.agent.correr([{"function": {"name": name, "arguments": args}}])
        finally:
            await self.send(thinking(False))
        result = done[-1][1] if done else None
        if result is not None and result.ok:
            return Reply("Va, no mandé nada." if "no mandé" in result.text else "Listo, ya lo mandé.", "happy")
        if result is not None and "no encontré a" in result.text:
            self.draft = (replace(letter, to=""), self.clock())
            return Reply("No encontré ese grupo. ¿Cómo se llama?" if letter.group else "No encontré ese chat. ¿Cómo se llama?", "curious", listen=True)
        if result is not None and "Dime cuál" in result.text:
            self.draft = (replace(letter, to=""), self.clock())
        return self.verdict(done) or self.canned("tool_failed", motivo="no pude mandarlo")

    def aloud(self, note: borrador.Note) -> str:
        said, body = silencio.flat(self.asked), silencio.flat(note.body)
        if body and body in said:
            return "¿Lo mando?"
        return f"Le puse: {note.body.rstrip('.')}{'' if note.body.endswith(('?', '!', '…')) else '.'} ¿Lo mando?" if len(note.body) <= ALOUD else "Te lo dejé escrito. ¿Lo mando?"

    async def ask(self, question: str, spoken: str = "") -> bool:
        cid = uuid.uuid4().hex[:8]
        note = question if isinstance(question, borrador.Note) else None
        if note is not None:
            self.notes[cid] = note
        aloud: str | None = self.aloud(note) if note is not None else spoken
        await self.send(thinking(False))
        try:
            while True:
                future = asyncio.get_running_loop().create_future()
                self.pending[cid] = future
                wait = self.confirm_timeout if note is None else EDITING if note.held else self.confirm_timeout * 2
                if aloud is not None:
                    await self.send(confirm(cid, question if note is None else note.asks, aloud, note.card(wait) if note is not None else None))
                aloud = await asyncio.wait_for(future, wait)
                if isinstance(aloud, bool):
                    return aloud
        except TimeoutError:
            return False
        finally:
            self.pending.pop(cid, None)
            self.notes.pop(cid, None)
            await self.send(confirm_done(cid))
            await self.send(thinking(True))

    def settle(self, ok: bool, cid: str, text: str | None = None) -> None:
        note = self.notes.get(cid)
        if ok and text is not None and (note is None or not note.put(text)):
            log.warning("el texto corregido no sirve; no mando nada")
            ok = False
        self.answer(ok, cid)

    def hold(self, cid: str, on: bool) -> None:
        note = self.notes.get(cid)
        if note is not None and note.held != on:
            note.held = on
            self.answer(None, cid)

    async def on_reading(self, order: lectura.Order) -> Reply:
        try:
            line = await asyncio.to_thread(lectura.apply, order)
        except (OSError, ValueError) as e:
            log.warning("no pude guardar qué mensajes leo: %s", type(e).__name__)
            return Reply("No pude guardar ese cambio.", "annoyed")
        if order.op not in ("tell", "off", "no") and not self.config.voice.enabled:
            line += " Pero mi voz está apagada: enciéndela en Preferencias."
        return Reply(clip(line, MAX_SAY), "happy", private=order.op == "tell")

    async def on_answering(self, order: contesta.Order) -> Reply:
        try:
            line, private = await self.contesta.order(order)
        except OSError as e:
            log.warning("no pude guardar cómo contesto: %s", type(e).__name__)
            return Reply("No pude guardar ese cambio.", "annoyed")
        return Reply(clip(line, MAX_SAY), "happy", private=private)

    async def reply_as_him(self, messages: list[dict[str, Any]]) -> str:
        raw = await self.llm.complete(messages, lite=True)
        if self.config.brain.provider == "gemini" and getattr(self.llm, "last", "") == "ollama":
            return ""
        return parse_reply(raw).say

    async def propose(self, question: Any, spoken: str = "") -> bool:
        try:
            return await self.ask(question, spoken)
        finally:
            await self.send(thinking(False))

    def occupied(self) -> bool:
        att = self.attention
        return bool(self.game or att is not None and self.config.brain.attention and att.away)

    def free(self) -> bool:
        talking = self.streaming is not None and not self.streaming.done()
        return not (self.pending or self.game or talking or self.lock.locked() or self.shut())

    def penned(self) -> str:
        estilo = self.estilo
        if estilo is None or estilo.samples() < 30:
            return ""
        return estilo.describe()

    async def pen(self, brief: str, group: bool, now: str = "") -> str:
        ask = f"Pedido: {brief}\nPara: {'un grupo de amigos' if group else 'una persona'}" + (f"\nTexto actual: {now}" if now else "")
        style = self.penned()
        if style:
            ask += f"\nEscríbelo como lo escribiría él. {style}"
        try:
            raw = await asyncio.wait_for(self.llm.complete([{"role": "system", "content": self.persona.strings["compose"]}, {"role": "user", "content": ask}], lite=True), WRITING)
            text = " ".join(parse_reply(raw).say.split()).strip(' "“”«»')
        except Exception as e:
            log.info("no pude redactar: %s", type(e).__name__)
            text = ""
        good = text and len(text) <= 400 and not re.search(r"[\[\]{}<>]", text)
        return text if good else now or recado.stock(brief, group)

    async def rewrite(self, text: str) -> bool:
        cid, note = next(iter(self.notes.items()), ("", None))
        if note is None or recado.wants(text) is not None:
            return False
        did = borrador.amend(text, note)
        if did is None or did == (borrador.ASK, "") and not note.open and self.fast(text) is not None:
            return False
        what, body = did
        if what == borrador.CANCEL:
            self.answer(False, cid)
        elif note.held:
            return True
        elif what == borrador.SEND:
            self.answer(True, cid)
        elif what == borrador.WRITE:
            before = note.body
            body = await self.pen(body, note.to.lower().startswith("grupo"), before)
            if self.notes.get(cid) is note and not note.held and note.body == before and note.put(body):
                note.open = False
                self.answer(self.aloud(note), cid)
        elif not body:
            note.open = True
            self.answer("¿Cómo lo pongo?", cid)
        elif note.put(body):
            note.open = False
            self.answer("¿Así lo mando?", cid)
        else:
            self.answer("Está muy largo. ¿Cómo lo pongo?", cid)
        return True

    def answer(self, ok: bool | str | None, cid: str | None = None) -> bool:
        ids = [cid] if cid else list(self.pending)
        hit = False
        for key in ids:
            future = self.pending.get(key)
            if future is not None and not future.done():
                future.set_result(ok)
                hit = True
        return hit

    async def relay(self, msg: dict[str, Any]) -> None:
        await self.send(msg)

    def canned(self, key: str, **values: Any) -> Reply:
        text = self.persona.canned(key, self.rng)
        for k, v in values.items():
            text = text.replace("{" + k + "}", str(v))
        return Reply(text, self.persona.mood_for(key))

    async def canned_reply(self, key: str, **values: Any) -> None:
        await self.deliver(self.canned(key, **values))

    async def quick_clip(self, text: str) -> Reply:
        assert self.tools is not None
        self.memory.add_message("user", text)
        result = await self.tools.take_clip(clip_seconds(text))
        if result.state == "saved" and result.via in ("medal", "gamebar"):
            return self.canned("clip_external", app="Medal" if result.via == "medal" else "la Game Bar")
        if result.state == "saved":
            return self.canned("clip_saved", n=round(result.seconds or 0))
        if result.reason == "off":
            return self.canned("clip_off")
        return self.canned("clip_error")

    async def on_file_drop(self, path: str) -> None:
        await self.drops.handle({"do": "open", "paths": [path]})
        if self.drops.tray is not None:
            await self.drops.work("ask", "", "")

    async def on_win(self, what: str) -> None:
        name = f"win_{what}"
        self.memory.add_event(name, self.boredom)
        if self.quiet():
            return
        urgent = what in URGENT_WIN
        if not urgent and not self.spontaneous_ok():
            return
        if not self.event_limiter.allow("win"):
            return
        if self.lock.locked():
            if urgent:
                await self.canned_reply(name)
            return
        async with self.lock:
            reply = await self.think(self.build(self.persona.event_prompt(name, self.boredom)), lite=True, strict=True)
        if reply is None or not reply.say:
            reply = Reply(self.persona.canned(name, self.rng), self.persona.mood_for(name))
        await self.deliver(reply)
        if not urgent:
            self.spoke()

    async def remind(self, text: str) -> None:
        line = self.persona.strings["reminder"].replace("{texto}", text)
        self.memory.add_message("sapo", line)
        await self.send(say(line, self.persona.mood_for("reminder")))
        await self.send(action("jump"))

    def remember(self, reply: Reply) -> None:
        if reply.say:
            self.told_at = self.clock()
        if reply.say and not reply.private:
            self.memory.add_message("sapo", reply.say)
            self.recent.add(reply.say)

    async def deliver(self, reply: Reply) -> None:
        if self.shut():
            return
        if not reply.private:
            reply.mood = self.giggle.mood(reply.mood)
            reply.say = once(self.giggle.text(reply.say)) or (self.persona.canned("funny", self.rng) if reply.say else "")
        self.remember(reply)
        if len(reply.say) > MAX_SAY:
            sid = next_id()
            await self.send(say_start(sid, reply.mood))
            for part in pieces(reply.say, MAX_SAY):
                await self.send(say_part(sid, part))
            await self.send(say_end(sid))
        elif reply.say:
            await self.send(say(reply.say, reply.mood, private=reply.private and not reply.aloud, listen=reply.listen))
        if reply.action != "none":
            await self.send(action(reply.action))

    def feel(self, text: str) -> str:
        personality = self.config.brain.personality
        self.feeling = self.temper.feel(text, tender=personality == "tierno")
        self.giggle.start(self.feeling.key)
        hint = self.persona.strings["feelings"].get(self.feeling.key, "")
        if not hint:
            return ""
        accents = self.persona.strings["accents"]
        rude = "" if personality in ("tierno", "tranquilo") else accents.get(self.config.brain.accent, accents["mexicano"])["groserias"]
        return "\n\n[" + hint.replace("{veces}", str(self.feeling.times)).replace("{groserias}", rude).strip() + "]"

    async def show_humor(self, again: bool = False) -> None:
        name, left = self.temper.humor()
        now = (name, self.temper.until if name else 0.0)
        if now == self.humor and not (again and name):
            return
        self.humor = now
        await self.send(humor(name, left))

    async def on_fed(self) -> None:
        self.interacted()
        was = self.temper.fed()
        await self.show_humor()
        if was in ("angry", "sad") and not self.quiet():
            await self.canned_reply("fed_" + was)

    def felt(self, reply: Reply) -> Reply:
        reply.mood = settle(reply.mood, self.feeling.mood)
        return reply

    def speechless(self) -> Reply:
        known, self.known = self.known, ""
        if known:
            return self.felt(Reply(clip(known), "happy"))
        key = self.feeling.key
        return self.felt(self.canned(key if key in self.persona.strings["canned"] else "error"))

    async def respond(self, text: str) -> Reply:
        kind = self.route(text)
        if kind == "clip":
            return await self.quick_clip(text)
        async with self.lock:
            note = self.learn(text)
            messages = self.build(self.noted(text) + (f"\n\n[{note}]" if note else "") + self.feel(text))
            await self.show_humor()
            reply = await (self.think_tools(text, messages) if kind == "tools" else self.think(messages))
            if reply is None or not reply.private:
                self.memory.add_message("user", text)
        if reply is None or (not reply.say and reply.action == "none"):
            return self.speechless()
        return self.felt(reply)

    def ticket(self, text: str) -> int | None:
        if self.route(text) != "tools":
            return None
        self.turns = getattr(self, "turns", 0) + 1
        return self.turns

    def streams(self, text: str) -> bool:
        if getattr(self.llm, "stream", None) is None:
            return False
        return self.route(text) != "clip"

    async def compose(self, text: str, follow: bool = False) -> tuple[list[dict[str, Any]], bool, Reply | None]:
        kind = self.route(text)
        self.known = ""
        note = self.learn(text) if not follow or memo(text) or forget(text) else ""
        feeling = self.feel(text) + ("\n\n" + self.persona.strings["follow"] if follow and kind == "chat" else "")
        await self.show_humor()
        instruction = self.noted(text) + (f"\n\n[{note}]" if note else "") + feeling
        factual = asks_fact(text) and kind == "chat" and not note
        if kind == "tools":
            done = await self.attempt(text)
            web = any(r.ok and r.text.startswith(FOUND) for _, r in done)
            verdict = self.verdict(done) or self.confirm(done)
            if verdict is not None:
                return [], False, self.felt(verdict)
            instruction = f"{instruction}\n\n[{self.tool_note(done)}]"
            facts = "; ".join(r.text.removeprefix("ok:").strip() for _, r in done if r.ok)
            self.known = linea.gist(facts.removeprefix(FOUND)) if web else facts[:1].upper() + facts[1:]
            factual = web or asks_fact(text) and not done
        return self.chat_messages(instruction), factual, None

    async def put(self, spoken: Spoken, part: str, mood: str, live: bool) -> None:
        mood = self.giggle.mood(mood)
        said = self.giggle.text(part)
        if part and not said:
            spoken.gag = True
            return
        part = spoken.once(said)
        if not part:
            log.info("me iba a repetir, me lo salto")
            return
        room = MAX_SAY - len(spoken.text) - (1 if spoken.parts else 0)
        if len(part) > room:
            spoken.full = True
            part = clip(part, room) if room >= 8 else ""
            if not part:
                return
        if live:
            if not spoken.sid:
                spoken.sid = next_id()
                await self.send(thinking(False))
                await self.send(say_start(spoken.sid, mood))
            await self.send(say_part(spoken.sid, part))
        spoken.parts.append(part)

    async def pump(self, messages: list[dict[str, Any]], live: bool = True, factual: bool = False, base: str = "sarcastic", follow: bool = False) -> Reply | None:
        cut = Sentences(skips=follow)
        spoken = Spoken()
        stream = getattr(self.llm, "stream")
        gen = stream(messages, factual=True) if factual else stream(messages)
        again = True
        try:
            async with asyncio.timeout(self.llm_timeout):
                while True:
                    try:
                        async for chunk in gen:
                            for part in cut.feed(chunk):
                                await self.put(spoken, part, settle(cut.mood, base), live)
                            if spoken.full:
                                break
                        break
                    except GeminiError as e:
                        if not again:
                            raise
                        again = False
                        log.warning("se cortó a media frase (%s), la retomo", e.reason)
                        await gen.aclose()
                        if spoken.parts:
                            cut.buf = ""
                            messages = [*messages, {"role": "assistant", "content": spoken.text}, {"role": "user", "content": self.persona.strings["go_on"]}]
                        else:
                            cut = Sentences(skips=follow)
                        gen = stream(messages, factual=True) if factual else stream(messages)
                if not spoken.full:
                    for part in cut.flush():
                        await self.put(spoken, part, settle(cut.mood, base), live)
                if spoken.gag and not spoken.parts:
                    await self.put(spoken, self.persona.canned("funny", self.rng), "happy", live)
        except asyncio.CancelledError:
            task = asyncio.current_task()
            if task is None or self.silenced is not task:
                raise
            task.uncancel()
            log.info("me callaron a media frase")
        except Exception as e:
            log.warning("el streaming falló: %r", e)
        finally:
            await gen.aclose()
        hushed = self.silenced is asyncio.current_task()
        if spoken.sid:
            await self.send(say_end(spoken.sid, "none" if hushed else cut.action))
        else:
            await self.send(thinking(False))
        if not spoken.parts:
            return Reply("") if cut.skipped else None
        return Reply(spoken.text, self.giggle.mood(settle(cut.mood, base)), "none" if hushed else cut.action, cut.fact)

    async def respond_stream(self, text: str, follow: bool = False) -> None:
        hushed = False
        reply = None
        turn = self.ticket(text)
        async with self.lock:
            if turn is not None and turn != self.turns:
                log.info("orden reemplazada por una más nueva")
                self.memory.add_message("user", text)
                return
            await self.send(thinking(True))
            messages, factual, verdict = await self.compose(text, follow)
            unsure = follow and verdict is None
            if not unsure and (verdict is None or not verdict.private):
                self.memory.add_message("user", text)
            if verdict is None:
                task = asyncio.create_task(self.pump(messages, factual=factual, base=self.feeling.mood, follow=follow))
                self.streaming = task
                try:
                    reply = await task
                finally:
                    if self.streaming is task:
                        self.streaming = None
                hushed = self.silenced is task
                if unsure and (reply is None or reply.say):
                    self.memory.add_message("user", text)
                    if not memo(text) and not forget(text):
                        self.learn(text)
                if reply is not None:
                    if not personal(text):
                        reply.fact = ""
                    self.remember(reply)
        if verdict is not None:
            await self.send(thinking(False))
            await self.deliver(verdict)
        elif reply is None and not hushed:
            await self.deliver(self.speechless())

    async def respond_full(self, text: str) -> Reply:
        if not self.streams(text):
            return await self.respond(text)
        async with self.lock:
            await self.send(thinking(True))
            messages, factual, verdict = await self.compose(text)
            if verdict is None or not verdict.private:
                self.memory.add_message("user", text)
            if verdict is not None:
                await self.send(thinking(False))
                return verdict
            reply = await self.pump(messages, live=False, factual=factual, base=self.feeling.mood)
        if reply is not None and not personal(text):
            reply.fact = ""
        return reply or self.speechless()

    def macro_for(self, text: str) -> Macro | None:
        macros = getattr(self.config, "macros", ())
        if not macros:
            return None
        key = norm_phrase(text)
        for prefix in ("", "oye sapo ", "sapo "):
            if prefix and not key.startswith(prefix):
                continue
            rest = key[len(prefix):]
            for macro in macros:
                if macro.key == rest:
                    return macro
        return None

    async def run_macro(self, macro: Macro) -> None:
        log.info("macro de %d pasos", len(macro.steps))
        for step in macro.steps:
            await self.on_chat(step, macros=False)

    async def on_chat(self, text: str, macros: bool = True, follow: bool = False) -> None:
        self.interacted()
        if silencio.calla(text) and self.macro_for(text) is None:
            await self.shut_up(text)
            return
        was, self.shut_until = self.shut(), 0.0
        if was and silencio.speaks(text):
            await self.deliver(Reply("Ya volví. ¿Qué onda?", "happy"))
            return
        self.asked = text
        if self.pending:
            if self.notes and await self.rewrite(text):
                return
            answer = parse_yes_no(text) if not self.notes else None
            self.answer(bool(answer))
            if answer is not None:
                return
        hand = getattr(self.tools, "hand", None)
        if hand is not None and hand.busy and roblox.stops(text):
            hand.stop()
            self.agent.cancelar()
            return
        order = self.drops.understand(text) if self.macro_for(text) is None else None
        if order is not None:
            self.last_heard_chat = self.clock()
            self.memory.add_message("user", text)
            await self.drops.work(*order)
            return
        reading = lectura.understand(text) if self.macro_for(text) is None else None
        if reading is not None:
            await self.deliver(await self.on_reading(reading))
            return
        answering = contesta.understand(text) if self.contesta is not None and self.macro_for(text) is None else None
        if answering is not None:
            self.last_heard_chat = self.clock()
            await self.deliver(await self.on_answering(answering))
            return
        letter = self.mailing(text) if self.macro_for(text) is None else None
        if letter is not None:
            self.last_heard_chat = self.clock()
            await self.deliver(await self.mail(letter))
            return
        move = self.steers(text)
        if move in ("suelta", "llama"):
            self.memory.add_message("user", text)
            if move == "llama":
                await self.on_cursor()
                return
            hand.forget()
            await self.deliver(Reply("Va, guardo mi cursor.", "happy"))
            return
        if move:
            self.last_heard_chat = self.clock()
            await self.reply_to(text, follow)
            return
        player = getattr(self.tools, "player", None)
        if player is not None and player.playing and roblox.stops(text):
            player.stop()
            return
        learned = await self.learner.hears(text) if self.learner is not None else ""
        if learned:
            self.memory.add_message("user", text)
            await self.deliver(Reply(learned, "happy"))
            return
        if self.agent.corriendo and es_alto(text):
            self.agent.cancelar()
            return
        self.last_heard_chat = self.clock()
        if feeds(text):
            self.memory.add_message("user", text)
            if self.game:
                await self.canned_reply("feed_later")
                return
            await self.send(feed())
            if self.temper.humor()[0] not in ("angry", "sad"):
                await self.canned_reply("feed")
            return
        macro = self.macro_for(text) if macros else None
        if macro is not None:
            await self.run_macro(macro)
            return
        clip_order = portapapeles.understand(text) if self.clips is not None else None
        if clip_order is not None:
            await self.deliver(await self.on_clips(clip_order))
            return
        order = understand(text) if self.config.brain.hermes else None
        if order is not None:
            await self.deliver(await self.on_agents(order))
            return
        if asks_hermes_detail(text):
            self.memory.add_message("user", text)
            await self.deliver(await self.hermes_detail())
            return
        body = for_hermes(text)
        if body is not None:
            self.memory.add_message("user", text)
            await self.deliver(await self.tell_hermes(body))
            return
        flip = toggle(text)
        if flip is not None:
            self.set_ambient(flip)
            self.memory.add_message("user", text)
            await self.deliver(Reply(self.persona.strings["ambient_on" if flip else "ambient_off"], "happy" if flip else "sleepy"))
            return
        sp = getattr(self.tools, "spotify", None) if self.tools is not None else None
        if sp is not None and library_question(text) and getattr(sp, "items", None):
            from .spotify import summary

            reply = Reply(summary(text, sp.items), "happy")
            self.memory.add_message("user", text)
            await self.deliver(reply)
            return
        await self.reply_to(text, follow)

    async def reply_to(self, text: str, follow: bool) -> None:
        self.aside = follow
        if self.streams(text):
            await self.respond_stream(text, follow)
        else:
            await self.deliver(await self.respond(text))

    async def on_phone(self, text: str) -> str:
        self.aside = False
        letter = self.mailing(text)
        reply = await self.mail(letter) if letter is not None else await self.respond_full(text)
        self.remember(reply)
        return reply.say

    async def on_event(self, name: str, boredom: float) -> None:
        self.boredom = boredom
        self.memory.add_event(name, boredom)
        if name == "game_on":
            self.game = True
            self.changed()
            await self.sync_quiet()
            await self.llm.set_game(True)
            await self.send(action("sleep"))
            return
        if name == "game_off":
            self.game = False
            self.changed()
            await self.sync_quiet()
            await self.llm.set_game(False)
            return
        if name == "fed":
            await self.on_fed()
            return
        if name in INTERACTIONS:
            self.interacted()
        if not self.config.brain.chatty:
            if name in QUIET_CROAKS:
                await self.send(croak(QUIET_CROAKS[name]))
            return
        if self.quiet() or not self.event_limiter.allow(name):
            return
        spontaneous = name in SPONTANEOUS
        if spontaneous and not self.spontaneous_ok():
            return
        if self.lock.locked():
            if not spontaneous:
                await self.send(say(self.persona.canned(name, self.rng), self.persona.mood_for(name)))
            return
        async with self.lock:
            reply = await self.think(self.build(self.persona.event_prompt(name, boredom)), lite=True, strict=True)
        if reply is None or not reply.say:
            reply = Reply(self.persona.canned(name, self.rng), self.persona.mood_for(name))
        await self.deliver(reply)
        if spontaneous:
            self.spoke()

    def next_delay(self) -> float:
        return self.rng.uniform(self.min_delay, self.max_delay) * (1.0 - 0.6 * self.boredom)

    async def tick(self) -> bool:
        if not self.spontaneous_ok() or self.lock.locked() or not self.auto_limiter.allow("auto"):
            return False
        age = self.memory.last_chat_age()
        idle = None if age is None else int(age // 60)
        async with self.lock:
            reply = await self.think(self.build(self.persona.autonomous_prompt(self.boredom, idle, self.rng, self.avoid())), lite=True, strict=True)
        if reply is None:
            return False
        await self.deliver(reply)
        if reply.say:
            self.spoke()
        return bool(reply.say or reply.action != "none")

    async def attend(self) -> bool:
        att = self.attention
        conf = self.config.brain
        if att is None or not conf.attention or self.lock.locked() or self.app_action() == "sin_comentarios":
            return False
        fg = att.pending()
        if fg is None or not self.spontaneous_ok():
            return False
        att.mark_commented()
        info = att.describe()
        view = ""
        see = getattr(self.llm, "see", None)
        if self.capture is not None and see is not None and not self.game and att.wants_vision(conf.vision):
            att.captured()
            try:
                image = await asyncio.to_thread(self.capture, fg)
                view = clip(await asyncio.wait_for(see(image, self.persona.strings["vision_prompt"]), self.llm_timeout), 160)
            except Exception as e:
                log.warning("no pude ver la ventana: %r", e)
        async with self.lock:
            reply = await self.think(self.build(self.persona.attention_prompt(info["app"], info["title"], info["here"], view, self.rng, self.avoid())), lite=True, strict=True)
        if reply is None or not reply.say:
            return False
        await self.deliver(reply)
        self.spoke()
        return True

    async def watch(self, read: Callable[[], Foreground | None], idle: Callable[[], float] = lambda: 0.0, every: float = 3.0) -> None:
        assert self.attention is not None
        while True:
            await asyncio.sleep(every)
            if not self.config.brain.attention:
                continue
            try:
                fg = await asyncio.to_thread(read)
                if fg is not None:
                    self.ctx.foco(fg.title, fg.process)
                self.attention.observe(fg, self.config.brain.blacklist, idle())
                if self.dia is not None:
                    self.dia.see(fg, self.attention.private, idle())
                    await asyncio.to_thread(self.dia.flush)
                self.changed()
                await self.sync_quiet()
                await self.attend()
            except Exception as e:
                log.warning("atención falló: %r", e)

    async def autonomous_loop(self) -> None:
        while True:
            await asyncio.sleep(self.next_delay())
            try:
                await self.tick()
            except Exception as e:
                log.warning("tick autónomo falló: %r", e)
