import copy
import json
import os
import re
import time
import unicodedata
from pathlib import Path

from . import system

BLACKLIST = ["keepass", "1password", "bitwarden", "bbva", "banamex", "santander", "banorte", "whatsapp", "outlook", "gmail", "inprivate", "incógnito", "hermes"]

PAGES = ("inicio", "musica", "avisos", "agenda", "tiempo", "sistema", "herramientas", "portapapeles", "notas", "volumen", "juego", "ia")

DEFAULTS = {
    "pc": {"accessory": "none", "energy": "Normal", "size": 0, "monitor": "auto", "notch": "principal", "notch_siempre": True, "notch_reposo": "mini", "notch_hover": True, "notch_color": "rojo", "notch_anim": "rebote", "notch_reloj": "12", "notch_segundos": False, "notch_letra": False, "notch_letra_color": "portada", "notch_letra_tam": "normal", "notch_letra_ajuste": 0.0, "notch_pos": "auto", "notch_layout": {"v": 2, "izq": ["sapo", "fecha", "reloj"], "der": ["cpu", "ram", "musica", "boton_letra", "clima", "avisos", "ia", "ajustes", "flecha"], "abajo": ["titulo", "reloj", "clima", "recordatorio", "musica", "gpu", "red", "disco", "bateria", "temporizador"]}, "notch_paginas": list(PAGES), "notch_contenido": {}, "notch_claude": True, "notch_codex": True, "food": "normal", "food_monitor": "auto", "notch_abre": "lado", "notch_punto": True, "notch_redondez": "normal", "notch_borde": False, "auto_update": True, "notch_opacidad": 1.0, "notch_escala": 1.0, "notch_auto_ocultar": False, "notch_fondo": "negro", "notch_mini": "hora", "sounds": True, "volume": 0.6},
    "brain": {"provider": "gemini", "personality": "sarcastico", "accent": "mexicano", "chatty": False, "router": True, "comment_minutes": 10, "ambient": True, "attention": True, "vision": True, "hermes": True, "clip_history": True, "ia_usage": True, "blacklist": BLACKLIST},
    "voice": {"enabled": True, "listen": "siempre", "ptt_key": "F9", "wake": "oye sapo", "wake_engine": "texto", "wake_sense": 60, "quiet_hours": "", "stt": "rapido", "engine": "gemini", "voice": "Zephyr", "pitch": 2.5, "speed": 1.08, "gemini_speed": 1.2, "mic": ""},
    "startup": {"autostart": False, "command": "", "tour": "pendiente"},
    "clips": {"enabled": False, "method": "native", "seconds": 30, "folder": ""},
    "phone": {"enabled": False},
    "redes": {"discord": True, "instagram": False, "telegram": False, "messenger": False, "x": False},
    "avisos": {"hermes": "voz", "permiso": "voz", "mensajes": "notch", "ia": "voz", "ia_limite": 80, "recordatorios": "voz", "bateria": "notch", "otras": "notch", "jugando": "voz", "segundos": 6, "silencio": []},
}


def home() -> Path:
    h = os.environ.get("SAPO_HOME")
    if h:
        return Path(h)
    return Path(os.environ.get("APPDATA") or Path.home()) / "Sapo"


def config_path() -> Path:
    return home() / "config.json"


ROOT_KEYS = {
    "pc": ("skin", "energy", "size", "monitor", "notch", "pin", "sounds", "volume"),
    "brain": ("provider", "personality", "persona", "chatty", "router", "comment_minutes", "ambient", "attention", "vision", "blacklist"),
    "voice": ("listen", "wake", "wake_engine", "wake_sense", "quiet_hours", "stt", "engine", "pitch", "speed", "gemini_speed", "mic"),
    "startup": ("autostart",),
}
KOKORO = re.compile(r"^[a-z]{2}_[a-z]+$")
LISTEN_MODES = ("siempre", "palabra", "apagado", "ptt")


def _section(data: dict, name: str) -> dict:
    sec = data.get(name)
    if not isinstance(sec, dict):
        sec = {}
        data[name] = sec
    return sec


def upgrade_layout(v):
    if not isinstance(v, dict) or "v" in v or not all(isinstance(v.get(z), list) for z in ZONES):
        return v
    low = ["titulo", "reloj", "clima", "recordatorio", "musica"] + (["ia"] if "ia" in v["abajo"] else [])
    return {
        "v": 2,
        "izq": list(v["izq"]),
        "der": [i for i in v["der"] if i not in ("ajustes", "flecha")] + ["ajustes", "flecha"],
        "abajo": low + [i for i in v["abajo"] if i not in low and i not in ("sapo", "fecha")],
    }


def migrate(data: dict) -> dict:
    out = copy.deepcopy(data) if isinstance(data, dict) else {}
    if isinstance(out.get("pc"), dict) and "notch_layout" in out["pc"]:
        out["pc"]["notch_layout"] = upgrade_layout(out["pc"]["notch_layout"])
    if isinstance(out.get("voice"), str):
        out["voice"] = {"voice": out["voice"]}
    if isinstance(out.get("brain"), str):
        provider = out.pop("brain")
        out["brain"] = {"provider": provider} if provider in ("gemini", "ollama") else {}
    for name, keys in ROOT_KEYS.items():
        for key in keys:
            if key not in out:
                continue
            sec = out.get(name)
            if isinstance(sec, dict) and key in sec:
                continue
            _section(out, name)[key] = out.pop(key)
    voice = out.get("voice") if isinstance(out.get("voice"), dict) else None
    brain = out.get("brain") if isinstance(out.get("brain"), dict) else None
    if brain is not None:
        persona = brain.get("persona")
        if persona == "como_yo" and brain.get("personality") != "como_yo":
            brain["personality"] = "como_yo"
        if "persona" in brain and persona == "como_yo":
            del brain["persona"]
    if voice is not None:
        if voice.get("listen") not in LISTEN_MODES and isinstance(brain, dict) and isinstance(brain.get("ambient"), bool):
            voice["listen"] = "siempre" if brain["ambient"] else "palabra"
        name = voice.get("voice")
        if isinstance(name, str):
            names = {n.lower(): n for n in system.GEMINI_VOICES}
            if voice.get("engine") == "local":
                if name.strip().lower() in names:
                    voice["voice"] = "ef_dora"
            elif name in system.LOCAL_VOICES or KOKORO.match(name.strip()):
                pick = voice.get("gemini_voice")
                voice["voice"] = names.get(str(pick).strip().lower(), "Zephyr")
            elif name.strip().lower() in names:
                voice["voice"] = names[name.strip().lower()]
    return out


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load() -> dict:
    return migrate(read_json(config_path()))


def migrate_file() -> bool:
    path = config_path()
    raw = read_json(path)
    data = migrate(raw)
    if data == raw:
        return False
    write_json(path, data)
    return True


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
RETIRED = {"cerebro", "encendida", "semana", "salidas", "energia", "animo", "hambre"}
WIDGET_MAX = {"izq": 14, "der": 14, "abajo": 24}


def _widget_id(v):
    return isinstance(v, str) and 0 < len(v) <= 24 and all(c in "abcdefghijklmnopqrstuvwxyz0123456789_" for c in v)


def _notch_screen(v):
    if isinstance(v, str) and (v in ("principal", "arriba", "apagado") or v.isascii() and v.isdigit() and len(v) < 3):
        return v
    raise ValueError("pantalla inválida")


def _notch_layout(v):
    if not isinstance(v, dict) or set(v) - {"v"} != set(ZONES) or v.get("v", 2) != 2:
        raise ValueError("distribución inválida")
    out = {"v": 2}
    for zone in ZONES:
        items = v[zone]
        if not isinstance(items, list) or len(items) > WIDGET_MAX[zone] or not all(_widget_id(i) for i in items):
            raise ValueError("distribución inválida")
        out[zone] = [i for i in items if i not in RETIRED]
    for group in (out["izq"] + out["der"], out["abajo"]):
        if len(set(group)) != len(group):
            raise ValueError("widget repetido")
    return out if "v" in v else upgrade_layout({z: out[z] for z in ZONES})


def _notch_pages(v):
    if not isinstance(v, list) or not v or any(p not in PAGES for p in v) or len(set(v)) != len(v):
        raise ValueError("deja al menos una página")
    return list(v)


def _notch_content(v):
    if not isinstance(v, dict) or any(p not in PAGES or p == "inicio" for p in v):
        raise ValueError("página inválida")
    for items in v.values():
        if not isinstance(items, list) or len(items) > WIDGET_MAX["abajo"] or not all(_widget_id(i) for i in items) or len(set(items)) != len(items):
            raise ValueError("contenido inválido")
    return {p: [i for i in items if i not in RETIRED] for p, items in v.items()}


LEGACY_KEYS = ("notch_puntos", "notch_pegar")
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


def _food_monitor(v):
    return v if v in ("sapo", "principal", "arriba") else _monitor(v)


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


PTT_NAMED = {
    "alt derecho": "Alt derecho", "altgr": "Alt derecho", "ralt": "Alt derecho",
    "xbutton1": "Botón lateral 1", "mouse4": "Botón lateral 1", "botón lateral 1": "Botón lateral 1", "boton lateral 1": "Botón lateral 1",
    "xbutton2": "Botón lateral 2", "mouse5": "Botón lateral 2", "botón lateral 2": "Botón lateral 2", "boton lateral 2": "Botón lateral 2",
    "pausa": "Pausa", "pause": "Pausa", "bloq despl": "Bloq despl", "scrolllock": "Bloq despl",
    "insert": "Insert", "home": "Inicio", "inicio": "Inicio", "end": "Fin", "fin": "Fin",
}
PTT_MODS = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift", "mayús": "Shift", "mayus": "Shift", "win": "Win", "windows": "Win"}
PTT_ORDER = ("Ctrl", "Alt", "Shift", "Win")
PTT_TAKEN = {
    "Ctrl+Shift+Espacio": "abre el chat del sapo",
    "Ctrl+Alt+C": "llama al cursor del sapo",
    "Ctrl+Alt+S": "calma o despierta al sapo",
    "Ctrl+Alt+Q": "cierra al sapo",
    "Alt+F4": "cierra ventanas",
}


def _ptt_key(v):
    parts = [" ".join(p.split()) for p in _text(40)(v).lower().split("+")]
    last = parts[-1]
    if not last:
        raise ValueError("elige una tecla")
    mods = [PTT_MODS.get(p) for p in parts[:-1]]
    if None in mods or len(set(mods)) != len(mods):
        raise ValueError("combinación no válida; prueba Ctrl+Alt+J")
    typed = last in ("space", "espacio") or len(last) == 1 and last.isascii() and last.isalnum()
    if last in PTT_NAMED:
        key = PTT_NAMED[last]
    elif last[0] == "f" and last[1:].isdigit() and 1 <= int(last[1:]) <= 24:
        key = "F" + str(int(last[1:]))
    elif typed:
        key = "Espacio" if len(last) > 1 else last.upper()
    else:
        raise ValueError("tecla no válida; prueba F9, Alt derecho o Ctrl+Alt+J")
    if typed and set(mods) <= {"Shift"}:
        raise ValueError(f"{key} sola se activaría al escribir; combínala, por ejemplo Ctrl+Alt+{key}")
    if typed and len(mods) == 1 and mods[0] in ("Ctrl", "Win"):
        raise ValueError(f"{mods[0]}+{key} ya lo usan otras apps; agrega Alt o Shift")
    name = "+".join([m for m in PTT_ORDER if m in mods] + [key])
    if name in PTT_TAKEN:
        raise ValueError(f"{name} ya {PTT_TAKEN[name]}")
    return name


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
        "notch": _notch_screen,
        "notch_siempre": _bool,
        "notch_reposo": _choice("barra", "mini", "abierto"),
        "notch_hover": _bool,
        "notch_color": _choice("rojo", "blanco", "verde", "azul", "ambar", "morado"),
        "notch_anim": _choice("suave", "rebote", "rapida"),
        "notch_reloj": _choice("12", "24"),
        "notch_segundos": _bool,
        "notch_letra": _bool,
        "notch_letra_color": _choice("portada", "notch", "blanco"),
        "notch_letra_tam": _choice("chica", "normal", "grande"),
        "notch_letra_ajuste": _number(-1.5, 1.5),
        "notch_pos": _notch_pos,
        "notch_layout": _notch_layout,
        "notch_paginas": _notch_pages,
        "notch_contenido": _notch_content,
        "notch_claude": _bool,
        "notch_codex": _bool,
        "food": _choice("apagada", "poca", "normal", "mucha"),
        "food_monitor": _food_monitor,
        "notch_abre": _choice("lado", "abajo", "arriba"),
        "notch_punto": _bool,
        "notch_opacidad": _number(0.3, 1),
        "notch_escala": _number(0.8, 1.5),
        "notch_auto_ocultar": _bool,
        "notch_fondo": _choice("negro", "vidrio", "sapo"),
        "notch_redondez": _choice("cuadrado", "normal", "redondo"),
        "notch_borde": _bool,
        "auto_update": _bool,
        "notch_mini": _choice("hora", "sapo", "bateria", "ia"),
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
        "hermes": _bool,
        "clip_history": _bool,
        "blacklist": _blacklist,
    },
    "voice": {
        "enabled": _bool,
        "listen": _choice("siempre", "palabra", "apagado", "ptt"),
        "ptt_key": _ptt_key,
        "wake": _wake,
        "wake_engine": _choice("texto", "oww"),
        "wake_sense": _number(0, 100, integer=True),
        "quiet_hours": _quiet,
        "stt": _choice("preciso", "rapido"),
        "engine": _choice("gemini", "local"),
        "voice": _text(40),
        "pitch": _number(-12, 12),
        "speed": _number(0.5, 2),
        "gemini_speed": _number(0.5, 2),
        "mic": _text(200, strip=False),
    },
    "startup": {
        "autostart": _bool,
        "command": _text(1000),
        "tour": _choice("pendiente", "empezado", "listo"),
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
    "redes": dict.fromkeys(DEFAULTS["redes"], _bool),
    "avisos": {
        "hermes": _choice("voz", "notch", "no"),
        "permiso": _choice("voz", "notch", "no"),
        "mensajes": _choice("leer", "quien", "notch", "no"),
        "ia": _choice("voz", "notch", "no"),
        "ia_limite": _number(50, 95, integer=True),
        "recordatorios": _choice("voz", "notch"),
        "bateria": _choice("voz", "notch", "no"),
        "otras": _choice("voz", "notch", "no"),
        "jugando": _choice("voz", "notch", "no"),
        "segundos": _number(3, 20, integer=True),
        "silencio": _blacklist,
    },
}


MAX_MACROS = 20
MAX_STEPS = 8


def phrase_key(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", t).split())


def _macros(v):
    if not isinstance(v, list):
        raise ValueError("debe ser lista")
    if len(v) > MAX_MACROS:
        raise ValueError(f"máximo {MAX_MACROS} comandos")
    out, seen = [], set()
    for item in v:
        if not isinstance(item, dict):
            raise ValueError("comando inválido")
        phrase = " ".join(_text(80)(item.get("frase", "")).split())
        if not 3 <= len(phrase) <= 60:
            raise ValueError("la frase va de 3 a 60 caracteres")
        key = phrase_key(phrase)
        if not key:
            raise ValueError("la frase necesita letras o números")
        if key in seen:
            raise ValueError(f"«{phrase}» está repetida")
        seen.add(key)
        steps = item.get("pasos")
        if not isinstance(steps, list):
            raise ValueError("los pasos deben ser una lista")
        clean = [" ".join(_text(200)(s).split()) for s in steps]
        clean = [s for s in clean if s]
        if not 1 <= len(clean) <= MAX_STEPS:
            raise ValueError(f"«{phrase}» necesita de 1 a {MAX_STEPS} pasos")
        out.append({"frase": phrase, "pasos": clean})
    return out


MAX_APPS = 50
APP_ACTIONS = ("callado", "sin_comentarios", "ocultar")


def _apps(v):
    if not isinstance(v, list):
        raise ValueError("debe ser lista")
    if len(v) > MAX_APPS:
        raise ValueError(f"máximo {MAX_APPS} apps")
    out, seen = [], set()
    for item in v:
        if not isinstance(item, dict):
            raise ValueError("regla inválida")
        process = _text(80)(item.get("proceso", "")).lower()
        if not process or any(c in process for c in '\\/:*?"<>|'):
            raise ValueError("el proceso va como obs64.exe, sin rutas")
        if process in seen:
            raise ValueError(f"{process} está repetido")
        seen.add(process)
        action = item.get("accion")
        if action not in APP_ACTIONS:
            raise ValueError(f"la acción debe ser: {', '.join(APP_ACTIONS)}")
        out.append({"proceso": process, "accion": action})
    return out


LISTS = {"macros": _macros, "apps": _apps}


def lenient_list(name: str, raw):
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        try:
            out = validate_list(name, out + [item])
        except (KeyError, ValueError):
            continue
    return out


def lists(data: dict | None = None) -> dict:
    data = load() if data is None else data
    return {name: lenient_list(name, data.get(name)) for name in LISTS}


def validate_list(name: str, value):
    check = LISTS.get(name)
    if check is None:
        raise KeyError(f"{name} no existe")
    return check(value)


def update_list(name: str, value):
    clean = validate_list(name, value)
    data = load()
    data[name] = clean
    write_json(config_path(), data)
    return clean


def validate(section: str, key: str, value):
    check = SCHEMA.get(section, {}).get(key)
    if check is None:
        raise KeyError(f"{section}.{key} no existe")
    return check(value)


def fit_voice(engine: str, voice: str) -> str:
    if engine == "local":
        return voice if voice in system.LOCAL_VOICES else "ef_dora"
    names = {n.lower(): n for n in system.GEMINI_VOICES}
    return names.get(str(voice).strip().lower(), "Zephyr")


def effective(data: dict | None = None) -> dict:
    data = load() if data is None else data
    out = {}
    for section, defaults in DEFAULTS.items():
        raw = data.get(section) if isinstance(data.get(section), dict) else {}
        sec = {}
        for key, default in defaults.items():
            try:
                sec[key] = validate(section, key, raw[key])
            except (KeyError, ValueError):
                sec[key] = list(default) if isinstance(default, list) else default
        out[section] = sec
    out["voice"]["voice"] = fit_voice(out["voice"]["engine"], out["voice"]["voice"])
    voice = data.get("voice") if isinstance(data.get("voice"), dict) else {}
    if voice.get("listen") not in ("siempre", "palabra", "apagado", "ptt"):
        out["voice"]["listen"] = "siempre" if out["brain"]["ambient"] else "palabra"
    return out


def notice_apps() -> list:
    raw = read_json(home() / "avisos_apps.json").get("apps")
    return sorted({a for a in raw if isinstance(a, str) and a}, key=str.lower) if isinstance(raw, list) else []


def update(section: str, key: str, value):
    return update_many([(section, key, value)])[0]


def update_many(changes) -> list:
    clean = [(section, key, validate(section, key, value)) for section, key, value in changes]
    path = config_path()
    data = load()
    for section, key, value in clean:
        sec = data.get(section) if isinstance(data.get(section), dict) else {}
        sec[key] = value
        data[section] = sec
    if isinstance(data.get("pc"), dict):
        for old in LEGACY_KEYS:
            data["pc"].pop(old, None)
    write_json(path, data)
    return [value for _, _, value in clean]


def drop_legacy() -> None:
    path = config_path()
    data = read_json(path)
    pc = data.get("pc")
    if isinstance(pc, dict) and any(k in pc for k in LEGACY_KEYS):
        for old in LEGACY_KEYS:
            pc.pop(old, None)
        write_json(path, data)


def remove(section: str, key: str) -> None:
    path = config_path()
    data = load()
    sec = data.get(section)
    if isinstance(sec, dict) and key in sec:
        del sec[key]
        write_json(path, data)
