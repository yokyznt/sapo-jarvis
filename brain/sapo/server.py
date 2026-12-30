from pathlib import Path
import argparse
import asyncio
import json
import logging
import os
import sys
import threading
from typing import Any

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from .apuntes import Apuntes
from .ausencia import Ausencia
from .dia import Dia
from .attention import Attention, MicWatch, capture, idle_seconds, read_foreground
from .ambient import Ambient, known_projects
from .brain import Brain
from .clips import make_clipper
from .config import LiveConfig, Settings, home_dir
from .energia import full_speed
from .gemini import Gemini, GeminiError
from .hardware import pick_profile
from .llm import Groq, Ollama, Router
from .mano import Hand, Motor
from .memory import Memory
from .pc import WindowsPC
from .personality import Persona
from .contesta import Contesta
from .estilo import Estilo
from .phone import PhoneLink, StyleStore
from .protocol import RELAYED, ProtocolError, decode, encode, hush, relayed, say
from .spotify import Spotify
from .tools import Toolbox
from . import aprende, ia_usage, mezclador
from .notch import NotchFeed
from .reminders import Reminders
from .roblox import Player
from .vault import KeyStore
from .limpieza import clean_old
from .portapapeles import Clips
from .precios import Memo, offers
from .vista import Vista
from .whatsapp import WhatsApp
from .yokisfy import Yokisfy

log = logging.getLogger("sapo.server")


class Hub:
    def __init__(self) -> None:
        self.clients: set[ServerConnection] = set()
        self.tasks: set[asyncio.Task] = set()

    async def send(self, msg: dict[str, Any]) -> None:
        data = encode(msg)
        for ws in list(self.clients):
            try:
                await ws.send(data)
            except ConnectionClosed:
                self.clients.discard(ws)

    def spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)


LOCAL_ORIGINS = [None, "file://"]


def watch_parent(loop: asyncio.AbstractEventLoop, closing: asyncio.Event) -> None:
    def wait() -> None:
        try:
            while sys.stdin.buffer.read(1):
                pass
        except (OSError, ValueError):
            pass
        try:
            loop.call_soon_threadsafe(closing.set)
        except RuntimeError:
            pass

    threading.Thread(target=wait, name="padre", daemon=True).start()


async def relay(raw: str | bytes, sender: ServerConnection, hub: Hub) -> bool:
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return False
    if not isinstance(data, dict) or not isinstance(data.get("type"), str) or data["type"] not in RELAYED:
        return False
    clean = relayed(data)
    if clean is None:
        return True
    msg = encode(clean)
    for ws in list(hub.clients - {sender}):
        try:
            await ws.send(msg)
        except ConnectionClosed:
            hub.clients.discard(ws)
    return clean["type"] != "hush"


def make_handler(brain: Brain, hub: Hub, feed: NotchFeed | None = None):
    async def handler(ws: ServerConnection) -> None:
        hub.clients.add(ws)
        log.info("cliente conectado (%d)", len(hub.clients))
        try:
            async for raw in ws:
                if await relay(raw, ws, hub):
                    continue
                try:
                    msg = decode(raw)
                except ProtocolError as e:
                    log.warning("mensaje ignorado: %s", e)
                    continue
                if msg["type"] == "try_voice":
                    await hub.send(hush())
                    await hub.send(say(msg["text"], "happy", urgent=True))
                    continue
                if msg["type"] == "notch":
                    if feed:
                        hub.spawn(feed.handle(msg))
                    continue
                if msg["type"] == "hello" and feed:
                    await ws.send(encode(feed.full()))
                hub.spawn(brain.handle(msg))
        except ConnectionClosed:
            pass
        finally:
            hub.clients.discard(ws)
            log.info("cliente desconectado (%d)", len(hub.clients))

    return handler


async def search_for(tools: Toolbox, query: str) -> str:
    return (await tools.online.ask(query))[0]


async def check_gemini(gemini: Gemini, config: LiveConfig) -> None:
    if config.brain.provider != "gemini":
        return
    if not gemini.has_key():
        log.warning("sin key de Gemini (GEMINI_API_KEY o secrets.json): uso Ollama")
        return
    try:
        names = set(await gemini.models())
    except GeminiError as e:
        log.warning("no pude listar modelos de Gemini: %s", e.reason)
        return
    for model in (config.brain.gemini_model, config.brain.gemini_lite_model):
        if model not in names:
            log.warning("Gemini no tiene el modelo %s; revisa brain.gemini_model en config.json", model)


async def run(settings: Settings, autonomous: bool = True) -> None:
    closing = asyncio.Event()
    if os.environ.get("SAPO_PADRE") == "1":
        watch_parent(asyncio.get_running_loop(), closing)
    clean_old()
    profile = pick_profile(settings)
    config = LiveConfig()
    ollama = Ollama(settings.ollama_url, settings.num_predict)
    groq = Groq(settings.groq_key, settings.groq_model) if settings.groq_key else None
    gemini = Gemini(KeyStore().get)
    router = Router(profile, ollama, groq, gemini, config)
    memory = Memory(settings.db_path)
    persona = Persona(settings.lang)
    hub = Hub()
    style = StyleStore()
    attention = Attention(mic=MicWatch())
    clipper = make_clipper(config)
    spotify = Spotify()
    yokisfy = Yokisfy()
    try:
        spotify.rescue()
    except Exception as e:
        log.info("no pude revisar la ventana de Spotify: %r", e)
    tools = Toolbox(WindowsPC(), see=router.see, look=router.look, spotify=spotify, yokisfy=yokisfy, notes_dir=settings.notes_dir, search_url=settings.search_url, clipper=clipper) if settings.tools else None
    brain = Brain(
        router,
        memory,
        persona,
        hub.send,
        history=settings.history,
        tools=tools,
        confirm_timeout=settings.confirm_timeout,
        config=config,
        attention=attention,
        capture=capture,
        style=style.describe,
        ambient=Ambient(),
        ambient_state=Path(settings.db_path).parent / "oido_apagado",
        projects=known_projects(config.brain.project_roots),
    )
    link = PhoneLink(brain, config, style=style)
    reminders = Reminders()
    whatsapp = WhatsApp()
    if tools:
        tools.reminders = reminders
        tools.show = hub.send
        tools.attach_whatsapp(whatsapp)
        brain.clips = Clips(tools.pc, read_foreground, lambda: config.brain.blacklist, lambda: config.brain.clip_history)
        tools.attach_clips(brain.clips)
        if config.brain.hermes:
            tools.attach_agents(brain.agents)
        tools.attach_roblox(Player(router.glance, brain.game_notice, lambda h: tools.pc.window_do(h, "focus")), home_dir())
        brain.learner = aprende.build(brain.game_notice)
        tools.hand = Hand(Motor(home_dir() / "cursor"), router.drive, tools.pc.open_app)
        tools.hand.signal = hub.send
        tools.networks = lambda: config.redes.on()
        tools.vista = Vista(tools.hand, router.reason, lambda: config.brain.blacklist)
        tools.vista.talk = lambda: memory.recent_messages(6)
        tools.vista.search = lambda q: search_for(tools, q)
        seen_prices = Memo()
        tools.vista.prices = lambda product, seen: offers(tools.get, product, seen, seen_prices)
        tools.vista.notice = brain.watch_notice
    mixer = mezclador.build()
    if tools and mixer:
        tools.attach_mixer(mixer)
    brain.away = Ausencia(idle_seconds)
    brain.dia = Dia()
    if tools:
        tools.away = brain.away
        tools.dia = brain.dia
        tools.quick.tell = brain.disk_notice
        tools.quick.rooms().blacklist = lambda: config.brain.blacklist
    feed = NotchFeed(hub.send, reminders, notify=lambda: tools.notify if tools else None, clips=brain.clips, mixer=mixer, away=brain.away, day=brain.dia)
    feed.speak = brain.give_notice
    feed.whatsapp = lambda: whatsapp.ready
    whatsapp.on_mail = feed.mail
    estilo = Estilo(lambda: whatsapp.store, phone=style)
    brain.estilo = estilo
    brain.style = estilo.voice
    brain.contesta = Contesta(whatsapp, brain.reply_as_him, brain.give_notice, brain.propose, busy=brain.occupied, phone_auto=link.auto, free=brain.free, estilo=estilo)
    whatsapp.on_live = brain.contesta.on_live
    whatsapp.on_lost = lambda: brain.give_notice({"kind": "prefs", "app": "WhatsApp", "title": "WhatsApp cerró la sesión", "text": "tócame para volver a vincularlo", "secs": 12}, "notch")
    if tools:
        feed.apuntes = Apuntes(lambda: tools.notes_dir or tools.pc.folder("documents") / "Sapo", tools.pc.trash, tools.pc.set_clipboard)
        feed.brightness = tools.brightness
    if mixer:
        feed.mic = mezclador.Mic()
    feed.open_chat = lambda session: brain.order_hermes("open", session, "")
    feed.bridged = lambda: config.brain.hermes and brain.hermes_alive()
    try:
        await ollama.ensure()
        installed = await ollama.models()
        for model in {router.big_model, router.small_model} - set(installed):
            log.warning("falta el modelo %s: corre `ollama pull %s`", model, model)
        router.warm_up()
    except Exception as e:
        log.warning("Ollama no responde en %s (%r)", settings.ollama_url, e)
    await check_gemini(gemini, config)
    async with serve(make_handler(brain, hub, feed), settings.host, settings.port, origins=LOCAL_ORIGINS) as server:
        print(f"Sapo cerebro en ws://{settings.host}:{settings.port} | {router.describe()}", flush=True)
        hub.spawn(config.watch())
        hub.spawn(router.watchdog())
        hub.spawn(clipper.watch(hub.send))
        hub.spawn(link.run())
        hub.spawn(ia_usage.watch())
        hub.spawn(feed.run())
        hub.spawn(whatsapp.run())
        if brain.clips:
            hub.spawn(brain.clips.watch())
        if spotify.pages():
            hub.spawn(spotify.library())
        if autonomous:
            hub.spawn(brain.autonomous_loop())
            hub.spawn(brain.watch(read_foreground, idle_seconds))
        try:
            await closing.wait()
        finally:
            if tools:
                tools.player.stop()
                await tools.hand.close()
            await whatsapp.stop()
            clipper.close()
            await link.stop()


def main() -> None:
    full_speed()
    parser = argparse.ArgumentParser(prog="sapo-brain", description="Cerebro local de Sapo-Jarvis")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--sin-autonomo", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    settings = Settings.from_env()
    if args.host:
        settings.host = args.host
    if args.port:
        settings.port = args.port
    try:
        asyncio.run(run(settings, autonomous=not args.sin_autonomo))
    except KeyboardInterrupt:
        pass
