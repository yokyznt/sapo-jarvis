import re

from ..ordenes import APPS, SITIOS, route
from ..pc import sounds_like
from .engine import normalize

CERRADAS = frozenset({
    "musica.control", "sistema.hora", "sistema.captura", "sistema.bloquear", "sistema.silencio", "sistema.volumen", "sistema.brillo",
    "obs.clip", "obs.grabar", "apps.abrir", "apps.cerrar", "apps.minimizar", "apps.maximizar", "apps.mostrar",
    "deshacer", "cancelar", "portapapeles.leer", "recordatorios.listar", "web.abrir",
})
VAGAS = frozenset({"carpeta", "archivo", "pagina", "app", "aplicacion", "juego", "programa", "ventana", "cancion", "documento", "todo", "todas"})
COLGADAS = frozenset({"y", "de", "del", "en", "la", "el", "los", "las", "una", "un", "que", "con", "para", "a", "al", "pon", "ponme", "abre", "busca", "por", "o", "mi", "tu", "e"})
SUELTAS = frozenset({"sube", "baja", "cierra", "quita", "toca", "reproduce"})
VERBOS = frozenset({"abre", "abreme", "pon", "ponme", "cierra", "sube", "subele", "baja", "bajale", "pausa", "busca", "quita", "toca", "reproduce"})
OIDAS = (
    (re.compile(r"s[ao]?abr[ei]l{1,2}a$|sabrela$|sabela$"), "abre la"),
    (re.compile(r"sabr[eiao]$|sable$|sabody$|sabade\w{0,2}$"), "abre"),
    (re.compile(r"sierra$|sierre$"), "cierra"),
    (re.compile(r"pone$|pony$|poni$|ponny$"), "pon"),
    (re.compile(r"bajo$"), "baja"),
    (re.compile(r"pause$"), "pausa"),
)
DUDOSAS = re.compile(r"sab\w*$|sob\w*$|zab\w*$|la$|el$|los$|las$")
SIGUE = frozenset({"y", "e", "luego", "despues", "tambien", "ademas"})
ORDEN = 0.2
COMPLEMENTOS = frozenset({"al", "a", "en", "de", "del", "con", "hasta"})
REPETIBLES = frozenset({"sistema.volumen", "sistema.brillo", "musica.poner", "web.abrir"})
NOMBRES = [*APPS, *SITIOS]


def unfinished(text: str) -> bool:
    words = normalize(text).split()
    return bool(words) and words[-1] in COLGADAS


def bare(text: str) -> bool:
    words = normalize(text).split()
    return len(words) == 1 and words[0] in SUELTAS


def hold(text: str) -> float:
    if not bare(text):
        return 3.5
    return 0.9 if normalize(text) in ("sube", "baja") else 1.5


def strange(text: str) -> bool:
    names = [str(s["args"].get("nombre") or "") for s in route(text).pasos if s["herramienta"] in ("apps.abrir", "apps.cerrar")]
    return any(normalize(n) not in NOMBRES and sounds_like(n, NOMBRES) is None for n in names)


def site(text: str, chosen: bool = False) -> str:
    steps = route(text).pasos if text else []
    if len(steps) != 1 or steps[0]["herramienta"] != "web.abrir":
        return ""
    return str(steps[0]["args"].get("navegador" if chosen else "url") or "")


def commands(text: str) -> bool:
    words = normalize(text).split()
    return bool(words) and words[0] in VERBOS and (unfinished(text) or bare(text) or bool(order(text)))


def mend(text: str) -> str:
    raw = text.split()
    if len(raw) > 1 and normalize(raw[0]) == normalize(raw[1]) and normalize(raw[0]) in VERBOS:
        return mend(" ".join(raw[1:]))
    if not raw or commands(text):
        return text
    first, rest = normalize(raw[0]), " ".join(raw[1:])
    if first in ("ponmusica", "ponmemusica"):
        return f"pon música {rest}".strip()
    if raw[0][-1] in ",.;:" and re.match(r"[sz][ae][pb]\w{0,2}$", first) and commands(rest):
        return rest
    if order(text):
        return text
    for heard, verb in OIDAS:
        if heard.match(first):
            fixed = mend(f"{verb} {rest}".strip())
            return fixed if commands(fixed) else text
    if first == "abrela" and rest and order(f"abre la {rest}"):
        return f"abre la {rest}"
    return text


def doubtful(text: str) -> bool:
    words = normalize(text).split()
    return bool(words) and len(words) <= 5 and DUDOSAS.match(words[0]) is not None and not commands(text)


def order(text: str) -> str:
    if not text.strip() or unfinished(text):
        return ""
    plan = route(text)
    if plan.capa != "reglas" or plan.needs_llm or plan.confirmar:
        return ""
    for step in plan.pasos:
        if step["herramienta"] not in CERRADAS:
            return "abierta"
        name = normalize(str(step["args"].get("nombre") or ""))
        if name and name.split()[-1] in VAGAS and step["herramienta"] != "apps.minimizar":
            return "abierta"
    return "cerrada"


def patience(text: str, quick: float) -> float | None:
    text = text.strip()
    if not text or unfinished(text) or text.endswith(("...", "…", ",")):
        return None
    if bare(text):
        return quick
    kind = order(text)
    if kind == "cerrada":
        return min(ORDEN, quick)
    if kind == "abierta" or re.search(r"[.!?]$", text):
        return quick
    return None


def completes(before: str, text: str) -> str:
    raw = text.split()
    glued = len(raw) == 1 and re.match(r"en\w{4,}$", normalize(raw[0])) is not None
    if not before or not (glued or len(raw) > 1 and normalize(raw[0]) in COMPLEMENTOS):
        return ""
    whole = f"{before.rstrip(' .,;:!?…')} {' '.join(raw)}"
    old, new = route(before), route(whole)
    if new.capa != "reglas" or new.needs_llm or new.confirmar or len(new.pasos) != 1 or new.pasos == old.pasos:
        return ""
    tool = new.pasos[0]["herramienta"]
    if glued and tool != "web.abrir":
        return ""
    return whole if tool in REPETIBLES and [step["herramienta"] for step in old.pasos] == [tool] else ""


def continues(text: str) -> str:
    raw = text.split()
    if len(raw) < 2 or normalize(raw[0]) not in SIGUE:
        return ""
    return " ".join(raw[1:])
