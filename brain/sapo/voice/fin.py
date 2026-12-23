import re

from ..ordenes import route
from .engine import normalize

CERRADAS = frozenset({
    "musica.control", "sistema.hora", "sistema.captura", "sistema.bloquear", "sistema.silencio", "sistema.volumen", "sistema.brillo",
    "obs.clip", "obs.grabar", "apps.abrir", "apps.cerrar", "apps.minimizar", "apps.maximizar", "apps.mostrar",
    "deshacer", "cancelar", "portapapeles.leer", "recordatorios.listar", "web.abrir",
})
VAGAS = frozenset({"carpeta", "archivo", "pagina", "app", "aplicacion", "juego", "programa", "ventana", "cancion", "documento", "todo", "todas"})
COLGADAS = frozenset({"y", "de", "del", "en", "la", "el", "los", "las", "una", "un", "que", "con", "para", "a", "al", "pon", "ponme", "abre", "busca", "por", "o", "mi", "tu", "e"})
SIGUE = frozenset({"y", "e", "luego", "despues", "tambien", "ademas"})
ORDEN = 0.2
COMPLEMENTOS = frozenset({"al", "a", "en", "de", "del", "con", "hasta"})
REPETIBLES = frozenset({"sistema.volumen", "sistema.brillo", "musica.poner"})


def unfinished(text: str) -> bool:
    words = normalize(text).split()
    return bool(words) and words[-1] in COLGADAS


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
    kind = order(text)
    if kind == "cerrada":
        return min(ORDEN, quick)
    if kind == "abierta" or re.search(r"[.!?]$", text):
        return quick
    return None


def completes(before: str, text: str) -> str:
    raw = text.split()
    if not before or len(raw) < 2 or normalize(raw[0]) not in COMPLEMENTOS:
        return ""
    whole = f"{before.rstrip(' .,;:!?…')} {' '.join(raw)}"
    old, new = route(before), route(whole)
    if new.capa != "reglas" or new.needs_llm or new.confirmar or len(new.pasos) != 1 or new.pasos == old.pasos:
        return ""
    tool = new.pasos[0]["herramienta"]
    return whole if tool in REPETIBLES and [step["herramienta"] for step in old.pasos] == [tool] else ""


def continues(text: str) -> str:
    raw = text.split()
    if len(raw) < 2 or normalize(raw[0]) not in SIGUE:
        return ""
    return " ".join(raw[1:])
