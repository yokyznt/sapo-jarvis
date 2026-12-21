import json
import os
import time
from pathlib import Path

BLACKLIST = ["keepass", "1password", "bitwarden", "bbva", "banamex", "santander", "banorte", "whatsapp", "outlook", "gmail", "inprivate", "incógnito", "hermes"]

DEFAULTS = {
    "pc": {"accessory": "none", "energy": "Normal", "size": 0, "monitor": "auto", "notch": "principal", "notch_siempre": True, "notch_reposo": "mini", "notch_hover": True, "notch_color": "rojo", "notch_anim": "rebote", "notch_reloj": "12", "notch_segundos": False, "notch_fecha": True, "notch_stats": True, "notch_pos": "auto", "notch_layout": {"izq": ["sapo", "fecha", "reloj"], "der": ["ia", "cpu", "gpu", "ram", "bateria"], "abajo": ["animo", "energia", "hambre", "cerebro", "encendida", "temporizador", "sonido"]}, "notch_redondez": "normal", "notch_borde": False, "auto_update": True, "notch_pegar": True, "notch_opacidad": 1.0, "notch_escala": 1.0, "notch_auto_ocultar": False, "notch_fondo": "negro", "notch_mini": "hora", "notch_timer": True, "notch_sonido": True, "pin": None, "sounds": True, "volume": 0.6},
    "brain": {"provider": "gemini", "personality": "sarcastico", "accent": "mexicano", "chatty": False, "router": True, "comment_minutes": 10, "ambient": True, "attention": True, "vision": True, "ia_usage": True, "blacklist": BLACKLIST},
    "voice": {"enabled": True, "listen": "siempre", "wake": "oye sapo", "wake_engine": "texto", "wake_threshold": 0.9, "quiet_hours": "", "stt": "preciso", "engine": "gemini", "voice": "ef_dora", "pitch": 2.5, "speed": 1.08, "mic": "", "speaker": ""},
    "startup": {"autostart": False, "command": ""},
    "clips": {"enabled": False, "method": "native", "seconds": 30, "folder": ""},
    "phone": {"enabled": False},
}


def home() -> Path:
    h = os.environ.get("SAPO_HOME")
    if h:
        return Path(h)
    return Path(os.environ.get("APPDATA") or Path.home()) / "Sapo"


def config_path() -> Path:
    return home() / "config.json"


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def _choice(*options):
    def check(v):
        if isinstance(v, str) and v in options:
            return v
        raise ValueError(f"debe ser uno de: {', '.join(options)}")
    return check


def _number(lo, hi, integer=False):
    def check(v):
        if isinstance(v, bool):
            raise ValueError("debe ser número")
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                raise ValueError("debe ser número") from None
        if not isinstance(v, (int, float)) or v != v:
            raise ValueError("debe ser número")
        if integer:
            if float(v) != int(v):
                raise ValueError("debe ser entero")
            v = int(v)
        if not lo <= v <= hi:
            raise ValueError(f"debe estar entre {lo} y {hi}")
        return v if integer else round(float(v), 3)
    return check


def _bool(v):
    if isinstance(v, bool):
        return v
    raise ValueError("debe ser sí o no")


def _text(limit, strip=True):
    def check(v):
        if not isinstance(v, str):
            raise ValueError("debe ser texto")
        if strip:
            v = v.strip()
        if len(v) > limit or any(ord(c) < 32 for c in v):
            raise ValueError("texto inválido")
        return v
    return check


def _accessory(v):
    if isinstance(v, str) and 0 < len(v) <= 40 and all(c.isalnum() or c in "-_" for c in v):
        return v
    raise ValueError("accesorio inválido")


ZONES = ("izq", "der", "abajo")
WIDGET_MAX = 12


def _widget_id(v):
    return isinstance(v, str) and 0 < len(v) <= 24 and all(c in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in v)


def _notch_layout(v):
    if not isinstance(v, dict) or set(v) != set(ZONES):
        raise ValueError("distribución inválida")
    seen = set()
    out = {}
    for zone in ZONES:
        items = v[zone]
        if not isinstance(items, list) or len(items) > WIDGET_MAX or not all(_widget_id(i) for i in items):
            raise ValueError("distribución inválida")
        if seen & set(items) or len(set(items)) != len(items):
            raise ValueError("widget repetido")
        seen |= set(items)
        out[zone] = list(items)
    return out


LEGACY_POS = {"centro": "auto", "izquierda": {"x": 0.08, "y": 0.0}, "derecha": {"x": 0.92, "y": 0.0}}


def _notch_pos(v):
    if isinstance(v, str):
        if v == "auto":
            return v
        if v in LEGACY_POS:
            legacy = LEGACY_POS[v]
            return dict(legacy) if isinstance(legacy, dict) else legacy
        raise ValueError("posición inválida")
    if isinstance(v, dict) and set(v) == {"x", "y"}:
        out = {}
        for k in ("x", "y"):
            n = v[k]
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not 0 <= n <= 1:
                raise ValueError("posición inválida")
            out[k] = float(n)
        return out
    raise ValueError("posición inválida")


def _size(v):
    if isinstance(v, int) and not isinstance(v, bool) and v in (0, 1, 2):
        return v
    raise ValueError("debe ser 0, 1 o 2")


def _monitor(v):
    if v == "auto":
        return v
    if isinstance(v, str) and v.isdigit():
        v = int(v)
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 16:
        return v
    raise ValueError("monitor inválido")


def _blacklist(v):
    if not isinstance(v, list):
        raise ValueError("debe ser lista")
    out = []
    for item in v:
        item = _text(80)(item).lower()
        if item and item not in out:
            out.append(item)
    if len(out) > 200:
        raise ValueError("lista demasiado larga")
    return out


def _wake(v):
    v = _text(40)(v)
    if not v:
        raise ValueError("la palabra clave no puede ir vacía")
    return v.lower()


def _clock(v: str) -> str:
    h, sep, m = v.partition(":")
    if not sep or not h.isdigit() or not m.isdigit() or len(h) > 2 or len(m) != 2 or int(h) > 23 or int(m) > 59:
        raise ValueError("la hora va como 23:00")
    return f"{int(h):02d}:{m}"


def _quiet(v):
    v = _text(20)(v).replace(" ", "")
    if not v:
        return ""
    a, sep, b = v.partition("-")
    if not sep:
        raise ValueError("el horario va como 23:00-07:00")
    a, b = _clock(a), _clock(b)
    if a == b:
        raise ValueError("el horario no puede empezar y terminar a la misma hora")
    return f"{a}-{b}"


SCHEMA = {
    "pc": {
        "accessory": _accessory,
        "energy": _choice("Zen", "Normal", "Travieso"),
        "size": _size,
        "monitor": _monitor,
        "notch": _choice("principal", "arriba", "apagado"),
        "notch_siempre": _bool,
        "notch_reposo": _choice("barra", "mini", "abierto"),
        "notch_hover": _bool,
        "notch_color": _choice("rojo", "blanco", "verde", "azul", "ambar", "morado"),
        "notch_anim": _choice("suave", "rebote", "rapida"),
        "notch_reloj": _choice("12", "24"),
        "notch_segundos": _bool,
        "notch_fecha": _bool,
        "notch_stats": _bool,
        "notch_pos": _notch_pos,
        "notch_layout": _notch_layout,
        "notch_pegar": _bool,
        "notch_opacidad": _number(0.3, 1),
        "notch_escala": _number(0.8, 1.5),
        "notch_auto_ocultar": _bool,
        "notch_fondo": _choice("negro", "vidrio", "sapo"),
        "notch_redondez": _choice("cuadrado", "normal", "redondo"),
        "notch_borde": _bool,
        "auto_update": _bool,
        "notch_mini": _choice("hora", "sapo", "bateria", "ia"),
        "notch_timer": _bool,
        "notch_sonido": _bool,
        "sounds": _bool,
        "volume": _number(0, 1),
    },
    "brain": {
        "provider": _choice("gemini", "ollama"),
        "personality": _choice("sarcastico", "tierno", "tranquilo", "chistoso", "grosero", "como_yo"),
        "accent": _choice("mexicano", "argentino", "espanol", "colombiano", "chileno", "neutro"),
        "chatty": _bool,
        "router": _bool,
        "ia_usage": _bool,
        "ambient": _bool,
        "comment_minutes": _number(1, 240, integer=True),
        "attention": _bool,
        "vision": _bool,
        "blacklist": _blacklist,
    },
    "voice": {
        "enabled": _bool,
        "listen": _choice("siempre", "palabra", "apagado"),
        "wake": _wake,
        "wake_engine": _choice("texto", "oww"),
        "wake_threshold": _number(0.5, 0.99),
        "quiet_hours": _quiet,
        "stt": _choice("preciso", "rapido"),
        "engine": _choice("gemini", "local"),
        "voice": _text(40),
        "pitch": _number(-12, 12),
        "speed": _number(0.5, 2),
        "mic": _text(200, strip=False),
        "speaker": _text(200, strip=False),
    },
    "startup": {
        "autostart": _bool,
        "command": _text(1000),
    },
    "clips": {
        "enabled": _bool,
        "method": _choice("obs", "native", "medal", "gamebar"),
        "seconds": _number(5, 120, integer=True),
        "folder": _text(260),
    },
    "phone": {
        "enabled": _bool,
    },
}


def validate(section: str, key: str, value):
    check = SCHEMA.get(section, {}).get(key)
    if check is None:
        raise KeyError(f"{section}.{key} no existe")
    return check(value)


def _pin(v):
    if isinstance(v, dict) and all(isinstance(v.get(k), (int, float)) and not isinstance(v.get(k), bool) for k in ("x", "y")):
        return {"x": v["x"], "y": v["y"]}
    return None


def effective(data: dict | None = None) -> dict:
    data = read_json(config_path()) if data is None else data
    out = {}
    for section, defaults in DEFAULTS.items():
        raw = data.get(section) if isinstance(data.get(section), dict) else {}
        sec = {}
        for key, default in defaults.items():
            if key == "pin":
                sec[key] = _pin(raw.get(key))
                continue
            try:
                sec[key] = validate(section, key, raw[key])
            except (KeyError, ValueError):
                sec[key] = list(default) if isinstance(default, list) else default
        out[section] = sec
    voice = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    if voice.get("listen") not in ("siempre", "palabra", "apagado"):
        out["voice"]["listen"] = "siempre" if out["brain"]["ambient"] else "palabra"
    return out


def update(section: str, key: str, value):
    return update_many([(section, key, value)])[0]


def update_many(changes) -> list:
    clean = [(section, key, validate(section, key, value)) for section, key, value in changes]
    path = config_path()
    data = read_json(path)
    for section, key, value in clean:
        sec = data.get(section) if isinstance(data.get(section), dict) else {}
        sec[key] = value
        data[section] = sec
    if isinstance(data.get("pc"), dict):
        data["pc"].pop("notch_puntos", None)
    write_json(path, data)
    return [value for _, _, value in clean]


def drop_legacy() -> None:
    path = config_path()
    data = read_json(path)
    pc = data.get("pc")
    if isinstance(pc, dict) and "notch_puntos" in pc:
        del pc["notch_puntos"]
        write_json(path, data)


def remove(section: str, key: str) -> None:
    path = config_path()
    data = read_json(path)
    sec = data.get(section)
    if isinstance(sec, dict) and key in sec:
        del sec[key]
        write_json(path, data)
