import asyncio
import io
import logging
import math
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from .agent import es_alto, normalizar
from .desktop import DANGER, Shot, same, thumb, to_screen

log = logging.getLogger("sapo.roblox")

W, SPACE, LEFT, RIGHT, F8 = 0x57, 0x20, 0x25, 0x27, 0x77
ACTIONS = {
    "avanzar": "caminar hacia un lugar que se ve",
    "saltar": "saltar un hueco u obstáculo que está justo enfrente",
    "usar": "usar la herramienta sobre el bloque marcado",
    "clic": "dar clic en un botón de la interfaz",
    "cerrar_menu": "cerrar un menú o ventana que tapa el juego",
    "girar": "girar la cámara porque no se ve a dónde ir",
    "esperar": "el personaje va cayendo o está muerto; esperar a reaparecer",
}
SCHEMA = {
    "type": "object",
    "properties": {
        "veo": {"type": "string"},
        "accion": {"type": "string", "enum": list(ACTIONS)},
        "x": {"type": "integer"},
        "y": {"type": "integer"},
        "compra": {"type": "boolean"},
    },
    "required": ["veo", "accion", "x", "y", "compra"],
}
CHECK = {"type": "object", "properties": {"textos": {"type": "string"}, "compra": {"type": "boolean"}}, "required": ["textos", "compra"]}
PROMPT = """Juegas Roblox viendo la pantalla. Lo que pidió el usuario: {goal}
Si no dijo cómo: en un obby avanza a la siguiente meta sin caerte; en un tycoon camina a botones del suelo que puedas pagar con dinero del juego; en un simulador junta y mejora.
Lo último que hiciste: {history}{stuck}
Nunca uses nada con precio en Robux (R$), ni el chat, ni invites o intercambies.
Elige UNA acción:
{actions}
Responde JSON: veo (máximo 12 palabras), accion, x,y del punto del suelo, bloque o botón al que apuntas en ESTA imagen, de 0 a 1000 (x: izquierda a derecha, y: arriba a abajo), y compra: true si hay abierta una ventana para comprar con Robux."""
CHECK_PROMPT = "Recorte de una pantalla de Roblox. El círculo rojo marca dónde se va a dar clic. Lee los textos y precios. R$ o el ícono hexagonal de Robux es dinero real; $ solo es dinero del juego. Responde JSON: textos (lo que lees cerca del círculo) y compra: true si lo marcado o su letrero cuesta Robux, confirma una compra, abre una tienda, intercambia o regala. Si dudas, true."
PLAY = re.compile(r"^(?:(?:oye|sapo|sapito|porfa|ahora|ya) )*(?:ponte a jugar|empieza a jugar|sigue jugando|juega|juegale|juegame)\b.*\broblox\b")
STOP = re.compile(r"\b(?:deja|para|ya no|detente|termina|sal)\b.*\b(?:jugar|jugando|juegues|roblox)\b|\b(?:suelta|dame) (?:el )?(?:control|mouse|teclado)\b")
MINUTES = re.compile(r"\b(\d{1,2}) ?min")
ROBUX = re.compile(r"robux|r\$", re.I)
TICK = 0.05
GAP = 4.0
QUIET = 4.0
PATIENCE = 120.0
TURN = 120.0
HALF_VIEW = math.radians(51.2)


def wants(text: str) -> dict[str, Any] | None:
    plain = normalizar(text)
    if not PLAY.search(plain):
        return None
    m = MINUTES.search(plain)
    return {"goal": text.strip()[:200], **({"minutes": int(m.group(1))} if m else {})}


def stops(text: str) -> bool:
    return es_alto(text) or bool(STOP.search(normalizar(text)))


def turn(x: float) -> tuple[int, float]:
    angle = math.degrees(math.atan((x - 500) / 500 * math.tan(HALF_VIEW)))
    return (RIGHT if angle > 0 else LEFT), abs(angle) / TURN


def walk(y: float) -> float:
    return max(0.4, min(2.0, (1000 - y) / 1000 * 3))


def is_roblox(process: str, title: str) -> bool:
    low = process.lower()
    return "robloxplayer" in low or (low.startswith("windows10universal") and title.strip() == "Roblox")


def closeup(image: bytes, x: float, y: float) -> bytes:
    from PIL import Image, ImageDraw

    img = Image.open(io.BytesIO(image)).convert("RGB")
    cx, cy = x / 1000 * img.width, y / 1000 * img.height
    w, h = img.width * 0.16, img.height * 0.2
    left, top = max(0, int(cx - w)), max(0, int(cy - h))
    part = img.crop((left, top, min(img.width, int(cx + w) + 1), min(img.height, int(cy + h) + 1)))
    zoom = 900 / part.width
    part = part.resize((900, max(1, round(part.height * zoom))))
    px, py = (cx - left) * zoom, (cy - top) * zoom
    ImageDraw.Draw(part).ellipse((px - 16, py - 16, px + 16, py + 16), outline=(255, 0, 0), width=5)
    buf = io.BytesIO()
    part.save(buf, "JPEG", quality=85)
    return buf.getvalue()


class Touched(Exception):
    pass


class Ended(Exception):
    pass


class GameHands:
    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self.ctypes, self.wt = ctypes, wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.GetAsyncKeyState.restype = ctypes.c_short
        self.user32.GetForegroundWindow.restype = wintypes.HWND
        for fn, args in (("GetClientRect", (wintypes.HWND, ctypes.POINTER(wintypes.RECT))), ("ClientToScreen", (wintypes.HWND, ctypes.POINTER(wintypes.POINT))), ("IsWindow", (wintypes.HWND,))):
            getattr(self.user32, fn).argtypes = args
        self.down: set[int] = set()
        self.freed: dict[int, float] = {}
        self.old: set[int] = set()
        self.at = (0, 0)

    def alive(self, hwnd: int) -> bool:
        return bool(self.user32.IsWindow(hwnd))

    def foreground(self) -> int:
        return int(self.user32.GetForegroundWindow() or 0)

    def cursor(self) -> tuple[int, int]:
        p = self.wt.POINT()
        self.user32.GetCursorPos(self.ctypes.byref(p))
        return p.x, p.y

    def pressed(self) -> set[int]:
        return {vk for vk in range(1, 255) if self.user32.GetAsyncKeyState(vk) < 0}

    def rest(self) -> None:
        self.at, self.old = self.cursor(), self.pressed()

    def touched(self) -> str:
        now, keys = time.monotonic(), self.pressed()
        self.old &= keys
        mine = self.down | {vk for vk, t in self.freed.items() if now - t < 0.25}
        if F8 in keys:
            return "fin"
        x, y = self.cursor()
        if keys - mine - self.old or abs(x - self.at[0]) + abs(y - self.at[1]) > 12:
            return "mano"
        return ""

    def key(self, vk: int, down: bool) -> None:
        flags = (0 if down else 2) | (1 if vk in (LEFT, RIGHT) else 0)
        if down:
            self.down.add(vk)
        self.user32.keybd_event(vk, self.user32.MapVirtualKeyW(vk, 0), flags, 0)
        if not down:
            self.down.discard(vk)
            self.freed[vk] = time.monotonic()

    def release(self) -> None:
        for vk in list(self.down):
            self.key(vk, False)

    def click(self, x: int, y: int, hold: float = 0.08) -> None:
        self.user32.SetCursorPos(x, y)
        time.sleep(0.06)
        self.user32.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(hold)
        self.user32.mouse_event(0x0004, 0, 0, 0, 0)
        self.freed[1] = time.monotonic()
        self.at = (x, y)

    def shot(self, hwnd: int) -> Shot:
        from PIL import ImageGrab

        r, p = self.wt.RECT(), self.wt.POINT(0, 0)
        self.user32.GetClientRect(hwnd, self.ctypes.byref(r))
        self.user32.ClientToScreen(hwnd, self.ctypes.byref(p))
        img = ImageGrab.grab(bbox=(p.x, p.y, p.x + r.right, p.y + r.bottom), all_screens=True).convert("RGB")
        img.thumbnail((1280, 1280))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
        return Shot(buf.getvalue(), p.x, p.y, r.right, r.bottom)


Glance = Callable[[bytes, str, dict[str, Any]], Awaitable[dict[str, Any] | None]]
Notice = Callable[[str, str, bool], Awaitable[None]]


class Player:
    def __init__(self, glance: Glance, notice: Notice, focus: Callable[[int], Any], hands: Any = None, sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep, clock: Callable[[], float] = time.monotonic):
        self.glance, self.notice, self.focus = glance, notice, focus
        self.hands, self.sleep, self.clock = hands, sleep, clock
        self.task: asyncio.Task | None = None
        self.hwnd = 0
        self.until = 0.0
        self.history: list[str] = []
        self.still = 0
        self.asked = -GAP

    @property
    def playing(self) -> bool:
        return self.task is not None and not self.task.done()

    def start(self, hwnd: int, goal: str, minutes: int) -> None:
        if self.hands is None:
            self.hands = GameHands()
        self.hwnd, self.until = hwnd, self.clock() + minutes * 60
        self.history, self.still, self.asked = [], 0, -GAP
        self.task = asyncio.create_task(self.run(goal))

    def stop(self) -> bool:
        if not self.playing:
            return False
        self.hands.release()
        self.task.cancel()
        return True

    async def run(self, goal: str) -> None:
        why = "Dejé de jugar Roblox."
        try:
            await asyncio.to_thread(self.focus, self.hwnd)
            await self.sleep(0.5)
            self.hands.rest()
            await self.notice("Estoy jugando", "toca algo y suelto; F8 termina", False)
            while True:
                try:
                    await self.turn_once(goal)
                except Touched:
                    self.hands.release()
                    await self.pause()
        except Ended as e:
            why = str(e)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            log.warning("el juego falló: %r", e)
            why = "Algo falló y solté el control de Roblox."
        finally:
            self.hands.release()
            await self.notice("Solté el control", why, True)

    def guard(self) -> None:
        if not self.hands.alive(self.hwnd):
            raise Ended("Se cerró Roblox.")
        if self.clock() >= self.until:
            raise Ended("Se acabó el tiempo de juego.")
        touch = self.hands.touched()
        if touch == "fin":
            raise Ended("Listo, tú tienes el control.")
        if touch or self.hands.foreground() != self.hwnd:
            raise Touched

    async def pause(self) -> None:
        await self.notice("En pausa", f"sigo cuando lleves {QUIET:.0f} s sin tocar nada", False)
        began = calm = self.clock()
        self.hands.rest()
        while self.clock() - calm < QUIET:
            await self.sleep(TICK * 2)
            try:
                self.guard()
                busy = bool(self.hands.pressed())
            except Touched:
                busy = True
            if busy:
                calm = self.clock()
                self.hands.rest()
            if self.clock() - began > PATIENCE:
                raise Ended("Tomaste el control, así que dejé de jugar.")
        await self.notice("Sigo jugando", "toca algo y suelto; F8 termina", False)

    async def wait(self, seconds: float) -> None:
        end = self.clock() + seconds
        while self.clock() < end:
            self.guard()
            await self.sleep(min(TICK, max(0.001, end - self.clock())))
        self.guard()

    async def hold(self, seconds: float, *keys: int) -> None:
        self.guard()
        try:
            for vk in keys:
                self.hands.key(vk, True)
            await self.wait(seconds)
        finally:
            self.hands.release()

    async def ask(self, image: bytes, prompt: str, schema: dict[str, Any]) -> dict[str, Any] | None:
        task = asyncio.ensure_future(self.glance(image, prompt, schema))
        try:
            while not task.done():
                self.guard()
                await self.sleep(TICK)
            return task.result()
        finally:
            task.cancel()

    def prompt(self, goal: str) -> str:
        stuck = "\nOJO: llevas pasos sin moverte; prueba otro camino." if self.still >= 2 else ""
        return PROMPT.format(goal=goal, history="; ".join(self.history[-5:]) or "nada", stuck=stuck, actions="\n".join(f"- {k}: {v}" for k, v in ACTIONS.items()))

    async def turn_once(self, goal: str) -> None:
        await self.wait(max(0.0, self.asked + GAP - self.clock()))
        for tries in range(4):
            self.asked = self.clock()
            shot = await asyncio.to_thread(self.hands.shot, self.hwnd)
            step = await self.ask(shot.image, self.prompt(goal), SCHEMA)
            if step is not None and step.get("accion") in ACTIONS:
                break
            if tries == 3:
                raise Ended("Gemini no contesta o se acabó el cupo, así que paré.")
            await self.wait(GAP * (tries + 1))
        await self.do(shot, step)
        after = await asyncio.to_thread(self.hands.shot, self.hwnd)
        a, b = thumb(shot.image), thumb(after.image)
        moved = a is None or b is None or not same(a, b)
        self.still = 0 if moved else self.still + 1
        self.history.append(f"{step['accion']} ({str(step.get('veo') or '')[:60]})" + ("" if moved else " y no cambió nada"))
        if self.still >= 3:
            self.still = 0
            await self.hold(0.7, LEFT)
            await self.hold(0.8, W, SPACE)

    async def do(self, shot: Shot, step: dict[str, Any]) -> None:
        action = step["accion"]
        try:
            x, y = (max(0.0, min(1000.0, float(step.get(k)))) for k in ("x", "y"))
        except (TypeError, ValueError):
            x, y = 500.0, 500.0
        log.info("juego: %s en %d,%d", action, x, y)
        if step.get("compra") is not False and action != "cerrar_menu":
            self.history.append("había una compra abierta; ciérrala con cerrar_menu")
            return
        if action in ("avanzar", "saltar"):
            key, secs = turn(x)
            if secs > 0.03:
                await self.hold(secs, key)
            if action == "avanzar":
                await self.hold(walk(y), W)
            else:
                await self.hold(0.8, W, SPACE)
        elif action == "girar":
            await self.hold(0.5, LEFT if x < 500 else RIGHT)
        elif action == "esperar":
            await self.wait(2.0)
        else:
            await self.press(shot, action, x, y, str(step.get("veo") or ""))

    async def press(self, shot: Shot, action: str, x: float, y: float, seen: str) -> None:
        if action != "cerrar_menu" and (DANGER.search(seen) or ROBUX.search(seen)):
            self.history.append("ese botón parecía de compra; no lo uses")
            return
        verdict = await self.ask(await asyncio.to_thread(closeup, shot.image, x, y), CHECK_PROMPT, CHECK)
        if verdict is None or verdict.get("compra") is not False or ROBUX.search(str(verdict.get("textos") or "")):
            self.history.append(f"el botón en {round(x)},{round(y)} podía comprar; no lo toqué")
            return
        self.guard()
        px, py = to_screen(shot, (y, x))
        await asyncio.to_thread(self.hands.click, px, py, 0.9 if action == "usar" else 0.08)
