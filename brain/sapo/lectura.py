import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .avisos import join, person
from .config import home_dir
from .pc import norm
from .recado import split
from .vault import load_json, load_sealed, save_json, save_sealed

MODES = ("todos", "personas", "elegidos")
MANY = 60


@dataclass(frozen=True)
class Reading:
    de: str = "personas"
    si: tuple[str, ...] = ()
    no: tuple[str, ...] = ()

    @classmethod
    def parse(cls, raw: Any) -> "Reading":
        raw = raw if isinstance(raw, dict) else {}
        return cls(raw.get("de") if raw.get("de") in MODES else "personas", clean(raw.get("si")), clean(raw.get("no")))

    def dump(self) -> dict[str, Any]:
        return {"de": self.de, "si": list(self.si), "no": list(self.no)}


@dataclass(frozen=True)
class Order:
    op: str
    names: tuple[str, ...] = field(default=())


def clean(raw: Any) -> tuple[str, ...]:
    out: dict[str, str] = {}
    for item in raw if isinstance(raw, (list, tuple)) else ():
        name = " ".join(item.split())[:60] if isinstance(item, str) else ""
        if norm(name):
            out.setdefault(norm(name), name)
    return tuple(out.values())[:MANY]


def path(home: Path | None = None) -> Path:
    return (home or home_dir()) / "lectura.json"


def load(home: Path | None = None) -> Reading:
    return Reading.parse(load_sealed(path(home)))


def save(reading: Reading, home: Path | None = None) -> None:
    save_sealed(path(home), reading.dump())


def level(home: Path | None = None) -> str:
    conf = load_json((home or home_dir()) / "config.json").get("avisos")
    return str(conf.get("mensajes") or "notch") if isinstance(conf, dict) else "notch"


def turn(value: str, home: Path | None = None) -> None:
    file = (home or home_dir()) / "config.json"
    data = load_json(file, strict=True)
    conf = data.get("avisos")
    data["avisos"] = {**(conf if isinstance(conf, dict) else {}), "mensajes": value}
    save_json(file, data)


def crowd(item: dict) -> bool:
    return bool(item.get("group")) or re.search(r"\(\s*#.*\)\s*$", item["title"]) is not None


LITTLE = {"el", "la", "los", "las", "mi", "mis", "grupo", "de", "del"}


def keywords(name: str) -> set[str]:
    words = set(norm(name).split())
    return words - LITTLE or words


def named(item: dict, names: tuple[str, ...]) -> bool:
    known = [set(norm(n).split()) for n in (person(item["title"]), item["title"], item.get("chat") or "", item["app"]) if n]
    return any(keywords(n) <= words for n in names for words in known)


def wanted(item: dict, reading: Reading) -> bool:
    if named(item, reading.no):
        return False
    if named(item, reading.si):
        return True
    return reading.de == "todos" or reading.de == "personas" and not crowd(item)


LEAD = r"(?:(?:oye|haz que|has que|puedes hacer que|sapo|sapito|porfa|por favor|y|ok|bueno|quiero que|ahora|tambien|tmb|tb|a partir de ahora|de ahora en adelante) )*"
READ = r"(?:lee|leeme|leemelos|leas|me leas|me lees|leer|leerme|empieza a leer(?:me)?|puedes leer(?:me)?)"
ONLY = r"(?:solo|solamente|nomas|nada mas|unicamente)"
MSGS = r"(?:(?:todos )?(?:los |mis )?(?:mensajes?|chats?|whats|whatsapps?)|(?:todos )?los|todo lo)"
COMING = r"(?:que (?:me )?(?:manden?|mandan|lleguen?|llegan|escriban?|escriben|envien?|envian)|cuando (?:me )?(?:lleguen?|llegan|escriban?|manden?)|nuevos cuando lleguen)"
OFF = re.compile(rf"{LEAD}(?:ya )?no (?:me )?(?:leas|estes leyendo) (?:mas )?(?:(?:los |mis )?mensajes?|nada)(?: {COMING})?|{LEAD}deja de leer(?:me)? (?:los |mis )?mensajes?(?: {COMING})?")
NEVER = re.compile(rf"{LEAD}(?:(?:ya )?no (?:me )?leas|deja de leer(?:me)?|nunca (?:me )?leas) (?:{MSGS} )?(?:lo )?(?:que (?:me )?(?:mande|manden|escriba|escriban) |de |del )(?P<who>.+)")
SOLO = re.compile(rf"{LEAD}(?:{READ} {ONLY}|{ONLY} (?:quiero que )?{READ}) (?:{MSGS} )?(?:lo )?(?:que (?:me )?(?:mande|manden|escriba|escriban) |de |del )(?P<who>.+)")
ALSO = re.compile(rf"{LEAD}{READ} (?:tambien|tmb|tb|siempre) (?:(?:{MSGS} )?(?:de |del |a )(?P<who>.+)|(?P<all>(?:los |mis )?grupos))|{LEAD}(?:tambien|tmb|tb|siempre) {READ} (?:(?:{MSGS} )?(?:de |del |a )(?P<also>.+)|(?P<too>(?:los |mis )?grupos))")
FROM = re.compile(rf"{LEAD}{READ} (?:{MSGS} )?(?:lo )?que (?:me )?(?:mande|escriba|envie|manden en|escriban en) (?P<who>.+)")
WHEN = re.compile(rf"{LEAD}cuando (?:me )?(?:escriba|mande|escriban|manden)(?: (?:un )?(?:mensajes?|algo|whats|whatsapp))? (?:(?:en |al )?(?P<who>.+?)) ,? ?(?:me lo (?:lees|leas)|me los (?:lees|leas)|leemelos?|leelos?|lo lees|leeme (?:el|los|sus) mensajes?|leeme)")
ALL = re.compile(rf"{LEAD}{READ} (?P<all>todos )?{MSGS} {COMING}|{LEAD}cuando me (?:escriban|manden (?:un )?mensajes?|llegue un mensaje|lleguen mensajes) ,? ?(?:me los? (?:lees|leas)|leemelos?|leelos?)|{LEAD}(?:activa|prende|enciende) (?:la )?lectura de mensajes")
WHO = re.compile(rf"{LEAD}(?:{ONLY} )?(?:dime|avisame|di) (?:{ONLY} )?quien (?:me )?(?:escribe|escribio|manda mensajes?|mando|es)(?: (?:pero )?(?:no|sin) (?:leas|leer|me leas)(?: el mensaje| los mensajes| nada)?)?|{LEAD}no (?:me )?leas (?:el|los) mensajes? {ONLY} (?:dime|di) quien(?: es| escribe)?")
TELL = re.compile(rf"{LEAD}(?:(?:que|cuales) mensajes (?:me )?(?:lees|estas leyendo)|de quien(?:es)? (?:me )?(?:lees|estas leyendo) (?:los )?mensajes|a quien(?:es)? (?:me )?lees)")
GROUPS = re.compile(r"(?:(?:todos )?(?:los |mis )?grupos?)")
PEOPLE = re.compile(r"(?:(?:las |mis |los )?(?:personas|contactos|amigos|gente|chats privados|privados))(?: (?:y )?no (?:de )?(?:los )?grupos)?")
EVERY = re.compile(r"(?:todos|todo el mundo|cualquiera|todas las personas)")


def people(text: str) -> tuple[str, ...]:
    out = []
    for part in re.split(r"\s*,\s*(?:y\s+)?|\s+[ye]\s+(?:(?:de|del|a)\s+)?", text, flags=re.I):
        part = re.sub(r"^(?:de |a )?(?:el |mi |al |del )?(?:grupo |chat )?(?:(?:de |del |que se llama )(?=\S))?", "", part.strip(), flags=re.I)
        part = re.sub(r"\s+(?:por|en|de)\s+(?:el\s+)?whats(?:app)?$|\s+(?:porfa|por favor)$", "", part, flags=re.I)
        out.append(part)
    return clean(out)


def understand(text: str) -> Order | None:
    f = split(text)
    if not f.n:
        return None
    s = f.s
    if TELL.fullmatch(s):
        return Order("tell")
    if WHO.fullmatch(s):
        return Order("quien")
    if OFF.fullmatch(s):
        return Order("off")
    for op, rule in (("no", NEVER), ("solo", SOLO), ("si", ALSO), ("si", WHEN), ("si", FROM)):
        m = rule.fullmatch(s)
        if m is None:
            continue
        key = next(k for k, v in m.groupdict().items() if v)
        who = m.group(key)
        if GROUPS.fullmatch(who):
            return Order({"no": "personas", "si": "todos"}[op]) if op != "solo" else None
        if PEOPLE.fullmatch(who):
            return Order("personas") if op != "no" else None
        if EVERY.fullmatch(who):
            return Order("off" if op == "no" else "todos")
        names = people(f.orig(m.start(key), m.end(key)))
        return Order(op, names) if names else None
    m = ALL.fullmatch(s)
    return Order("todos" if m.group("all") or re.search(r"\btodos\b|\btodo lo\b", s) else "on") if m else None


def less(names: tuple[str, ...], gone: tuple[str, ...]) -> tuple[str, ...]:
    keys = {norm(g) for g in gone}
    return tuple(n for n in names if norm(n) not in keys)


def describe(reading: Reading, value: str) -> str:
    if value not in ("leer", "quien"):
        return "Ahorita no te leo mensajes, solo salen en el notch."
    base = {"todos": "todos, también los grupos", "personas": "los de personas, sin grupos", "elegidos": "solo los que elegiste"}[reading.de]
    verb = "Te leo" if value == "leer" else "Te digo quién escribe:"
    yes = f" Siempre: {join(list(reading.si))}." if reading.si else ""
    no = f" Nunca: {join(list(reading.no))}." if reading.no else ""
    return f"{verb} {base}.{yes}{no}"


def apply(order: Order, home: Path | None = None) -> str:
    now = load(home)
    if order.op == "tell":
        return describe(now, level(home))
    if order.op == "off":
        turn("notch", home)
        return "Va, ya no te leo mensajes. Siguen saliendo en el notch."
    if order.op == "quien":
        turn("quien", home)
        return "Va, nomás te digo quién te escribe."
    who = join(list(order.names)) if order.names else ""
    if order.op == "no":
        save(Reading(now.de, less(now.si, order.names), clean([*now.no, *order.names])), home)
        return f"Va, los de {who} ya no te los leo."
    if order.op == "solo":
        save(Reading("elegidos", order.names, less(now.no, order.names)), home)
        line = f"Va, solo te leo los de {who}."
    elif order.op == "si":
        save(Reading(now.de, clean([*now.si, *order.names]), less(now.no, order.names)), home)
        line = f"Va, te leo los de {who}."
    elif order.op in ("todos", "personas"):
        save(Reading(order.op, now.si, now.no), home)
        line = "Va, te leo todos, también los grupos." if order.op == "todos" else "Va, te leo los de personas, sin grupos."
    else:
        line = "Va, te leo los mensajes que te lleguen." + (" Los grupos no, a menos que me digas." if now.de == "personas" else "")
    turn("leer", home)
    return line
