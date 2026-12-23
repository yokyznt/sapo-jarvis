import asyncio
import json
import logging
import os
import re
import subprocess
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .agent import normalizar

log = logging.getLogger("sapo.aprende")

PYTHON = Path(os.environ.get("SAPO_JUEGO_PY", "D:/Dev/venvs/juego/Scripts/python.exe"))
SCRIPT = Path(__file__).resolve().parents[2] / "tools/juego/grabar.py"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
START = re.compile(r"^(?:(?:oye|sapo|sapito|porfa|ahora|ya|ven) )*(?:(?:aprende|aprendete|mira|ve|fijate|observa|graba) (?:de |en )?como juego|(?:mirame|veme|observame|grabame) (?:jugar|jugando|mientras juego)|aprende a jugar)\b")
STOP = re.compile(r"\b(?:deja|para|ya no|termina)\b.*\b(?:grabar|grabes|grabarme|aprender|aprendas|mirar|mires|mirarme|verme|observarme)\b")
FIRST = 25.0
ENDS = {"disco": "Paré de grabar: queda poco espacio en D.", "tiempo": "Llevo cuatro horas viéndote, ya paré."}


class Learner:
    def __init__(self, notice: Callable[[str, str, bool], Awaitable[None]], python: Path = PYTHON, script: Path = SCRIPT):
        self.notice, self.python, self.script = notice, python, script
        self.proc: asyncio.subprocess.Process | None = None
        self.task: asyncio.Task | None = None

    @property
    def watching(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    async def hears(self, text: str) -> str:
        plain = normalizar(text)
        if self.watching and STOP.search(plain):
            self.proc.stdin.close()
            return "Va, ya no grabo."
        return await self.start() if START.search(plain) else ""

    async def line(self) -> dict[str, Any]:
        raw = await self.proc.stdout.readline()
        try:
            return json.loads(raw) if raw else {"estado": "fin", "motivo": "fallo", "minutos": 0}
        except ValueError:
            return {}

    async def start(self) -> str:
        if self.watching:
            return "Ya te estoy viendo jugar."
        try:
            self.proc = await asyncio.create_subprocess_exec(str(self.python), "-u", str(self.script), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=FLAGS)
            first = await asyncio.wait_for(self.line(), FIRST)
        except (OSError, TimeoutError) as e:
            log.warning("la grabadora no arrancó: %r", e)
            if self.watching:
                self.proc.kill()
            return "No pude prender la grabadora."
        if first.get("estado") != "grabando":
            self.proc.stdin.close()
            await self.proc.wait()
            return "Abre Roblox, entra a un juego y dime otra vez." if first.get("motivo") == "sin roblox" else "No pude prender la grabadora."
        self.task = asyncio.create_task(self.follow())
        return "Va, te veo jugar. Paro con F8 o si me dices deja de grabar."

    async def follow(self) -> None:
        while True:
            said = await self.line()
            if said.get("estado") == "fin":
                break
        await self.proc.wait()
        self.proc.stdin.close()
        minutes = said.get("minutos") or 0
        await self.notice("Dejé de grabar", f"{minutes} minutos de partida guardados", False)
        if said.get("motivo") in ENDS:
            await self.notice("Dejé de grabar", ENDS[said["motivo"]], True)


def build(notice: Callable[[str, str, bool], Awaitable[None]]) -> Learner | None:
    return Learner(notice) if PYTHON.exists() and SCRIPT.exists() else None
