import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus

import httpx

from .agentes import AgentError
from .archivos import ArchivoError, Archivos
from .borrador import note
from .brillo import Brillo, BrilloError
from .clips import Clipper, ClipResult
from .config import home_dir
from .deshacer import Pila
from .facts import calculate
from .imagenes import Pictures
from .linea import Online
from .mano import MotorError, Refused
from .mezclador import MixerError, pick, usual
from .obs import ObsClient, ObsError, read_ws_config, ws_config_path, ws_settings
from .rapidas import Quick
from .pc import PC, Window, best_match, norm, sounds_like
from .portapapeles import ClipError
from .spotify import pick as from_library
from .vista import MODES, Look, VistaError, due
from .whatsapp import WhatsAppError

log = logging.getLogger("sapo.tools")
logging.getLogger("httpx").setLevel(logging.WARNING)

Ask = Callable[[str], Awaitable[bool]]
Notify = Callable[[str], Awaitable[None]]
Emit = Callable[[dict[str, Any]], Awaitable[None]]
See = Callable[[bytes, str], Awaitable[str]]
Handler = Callable[[dict[str, Any], Ask | None], Awaitable[str]]

YES = {"si", "sip", "simon", "dale", "va", "ok", "okay", "hazlo", "claro", "adelante", "confirmo", "yes", "orale", "sale", "mandalo", "mandaselo", "mandaselos", "envialo", "enviaselo", "enviaselos"}
NO = {"no", "nel", "nop", "cancela", "cancelar", "cancelalo", "alto", "espera", "nada"}
FOLDERS = {
    "documentos": "documents",
    "documents": "documents",
    "mis documentos": "documents",
    "escritorio": "desktop",
    "desktop": "desktop",
    "descargas": "downloads",
    "downloads": "downloads",
    "imagenes": "pictures",
    "fotos": "pictures",
    "pictures": "pictures",
    "musica": "music",
    "music": "music",
    "videos": "videos",
    "inicio": "home",
    "usuario": "home",
    "home": "home",
}
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
POWER = {"shutdown": "¿Apago la compu?", "restart": "¿Reinicio la compu?", "sleep": "¿Suspendo la compu?"}
MAX_TIMER = 7 * 24 * 3600
CLIP_WORDS = re.compile(r"\b(clip\w*|clipazo|clipe\w*)\b|\b(graba|grabalo|guarda|guardalo)\s+(eso|esto|lo que paso|la jugada)\b")
NOT_CLIP = ("nota", "apunta", "anota", "portapapeles", "clipboard", "archivo", "documento")
NUMBERS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cinco": 5, "diez": 10, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "sesenta": 60, "noventa": 90, "medio": 0.5}


def parse_yes_no(text: str) -> bool | None:
    words = norm(text).split()
    if not words:
        return None
    if words[0] in YES:
        return True
    if words[0] in NO or words[:2] == ["mejor", "no"]:
        return False
    return None


SITES = {
    "youtube": "https://www.youtube.com",
    "word": "https://www.office.com/launch/word",
    "excel": "https://www.office.com/launch/excel",
    "powerpoint": "https://www.office.com/launch/powerpoint",
    "chatgpt": "https://chatgpt.com",
    "gemini": "https://gemini.google.com",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "tiktok": "https://www.tiktok.com",
    "instagram": "https://www.instagram.com",
    "gmail": "https://mail.google.com",
    "correo": "https://mail.google.com",
    "google": "https://www.google.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "tiktok": "https://www.tiktok.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "github": "https://github.com",
    "roblox": "https://www.roblox.com",
    "whatsapp": "https://web.whatsapp.com",
    "classroom": "https://classroom.google.com",
    "maps": "https://maps.google.com",
    "amazon": "https://www.amazon.com.mx",
    "mercado libre": "https://www.mercadolibre.com.mx",
}


def site_for(name: str) -> str | None:
    key = norm(name).removeprefix("el ").removeprefix("la ").strip()
    if key in SITES:
        return SITES[key]
    raw = name.strip().lower()
    if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", raw):
        return "https://" + raw
    return None


LEAD = r"(?:(?:oye|sapo|sapito|y|pero|a ver|dime|wey|bueno|entonces)\s+)*"
ASKS = re.compile(rf"^{LEAD}(?:como|por que|quien|quienes|cual|cuales|que|para que|cuanto|cuantos|cuantas|cuando|donde|sabes|crees|te (?:gusta|gustan|late|cae))\b")
CHATS = re.compile(r"\b(?:favorit\w*|recomiendas|opinas|piensas|buen(?:os)? dias?|mal dia)\b")
THINGS = r"(?:cancion|rola|musica|pantalla|ventanas?|volumen|pagina|programas?|apps?|aplicacion\w*|video|brillo|portapapeles|carpeta)"
SHOWS = r"(?:suena|sonando|esta|estan|estoy|tengo|hay|ves|veo|abiert\w*|puest\w*|copiad\w*)"
STATE = re.compile(
    rf"\bque horas?\b|\bla hora\b(?! de)|\bque dia (?:es|cae|sera|estamos)\b|\bque fecha\b|\bfecha de hoy\b|\b{THINGS}\b.*\b{SHOWS}\b|\b{SHOWS}\b.*\b{THINGS}\b"
    r"|\bclima\b|\bllov\w*|\bllueve\b|\blluvia\b|\btemperatura\b|\bpronostico\b|\bquien canta\b|\btemporizador\w*|\brecordatorios?\b|\balarmas?\b|\btimer\b"
)
THEIRS = re.compile(rf"\b{THINGS} (?:de|del) (?:mi|mis|la|el|un|una|los|las|tu)?\s*(?!compu|pantalla|pc|lap|fondo|spotify|youtube|chrome)\w+")
VERBS = tuple(
    "abr pon sub baj silenci mute desilenci paus reproduc toca toqu salta deten avis recuerd recorda apunt anot copi peg minimiz maximiz restaur enfoc cambi cierr cerr captur bloque apag"
    " prend reinici suspend borr elimin busc ejecut lanz inici clip grab guard mand quit muev mover muestr ensen escrib descarg program".split()
)
PAST = re.compile(r"(?:aron|ieron|aba|aban|ado|ados|ada|adas|ando|iendo|aste|iste|amos|acion|aciones)$")
ARTICLES = {"el", "la", "los", "las", "un", "una", "mi", "tu", "su", "esa", "ese", "esta", "este", "que", "se"}


def orders(t: str) -> bool:
    words = t.split()
    for i, w in enumerate(words):
        if not w.startswith(VERBS) or w in ("programa", "programas", "programar", "programacion", "subida", "bajo", "sobre") or PAST.search(w):
            continue
        before = words[i - 1] if i else ""
        if before in ARTICLES and not (before in ("la", "lo", "que") and i > 1 and words[i - 2] in ("quiero", "necesito", "ocupo")):
            continue
        if before in ("me", "te", "le") and i > 1 and words[i - 2] == "se":
            continue
        return True
    return False


def small_talk(text: str) -> bool:
    t = norm(text)
    if STATE.search(t) and not THEIRS.search(t):
        return False
    if ASKS.match(t) or CHATS.search(t):
        return True
    return (len(t.split()) > 3 or re.match(rf"{LEAD}(?:estoy|ando|soy|tuve|fui|me siento)\b", t) is not None) and not orders(t)


def wants_tools(text: str, prefixes: list[str]) -> bool:
    words = norm(text).split()
    return any(w.startswith(p) for w in words for p in prefixes if len(p) >= 4 or w == p)


def wants_clip(text: str) -> bool:
    t = norm(text)
    if not CLIP_WORDS.search(t):
        return False
    return not any(w in t.split() for w in NOT_CLIP)


def clip_seconds(text: str) -> float | None:
    t = norm(text)
    m = re.search(r"(\d+(?:\s\d+)?|cuarenta y cinco|[a-z]+)\s+(segundos?|seg|s|minutos?|min)\b", t)
    if not m:
        return None
    raw = m.group(1).replace(" ", ".")
    try:
        value = float(raw)
    except ValueError:
        if raw.replace(".", " ") not in NUMBERS:
            return None
        value = float(NUMBERS[raw.replace(".", " ")])
    if m.group(2).startswith("min"):
        value *= 60
    return value if value > 0 else None


MAX_WHATSAPP = 2000


class ToolError(Exception):
    pass


def connect_obs() -> Any:
    _, port, password = ws_settings(read_ws_config(ws_config_path()))
    return ObsClient(port=port, password=password).connect()


@dataclass
class Result:
    text: str
    ok: bool = True
    blocked: bool = False

INCOMPLETE = "dime todo junto a quién y qué le pongo, así: «mándale a Juan por Discord que ya llegué»"


@dataclass
class Tool:
    name: str
    description: str
    params: dict[str, Any]
    required: tuple[str, ...]
    handler: Handler
    desktop: bool = False
    confirms: bool = False
    private: bool = False
    local: bool = False

    def spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {"type": "object", "properties": self.params, "required": list(self.required)},
            },
        }


SKY = (
    ((0,), "despejado"),
    ((1, 2), "medio nublado"),
    ((3,), "nublado"),
    ((45, 48), "con niebla"),
    (tuple(range(51, 58)), "con llovizna"),
    (tuple(range(61, 68)), "con lluvia"),
    (tuple(range(71, 78)), "con nieve"),
    ((80, 81, 82), "con chubascos"),
    ((85, 86), "con nevadas"),
    ((95, 96, 99), "con tormenta"),
)


def sky(code: Any) -> str:
    for codes, name in SKY:
        if code in codes:
            return name
    return "variable"


Fetch = Callable[[str, dict[str, Any]], Awaitable[Any]]
AGENT = "SapoJarvis/2.1 (https://github.com/yokyznt/sapo-jarvis)"
EXACT = "exacto: "
FOUND = "internet: "
SEEN = "visto: "


def enum(*values: str, desc: str = "") -> dict[str, Any]:
    d: dict[str, Any] = {"type": "string", "enum": list(values)}
    if desc:
        d["description"] = desc
    return d


def text(desc: str) -> dict[str, Any]:
    return {"type": "string", "description": desc}


def find_window(windows: list[Window], query: str) -> Window | None:
    q = norm(query)
    if not q:
        return None
    for w in windows:
        if norm(w.title) == q:
            return w
    for w in windows:
        if norm(Path(w.process).stem) == q:
            return w
    for w in windows:
        if q in norm(w.title) or q in norm(Path(w.process).stem):
            return w
    hit = best_match(query, [w.title for w in windows])
    if hit is None:
        hit = sounds_like(query, [Path(w.process).stem for w in windows])
        return next((w for w in windows if hit and Path(w.process).stem == hit), None)
    return next((w for w in windows if w.title == hit), None)


class Toolbox:
    def __init__(
        self,
        pc: PC,
        see: See | None = None,
        notes_dir: Path | None = None,
        search_url: str = "https://duckduckgo.com/?q={q}",
        now: Callable[[], datetime] = datetime.now,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        clipper: Clipper | None = None,
        fetch: Fetch | None = None,
        agent: Callable[..., Any] | None = None,
        look: See | None = None,
        spotify: Any = None,
        yokisfy: Any = None,
        brightness: Any = None,
        obs: Callable[[], Any] | None = None,
        extra_roots: list[Path] | None = None,
    ):
        self.archivos = Archivos(pc.folder, FOLDERS, extra_roots)
        self.obs = obs or connect_obs
        self.brightness = brightness if brightness is not None else Brillo()
        self.look = look
        self.spotify = spotify
        self.yokisfy = yokisfy
        self.in_game = False
        self.pc = pc
        self.clips: Any = None
        self.fetch = fetch
        self.net: httpx.AsyncClient | None = None
        self.online = Online(self.get, now)
        self.agent = agent
        self.clipper = clipper
        self.emit: Emit | None = None
        self.show: Emit | None = None
        self.pictures = Pictures(self.get, home_dir() / "cache" / "imagenes")
        self.see = see
        self.notes_dir = notes_dir
        self.search_url = search_url
        self.now = now
        self.sleep = sleep
        self.notify: Notify | None = None
        self.reminders: Any = None
        self.timers: set[asyncio.Task] = set()
        self.pila = Pila()
        self.pending: dict[asyncio.Task, tuple[datetime, str]] = {}
        self.whatsapp: Any = None
        self.player: Any = None
        self.hand: Any = None
        self.vista: Any = None
        self.networks: Callable[[], tuple[str, ...]] = lambda: ("discord",)
        self.away: Any = None
        self.dia: Any = None
        self.quick = Quick(self)
        self.tools = {t.name: t for t in self.build()}

    def attach_clips(self, clips: Any) -> None:
        self.clips = clips
        for tool in (
            Tool("copy_selection", "Copia lo que el usuario tiene seleccionado en su ventana actual.", {}, (), self.copy_selection, desktop=True),
            Tool("paste", "Pega en la ventana actual. text: texto a pegar; vacío pega lo que ya está copiado.", {"text": text("texto a pegar")}, (), self.paste, desktop=True),
        ):
            self.tools[tool.name] = tool

    def attach_roblox(self, player: Any, home: Path) -> None:
        self.player, self.player_file = player, home / "roblox.json"
        tool = Tool(
            "play_roblox",
            "El sapo juega Roblox solo, viendo la pantalla y usando teclado y mouse. Solo si pide que el sapo juegue.",
            {"goal": text("qué quiere que haga en el juego"), "minutes": {"type": "integer", "description": "cuántos minutos; por defecto 15"}},
            (),
            self.play_roblox,
            confirms=True,
        )
        self.tools[tool.name] = tool

    async def play_roblox(self, a, ask) -> str:
        from .roblox import is_roblox

        if self.player.playing:
            return "ok: ya estoy jugando Roblox"
        win = next((w for w in await self.call(self.pc.windows) if is_roblox(w.process, w.title)), None)
        if win is None:
            raise ToolError("abre Roblox y entra a un juego; de ahí sigo yo")
        if not self.player_file.exists():
            if not await self.confirmed(ask, "Voy a usar tu teclado y mouse en Roblox. Usa una cuenta secundaria: Roblox podría sancionarla. ¿Le entro?"):
                raise ToolError("no me diste permiso")
            self.player_file.write_text("{}", encoding="utf-8")
        minutes = a.get("minutes")
        minutes = max(1, min(60, int(minutes))) if isinstance(minutes, (int, float)) and not isinstance(minutes, bool) else 15
        self.player.start(win.hwnd, str(a.get("goal") or "juega").strip()[:200], minutes)
        return f"ok: juego {minutes} minutos; toca algo y suelto el control"

    def attach_mixer(self, mixer: Any) -> None:
        self.mixer = mixer
        for tool in (
            Tool(
                "app_volume",
                "Volumen de una sola app que esté sonando (Spotify, Discord, un juego): subir, bajar, fijar %, silenciar.",
                {"app": text("nombre de la app"), "action": {"type": "string", "enum": ["up", "down", "set", "mute", "unmute"]}, "percent": {"type": "integer", "description": "0-100; para set o cuánto subir/bajar"}},
                ("app", "action"),
                self.app_volume,
            ),
            Tool(
                "audio_output",
                "Cambia por dónde sale el audio (audífonos, bocinas, tele). Con app, solo esa app.",
                {"output": text("nombre de la salida"), "app": text("app; vacío para toda la PC")},
                ("output",),
                self.audio_output,
            ),
        ):
            self.tools[tool.name] = tool

    async def app_volume(self, a, ask) -> str:
        try:
            app = pick(str(a.get("app") or ""), (await self.call(self.mixer.read))["apps"])
            action, pct = a.get("action"), a.get("percent")
            has = isinstance(pct, (int, float)) and not isinstance(pct, bool)
            if action in ("mute", "unmute"):
                await self.call(self.mixer.set_mute, app["id"], action == "mute")
                return f"{app['name']}: " + ("silenciado" if action == "mute" else "con sonido")
            if action == "set" and not has:
                raise ToolError("falta percent")
            if action not in ("up", "down", "set"):
                raise ToolError("acción inválida")
            step = int(pct) if has and pct else 10
            level = int(pct) if action == "set" else app["volume"] + (step if action == "up" else -step)
            level = max(0, min(100, level))
            await self.call(self.mixer.set_volume, app["id"], level)
            return f"volumen de {app['name']}: {level}%"
        except MixerError as e:
            raise ToolError(str(e)) from e

    async def audio_output(self, a, ask) -> str:
        try:
            now = await self.call(self.mixer.read)
            if usual(str(a.get("output") or "")) and str(a.get("app") or "").strip():
                app = pick(str(a["app"]), now["apps"])
                await self.call(self.mixer.route, app["id"], "")
                return f"{app['name']} sale por donde diga Windows"
            out = pick(str(a.get("output") or ""), now["outputs"])
            if str(a.get("app") or "").strip():
                app = pick(str(a["app"]), now["apps"])
                await self.call(self.mixer.route, app["id"], out["id"])
                return f"{app['name']} sale por {out['name']}"
            await self.call(self.mixer.use, out["id"])
            return f"el audio sale por {out['name']}"
        except MixerError as e:
            raise ToolError(str(e)) from e

    async def copy_selection(self, a, ask) -> str:
        return await self.call(self.clips.copy)

    async def paste(self, a, ask) -> str:
        return await self.call(self.clips.paste, str(a.get("text") or "") or None)

    def attach_agents(self, agents: Any) -> None:
        self.agents = agents
        app = {"type": "string", "enum": ["hermes", "claude"]}
        for tool in (
            Tool("agent_chats", "Muestra los chats recientes de Hermes o Claude Code.", {"app": app}, ("app",), self.agent_chats, private=True),
            Tool("agent_read", "Muestra lo último de un chat de Hermes o Claude Code.", {"app": app, "chat": text("nombre del chat")}, ("app", "chat"), self.agent_read, private=True),
            Tool(
                "agent_write",
                "Escribe un mensaje en un chat de Hermes o Claude Code (pide confirmación). text: solo el mensaje, tal cual.",
                {"app": app, "chat": text("nombre del chat"), "text": text("mensaje")},
                ("app", "chat", "text"),
                self.agent_write,
                confirms=True,
                private=True,
            ),
        ):
            self.tools[tool.name] = tool

    async def agent_chats(self, a, ask) -> str:
        return await self.agents.overview(str(a.get("app") or ""))

    async def agent_read(self, a, ask) -> str:
        return await self.agents.read(str(a.get("app") or ""), str(a.get("chat") or ""))

    async def agent_write(self, a, ask) -> str:
        body = str(a.get("text") or "").strip()
        if not body:
            raise ToolError("falta el mensaje")
        app = str(a.get("app") or "")
        chat = await self.agents.find(app, str(a.get("chat") or ""))
        ready = note(f"¿Escribo en «{chat.title}» de {app.capitalize()}: «{{}}»?", chat.title, app.capitalize(), body)
        if not await self.confirmed(ask, ready):
            return "ok: no escribí nada"
        return await self.agents.write(app, chat, ready.body)

    def attach_whatsapp(self, wa: Any) -> None:
        self.whatsapp = wa
        wa.on_change = self.sync_whatsapp
        self.sync_whatsapp()

    def sync_whatsapp(self) -> None:
        for tool in self.whatsapp_tools():
            self.tools[tool.name] = tool

    def whatsapp_tools(self) -> list[Tool]:
        return [
            Tool("whatsapp_chats", "Muestra los chats recientes de WhatsApp. unread: solo los que tienen mensajes sin leer.", {"unread": {"type": "boolean"}}, (), self.whatsapp_chats, private=True),
            Tool("whatsapp_read", "Muestra los últimos mensajes del chat de WhatsApp con una persona o grupo.", {"who": text("persona o grupo")}, ("who",), self.whatsapp_read, private=True),
            Tool("whatsapp_search", "Busca un texto en los chats de WhatsApp.", {"query": text("qué buscar")}, ("query",), self.whatsapp_search, private=True),
            Tool(
                "whatsapp_send",
                "Manda un mensaje de WhatsApp a una persona o grupo (pide confirmación). text: solo lo que hay que decir, tal cual.",
                {"to": text("persona o grupo"), "text": text("mensaje")},
                ("to", "text"),
                self.whatsapp_send,
                confirms=True,
                private=True,
            ),
        ]

    async def whatsapp_chats(self, a, ask) -> str:
        return self.whatsapp.overview(bool(a.get("unread")))

    async def whatsapp_read(self, a, ask) -> str:
        return self.whatsapp.conversation(str(a.get("who") or "").strip())

    async def whatsapp_search(self, a, ask) -> str:
        return self.whatsapp.lookup(str(a.get("query") or "").strip())

    async def whatsapp_send(self, a, ask) -> str:
        body = str(a.get("text") or "").strip()[:MAX_WHATSAPP]
        if not body:
            raise ToolError(INCOMPLETE)
        if not self.whatsapp.linked:
            await self.open_prefs("whatsapp")
            raise ToolError("WhatsApp no está vinculado. Te abrí Preferencias: dale a Conectar, escanea el código con tu celular y me lo vuelves a pedir")
        jid, name = self.whatsapp.pick(str(a.get("to") or "").strip())
        body = body[0].upper() + body[1:]
        ready = note(f"¿Le mando a {name}: «{{}}»?", name, "WhatsApp", body, MAX_WHATSAPP)
        if not await self.confirmed(ask, ready):
            return "ok: no mandé nada"
        await self.whatsapp.send(jid, ready.body)
        return f"ok: mandado a {name}"

    async def open_prefs(self, tab: str) -> None:
        if self.show is not None:
            await self.show({"type": "prefs", "tab": tab})

    async def message_send(self, a, ask) -> str:
        from . import redes
        from .mano import MotorError, Refused

        net = redes.network(str(a.get("network") or ""))
        who, body = str(a.get("to") or "").strip()[:80], redes.tidy(a.get("text"))
        if not who or not body:
            raise ToolError(INCOMPLETE)
        if net == "whatsapp" and self.whatsapp is not None:
            return await self.whatsapp_send({"to": who, "text": body}, ask)
        site = redes.NETWORKS.get(net)
        if site is None:
            raise ToolError("por esa red no sé mandar; puedo por " + ", ".join(["WhatsApp", *(n.name for n in redes.NETWORKS.values())]))
        if net not in self.networks():
            await self.open_prefs("redes")
            raise ToolError(f"{site.name} está apagado. Te abrí Preferencias, Redes: entra a tu cuenta, enciéndelo y me lo vuelves a pedir")
        if len(body) > redes.MAX_TEXT:
            raise ToolError("ese mensaje está muy largo")
        if body.startswith("/"):
            raise ToolError("eso sería un comando de la app, no un mensaje")
        if self.hand is None:
            raise ToolError("ahorita no tengo mi cursor a la mano")
        body = body[0].upper() + body[1:]
        try:
            ok, note = await redes.deliver(self.hand, net, who, body, ask)
        except (MotorError, Refused) as e:
            raise ToolError(str(e)) from e
        if not ok:
            raise ToolError(note)
        return f"ok: {note or 'mandado'}"

    def build(self) -> list[Tool]:
        return [
            Tool("quick", "Contesta al instante cosas de la compu, sin modelo.", {}, (), self.quick.run, local=True),
            Tool("quick_pc", "Mueve cosas de la compu al instante, sin modelo.", {}, (), self.quick.run, desktop=True, local=True),
            Tool("quick_private", "Contesta cosas tuyas al instante, sin modelo.", {}, (), self.quick.run, private=True, local=True),
            Tool("get_time", "Fecha y hora actual; solo si el usuario la pregunta.", {}, (), self.get_time),
            Tool(
                "set_timer",
                "Pone un temporizador o recordatorio; el sapo avisa al vencer. Usa minutes (en cuánto) o at (HH:MM, 24 h).",
                {"minutes": {"type": "number", "description": "minutos desde ahora"}, "at": text("hora HH:MM"), "text": text("qué recordar")},
                ("text",),
                self.set_timer,
            ),
            Tool("list_timers", "Lista los recordatorios y temporizadores pendientes.", {}, (), self.list_timers),
            Tool(
                "volume",
                "Volumen de la PC: subir, bajar, fijar %, silenciar o consultar.",
                {"action": enum("up", "down", "set", "mute", "unmute", "get"), "percent": {"type": "integer", "description": "0-100; para set o cuánto subir/bajar"}},
                ("action",),
                self.volume,
            ),
            Tool(
                "brightness",
                "Brillo de la pantalla: subir, bajar, fijar % o consultar.",
                {"action": enum("up", "down", "set", "get"), "percent": {"type": "integer", "description": "0-100; para set o cuánto subir/bajar"}},
                ("action",),
                self.set_brightness,
            ),
            Tool(
                "obs_record",
                "Empieza o detiene la grabación de OBS (graba, deja de grabar).",
                {"action": enum("start", "stop")},
                ("action",),
                self.obs_record,
            ),
            Tool("obs_scene", "Cambia la escena activa de OBS por nombre.", {"name": text("nombre de la escena")}, ("name",), self.obs_scene),
            Tool("media", "Control de música/video: play/pausa, siguiente, anterior, detener.", {"action": enum("play_pause", "next", "previous", "stop", "resume")}, ("action",), self.media),
            Tool("open_app", "Abre una aplicación por nombre (Spotify, Chrome, bloc de notas...).", {"name": text("nombre de la app")}, ("name",), self.open_app, desktop=True),
            Tool("open_url", "Abre una página web en el navegador.", {"url": text("dirección web"), "browser": text("chrome, brave, edge, firefox u opera, solo si lo pide")}, ("url",), self.open_url, desktop=True),
            Tool("look_up", "Consulta un dato en internet y lo contesta hablando, sin abrir nada: precios, dólar, noticias, resultados, quién es, cuándo sale.", {"query": text("la pregunta completa")}, ("query",), self.look_up),
            Tool("show_images", "Enseña varias imágenes de internet sobre algo, en el notch de la pantalla.", {"query": text("de qué son las imágenes")}, ("query",), self.show_images),
            Tool("web_search", "Abre el navegador con una búsqueda, si quiere verla en pantalla.", {"query": text("qué buscar")}, ("query",), self.web_search, desktop=True),
            Tool("open_folder", "Abre una carpeta (documentos, descargas, escritorio, imágenes, música, videos o una ruta).", {"name": text("carpeta o ruta")}, ("name",), self.open_folder, desktop=True),
            Tool("create_note", "Crea una nota de texto en Documentos/Sapo.", {"text": text("contenido"), "title": text("título corto")}, ("text",), self.create_note),
            Tool("clipboard_read", "Lee el texto del portapapeles.", {}, (), self.clipboard_read),
            Tool("clipboard_write", "Copia un texto al portapapeles.", {"text": text("texto a copiar")}, ("text",), self.clipboard_write),
            Tool("list_windows", "Lista las ventanas abiertas.", {}, (), self.list_windows),
            Tool(
                "window",
                "Minimiza, maximiza, restaura o enfoca una ventana por título o app.",
                {"action": enum("minimize", "maximize", "restore", "focus"), "title": text("título o app de la ventana")},
                ("action", "title"),
                self.window,
                desktop=True,
            ),
            Tool(
                "move_window",
                "Mueve una ventana a la posición x, y de la pantalla (en píxeles, esquina superior izquierda).",
                {"title": text("título o app de la ventana"), "x": {"type": "integer", "description": "posición horizontal"}, "y": {"type": "integer", "description": "posición vertical"}},
                ("title", "x", "y"),
                self.move_window,
                desktop=True,
            ),
            Tool("undo", "Deshace la última acción reversible (volumen, mover ventana). Minimizar, maximizar y cerrar no se deshacen.", {}, (), self.undo),
            Tool("minimize_all", "Minimiza todas las ventanas (minimiza todo, muestra el escritorio).", {}, (), self.minimize_all, desktop=True),
            Tool("calcular", "Hace cuentas exactas (+ - * / ^ y paréntesis).", {"expresion": text("la cuenta, por ejemplo 144/12+7*3")}, ("expresion",), self.calcular),
            Tool("close_window", "Cierra una ventana o app (pide confirmación).", {"title": text("título o app de la ventana")}, ("title",), self.close_window, desktop=True, confirms=True),
            Tool(
                "weather",
                "Clima actual y pronóstico (hoy o mañana). city opcional; sin city usa la ciudad del usuario.",
                {"city": text("ciudad, si la dijo"), "day": enum("hoy", "mañana")},
                (),
                self.weather,
            ),
            Tool(
                "play_music",
                "Pone una canción, artista o playlist y le da play (en Yokisfy, Spotify o YouTube). where solo si dijo dónde.",
                {"query": text("qué poner"), "where": enum("youtube", "spotify", "yokisfy")},
                ("query",),
                self.play_music,
            ),
            Tool(
                "control_pc",
                "El sapo saca su propio cursor y maneja la compu solo, viendo la pantalla: abre apps y páginas, da clics, escribe, arrastra. Para lo que pida hacer en la compu que ninguna otra herramienta haga, o de varios pasos. goal: todo lo que pidió, completo; app: dónde empezar.",
                {"goal": text("qué lograr, con detalle"), "app": text("app o ventana, si la dijo")},
                ("goal",),
                self.control_pc,
                desktop=True,
            ),
            Tool(
                "message_send",
                "Manda un mensaje a una persona por Discord, Instagram, Telegram, Messenger o X (pide confirmación). text: solo lo que hay que decir, tal cual. Si falta a quién o qué, mándalo vacío.",
                {"network": {"type": "string", "enum": ["discord", "instagram", "telegram", "messenger", "x", "whatsapp"]}, "to": text("persona"), "text": text("mensaje")},
                ("network", "to", "text"),
                self.message_send,
                desktop=True,
                confirms=True,
                private=True,
            ),
            Tool("take_screenshot", "Toma una captura de pantalla y la GUARDA como imagen (cuando pide tomar, sacar o guardar una captura). No la describe.", {}, (), self.take_screenshot, desktop=True),
            Tool(
                "screen",
                "Mira la pantalla del usuario y contesta sobre lo que hay en ella: preguntas, errores, textos, imágenes, qué hacer. mode: ver contesta; copiar copia el texto que pide; nota lo guarda en una nota; recordar crea un recordatorio con la fecha que se ve; senalar enseña dónde dar clic; vigilar avisa cuando algo termine o cambie; dejar para de vigilar.",
                {"question": text("lo que pidió, con sus palabras completas"), "mode": enum(*MODES)},
                (),
                self.screen,
                desktop=True,
            ),
            Tool("lock_pc", "Bloquea la PC.", {}, (), self.lock_pc, desktop=True),
            Tool("power", "Apaga, reinicia o suspende la PC (pide confirmación).", {"action": enum("shutdown", "restart", "sleep")}, ("action",), self.power, confirms=True),
            Tool(
                "clip",
                "Guarda un clip de video de los últimos segundos de la pantalla con audio (clipea eso, graba eso, guarda eso).",
                {"seconds": {"type": "integer", "description": "cuántos segundos hacia atrás; por defecto el de la config (30)"}},
                (),
                self.clip,
            ),
            Tool(
                "file_search",
                "Busca archivos o carpetas por nombre en Escritorio, Documentos, Descargas, Imágenes, Videos y D:.",
                {"query": text("qué buscar"), "folder": text("carpeta donde buscar, si la dijo (descargas, documentos...)")},
                ("query",),
                self.file_search,
            ),
            Tool(
                "file_copy",
                "Copia un archivo o carpeta a otra carpeta. source: nombre o ruta; dest: carpeta.",
                {"source": text("archivo o carpeta a copiar"), "dest": text("carpeta destino")},
                ("source", "dest"),
                self.file_copy,
            ),
            Tool(
                "file_move",
                "Mueve un archivo o carpeta a otra carpeta (pide confirmación).",
                {"source": text("archivo o carpeta a mover"), "dest": text("carpeta destino")},
                ("source", "dest"),
                self.file_move,
                confirms=True,
            ),
            Tool(
                "file_rename",
                "Cambia el nombre de un archivo o carpeta (pide confirmación).",
                {"path": text("archivo o carpeta"), "new_name": text("nombre nuevo")},
                ("path", "new_name"),
                self.file_rename,
                confirms=True,
            ),
            Tool("file_undo", "Deshace lo último que se movió o renombró.", {}, (), self.file_undo),
            Tool("delete_file", "Manda un archivo o carpeta a la papelera (pide confirmación).", {"path": text("ruta o nombre del archivo")}, ("path",), self.delete_file, confirms=True),
        ]

    def specs(self) -> list[dict[str, Any]]:
        hide = self.whatsapp is not None and not self.whatsapp.linked
        return [t.spec() for t in self.tools.values() if not t.local and not (hide and t.name.startswith("whatsapp_") and t.name != "whatsapp_send")]

    async def run(self, name: str, args: Any, game: bool = False, ask: Ask | None = None) -> Result:
        tool = self.tools.get(name)
        if tool is None:
            return Result(f"error: no existe la herramienta {name}", ok=False)
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except ValueError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        if game and tool.desktop and not (name == "control_pc" and self.hand is not None):
            return Result("bloqueado: el usuario está jugando", ok=False, blocked=True)
        self.in_game = game
        try:
            return Result(await tool.handler(args, ask))
        except (ToolError, WhatsAppError, AgentError, ClipError) as e:
            return Result(f"error: {e}", ok=False)
        except Exception as e:
            log.warning("la herramienta %s falló: %r", name, e)
            return Result(f"error: {e!r}"[:300], ok=False)

    async def confirmed(self, ask: Ask | None, question: str) -> bool:
        return ask is not None and await ask(question)

    async def call(self, fn, *args):
        return await asyncio.to_thread(fn, *args)

    async def get_time(self, a, ask) -> str:
        n = self.now()
        return f"{DAYS[n.weekday()]} {n.day} de {MONTHS[n.month - 1]} de {n.year}, {n:%H:%M}"

    async def set_timer(self, a, ask) -> str:
        what = str(a.get("text") or "tu recordatorio").strip()[:120]
        now = self.now()
        if a.get("at"):
            m = re.fullmatch(r"\s*(\d{1,2})[:.h](\d{2})\s*", str(a["at"]))
            if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
                raise ToolError("hora inválida, usa HH:MM")
            due = now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
            if due <= now or a.get("day") == "mañana":
                due += timedelta(days=1)
            seconds = (due - now).total_seconds()
        else:
            try:
                seconds = float(a.get("minutes")) * 60
            except (TypeError, ValueError):
                raise ToolError("falta minutes o at")
            due = now + timedelta(seconds=seconds)
        if not 0 < seconds <= MAX_TIMER:
            raise ToolError("el tiempo debe ser entre 1 segundo y 7 días")
        if self.reminders is not None:
            self.reminders.add(what, due)
        else:
            task = asyncio.create_task(self.fire(seconds, what))
            self.timers.add(task)
            self.pending[task] = (due, what)
            task.add_done_callback(self.timers.discard)
            task.add_done_callback(lambda t: self.pending.pop(t, None))
        return f"listo: aviso a las {due:%H:%M} ({round(seconds / 60, 1):g} min): {what}"

    async def list_timers(self, a, ask) -> str:
        now = self.now()
        if self.reminders is not None:
            items = [(datetime.fromisoformat(i["due"]), i["text"]) for i in self.reminders.items()]
        else:
            items = sorted((d, w) for t, (d, w) in self.pending.items() if not t.done())
        if not items:
            return "no tienes recordatorios pendientes"
        def when(d: datetime) -> str:
            return f"{d:%H:%M}" + ("" if d.date() == now.date() else " de mañana" if (d.date() - now.date()).days == 1 else f" del {d:%d/%m}")
        return f"tienes {len(items)}: " + "; ".join(f"{when(d)}: {w}" for d, w in items)

    async def fire(self, seconds: float, what: str) -> None:
        await self.sleep(seconds)
        if self.notify:
            await self.notify(what)

    async def volume(self, a, ask) -> str:
        action = a.get("action")
        pct = a.get("percent")
        before = await self.call(self.pc.volume) if action != "get" else None
        if action in ("up", "down"):
            current, _ = await self.call(self.pc.volume)
            step = int(pct) if isinstance(pct, (int, float)) and pct else 10
            await self.call(self.pc.set_volume, max(0, min(100, current + (step if action == "up" else -step))))
        elif action == "set":
            if not isinstance(pct, (int, float)):
                raise ToolError("falta percent")
            await self.call(self.pc.set_volume, max(0, min(100, int(pct))))
        elif action in ("mute", "unmute"):
            await self.call(self.pc.set_mute, action == "mute")
        elif action != "get":
            raise ToolError("acción inválida")
        level, muted = await self.call(self.pc.volume)
        if before is not None and before != (level, muted):
            self.pila.meter(f"volumen de {before[0]}%" + (" (silenciado)" if before[1] else ""), self.restore_volume(*before))
        return f"volumen: {level}%" + (" (silenciado)" if muted else "")

    def restore_volume(self, level: int, muted: bool):
        async def back() -> None:
            await self.call(self.pc.set_volume, level)
            await self.call(self.pc.set_mute, muted)

        return back

    async def set_brightness(self, a, ask) -> str:
        action = a.get("action")
        pct = a.get("percent")
        if action not in ("up", "down", "set", "get"):
            raise ToolError("acción inválida")
        try:
            if action in ("up", "down"):
                current = await self.call(self.brightness.get)
                step = int(pct) if isinstance(pct, (int, float)) and pct else 10
                await self.call(self.brightness.set, max(0, min(100, current + (step if action == "up" else -step))))
            elif action == "set":
                if not isinstance(pct, (int, float)):
                    raise ToolError("falta percent")
                await self.call(self.brightness.set, max(0, min(100, int(pct))))
            return f"brillo: {await self.call(self.brightness.get)}%"
        except BrilloError as e:
            return f"no pude cambiar el brillo: {e}"

    def obs_do(self, work: Callable[[Any], str]) -> str:
        try:
            client = self.obs()
        except ObsError:
            raise ToolError("no pude hablar con OBS, ¿está abierto?")
        try:
            return work(client)
        except ObsError as e:
            raise ToolError(f"OBS dice: {e}")
        finally:
            try:
                client.close()
            except Exception:
                pass

    async def obs_record(self, a, ask) -> str:
        action = a.get("action")
        if action not in ("start", "stop"):
            raise ToolError("acción inválida")

        def work(c) -> str:
            active = bool(c.request("GetRecordStatus").get("outputActive"))
            if action == "start":
                if active:
                    return "ya estoy grabando"
                c.request("StartRecord")
                return "ok: empecé a grabar en OBS"
            if not active:
                return "no estoy grabando nada"
            out = c.request("StopRecord").get("outputPath")
            return "ok: dejé de grabar" + (f", quedó en {out}" if out else "")

        return await self.call(self.obs_do, work)

    async def obs_scene(self, a, ask) -> str:
        want = str(a.get("name") or "").strip()
        if not want:
            raise ToolError("falta name")

        def work(c) -> str:
            names = [s.get("sceneName", "") for s in c.request("GetSceneList").get("scenes") or []]
            hit = best_match(want, names)
            if hit is None:
                raise ToolError(f"no hay una escena «{want}» en OBS" + (": " + ", ".join(names[:8]) if names else ""))
            c.request("SetCurrentProgramScene", {"sceneName": hit})
            return f"ok: escena {hit}"

        return await self.call(self.obs_do, work)

    async def media(self, a, ask) -> str:
        action = a.get("action")
        if action not in ("play_pause", "next", "previous", "stop", "resume"):
            raise ToolError("acción inválida")
        sp, yk = self.spotify, self.yokisfy
        if yk is not None and await yk.alive():
            sounds = bool((await yk.now()).get("playing"))
            if (sounds or sp is None or not sp.pages()) and await yk.control(action):
                return f"ok: Yokisfy {action}"
        if sp is not None and sp.pages() and action == "resume":
            if await sp.resume():
                return "ok: Spotify sigue sonando"
        if sp is not None and sp.pages():
            testid = {"play_pause": "control-button-playpause", "next": "control-button-skip-forward", "previous": "control-button-skip-back"}.get(action)
            if action == "stop":
                if await sp.pause():
                    return "ok: pausé Spotify"
            elif testid and await sp.press(testid):
                return f"ok: Spotify {action}"
        if self.in_game:
            raise ToolError("mientras juegas solo puedo mover la música de Spotify o Yokisfy")
        await self.call(self.pc.media_key, "play_pause" if action == "resume" else action)
        return f"ok: tecla {action} enviada"

    async def open_app(self, a, ask) -> str:
        name = str(a.get("name") or "").strip()
        if not name:
            raise ToolError("falta name")
        try:
            opened = await self.call(self.pc.open_app, name)
        except LookupError:
            site = site_for(name)
            if site is None:
                raise ToolError(f"no encontré la app {name}")
            await self.call(self.pc.open_url, site)
            return f"ok: abrí {site}"
        return f"ok: abrí {opened}"

    async def open_url(self, a, ask) -> str:
        url = str(a.get("url") or "").strip()
        if not url or " " in url:
            raise ToolError("url inválida")
        if not re.match(r"https?://", url, re.I):
            url = "https://" + url.split("://")[-1]
        return f"ok: abrí {url}" + await self.browse(url, a)

    async def browse(self, url: str, a: dict[str, Any]) -> str:
        browser = norm(str(a.get("browser") or ""))
        if not browser:
            await self.call(self.pc.open_url, url)
            return ""
        try:
            await self.call(self.pc.open_url, url, browser)
        except LookupError:
            await self.call(self.pc.open_url, url)
            return f" en tu navegador de siempre, no encontré {browser}"
        return f" en {browser}"

    async def show_images(self, a, ask) -> str:
        more = bool(a.get("more"))
        q = str(a.get("query") or "").strip()
        if self.show is None:
            raise ToolError("no tengo dónde enseñarlas")
        if not q and not (more and self.pictures.query):
            raise ToolError("no me dijiste de qué")
        try:
            album = await self.pictures.show(q, more)
        except OSError as e:
            log.warning("no pude guardar las imágenes: %s", type(e).__name__)
            raise ToolError("no pude guardar las imágenes") from e
        if album is None:
            raise ToolError("ya no encontré más imágenes" if more else f"no encontré imágenes de {q}")
        await self.show(album)
        about = self.pictures.query
        if more:
            return f"{EXACT}Van otras de {about}."
        if about != q:
            return f"{EXACT}De {q} no hallé, pero mira, estas son de {about}."
        return f"{EXACT}Mira, encontré {'una imagen' if len(album['items']) == 1 else 'estas imágenes'} de {about}."

    async def look_up(self, a, ask) -> str:
        q = str(a.get("query") or "").strip()
        if not q:
            raise ToolError("falta query")
        try:
            found, exact = await self.online.ask(q)
        except Exception as e:
            log.warning("la consulta en internet falló: %s", type(e).__name__)
            raise ToolError("no me pude conectar a internet para checarlo") from e
        if not found:
            raise ToolError("busqué en internet y no salió nada claro de eso")
        return f"{EXACT if exact else FOUND}{found}"

    async def web_search(self, a, ask) -> str:
        q = str(a.get("query") or "").strip()
        if not q:
            raise ToolError("falta query")
        return f"ok: busqué «{q}»" + await self.browse(self.search_url.replace("{q}", quote_plus(q)), a)

    def resolve_folder(self, name: str) -> Path:
        key = FOLDERS.get(norm(name))
        if key:
            return self.pc.folder(key)
        p = Path(name).expanduser()
        if p.is_absolute():
            return p
        for base in ("desktop", "documents", "downloads", "home"):
            candidate = self.pc.folder(base) / name
            if candidate.exists():
                return candidate
        raise ToolError(f"no encontré {name}")

    async def open_folder(self, a, ask) -> str:
        path = self.resolve_folder(str(a.get("name") or "documentos"))
        if not path.is_dir():
            raise ToolError(f"no existe la carpeta {path}")
        await self.call(self.pc.open_path, path)
        return f"ok: abrí {path}"

    async def create_note(self, a, ask) -> str:
        body = str(a.get("text") or "").strip()
        if not body:
            raise ToolError("falta text")
        title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(a.get("title") or "")).strip()[:40] or "nota"
        folder = self.notes_dir or self.pc.folder("documents") / "Sapo"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.now():%Y-%m-%d %H%M} {title}.txt"
        i = 2
        while path.exists():
            path = folder / f"{self.now():%Y-%m-%d %H%M} {title} {i}.txt"
            i += 1
        path.write_text(body + "\n", encoding="utf-8")
        return f"ok: nota guardada en {path}"

    async def clipboard_read(self, a, ask) -> str:
        content = await self.call(self.clips.current if self.clips else self.pc.clipboard)
        if not content:
            return "el portapapeles está vacío o no tiene texto"
        return "portapapeles: " + content[:1000]

    async def clipboard_write(self, a, ask) -> str:
        await self.call(self.pc.set_clipboard, str(a.get("text") or ""))
        return "ok: copiado al portapapeles"

    async def list_windows(self, a, ask) -> str:
        windows = await self.call(self.pc.windows)
        if not windows:
            return "no hay ventanas abiertas"
        return "ventanas: " + "; ".join(f"{w.title} ({w.process})" for w in windows[:20])

    async def target(self, a) -> Window:
        query = str(a.get("title") or "").strip()
        w = find_window(await self.call(self.pc.windows), query)
        if w is None:
            raise ToolError(f"no encontré una ventana «{query}»")
        return w

    async def window(self, a, ask) -> str:
        action = a.get("action")
        if action not in ("minimize", "maximize", "restore", "focus"):
            raise ToolError("acción inválida")
        w = await self.target(a)
        await self.call(self.pc.window_do, w.hwnd, action)
        self.pila.meter(f"{action} {w.title}")
        return f"ok: {action} {w.title}"

    async def move_window(self, a, ask) -> str:
        try:
            x, y = int(a["x"]), int(a["y"])
        except (KeyError, TypeError, ValueError):
            raise ToolError("faltan x e y")
        w = await self.target(a)
        old = await self.call(self.pc.window_rect, w.hwnd)
        await self.call(self.pc.window_move, w.hwnd, x, y, old[2], old[3])

        async def back() -> None:
            await self.call(self.pc.window_move, w.hwnd, *old)

        self.pila.meter(f"la ventana {w.title} en su lugar de antes", back)
        return f"ok: moví {w.title}"

    async def undo(self, a, ask) -> str:
        item = self.pila.sacar()
        if item is None:
            raise ToolError("no hay nada que deshacer")
        if item.inversa is None:
            raise ToolError(f"eso no se deshace ({item.texto})")
        await item.inversa()
        return f"ok: regresé {item.texto}"

    async def minimize_all(self, a, ask) -> str:
        windows = await self.call(self.pc.windows)
        for w in windows:
            await self.call(self.pc.window_do, w.hwnd, "minimize")
        self.pila.meter(f"minimizar {len(windows)} ventanas")
        return f"ok: minimicé {len(windows)} ventanas"

    async def calcular(self, a, ask) -> str:
        expr = str(a.get("expresion") or a.get("expression") or "").strip()
        if not expr:
            raise ToolError("falta expresion")
        result = calculate(expr)
        if result is None:
            raise ToolError(f"no entendí la cuenta «{expr[:60]}»")
        return f"resultado: {result}"

    async def close_window(self, a, ask) -> str:
        w = await self.target(a)
        if not await self.confirmed(ask, f"¿Cierro «{w.title[:50]}»?"):
            return "cancelado: el usuario no confirmó"
        await self.call(self.pc.window_do, w.hwnd, "close")
        self.pila.meter(f"cerrar {w.title}")
        return f"ok: cerré {w.title}"

    async def screen(self, a, ask) -> str:
        question = str(a.get("question") or "").strip()
        if self.vista is not None:
            return await self.look_at(question or "¿Qué hay en mi pantalla?", str(a.get("mode") or "ver"), ask)
        if self.see is None:
            raise ToolError("no tengo visión")
        image = await self.call(self.pc.screenshot)
        prompt = "Describe en español, en 2 o 3 frases, qué se ve en esta captura de pantalla: apps, ventanas y contenido principal."
        if question:
            prompt += f" Responde además: {question}"
        description = (await self.see(image, prompt)).strip()
        return "pantalla: " + (description[:800] or "no pude distinguir nada")

    async def look_at(self, question: str, mode: str, ask: Ask | None) -> str:
        mode = mode if mode in MODES else "ver"
        if mode == "dejar":
            return SEEN + ("Va, ya no la vigilo." if self.vista.stop() else "No estaba vigilando nada.")
        try:
            if mode == "vigilar":
                return SEEN + await self.vista.watch(question)
            out, shots = await self.vista.solve(Look(mode, question))
        except (VistaError, MotorError, Refused) as e:
            raise ToolError(str(e)) from e
        told = out["respuesta"]
        body = str(out.get("texto") or "").strip()
        if mode == "copiar" and body:
            await self.call(self.pc.set_clipboard, body)
        elif mode == "nota" and body:
            await self.create_note({"title": out.get("titulo"), "text": body}, ask)
        elif mode == "recordar":
            when = due(str(out.get("cuando") or ""), self.now())
            what = " ".join(str(out.get("que") or "").split())
            if when is None or not what or self.reminders is None:
                raise ToolError("no encontré una fecha que venga; dime para cuándo te lo recuerdo")
            self.reminders.add(what, when)
            told = f"Va, el {DAYS[when.weekday()]} {when.day} de {MONTHS[when.month - 1]} a las {when:%H:%M} te recuerdo: {what}."
        elif mode == "senalar":
            await self.vista.point(out, shots[0])
        return SEEN + told

    async def get(self, url: str, params: dict[str, Any], kind: str = "json") -> Any:
        if self.fetch is not None:
            return await self.fetch(url, params)
        if self.net is None:
            self.net = httpx.AsyncClient(timeout=8, follow_redirects=True, headers={"User-Agent": AGENT, "Accept-Language": "es-MX,es;q=0.9"})
        r = await self.net.get(url, params=params or None)
        r.raise_for_status()
        return r.json() if kind == "json" else r.text

    async def weather(self, a, ask) -> str:
        city = str(a.get("city") or "").strip()
        tomorrow = 1 if norm(str(a.get("day") or "")).startswith("man") else 0
        try:
            if city:
                found = (await self.get("https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1, "language": "es"})).get("results") or []
                if not found:
                    raise ToolError(f"no encontré la ciudad {city}")
                lat, lon, place = found[0]["latitude"], found[0]["longitude"], found[0]["name"]
            else:
                where = await self.get("https://ipapi.co/json/", {})
                lat, lon, place = where["latitude"], where["longitude"], where.get("city") or "tu zona"
            w = await self.get(
                "https://api.open-meteo.com/v1/forecast",
                {
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                    "timezone": "auto",
                    "forecast_days": 2,
                },
            )
            d = w["daily"]
            line = (
                f"clima en {place} {'mañana' if tomorrow else 'hoy'}: {sky(d['weather_code'][tomorrow])}, "
                f"máxima {round(d['temperature_2m_max'][tomorrow])} °C, mínima {round(d['temperature_2m_min'][tomorrow])} °C, "
                f"probabilidad de lluvia {d['precipitation_probability_max'][tomorrow] or 0}%"
            )
            if not tomorrow and w.get("current"):
                line += f"; ahorita {round(w['current']['temperature_2m'])} °C y {sky(w['current']['weather_code'])}"
            return line
        except ToolError:
            raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
            raise ToolError("no pude consultar el clima, ¿hay internet?")

    def make_agent(self, steps: int, done_when: Callable[[str], bool] | None = None) -> Any:
        if self.agent is not None:
            return self.agent(steps=steps, done_when=done_when)
        if self.see is None:
            raise ToolError("no tengo visión para ver la pantalla")
        from .desktop import DesktopAgent, Hands

        return DesktopAgent(Hands(), self.see, lambda h: self.pc.window_do(h, "focus"), sleep=self.sleep, max_steps=steps, done_when=done_when, verify=self.look)

    def find_window(self, name: str) -> Window | None:
        key = norm(name)
        shown = [w for w in self.pc.windows() if norm(w.process) not in ("sapo exe", "godot") and "godot" not in norm(w.process)]
        if not key:
            return shown[0] if shown else None
        for w in shown:
            if key in norm(w.process).replace(" exe", ""):
                return w
        for w in shown:
            if key in norm(w.title):
                return w
        return None

    async def wait_window(self, name: str, seconds: float = 15.0) -> Window | None:
        for _ in range(int(seconds / 0.5)):
            win = await self.call(self.find_window, name)
            if win is not None:
                return win
            await self.sleep(0.5)
        return None

    async def control_pc(self, a, ask) -> str:
        goal = str(a.get("goal") or "").strip()
        if not goal:
            raise ToolError("falta qué hacer")
        app = str(a.get("app") or "").strip()
        if self.hand is not None:
            return await self.use_hand(goal, app, ask)
        win = await self.call(self.find_window, app)
        if win is None and app:
            try:
                await self.call(self.pc.open_app, app)
            except LookupError:
                raise ToolError(f"no encontré la app {app}")
            win = await self.wait_window(app)
        if win is None:
            raise ToolError("no encontré esa ventana")
        ok, note = await self.make_agent(10).run(win.hwnd, goal)
        if not ok:
            raise ToolError(note)
        return f"ok: lo hice en {win.title or app}: {note}"

    async def use_hand(self, goal: str, app: str, ask: Ask | None) -> str:
        from .mano import MotorError, Refused

        try:
            ok, note = await self.hand.run(goal, app, ask, self.in_game)
        except (MotorError, Refused) as e:
            raise ToolError(str(e)) from e
        if self.hand.halted:
            return f"{EXACT}Va, ahí lo dejo. Si quieres que lo termine, dime «sigue»."
        if not ok:
            raise ToolError(note)
        return f"{EXACT}{note}" if self.hand.spoken else f"ok: {note or 'ya quedó'}"

    async def spotify_play(self, query: str) -> tuple[bool, str]:
        await self.call(self.pc.open_url, f"spotify:search:{quote(query)}")
        win = await self.wait_window("spotify", 20)
        if win is None:
            return False, "no se abrió Spotify"
        await self.sleep(2.5)
        words = [w for w in norm(query).split() if len(w) > 3] or norm(query).split()

        def playing(title: str) -> bool:
            return not norm(title).startswith("spotify") and all(w in norm(title) for w in words)

        agent = self.make_agent(5, playing)
        return await agent.run(
            win.hwnd,
            f"Haz que empiece a sonar «{query}»: dale doble click a esa canción en los resultados de búsqueda (fila de Canción), o al botón verde de play del mejor resultado.",
        )

    async def play_music(self, a, ask) -> str:
        query = str(a.get("query") or "").strip()
        if not query:
            raise ToolError("falta qué poner")
        sp, yk = self.spotify, self.yokisfy
        where = a.get("where") or ""
        if yk is not None and not where and await yk.alive():
            theirs = from_library(query, getattr(sp, "items", None) or [])
            where = "spotify" if theirs is not None and await yk.mine(query) is None else "yokisfy"
        if yk is not None and where == "yokisfy":
            if not await yk.alive():
                if self.in_game:
                    raise ToolError("Yokisfy está cerrada y mientras juegas no la abro")
                try:
                    await self.call(self.pc.open_app, "Yokisfy")
                except LookupError:
                    raise ToolError("no encontré Yokisfy en la compu")
                if not await yk.wait(self.sleep):
                    raise ToolError("abrí Yokisfy pero no contestó")
            ok, note = await yk.play(query, self.sleep)
            if ok:
                return f"ok: ya suena en Yokisfy: {note}"
            raise ToolError(f"no pude ponerla en Yokisfy: {note}")
        wants_spotify = where == "spotify" or (where != "youtube" and sp is not None and sp.installed())
        if wants_spotify and sp is not None and sp.installed():
            ok, note = await sp.play(query, self.sleep)
            if ok:
                return f"ok: ya suena en Spotify: {note}"
            raise ToolError(f"no pude ponerla en Spotify: {note}")
        if self.in_game:
            raise ToolError("mientras juegas solo puedo poner música en Spotify o Yokisfy")
        if where == "spotify":
            ok, note = await self.spotify_play(query)
            if not ok:
                raise ToolError(f"abrí Spotify pero no pude darle play: {note}")
            return f"ok: ya suena en Spotify: {note}"
        video = None
        try:
            page = await self.get("https://www.youtube.com/results", {"search_query": query}, kind="text")
            found = re.search(r'"videoId":"([\w-]{11})"', page or "")
            video = found.group(1) if found else None
        except (httpx.HTTPError, TypeError):
            video = None
        if video:
            await self.call(self.pc.open_url, f"https://www.youtube.com/watch?v={video}")
            return f"ok: puse {query} en YouTube"
        await self.call(self.pc.open_url, "https://www.youtube.com/results?search_query=" + quote_plus(query))
        return f"ok: abrí YouTube buscando {query}"

    async def take_screenshot(self, a, ask) -> str:
        path = await self.call(self.pc.save_screenshot)
        return f"ok: captura guardada en Imágenes/{path.parent.name}/{path.name}"

    async def lock_pc(self, a, ask) -> str:
        await self.call(self.pc.lock)
        return "ok: PC bloqueada"

    async def power(self, a, ask) -> str:
        action = a.get("action")
        if action not in POWER:
            raise ToolError("acción inválida")
        if not await self.confirmed(ask, POWER[action]):
            return "cancelado: el usuario no confirmó"
        await self.call(self.pc.power, action)
        return f"ok: {action} en marcha"

    def protected(self, path: Path) -> bool:
        resolved = path.resolve()
        if resolved.parent == resolved:
            return True
        roots = [Path("C:/Windows"), Path("C:/Program Files"), Path("C:/Program Files (x86)"), Path("C:/ProgramData")]
        if any(resolved == r or r in resolved.parents for r in roots):
            return True
        keys = ("home", "desktop", "documents", "downloads", "pictures", "music", "videos")
        return any(resolved == self.pc.folder(k).resolve() for k in keys)

    async def delete_file(self, a, ask) -> str:
        name = str(a.get("path") or "").strip()
        if not name:
            raise ToolError("falta path")
        path = self.resolve_folder(name)
        if not path.exists():
            raise ToolError(f"no encontré {name}")
        if self.protected(path):
            raise ToolError("esa ruta no la toco")
        if not await self.confirmed(ask, f"¿Mando «{path.name[:50]}» a la papelera?"):
            return "cancelado: el usuario no confirmó"
        await self.call(self.pc.trash, path)
        return f"ok: {path} está en la papelera"

    def short(self, p: Path) -> str:
        return f"{p.parent.name}/{p.name}" if p.parent.name else str(p)

    async def file_search(self, a, ask) -> str:
        q = str(a.get("query") or "").strip()
        if not q:
            raise ToolError("falta query")
        try:
            hits = await self.call(self.archivos.buscar, q, str(a.get("folder") or ""))
        except ArchivoError as e:
            raise ToolError(str(e))
        if not hits:
            return f"no encontré nada que se llame «{q}»"
        return f"encontré {len(hits)}: " + "; ".join(str(p) for p in hits)

    async def file_copy(self, a, ask) -> str:
        try:
            src, dst = await self.call(self.archivos.copiar, str(a.get("source") or ""), str(a.get("dest") or ""))
        except ArchivoError as e:
            raise ToolError(str(e))
        return f"ok: copié {src.name} a {dst.parent}"

    async def file_move(self, a, ask) -> str:
        try:
            src, dst = await self.call(self.archivos.plan_mover, str(a.get("source") or ""), str(a.get("dest") or ""))
            if not await self.confirmed(ask, f"¿Muevo «{src.name[:50]}» a {dst.parent.name}?"):
                return "cancelado: el usuario no confirmó"
            await self.call(self.archivos.mover, src, dst)
        except ArchivoError as e:
            raise ToolError(str(e))
        return f"ok: moví {src.name} a {dst.parent}"

    async def file_rename(self, a, ask) -> str:
        try:
            src, dst = await self.call(self.archivos.plan_renombrar, str(a.get("path") or ""), str(a.get("new_name") or ""))
            if not await self.confirmed(ask, f"¿Le cambio el nombre a «{src.name[:40]}» por «{dst.name[:40]}»?"):
                return "cancelado: el usuario no confirmó"
            await self.call(self.archivos.renombrar, src, dst)
        except ArchivoError as e:
            raise ToolError(str(e))
        return f"ok: ahora se llama {dst.name}"

    async def file_undo(self, a, ask) -> str:
        try:
            return "ok: " + await self.call(self.archivos.deshacer)
        except ArchivoError as e:
            raise ToolError(str(e))

    async def take_clip(self, seconds: float | None = None) -> ClipResult:
        if self.clipper is None:
            result = ClipResult("error", reason="off")
        else:
            result = await self.clipper.save(seconds)
        if self.emit is not None:
            await self.emit(result.message())
        return result

    async def clip(self, a, ask) -> str:
        seconds = a.get("seconds")
        if isinstance(seconds, str):
            try:
                seconds = float(seconds)
            except ValueError:
                seconds = None
        result = await self.take_clip(seconds if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) else None)
        if result.state != "saved":
            reasons = {
                "off": "los clips están apagados; se activan en Preferencias",
                "no_ffmpeg": "no encontré FFmpeg",
                "not_ready": "el grabador todavía no tiene video",
                "hotkey": "el atajo de Medal es inválido",
            }
            raise ToolError(reasons.get(result.reason, "no se pudo guardar el clip"))
        if result.via in ("medal", "gamebar"):
            return f"ok: le pedí el clip a {'Medal' if result.via == 'medal' else 'la Xbox Game Bar'}"
        return f"ok: clip de {round(result.seconds or 0)} s guardado en {result.path}"
