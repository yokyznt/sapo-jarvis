import re
import time
import unicodedata
from collections.abc import Awaitable, Callable
from typing import Any

ALTO = frozenset({"ya", "para", "cancela", "detente"})
RELLENO = frozenset({"sapo", "sapito", "porfa", "porfis", "plis", "please", "favor", "por"})
MAX_PASOS = 12
MAX_SEGUNDOS = 180.0

VERBOS = {
    "open_app": "Abriendo {name}",
    "open_url": "Abriendo la página",
    "open_folder": "Abriendo {name}",
    "play_music": "Poniendo {query}",
    "media": "Moviendo la música",
    "volume": "Ajustando el volumen",
    "app_volume": "Ajustando el volumen de {app}",
    "audio_output": "Cambiando la salida a {output}",
    "window": "Moviendo la ventana de {title}",
    "close_window": "Cerrando {title}",
    "minimize_all": "Minimizando todo",
    "web_search": "Buscando {query}",
    "look_up": "Checando en internet",
    "show_images": "Buscando imágenes de {query}",
    "create_note": "Anotando eso",
    "set_timer": "Poniendo el recordatorio",
    "weather": "Viendo el clima",
    "take_screenshot": "Sacando la captura",
    "screen": "Viendo tu pantalla",
    "control_pc": "Trabajando en la compu",
    "move_window": "Moviendo la ventana de {title}",
    "undo": "Deshaciendo",
}


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def es_alto(texto: str) -> bool:
    palabras = [p for p in normalizar(texto).split() if p not in RELLENO]
    return len(palabras) == 1 and palabras[0] in ALTO


def describir(call: dict[str, Any], n: int, total: int) -> str:
    fn = call["function"]
    args = fn.get("arguments") or {}
    if not isinstance(args, dict):
        args = {}
    plantilla = VERBOS.get(fn["name"], "Haciendo " + fn["name"].replace("_", " "))
    try:
        paso = plantilla.format_map({**{"name": "eso", "query": "eso", "title": "eso"}, **{k: v for k, v in args.items() if v}})
    except (KeyError, ValueError, IndexError):
        paso = plantilla
    return f"{n} de {total}: {paso}"


class Agent:
    def __init__(
        self,
        ejecutar: Callable[[dict[str, Any]], Awaitable[Any]],
        aviso: Callable[[str], Awaitable[Any]] | None = None,
        reloj: Callable[[], float] = time.monotonic,
        max_pasos: int = MAX_PASOS,
        max_segundos: float = MAX_SEGUNDOS,
    ):
        self.ejecutar = ejecutar
        self.aviso = aviso
        self.reloj = reloj
        self.max_pasos = max_pasos
        self.max_segundos = max_segundos
        self.corriendo = False
        self.motivo: str | None = None
        self.alto = False

    def cancelar(self) -> bool:
        if not self.corriendo:
            return False
        self.alto = True
        return True

    async def correr(self, llamadas: list[dict[str, Any]]) -> list[tuple[dict[str, Any], Any]]:
        self.corriendo = True
        self.alto = False
        self.motivo = None
        inicio = self.reloj()
        hechos: list[tuple[dict[str, Any], Any]] = []
        try:
            for i, call in enumerate(llamadas):
                if self.alto:
                    self.motivo = "cancelado"
                    break
                if i >= self.max_pasos:
                    self.motivo = "pasos"
                    break
                if self.reloj() - inicio >= self.max_segundos:
                    self.motivo = "tiempo"
                    break
                if self.aviso is not None and len(llamadas) > 1:
                    await self.aviso(describir(call, i + 1, len(llamadas)))
                result = await self.ejecutar(call)
                hechos.append((call, result))
                if getattr(result, "blocked", False):
                    break
        finally:
            self.corriendo = False
        return hechos
