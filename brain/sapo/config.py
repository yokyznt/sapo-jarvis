import asyncio
import json
import logging
import os
import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from .listen import DEFAULT_PTT, MODES, norm_quiet, valid_ptt

PROMPTS = Path(__file__).parent / "prompts"
PERSONALITIES = ("sarcastico", "tierno", "tranquilo", "chistoso", "grosero", "como_yo")
ACCENTS = ("mexicano", "argentino", "espanol", "colombiano", "chileno", "neutro")
DEFAULT_BLACKLIST = (
    "keepass",
    "1password",
    "bitwarden",
    "bbva",
    "banamex",
    "santander",
    "banorte",
    "whatsapp",
    "outlook",
    "gmail",
    "inprivate",
    "incógnito",
    "hermes",
)

log = logging.getLogger("sapo.config")


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "Sapo"


def home_dir() -> Path:
    home = os.environ.get("SAPO_HOME")
    return Path(home) if home else data_dir()


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8765
    lang: str = "es"
    ollama_url: str = "http://127.0.0.1:11434"
    big_model: str = "qwen3.5:4b"
    small_model: str = "qwen3.5:2b"
    groq_key: str | None = None
    groq_model: str = "openai/gpt-oss-20b"
    db_path: Path = field(default_factory=lambda: data_dir() / "memoria.db")
    history: int = 12
    num_predict: int = 320
    min_vram_mb: int = 6000
    tools: bool = True
    confirm_timeout: float = 30.0
    search_url: str = "https://duckduckgo.com/?q={q}"
    notes_dir: Path | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ.get
        s = cls()
        s.host = env("SAPO_HOST", s.host)
        s.port = int(env("SAPO_PORT", s.port))
        s.lang = env("SAPO_LANG", s.lang)
        s.ollama_url = env("OLLAMA_URL", s.ollama_url)
        s.big_model = env("SAPO_MODEL_BIG", s.big_model)
        s.small_model = env("SAPO_MODEL_SMALL", s.small_model)
        s.groq_key = env("GROQ_API_KEY") or None
        s.groq_model = env("GROQ_MODEL", s.groq_model)
        db = env("SAPO_DB")
        if db:
            s.db_path = Path(db)
        s.history = int(env("SAPO_HISTORY", s.history))
        s.num_predict = int(env("SAPO_NUM_PREDICT", s.num_predict))
        s.tools = env("SAPO_TOOLS", "1") not in ("0", "no", "false")
        s.confirm_timeout = float(env("SAPO_CONFIRM_TIMEOUT", s.confirm_timeout))
        s.search_url = env("SAPO_SEARCH_URL", s.search_url)
        notes = env("SAPO_NOTES")
        if notes:
            s.notes_dir = Path(notes)
        return s


@dataclass(frozen=True)
class BrainConfig:
    provider: str = "gemini"
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_lite_model: str = "gemini-flash-lite-latest"
    ollama_model: str = ""
    ollama_game_model: str = ""
    personality: str = "sarcastico"
    accent: str = "mexicano"
    comment_minutes: float = 10.0
    attention: bool = True
    vision: bool = True
    ambient: bool = True
    roast_minutes: float = 4.0
    hermes: bool = True
    clip_history: bool = True
    chatty: bool = False
    router: bool = True
    project_roots: tuple[str, ...] = ("~/Trabajos/Proyectos", "D:/Trabajos/Proyectos", "~/Documents/GitHub", "~/source/repos")
    blacklist: tuple[str, ...] = DEFAULT_BLACKLIST

    @classmethod
    def parse(cls, raw: Any) -> "BrainConfig":
        d = cls()
        if not isinstance(raw, dict):
            return d
        values: dict[str, Any] = {}
        for key in ("gemini_model", "gemini_lite_model", "ollama_model", "ollama_game_model"):
            v = raw.get(key)
            if isinstance(v, str) and v.strip():
                values[key] = v.strip()
        for key, allowed in (("provider", ("gemini", "ollama")), ("personality", PERSONALITIES), ("accent", ACCENTS)):
            v = raw.get(key)
            if key == "personality" and raw.get("persona") == "como_yo":
                v = "como_yo"
            if isinstance(v, str) and v.strip().lower() in allowed:
                values[key] = v.strip().lower()
        minutes = raw.get("comment_minutes")
        if isinstance(minutes, (int, float)) and not isinstance(minutes, bool) and 1 <= minutes <= 240:
            values["comment_minutes"] = float(minutes)
        for key in ("attention", "vision", "ambient", "hermes", "clip_history", "chatty", "router"):
            if isinstance(raw.get(key), bool):
                values[key] = raw[key]
        roast = raw.get("roast_minutes")
        if isinstance(roast, (int, float)) and not isinstance(roast, bool) and 0.5 <= roast <= 240:
            values["roast_minutes"] = float(roast)
        roots = raw.get("project_roots")
        if isinstance(roots, list):
            values["project_roots"] = tuple(r.strip() for r in roots if isinstance(r, str) and r.strip())
        black = raw.get("blacklist")
        if isinstance(black, list):
            values["blacklist"] = tuple(w.strip().lower() for w in black if isinstance(w, str) and w.strip())
        return cls(**{f.name: values.get(f.name, getattr(d, f.name)) for f in fields(cls)})


GEMINI_VOICES = (
    "Achernar",
    "Achird",
    "Algenib",
    "Algieba",
    "Alnilam",
    "Aoede",
    "Autonoe",
    "Callirrhoe",
    "Charon",
    "Despina",
    "Enceladus",
    "Erinome",
    "Fenrir",
    "Gacrux",
    "Iapetus",
    "Kore",
    "Laomedeia",
    "Leda",
    "Orus",
    "Puck",
    "Pulcherrima",
    "Rasalgethi",
    "Sadachbia",
    "Sadaltager",
    "Schedar",
    "Sulafat",
    "Umbriel",
    "Vindemiatrix",
    "Zephyr",
    "Zubenelgenubi",
)


@dataclass(frozen=True)
class VoiceConfig:
    enabled: bool = True
    wake: str = "oye sapo"
    engine: str = "gemini"
    gemini_voice: str = "Zephyr"
    voice: str = "ef_dora"
    pitch: float = 2.5
    speed: float = 1.08
    gemini_speed: float = 1.0
    live_timeout: float = 20.0
    live_model: str = "gemini-3.8-live"
    mic: str = ""
    stt: str = "rapido"
    wake_engine: str = "texto"
    wake_model: str = "tools/wake/salida/oye_sapo.onnx"
    wake_sense: int = 60
    listen: str = "siempre"
    quiet_hours: str = ""
    ptt_key: str = "F9"

    @classmethod
    def parse(cls, raw: Any) -> "VoiceConfig":
        d = cls()
        if not isinstance(raw, dict):
            return d
        values: dict[str, Any] = {}
        for key in ("wake", "voice", "live_model", "wake_model"):
            v = raw.get(key)
            if isinstance(v, str) and v.strip():
                values[key] = v.strip()
        if isinstance(raw.get("mic"), str):
            values["mic"] = raw["mic"]
        stt = raw.get("stt")
        if isinstance(stt, str) and stt.strip().lower() in ("preciso", "rapido"):
            values["stt"] = stt.strip().lower()
        engine = raw.get("engine")
        if isinstance(engine, str) and engine.strip().lower() in ("gemini", "local"):
            values["engine"] = engine.strip().lower()
        wake_engine = raw.get("wake_engine")
        if isinstance(wake_engine, str) and wake_engine.strip().lower() in ("texto", "oww"):
            values["wake_engine"] = wake_engine.strip().lower()
        listen = raw.get("listen")
        if isinstance(listen, str) and listen.strip().lower() in MODES:
            values["listen"] = listen.strip().lower()
        values["quiet_hours"] = norm_quiet(raw.get("quiet_hours"))
        values["ptt_key"] = valid_ptt(raw.get("ptt_key", DEFAULT_PTT))
        names = {n.lower(): n for n in GEMINI_VOICES}
        for key in ("voice", "gemini_voice"):
            v = raw.get(key)
            if isinstance(v, str) and v.strip().lower() in names:
                values["gemini_voice"] = names[v.strip().lower()]
                break
        if isinstance(raw.get("enabled"), bool):
            values["enabled"] = raw["enabled"]
        sense = raw.get("wake_sense")
        if isinstance(sense, (int, float)) and not isinstance(sense, bool) and 0 <= sense <= 100:
            values["wake_sense"] = int(sense)
        for key, low, high in (("pitch", -12, 12), ("speed", 0.5, 2), ("gemini_speed", 0.5, 2), ("live_timeout", 5, 120)):
            v = raw.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high:
                values[key] = float(v)
        return cls(**{f.name: values.get(f.name, getattr(d, f.name)) for f in fields(cls)})


CLIP_METHODS = ("native", "obs", "medal", "gamebar")
ENCODER_CHOICES = ("auto", "h264_nvenc", "h264_amf", "h264_qsv", "libx264")


def default_clip_method() -> str:
    from .obs import find_obs

    return "obs" if find_obs() else "native"


@dataclass(frozen=True)
class ClipsConfig:
    enabled: bool = False
    method: str = field(default_factory=default_clip_method)
    seconds: int = 30
    buffer: int = 120
    fps: int = 30
    folder: str = ""
    monitor: str = "primary"
    encoder: str = "auto"
    medal_hotkey: str = "F8"
    audio: bool = True

    @classmethod
    def parse(cls, raw: Any) -> "ClipsConfig":
        d = cls()
        if not isinstance(raw, dict):
            return d
        values: dict[str, Any] = {}
        for key in ("enabled", "audio"):
            if isinstance(raw.get(key), bool):
                values[key] = raw[key]
        for key, allowed in (("method", CLIP_METHODS), ("encoder", ENCODER_CHOICES)):
            v = raw.get(key)
            if isinstance(v, str) and v.strip().lower() in allowed:
                values[key] = v.strip().lower()
        for key, low, high in (("seconds", 5, 300), ("buffer", 10, 600), ("fps", 10, 60)):
            v = raw.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high:
                values[key] = int(v)
        if isinstance(raw.get("folder"), str):
            values["folder"] = raw["folder"].strip()
        monitor = raw.get("monitor")
        if isinstance(monitor, int) and not isinstance(monitor, bool) and 0 <= monitor < 16:
            values["monitor"] = str(monitor)
        elif isinstance(monitor, str) and (monitor.strip().lower() in ("primary", "auto", "") or monitor.strip().isdigit()):
            values["monitor"] = monitor.strip().lower() if monitor.strip().isdigit() else "primary"
        hotkey = raw.get("medal_hotkey")
        if isinstance(hotkey, str) and hotkey.strip():
            values["medal_hotkey"] = hotkey.strip()[:40]
        merged = {f.name: values.get(f.name, getattr(d, f.name)) for f in fields(cls)}
        merged["seconds"] = min(merged["seconds"], merged["buffer"])
        return cls(**merged)


@dataclass(frozen=True)
class PhoneConfig:
    enabled: bool = False
    name: str = ""

    @classmethod
    def parse(cls, raw: Any) -> "PhoneConfig":
        if not isinstance(raw, dict):
            return cls()
        enabled = raw.get("enabled") is True
        name = raw.get("name")
        name = " ".join(name.split())[:40] if isinstance(name, str) else ""
        return cls(enabled, name)


@dataclass(frozen=True)
class RedesConfig:
    discord: bool = True
    instagram: bool = False
    telegram: bool = False
    messenger: bool = False
    x: bool = False

    @classmethod
    def parse(cls, raw: Any) -> "RedesConfig":
        names = cls.__dataclass_fields__
        return cls(**{k: v for k, v in raw.items() if k in names and isinstance(v, bool)}) if isinstance(raw, dict) else cls()

    def on(self) -> tuple[str, ...]:
        return tuple(k for k in self.__dataclass_fields__ if getattr(self, k))


MAX_MACROS = 20
MAX_STEPS = 8
APP_ACTIONS = ("callado", "sin_comentarios", "ocultar")


def norm_phrase(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", t).split())


@dataclass(frozen=True)
class Macro:
    phrase: str
    steps: tuple[str, ...]

    @property
    def key(self) -> str:
        return norm_phrase(self.phrase)


def parse_macros(raw: Any) -> tuple[Macro, ...]:
    if not isinstance(raw, list):
        return ()
    out: list[Macro] = []
    seen: set[str] = set()
    for item in raw:
        if len(out) >= MAX_MACROS:
            break
        if not isinstance(item, dict):
            continue
        phrase, steps = item.get("frase"), item.get("pasos")
        if not isinstance(phrase, str) or not isinstance(steps, list):
            continue
        phrase = " ".join(phrase.split())
        clean = tuple(" ".join(s.split()) for s in steps if isinstance(s, str) and s.strip())
        if not 3 <= len(phrase) <= 60 or not 1 <= len(clean) <= MAX_STEPS:
            continue
        key = norm_phrase(phrase)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(Macro(phrase, clean))
    return tuple(out)


VOICED = ("voz", "notch", "no")
NOTICE_LEVELS = {"hermes": VOICED, "permiso": VOICED, "mensajes": ("leer", "quien", "notch", "no"), "ia": VOICED, "recordatorios": ("voz", "notch"), "bateria": VOICED, "otras": VOICED, "jugando": VOICED}


@dataclass(frozen=True)
class AvisosConfig:
    hermes: str = "voz"
    permiso: str = "voz"
    mensajes: str = "notch"
    ia: str = "voz"
    ia_limite: int = 80
    recordatorios: str = "voz"
    bateria: str = "notch"
    otras: str = "notch"
    jugando: str = "voz"
    segundos: int = 6
    silencio: tuple[str, ...] = ()

    @classmethod
    def parse(cls, raw: Any) -> "AvisosConfig":
        if not isinstance(raw, dict):
            return cls()
        values: dict[str, Any] = {k: raw[k] for k, allowed in NOTICE_LEVELS.items() if raw.get(k) in allowed}
        for key, low, high in (("ia_limite", 50, 95), ("segundos", 3, 20)):
            v = raw.get(key)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high:
                values[key] = int(v)
        if isinstance(raw.get("silencio"), list):
            values["silencio"] = tuple(a.strip().lower() for a in raw["silencio"] if isinstance(a, str) and a.strip())
        return cls(**values)


@dataclass(frozen=True)
class AppRule:
    process: str
    action: str


def parse_apps(raw: Any) -> tuple[AppRule, ...]:
    if not isinstance(raw, list):
        return ()
    out: dict[str, AppRule] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        process, action = item.get("proceso"), item.get("accion")
        if not isinstance(process, str) or action not in APP_ACTIONS:
            continue
        process = process.strip().lower()
        if not process or len(process) > 80 or process in out:
            continue
        out[process] = AppRule(process, action)
    return tuple(out.values())


def config_path() -> Path:
    return home_dir() / "config.json"


class LiveConfig:
    def __init__(self, path: Path | None = None):
        self.path = path or config_path()
        self.stamp: tuple[int, int] | None = None
        self.sure = False
        self.blind: Any = None
        self.brain = BrainConfig()
        self.voice = VoiceConfig()
        self.clips = ClipsConfig()
        self.phone = PhoneConfig()
        self.redes = RedesConfig()
        self.avisos = AvisosConfig()
        self.macros: tuple[Macro, ...] = ()
        self.apps: tuple[AppRule, ...] = ()
        self.listeners: list[Callable[[BrainConfig], None]] = []
        self.poll()
        for wait in (0.02, 0.05, 0.1, 0.2, 0.4):
            if self.sure:
                break
            time.sleep(wait)
            self.poll()

    def read(self) -> tuple[tuple[int, int] | None, Any]:
        try:
            st = self.path.stat()
        except (FileNotFoundError, NotADirectoryError):
            return None, {}
        stamp = st.st_mtime_ns, st.st_size
        return stamp, None if stamp == self.stamp else json.loads(self.path.read_text(encoding="utf-8-sig"))

    def poll(self) -> bool:
        try:
            stamp, raw = self.read()
        except (OSError, ValueError) as e:
            if self.blind != str(e):
                self.blind = str(e)
                log.warning("config.json ilegible (%s), sigo con la anterior", e)
            return False
        self.sure, self.blind = True, None
        if stamp == self.stamp:
            return False
        self.stamp = stamp
        section = raw if isinstance(raw, dict) else {}
        new = BrainConfig.parse(section.get("brain"))
        voice = VoiceConfig.parse(section.get("voice"))
        clips = ClipsConfig.parse(section.get("clips"))
        phone = PhoneConfig.parse(section.get("phone"))
        voice_changed = voice != self.voice or clips != self.clips or phone != self.phone
        self.voice = voice
        self.clips = clips
        self.phone = phone
        self.redes = RedesConfig.parse(section.get("redes"))
        self.macros = parse_macros(section.get("macros"))
        self.apps = parse_apps(section.get("apps"))
        self.avisos = AvisosConfig.parse(section.get("avisos"))
        if new == self.brain:
            return voice_changed
        self.brain = new
        log.info("config recargada: proveedor %s, personalidad %s, comentarios cada %s min", new.provider, new.personality, new.comment_minutes)
        for listener in self.listeners:
            listener(new)
        return True

    async def watch(self, every: float = 1.0) -> None:
        while True:
            await asyncio.sleep(every)
            try:
                self.poll()
            except Exception as e:
                log.warning("no pude releer la config: %r", e)


def static_config(**kw: Any) -> LiveConfig:
    conf = LiveConfig(Path(os.devnull) / "sapo-sin-config.json")
    conf.brain = BrainConfig(**kw)
    return conf
