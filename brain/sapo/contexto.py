import json
from typing import Any

MAX_NOMBRE = 120


def stem(proceso: str) -> str:
    p = (proceso or "").strip()
    return p[:-4] if p.lower().endswith(".exe") else p


class Ctx:
    def __init__(self) -> None:
        self.titulo = ""
        self.proceso = ""
        self.tipo = ""
        self.nombre = ""
        self.sitio = ""
        self.volumen: tuple[str, int] | None = None

    def foco(self, titulo: str, proceso: str) -> None:
        cambio = stem(proceso).lower() != stem(self.proceso).lower()
        self.titulo = (titulo or "")[:MAX_NOMBRE]
        self.proceso = (proceso or "")[:MAX_NOMBRE]
        if cambio and self.sitio and self.sitio.lower() not in f"{self.titulo} {self.proceso}".lower():
            self.sitio = ""

    def mencion(self, tipo: str, nombre: Any) -> None:
        nombre = str(nombre or "").strip()[:MAX_NOMBRE]
        if nombre:
            self.tipo, self.nombre = tipo, nombre
            if tipo in ("app", "ventana"):
                self.sitio = nombre

    def tras(self, herramienta: str, args: Any, ok: bool = True) -> None:
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except ValueError:
                args = {}
        if not isinstance(args, dict) or not ok:
            return
        if herramienta == "volume":
            accion = args.get("action")
            if accion in ("up", "down"):
                pct = args.get("percent")
                self.volumen = (accion, int(pct) if isinstance(pct, (int, float)) and pct else 10)
            else:
                self.volumen = None
            return
        self.volumen = None
        if herramienta == "open_app":
            self.mencion("app", args.get("name"))
        elif herramienta in ("window", "close_window", "move_window"):
            self.mencion("ventana", args.get("title"))
        elif herramienta == "open_folder":
            self.mencion("archivo", args.get("name"))
        elif herramienta == "play_music":
            self.mencion("cancion", args.get("query"))
        elif herramienta == "open_url":
            self.mencion("web", args.get("url"))

    def activa(self) -> str:
        return stem(self.proceso) or self.titulo

    def router(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        ventana = self.sitio or self.activa()
        if ventana:
            out["ventana"] = ventana
        if self.nombre:
            out["ultimo"] = self.nombre
            if self.tipo == "archivo":
                out["_archivo"] = True
        return out

    def clave(self) -> tuple[tuple[str, Any], ...]:
        return tuple(sorted(self.router().items()))

    def repetir(self) -> tuple[str, dict[str, Any]] | None:
        if not self.nombre:
            return None
        if self.tipo in ("app", "ventana"):
            return "open_app", {"name": self.nombre}
        if self.tipo == "archivo":
            return "open_folder", {"name": self.nombre}
        if self.tipo == "cancion":
            return "play_music", {"query": self.nombre}
        if self.tipo == "web":
            return "open_url", {"url": self.nombre}
        return None
