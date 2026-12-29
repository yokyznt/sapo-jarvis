import asyncio
import logging
import os
import sys
import time
import uuid
import webbrowser
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from . import bandeja, redes
from .bandeja import LABELS, PrivateError, Tray, TrayError
from .personality import Reply, clip
from .protocol import thinking
from .whatsapp import WhatsAppError

if TYPE_CHECKING:
    from .brain import Brain

log = logging.getLogger("sapo.soltados")
ASK_PATIENCE = 75.0
MADE = {"carpeta": "Listo, ya lo descomprimí.", "zip": "Listo, ya quedó comprimido."}


def app_link(net: str) -> str:
    if net == "discord" and sys.platform == "win32":
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, r"Software\\Classes\\discord\\shell\\open\\command"):
                    return "discord://-/channels/@me"
            except OSError:
                continue
    return redes.NETWORKS[net].url


def open_link(link: str) -> None:
    if link.startswith("https://"):
        webbrowser.open(link)
    else:
        os.startfile(link)


class Dropped:
    def __init__(self, brain: "Brain", clock: Callable[[], float] = time.monotonic, copy: Callable[..., None] = bandeja.copy_files, launch: Callable[[str], None] = open_link, reveal: Callable[..., None] = bandeja.reveal):
        self.brain = brain
        self.clock = clock
        self.copy = copy
        self.launch = launch
        self.reveal = reveal
        self.tray: Tray | None = None
        self.busy = False
        self.offered: dict[str, str] = {}

    @property
    def live(self) -> bool:
        return bandeja.fresh(self.tray, self.clock())

    def understand(self, text: str) -> tuple[str, str, str] | None:
        if self.tray is None or not self.live:
            return None
        return bandeja.order(text, self.tray)

    def chats(self) -> list[dict[str, str]]:
        wa = getattr(self.brain.tools, "whatsapp", None)
        store = getattr(wa, "store", None)
        if wa is None or not wa.linked or store is None:
            return []
        self.offered = {c["jid"]: c["name"] for c in store.recent(8)}
        return [{"id": jid, "name": name[:40]} for jid, name in self.offered.items()]

    async def show(self, state: str = "ready", note: str = "") -> None:
        if self.tray is not None:
            await self.brain.send({"type": "notch_file", **self.tray.card(), "state": state, "note": note[:120], "chats": self.chats()})

    async def close(self) -> None:
        self.tray = None
        await self.brain.send({"type": "notch_file", "id": "", "state": "closed"})

    async def open(self, paths: list[str]) -> Tray:
        if self.busy:
            raise TrayError("Espérame, todavía estoy con el otro archivo.")
        self.tray = await asyncio.to_thread(bandeja.take, paths, self.brain.config.brain.blacklist, uuid.uuid4().hex[:8], self.clock())
        await self.show()
        return self.tray

    async def handle(self, msg: dict[str, Any]) -> None:
        do = msg["do"]
        self.brain.interacted()
        if do == "open":
            self.brain.memory.add_event("file_drop", self.brain.boredom)
            await self.work("open", msg["paths"], "")
        elif self.tray is None or msg.get("id") != self.tray.id:
            await self.brain.send({"type": "notch_file", "id": "", "state": "closed"})
        elif do == "close":
            await self.close()
        else:
            await self.work(do, msg.get("to", ""), msg.get("net", ""))

    async def work(self, do: str, to: Any, net: str) -> None:
        try:
            if do == "open":
                await self.open(to)
                return
            if self.tray is None or not self.live:
                raise TrayError("Ya no tengo ese archivo; suéltamelo otra vez.")
            if do == "close":
                await self.close()
                await self.tell("Va, lo suelto.")
                return
            if do == "cant":
                able = ", ".join(self.tray.formats)
                if to in bandeja.FORMATS.get(self.tray.kind, ()) and self.tray.kind in ("pdf", *bandeja.OFFICE):
                    raise TrayError(f"Para pasarlo a {to} necesito Office activado en tu PC. Sin eso puedo a: {able}.")
                raise TrayError(f"Eso no lo sé pasar a {to}. Puedo a: {able}.")
            if do == "show":
                await asyncio.to_thread(self.reveal, self.tray.paths[0])
                return
            if self.busy:
                raise TrayError("Espérame, todavía estoy con el otro archivo.")
            self.busy = True
            try:
                await {"ask": self.ask, "convert": self.convert, "send": self.send, "share": self.share}[do](to, net)
            finally:
                self.busy = False
        except (TrayError, WhatsAppError) as e:
            said = str(e)[:1].upper() + str(e)[1:]
            if do == "open":
                self.tray = None
                await self.brain.send({"type": "notch_file", "id": "", "state": "closed"})
            else:
                await self.show("error", said)
            await self.tell(said, "sad")

    async def tell(self, text: str, mood: str = "happy") -> None:
        await self.brain.deliver(Reply(text, mood))

    async def convert(self, to: str, _net: str) -> None:
        tray = self.tray
        if to not in tray.formats:
            raise TrayError(f"Eso no lo sé pasar a {to}.")
        await self.show("busy", "Descomprimiendo" if to == "carpeta" else f"Convirtiendo a {to.upper()}")
        made = await asyncio.to_thread(bandeja.convert, tray.paths, to)
        self.tray = await asyncio.to_thread(bandeja.take, [str(p) for p in made], self.brain.config.brain.blacklist, uuid.uuid4().hex[:8], self.clock(), True)
        self.tray.private = self.tray.private or tray.private
        await self.show("done", "Quedó junto al original" if made[0].parent == tray.paths[0].parent else "Quedó en Descargas")
        await self.tell(MADE.get(to) or f"Listo, ya quedó en {to.upper()}.")

    async def ask(self, question: str, _net: str) -> None:
        brain, tray = self.brain, self.tray
        if tray.private:
            await self.refuse()
            return
        await self.show("busy", "Leyéndolo")
        await brain.send(thinking(True))
        reply = None
        try:
            reply = await asyncio.wait_for(self.answer(tray, question), ASK_PATIENCE)
        except PrivateError:
            tray.private = True
        except TrayError:
            raise
        except Exception as e:
            log.warning("no pude leer el archivo: %s", type(e).__name__)
        finally:
            await brain.send(thinking(False))
        if tray.private:
            await self.refuse()
            return
        if self.tray is tray:
            await self.show()
        if reply is None or not reply.say:
            await brain.canned_reply("file_unreadable")
            return
        await brain.deliver(reply)

    async def refuse(self) -> None:
        await self.show("error", "Es privado: no lo leo ni lo mando a la IA")
        await self.brain.canned_reply("file_refused")

    async def answer(self, tray: Tray, question: str) -> Reply | None:
        brain, strings = self.brain, self.brain.persona.strings
        if tray.text is None:
            texts = []
            for path in tray.paths[:8]:
                body = await asyncio.to_thread(bandeja.read_text, path)
                texts.append(f"# {path.name}\n{body}" if len(tray.paths) > 1 and body.strip() else body)
            tray.text = "\n\n".join(t for t in texts if t.strip())
        if not tray.text.strip():
            seen = [part for path in tray.paths[:4] for part in await asyncio.to_thread(bandeja.looks, path)][:6]
            if not seen:
                size = bandeja.size_text(tray.size)
                return Reply(f"Eso es un archivo {tray.paths[0].suffix or 'sin extensión'} de {size}; por dentro no lo sé leer, pero te lo puedo comprimir o mandar.", "neutral")
            watch = getattr(brain.llm, "watch", None)
            if watch is not None:
                said = await watch(seen, strings["file_watch"].replace("{pregunta}", question or strings["file_what"]))
                return Reply(clip(said, 700), "happy") if said else None
            tray.text = clip(await brain.llm.see(seen[0][1], strings["file_vision"]), 600)
            if not tray.text:
                return None
        whole = len(tray.paths) <= 8 and len(tray.text) < bandeja.MAX_CHARS and all(p.stat().st_size <= bandeja.MAX_READ for p in tray.paths if tray.kind == "text")
        body = await asyncio.to_thread(bandeja.excerpt, tray.text, question, whole)
        prompt = brain.persona.file_prompt(tray.name, LABELS[tray.kind], body, question)
        async with brain.lock:
            return await brain.think(brain.build(prompt))

    async def send(self, to: str, net: str) -> None:
        tray, net = self.tray, redes.network(net or "whatsapp")
        if net != "whatsapp":
            await self.share(to, net)
            return
        wa = getattr(self.brain.tools, "whatsapp", None)
        if wa is None or not wa.linked:
            await self.brain.tools.open_prefs("whatsapp")
            raise TrayError("WhatsApp no está vinculado. Te abrí Preferencias para conectarlo.")
        if any(p.is_dir() for p in tray.paths):
            raise TrayError("Las carpetas no se mandan así; primero comprímela.")
        if tray.size > bandeja.MAX_WHATSAPP * len(tray.paths) or any(p.stat().st_size > bandeja.MAX_WHATSAPP for p in tray.paths):
            raise TrayError("Pesa más de 200 MB; así no lo mando por WhatsApp.")
        jid, name = (to, self.offered[to]) if to in self.offered else wa.pick(to)
        what = f"«{tray.name}» ({bandeja.size_text(tray.size)})"
        wary = " Ojo, parece privado." if tray.private else ""
        thing = "los archivos" if len(tray.paths) > 1 else "el archivo"
        try:
            ok = await self.brain.ask(f"¿Le mando {what} a {name} por WhatsApp?{wary}", f"¿Se lo mando a {name}?{wary}")
        finally:
            await self.brain.send(thinking(False))
        if not ok:
            await self.show()
            await self.tell("Va, no mandé nada.")
            return
        await self.show("busy", f"Mandándolo a {name}")
        for path in tray.paths:
            await wa.send_file(jid, path)
        await self.show("done", f"Mandado a {name}")
        await self.tell(f"Listo, ya le mandé {thing} a {name}.")

    async def share(self, _to: str, net: str) -> None:
        net = redes.network(net)
        if net == "whatsapp":
            await self.show("chats")
            await self.tell("¿A quién se lo mando?")
            return
        site = redes.NETWORKS.get(net)
        if site is None:
            raise TrayError("Esa red no la conozco.")
        await asyncio.to_thread(self.copy, self.tray.paths)
        await asyncio.to_thread(self.launch, app_link(net))
        await self.show("done", f"Copiado: elige el chat en {site.name} y pega con Ctrl+V")
        await self.tell(f"Te abrí {site.name} y ya lo traes copiado. Elige el chat y pégalo con Control V.")
