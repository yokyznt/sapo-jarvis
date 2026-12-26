import asyncio
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sapo import redes
from sapo.config import RedesConfig
from sapo.despacho import despachar
from sapo.mano import Hand
from sapo.tools import Toolbox, small_talk, wants_tools

WORDS = json.loads((Path(redes.__file__).parent / "prompts" / "es.json").read_text("utf-8"))["tool_words"]


class FakeDiscord:
    def __init__(self, people=("Juan",), draft="", garble=False, stuck=False, opens=None, talked=()):
        self.talked = talked
        self.people, self.value, self.garble, self.stuck, self.opens = people, draft, garble, stuck, opens
        self.chat, self.searching, self.alive = "Ana", False, False
        self.sent, self.calls = [], []

    async def start(self):
        self.alive = True

    async def close(self):
        self.alive = False

    def items(self):
        def one(n, role, label, **kw):
            return {"element_token": f"s:{n}", "role": role, "label": label, "screenshot_frame": {"x": 10, "y": 10 * n, "w": 30, "h": 10}, **kw}

        out = [one(1, "TreeItem", "Mensajes directos"), one(2, "Button", "Busca o inicia una conversación")]
        if self.searching:
            out += [one(3, "ComboBox", "Cambiador rápido"), *(one(10 + i, "ListItem", f"{p.split('/')[0]}, usuario, {p.split('/')[-1].lower()}") for i, p in enumerate(self.people))]
        else:
            out += [one(5 + i, "Hyperlink", f"{p} (mensaje directo), En línea") for i, p in enumerate(self.talked)]
        return [*out, one(4, "Edit", f"Enviar mensaje a @{self.chat}", value=self.value)]

    async def call(self, name, /, **a):
        self.calls.append((name, a))
        token = a.get("element_token")
        if name == "list_windows":
            return {"windows": [{"window_id": 9, "pid": 90, "app_name": "Discord.exe", "title": "Discord", "bounds": {}}]}
        if name == "get_window_state":
            return {"elements": self.items()}
        if name == "click" and token == "s:2":
            self.searching = True
        elif name == "click" and token:
            self.chat, self.searching = self.opens or self.people[int(token[2:]) - 10].split("/")[0], False
        elif name == "type_text":
            self.value = a["text"][:-1] if self.garble else a["text"]
        elif name == "press_key" and a["key"] == "backspace":
            self.value = ""
        elif name == "press_key" and a["key"] == "return" and not self.stuck:
            self.sent.append((self.chat, self.value))
            self.value = "\ufeff\n"
        return {}


def box(motor, answer=True, on=("discord",)):
    async def nap(seconds):
        await asyncio.sleep(0)

    async def drive(*a):
        raise AssertionError("Discord no debe pasar por el modelo")

    tools = Toolbox(MagicMock(), MagicMock(), MagicMock())
    tools.hand = Hand(motor, drive, sleep=nap, panic=lambda: False, front=lambda: 0)
    tools.networks = lambda: on
    asked = []

    async def ask(question):
        asked.append(question)
        return answer

    return tools, ask, asked


async def send(motor, to="juan", text="ya llegué", net="discord", game=False, **kw):
    tools, ask, asked = box(motor, **kw)
    return await tools.run("message_send", {"network": net, "to": to, "text": text}, game=game, ask=ask), asked


async def test_discord_sends_after_the_yes():
    motor = FakeDiscord()
    out, asked = await send(motor)
    assert out.ok and out.text == "ok: mandado a Juan por Discord"
    assert motor.sent == [("Juan", "Ya llegué")] and asked == ["¿Le mando a Juan por Discord: «Ya llegué»?"]


async def test_discord_types_the_changed_text_in_one_line():
    motor = FakeDiscord()
    tools, _, _ = box(motor)

    async def ask(ready):
        return ready.put("ya no voy\nperdón")

    out = await tools.run("message_send", {"network": "discord", "to": "juan", "text": "ya llegué"}, ask=ask)
    assert out.ok and motor.sent == [("Juan", "ya no voy perdón")]


async def test_without_a_yes_nothing_is_typed():
    motor = FakeDiscord()
    out, _ = await send(motor, answer=False)
    assert out.text == "ok: no mandé nada" and not motor.sent and not any(n == "type_text" for n, _ in motor.calls)


@pytest.mark.parametrize(("kw", "said"), [
    ({"people": ()}, "no encontré"),
    ({"people": ("Juan P", "Juan M")}, "varios"),
    ({"draft": "algo mío"}, "borrador"),
    ({"opens": "Pedro"}, "confirmar"),
    ({"garble": True}, "no quedó bien escrito"),
])
async def test_when_in_doubt_it_does_not_send(kw, said):
    motor = FakeDiscord(**kw)
    out, _ = await send(motor)
    assert not out.ok and said in out.text and not motor.sent
    assert motor.value == kw.get("draft", "")


@pytest.mark.parametrize(("to", "kw", "name"), [
    ("juan", {"people": ("Juan P", "Juan M"), "talked": ("Juan M",)}, "Juan M"),
    ("juan 23", {"people": ("Juan/juan_7", "Juan/juan_23")}, "Juan"),
])
async def test_it_tells_people_apart(to, kw, name):
    motor = FakeDiscord(**kw)
    out, asked = await send(motor, to)
    assert out.ok and motor.sent == [(name, "Ya llegué")]
    assert to != "juan 23" or "Juan (juan_23)" in asked[0]


async def test_the_users_window_comes_back():
    motor, back, now = FakeDiscord(), [], [5]
    tools, ask, _ = box(motor)
    tools.hand.front = lambda: now[0]

    def give(window):
        back.append(window)
        now[0] = window

    tools.hand.back = give
    call = motor.call

    async def steal(name, /, **a):
        if name in ("click", "type_text", "press_key"):
            now[0] = 9
        return await call(name, **a)

    motor.call = steal
    assert (await tools.run("message_send", {"network": "discord", "to": "juan", "text": "hola"}, ask=ask)).ok
    assert now[0] == 5 and set(back) == {5}


async def test_an_unconfirmed_send_is_not_called_sent():
    out, _ = await send(FakeDiscord(stuck=True))
    assert not out.ok and "no pude confirmar" in out.text


async def test_nothing_is_sent_while_playing():
    motor = FakeDiscord()
    out, _ = await send(motor, game=True)
    assert out.blocked and not motor.calls


async def test_a_network_that_is_off_opens_preferences():
    tools, ask, asked = box(FakeDiscord(), on=())
    shown = []

    async def show(msg):
        shown.append(msg)

    tools.show = show
    out = await tools.run("message_send", {"network": "instagram", "to": "ana", "text": "hola"}, ask=ask)
    assert not out.ok and shown == [{"type": "prefs", "tab": "redes"}] and not asked


async def test_whatsapp_without_a_session_opens_preferences():
    tools, ask, _ = box(FakeDiscord())
    shown = []

    async def show(msg):
        shown.append(msg)

    tools.show = show
    wa = MagicMock()
    wa.linked = False
    tools.attach_whatsapp(wa)
    out = await tools.run("whatsapp_send", {"to": "ana", "text": "hola"}, ask=ask)
    assert not out.ok and "Preferencias" in out.text and shown == [{"type": "prefs", "tab": "whatsapp"}]
    assert "whatsapp_send" in {t["function"]["name"] for t in tools.specs()}


NAMES = {"message_send", "whatsapp_send"}


@pytest.mark.parametrize(("said", "name", "args"), [
    ("mándale a juan por discord que ya llegué", "message_send", {"network": "discord", "to": "juan", "text": "ya llegué"}),
    ("manda msj por discord a juan que ya voy", "message_send", {"network": "discord", "to": "juan", "text": "ya voy"}),
    ("en discord mándale a juan que se conecte", "message_send", {"network": "discord", "to": "juan", "text": "se conecte"}),
    ("mándale un mensaje a juan por instagram que ya llegué", "message_send", {"network": "instagram", "to": "juan", "text": "ya llegué"}),
    ("mándale msj a ana q ya voy", "whatsapp_send", {"to": "ana", "text": "ya voy"}),
    ("mándale a juan que nos vemos en telegram", "whatsapp_send", {"to": "juan", "text": "nos vemos en telegram"}),
    ("manda un mensaje por discord", "message_send", {"network": "discord", "to": "", "text": ""}),
])
def test_ways_of_asking(said, name, args):
    call = despachar(said, NAMES)[0]["function"]
    assert call["name"] == name and call["arguments"] == args


@pytest.mark.parametrize("said", ["manda msj por discord", "puedes mandar un mensaje por whatsapp", "avísale a juan por discord"])
def test_messages_are_not_small_talk(said):
    assert wants_tools(said, WORDS) and not small_talk(said)


def test_only_discord_starts_on():
    assert RedesConfig.parse(None).on() == ("discord",)
    assert RedesConfig.parse({"discord": False, "x": True, "otra": True, "telegram": "si"}).on() == ("x",)
