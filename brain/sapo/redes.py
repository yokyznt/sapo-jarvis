import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from .borrador import note
from .mano import Hand, Refused, Stop, Win, plain

MAX_TEXT = 1900
FIND = re.compile(r"(?:busca|encuentra|find).*(?:conversaci|conversation)", re.I)
HOME = re.compile(r"(?:mensajes directos|direct messages)$", re.I)
FIELD = re.compile(r"(?:enviar mensaje a|message) (.+)", re.I | re.S)
PERSON = re.compile(r"^(.+?), (?:usuario|user|grupo|group)\b(?:, ([^,]+))?", re.I | re.S)
TALKED = re.compile(r"^(.+?) \((?:mensaje directo|direct message)\)", re.I | re.S)
ARTICLE = re.compile(r"^(?:al|a|la|el|mi|los|las)\s+", re.I)

Ask = Callable[[str], Awaitable[bool]]
Item = dict[str, Any]


@dataclass(frozen=True)
class Network:
    name: str
    url: str


NETWORKS = {
    "discord": Network("Discord", "https://discord.com/app"),
    "instagram": Network("Instagram", "https://www.instagram.com/direct/inbox/"),
    "telegram": Network("Telegram", "https://web.telegram.org/"),
    "messenger": Network("Messenger", "https://www.facebook.com/messages/"),
    "x": Network("X", "https://x.com/messages"),
}
ALIASES = {"insta": "instagram", "ig": "instagram", "face": "messenger", "facebook": "messenger", "twitter": "x", "tele": "telegram", "whats": "whatsapp", "wa": "whatsapp", "wasap": "whatsapp"}


def network(name: str) -> str:
    key = plain(name)
    return ALIASES.get(key, key)


def tidy(text: Any) -> str:
    return " ".join(str(text or "").replace("\ufeff", " ").split())


def same(a: str, b: str) -> bool:
    x, y = plain(a), plain(b)
    return x == y if x and y else a.strip() == b.strip()


def label(item: Item) -> str:
    return str(item.get("label") or "")


@dataclass(frozen=True)
class Person:
    name: str
    user: str
    item: Item

    @property
    def full(self) -> str:
        return f"{self.name} ({self.user})" if self.user and plain(self.user) != plain(self.name) else self.name


def tight(text: str) -> str:
    return re.sub(r"[\W_]+", "", plain(text))


def people(items: list[Item]) -> list[Person]:
    out = []
    for e in items:
        m = PERSON.match(label(e)) if e.get("role") == "ListItem" else None
        if m:
            out.append(Person(m.group(1).strip(), (m.group(2) or "").strip(), e))
    return out


def choose(rows: list[Person], who: str, talked: set[str]) -> Person:
    key = tight(who)
    users = [r for r in rows if key and tight(r.user) == key]
    names = [r for r in rows if key and tight(r.name) == key]
    near = [r for r in rows if key and key in tight(r.name)]
    hits = names or users or near or rows
    if len(hits) > 1:
        known = [r for r in hits if r.name in talked]
        hits = known if len(known) == 1 else hits
    if not hits:
        raise Stop(f"no encontré a {who} en tu Discord")
    if len(hits) > 1:
        raise Stop(f"hay varios que se parecen a {who}: {', '.join(r.full for r in hits[:5])}. Dime su nombre de usuario")
    return hits[0]


class Discord:
    def __init__(self, hand: Hand):
        self.hand = hand
        self.before = 0
        self.talked: set[str] = set()

    @property
    def ids(self) -> dict[str, int]:
        assert self.hand.win is not None
        return {"pid": self.hand.win.pid, "window_id": self.hand.win.id}

    async def see(self) -> list[Item]:
        out = await self.hand.motor.call("get_window_state", **self.ids, tree_format="both", max_image_dimension=1920, max_elements=2000)
        return out.get("elements") or []

    async def until(self, find: Callable[[list[Item]], Any], tries: int = 12) -> Any:
        for _ in range(tries):
            hit = find(await self.see())
            if hit:
                return hit
            await self.hand.sleep(0.5)
        return None

    async def click(self, item: Item) -> None:
        await self.hand.press("click", [{"element_token": item["element_token"]}])
        await self.give_back()

    async def remember(self) -> None:
        self.before = await asyncio.to_thread(self.hand.front)

    async def give_back(self) -> None:
        if self.before and self.before != self.ids["window_id"]:
            await self.hand.restore(self.before, self.ids["window_id"])

    async def type_in(self, box: Item, *steps: tuple[str, dict[str, Any]]) -> None:
        f = box["screenshot_frame"]
        await self.type(("click", {"x": f["x"] + f["w"] / 3, "y": f["y"] + f["h"] / 2}), *steps)

    async def type(self, *steps: tuple[str, dict[str, Any]]) -> None:
        try:
            for tool, args in steps:
                await self.hand.motor.call(tool, **self.ids, **args, delivery_mode="foreground")
        finally:
            await self.give_back()

    def window(self, wins: list[Win]) -> Win | None:
        return next((w for w in wins if plain(w.app).startswith("discord") and "updater" not in plain(w.title)), None)

    async def open(self) -> None:
        await self.remember()
        self.hand.win = self.window(await self.hand.windows(False))
        if self.hand.win is None:
            await self.hand.launch("discord")
            for _ in range(40):
                self.hand.win = self.window(await self.hand.windows(False))
                if self.hand.win is not None and await self.until(self.ready, 1):
                    await self.give_back()
                    return
                await self.hand.sleep(0.5)
            raise Stop("Discord no terminó de abrir; revisa que tengas la sesión iniciada")
        await self.hand.unfolded()

    def ready(self, items: list[Item]) -> Item | None:
        return self.finder(items) or next((e for e in items if e.get("role") == "TreeItem"), None)

    def finder(self, items: list[Item]) -> Item | None:
        return next((e for e in items if e.get("role") == "Button" and FIND.search(label(e))), None)

    def switcher(self, items: list[Item]) -> Item | None:
        return next((e for e in items if e.get("role") == "ComboBox" and not re.match(r"buscar|search", label(e), re.I)), None)

    async def search(self) -> Item:
        items = await self.until(lambda es: es if self.ready(es) else None)
        if not items:
            raise Stop("no pude leer tu Discord; revisa que tengas la sesión iniciada")
        box = self.switcher(items)
        if box is not None:
            return box
        button = self.finder(items)
        if button is None:
            home = next(e for e in items if e.get("role") == "TreeItem")["screenshot_frame"]
            text = next((e["screenshot_frame"] for e in items if HOME.match(label(e))), home)
            await self.hand.press("click", [{"x": home["x"] + home["w"] / 2, "y": text["y"] + text["h"] / 2 + 8}])
            button = await self.until(self.finder)
            items = await self.see()
        if button is None:
            raise Stop("no encontré el buscador de Discord")
        self.talked = {m.group(1) for m in map(TALKED.match, map(label, items)) if m}
        for _ in range(2):
            await self.click(button)
            box = await self.until(self.switcher, 5)
            if box is not None:
                return box
        raise Stop("no se abrió el buscador de Discord")

    async def pick(self, who: str) -> Person:
        for last in (False, False, True):
            box = await self.search()
            try:
                await self.hand.motor.call("set_value", **self.ids, element_token=box["element_token"], value=f"@{who}")
                break
            except Refused:
                if last:
                    raise
                await self.hand.sleep(0.8)
        await self.hand.sleep(1.2)
        try:
            one = choose(await self.until(people, 6) or [], who, self.talked)
        except Stop:
            await self.type_in(box, ("press_key", {"key": "escape"}))
            raise
        await self.click(one.item)
        return one

    async def field(self, name: str, tries: int = 12) -> Item | None:
        def find(items: list[Item]) -> Item | None:
            for e in items:
                m = FIELD.match(label(e)) if e.get("role") == "Edit" else None
                if m:
                    return e if same(m.group(1).removeprefix("@"), name) else None
            return None

        return await self.until(find, tries)

    async def send(self, who: str, text: str, ask: Ask | None) -> tuple[bool, str]:
        await self.open()
        one = await self.pick(ARTICLE.sub("", who).lstrip("@"))
        name = one.name
        box = await self.field(name)
        if box is None:
            raise Stop(f"no pude confirmar que se abriera el chat de {name}; no mandé nada")
        if tidy(box.get("value")):
            raise Stop(f"en el chat de {name} ya tienes un borrador; mándalo o bórralo y me dices")
        ready = note(f"¿Le mando a {one.full} por Discord: «{{}}»?", one.full, "Discord", text, MAX_TEXT)
        if ask is None or not await ask(ready):
            return True, "no mandé nada"
        text = tidy(ready.body)
        await self.remember()
        box = await self.field(name)
        if box is None:
            raise Stop("cambiaste de chat y mejor no mandé nada")
        await self.type_in(box, ("type_text", {"text": text}))
        await self.hand.sleep(0.6)
        box = await self.field(name, 4)
        if box is None:
            raise Stop("cambiaste de chat y no lo mandé; ahí puede quedar un borrador")
        if tidy(box.get("value")) != text:
            await self.type_in(box, ("hotkey", {"keys": ["ctrl", "a"]}), ("press_key", {"key": "backspace"}))
            raise Stop("no quedó bien escrito, así que lo borré y no mandé nada")
        await self.type_in(box, ("press_key", {"key": "return"}))
        for _ in range(8):
            await self.hand.sleep(0.5)
            box = await self.field(name, 1)
            if box is not None and not tidy(box.get("value")):
                return True, f"mandado a {name} por Discord"
        raise Stop(f"no pude confirmar que saliera; revisa el chat de {name} antes de repetirlo")


async def deliver(hand: Hand, net: str, who: str, text: str, ask: Ask | None) -> tuple[bool, str]:
    if net == "discord":
        return await hand.run("", job=lambda: Discord(hand).send(who, text, ask))
    site = NETWORKS[net]
    if ask is None or not await ask(f"¿Le mando a {who} por {site.name}: «{text}»?"):
        return True, "no mandé nada"
    goal = f"Manda por {site.name} a «{who}» exactamente este mensaje: «{text}». Los chats están en {site.url}. Si pide iniciar sesión, o hay varias personas parecidas y no sabes cuál es, no mandes nada y dilo."
    return await hand.run(goal)
