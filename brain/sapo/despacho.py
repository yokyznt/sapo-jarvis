import re
from functools import lru_cache
from typing import Any

from .agent import RELLENO, normalizar
from .contexto import Ctx
from . import rapidas
from .ordenes import route
from .whatsapp import understand

MEDIA = {"pausa": "play_pause", "sigue": "resume", "siguiente": "next", "anterior": "previous"}
POWER = {"sistema.apagar": "shutdown", "sistema.reiniciar": "restart", "sistema.suspender": "sleep"}
FIJAS = {
    "sistema.bloquear": "lock_pc",
    "sistema.captura": "take_screenshot",
    "sistema.hora": "get_time",
    "portapapeles.leer": "clipboard_read",
}
VENTANA = {"apps.maximizar": "maximize", "apps.mostrar": "focus", "apps.minimizar": "minimize"}


def cuando(texto: str) -> dict[str, Any] | None:
    t = texto.lower()
    m = re.search(r"\ben (\d{1,3}) (minutos?|mins?|horas?)\b", t)
    if m:
        n = int(m.group(1))
        return {"minutes": n * 60 if m.group(2).startswith("hora") else n}
    m = re.fullmatch(r"(?:hoy )?a las (\d{1,2})(?::(\d{2}))?(?: (?:de la )?(tarde|noche|manana|mañana))?", t.strip())
    if m:
        h = int(m.group(1))
        if m.group(3) in ("tarde", "noche") and h < 12:
            h += 12
        if h > 23:
            return None
        return {"at": f"{h:02d}:{int(m.group(2) or 0):02d}"}
    return None


def llamada(h: str, a: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    if h in FIJAS:
        return FIJAS[h], {}
    if h == "deshacer":
        return "undo", {}
    if h in POWER:
        return "power", {"action": POWER[h]}
    if h == "apps.abrir" and a.get("nombre"):
        return "open_app", {"name": a["nombre"]}
    if h == "apps.cerrar" and a.get("nombre") and a["nombre"] != "todo":
        return "close_window", {"title": a["nombre"]}
    if h == "apps.minimizar" and a.get("nombre") in (None, "", "todo", "todas"):
        return "minimize_all", {}
    if h in VENTANA and a.get("nombre"):
        return "window", {"action": VENTANA[h], "title": a["nombre"]}
    if h == "archivos.abrir" and a.get("ruta"):
        return "open_folder", {"name": a["ruta"]}
    if h == "archivos.borrar" and a.get("ruta"):
        return "delete_file", {"path": a["ruta"]}
    if h == "archivos.buscar" and a.get("consulta"):
        out = {"query": a["consulta"]}
        if a.get("carpeta"):
            out["folder"] = a["carpeta"]
        return "file_search", out
    if h in ("archivos.copiar", "archivos.mover") and a.get("origen") and a.get("destino"):
        return ("file_copy" if h == "archivos.copiar" else "file_move"), {"source": a["origen"], "dest": a["destino"]}
    if h == "archivos.renombrar" and a.get("ruta") and a.get("nuevo"):
        return "file_rename", {"path": a["ruta"], "new_name": a["nuevo"]}
    if h == "calcular" and a.get("expresion"):
        return "calcular", {"expresion": a["expresion"]}
    if h == "clima.consultar":
        out = {"city": a["ciudad"]} if a.get("ciudad") else {}
        if a.get("dia") in ("hoy", "mañana"):
            out["day"] = a["dia"]
        return "weather", out
    if h == "musica.control" and a.get("accion") in MEDIA:
        return "media", {"action": MEDIA[a["accion"]]}
    if h == "musica.poner" and a.get("busqueda"):
        out = {"query": a["busqueda"]}
        if a.get("donde") in ("youtube", "spotify", "yokisfy"):
            out["where"] = a["donde"]
        return "play_music", out
    if h == "notas.crear" and a.get("texto"):
        return "create_note", {"text": a["texto"]}
    if h == "obs.clip":
        return "clip", {"seconds": int(a["segundos"])} if a.get("segundos") else {}
    if h == "obs.grabar":
        return "obs_record", {"action": "start" if a.get("on", True) else "stop"}
    if h == "obs.escena" and a.get("nombre"):
        return "obs_scene", {"name": a["nombre"]}
    if h == "pantalla.tarea" and a.get("tarea"):
        out = {"goal": a["tarea"]}
        if a.get("app"):
            out["app"] = a["app"]
        return "control_pc", out
    if h == "recordatorios.crear" and a.get("texto") and a.get("cuando"):
        c = cuando(a["cuando"])
        return ("set_timer", {"text": a["texto"], **c}) if c else None
    if h == "recordatorios.listar":
        return "list_timers", {}
    if h == "sistema.salida" and a.get("salida"):
        return "audio_output", {"output": a["salida"], **({"app": a["app"]} if a.get("app") else {})}
    if h == "sistema.silencio" and a.get("app"):
        return "app_volume", {"app": a["app"], "action": "mute" if a.get("on", True) else "unmute"}
    if h == "sistema.volumen" and a.get("app"):
        if isinstance(a.get("nivel"), (int, float)):
            return "app_volume", {"app": a["app"], "action": "set", "percent": int(a["nivel"])}
        if isinstance(a.get("cambio"), (int, float)) and a["cambio"]:
            return "app_volume", {"app": a["app"], "action": "up" if a["cambio"] > 0 else "down", "percent": abs(int(a["cambio"]))}
        return None
    if h == "sistema.silencio":
        return "volume", {"action": "mute" if a.get("on", True) else "unmute"}
    if h == "sistema.brillo":
        if isinstance(a.get("nivel"), (int, float)):
            return "brightness", {"action": "set", "percent": int(a["nivel"])}
        if isinstance(a.get("cambio"), (int, float)) and a["cambio"]:
            return "brightness", {"action": "up" if a["cambio"] > 0 else "down", "percent": abs(int(a["cambio"]))}
        return None
    if h == "sistema.volumen":
        if isinstance(a.get("nivel"), (int, float)):
            return "volume", {"action": "set", "percent": int(a["nivel"])}
        if isinstance(a.get("cambio"), (int, float)) and a["cambio"]:
            return "volume", {"action": "up" if a["cambio"] > 0 else "down", "percent": abs(int(a["cambio"]))}
        return None
    if h == "whatsapp.enviar" and a.get("contacto") and a.get("texto"):
        return "whatsapp_send", {"to": a["contacto"], "text": a["texto"]}
    if h == "discord.enviar" and a.get("destino") and a.get("texto"):
        return "message_send", {"network": "discord", "to": a["destino"], "text": a["texto"]}
    if h == "redes.enviar" and a.get("red"):
        return "message_send", {"network": a["red"], "to": a.get("contacto") or "", "text": a.get("texto") or ""}
    browser = {"browser": a["navegador"]} if a.get("navegador") else {}
    if h == "web.abrir" and a.get("url"):
        url = a["url"] if "://" in a["url"] else "https://" + a["url"]
        return "open_url", {"url": url, **browser}
    if h == "web.buscar" and a.get("consulta"):
        return "web_search", {"query": a["consulta"], **browser}
    return None


REPITE = re.compile(r"(?:(?:abre|pon|reproduce|prende|lanza|inicia)(?:lo|la|melo|mela)?|vuelve a (?:abrir|poner|reproducir|prender)(?:lo|la|melo|mela)?) ?(?:otra vez|de nuevo|de vuelta)?")
OTRA_VEZ = re.compile(r"(?:otra vez|de nuevo|de vuelta)|vuelve a .*")
VOLUMEN_MAS = re.compile(r"(?P<v>subele|bajale|sube|baja)(?: el volumen)?(?: (?:un poco|tantito|otro poco|otro tanto))? (?:mas|otra vez|de nuevo)")


DESHACE = re.compile(r"deshaz(?:lo| eso| todo eso)?|deshacer(?: eso)?|regresalo|regresa eso|regresalo como estaba|dejalo como estaba|revierte eso|revertir eso|ctrl z|control z")


def palabras(texto: str) -> str:
    return " ".join(p for p in normalizar(texto).split() if p not in RELLENO)


def resolver(texto: str, ctx: Ctx | None) -> list[tuple[str, dict[str, Any]]] | None:
    t = palabras(texto)
    if DESHACE.fullmatch(t):
        return [("undo", {})]
    if ctx is None:
        return None
    if REPITE.fullmatch(t) and OTRA_VEZ.search(t):
        c = ctx.repetir()
        return [c] if c else None
    m = VOLUMEN_MAS.fullmatch(t)
    if m and ctx.volumen:
        subir = m.group("v").startswith("sub")
        return [("volume", {"action": "up" if subir else "down", "percent": ctx.volumen[1]})]
    return None


@lru_cache(maxsize=64)
def _plan(texto: str, clave: tuple = ()) -> tuple[tuple[str, tuple[tuple[str, Any], ...]], ...] | None:
    try:
        p = route(texto, dict(clave))
    except Exception:
        return None
    if p.capa != "reglas" or p.needs_llm or p.confianza < 0.9:
        return None
    out = []
    for s in p.pasos:
        c = llamada(s.get("herramienta", ""), s.get("args") or {})
        if c is None:
            return None
        out.append((c[0], tuple(sorted(c[1].items()))))
    return tuple(out) or None


def despachar(texto: str, nombres: Any = None, ctx: Ctx | None = None) -> list[dict[str, Any]] | None:
    directo = resolver(texto, ctx)
    ya = None if directo else rapidas.wants(texto or "")
    if ya and (nombres is None or ya[0] in nombres):
        directo = [ya]
    leer = None if directo else understand(texto or "")
    if leer and (nombres is None or leer[0] in nombres):
        directo = [leer]
    if directo:
        plan = tuple((n, tuple(sorted(a.items()))) for n, a in directo)
    else:
        plan = _plan(" ".join((texto or "").split()), ctx.clave() if ctx is not None else ())
    if not plan:
        return None
    if nombres is not None and any(n not in nombres for n, _ in plan):
        return None
    return [{"function": {"name": n, "arguments": dict(a)}} for n, a in plan]
