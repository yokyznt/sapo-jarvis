import asyncio
import time
from datetime import datetime

import pytest

from sapo.avisos import message_line
from sapo.lectura import Order, Reading, apply, level, load, save, understand, wanted
from sapo.vault import load_json, save_json
from sapo.whatsapp import Chats, WhatsApp
from tests.test_notch import feed  # noqa: F401

ANA = "5210000000001@s.whatsapp.net"
NADIE = "5210000000002@s.whatsapp.net"
COMPAS = "1203630000001@g.us"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize("text,want", [
    ("léeme los mensajes q me manden", Order("on")),
    ("haz q me leas todos los mensajes q me lleguen", Order("todos")),
    ("haz q tmb me leas los mensajes q me manden", Order("on")),
    ("lee tmb los del grupo Los Compas", Order("si", ("Los Compas",))),
    ("leeme todos los mensajes que me lleguen", Order("todos")),
    ("ya no me leas los mensajes", Order("off")),
    ("no me leas mensajes de los grupos", Order("personas")),
    ("lee tambien los grupos", Order("todos")),
    ("no me leas los mensajes del grupo de los Avengers", Order("no", ("los Avengers",))),
    ("lee solo los mensajes de Ana y Luis Pérez", Order("solo", ("Ana", "Luis Pérez"))),
    ("léeme también los del grupo Los Compas", Order("si", ("Los Compas",))),
    ("cuando me escriba Ana léemelo", Order("si", ("Ana",))),
    ("solo dime quién me escribe", Order("quien")),
    ("qué mensajes me lees", Order("tell")),
    ("léeme los mensajes de Ana", None),
    ("léeme los mensajes nuevos", None),
    ("lee la pantalla", None),
    ("lee también el segundo párrafo", None),
    ("no me leas eso", None),
])
def test_what_to_read_is_said_out_loud(text, want):
    assert understand(text) == want


def item(title, group=False, chat="", app="WhatsApp", text="hola"):
    return {"app": app, "title": title, "text": text, "at": "2026-12-26T10:00:00", "group": group, "chat": chat}


def test_who_gets_read():
    ana, avengers = item("Ana López"), item("Luis en Los Avengers", True, "Los Avengers")
    assert wanted(ana, Reading()) and not wanted(avengers, Reading())
    assert wanted(avengers, Reading("todos")) and wanted(avengers, Reading(si=("los avengers",)))
    assert not wanted(ana, Reading("elegidos")) and wanted(ana, Reading("elegidos", ("Ana",)))
    assert not wanted(ana, Reading("todos", no=("ana lópez",)))
    assert not wanted(item("Mariana"), Reading("elegidos", ("Ana",)))
    assert not wanted(item("Luis (#general, Server)", app="Discord"), Reading())


def test_choices_are_kept_sealed(home):
    apply(Order("solo", ("Ana", "Los Compas")))
    assert load() == Reading("elegidos", ("Ana", "Los Compas")) and level() == "leer"
    assert b"Ana" not in (home / "lectura.json").read_bytes() and "Ana" not in (home / "config.json").read_text("utf-8")
    apply(Order("no", ("ana",)))
    assert load() == Reading("elegidos", ("Los Compas",), ("ana",))
    apply(Order("off"))
    assert level() == "notch" and load().si == ("Los Compas",)


def test_turning_it_on_keeps_the_other_settings(home):
    save_json(home / "config.json", {"pc": {"notch": "principal"}, "avisos": {"otras": "no", "mensajes": "notch"}})
    apply(Order("on"))
    assert load_json(home / "config.json") == {"pc": {"notch": "principal"}, "avisos": {"otras": "no", "mensajes": "leer"}}


@pytest.mark.parametrize("text,want", [
    ("ya llegué 😂😂", "Ana dice: ya llegué"),
    ("[foto] mira esto", "Ana mandó una foto y dice: mira esto"),
    ("[audio]", "Ana mandó un audio"),
    ("https://a.b/c", "Ana dice: un enlace"),
])
def test_how_it_sounds(text, want):
    assert want in message_line([item("Ana", text=text)], "leer")


def test_codes_are_never_read():
    assert "482913" not in message_line([item("Banco", text="Tu código es 482913")], "leer")


async def deliver(feed, *items):  # noqa: F811
    feed.mail(list(items))
    await feed.sorting


@pytest.fixture
def heard(feed, monkeypatch):  # noqa: F811
    monkeypatch.setattr("sapo.notch.MAIL_WAIT", 0)
    out = []

    async def speak(alert, level, line="", mood="happy", keep=False):
        out.append((alert, level, line))

    feed.speak = speak
    return out


async def test_only_the_chosen_ones_are_spoken(feed, heard, home):  # noqa: F811
    save_json(home / "config.json", {"avisos": {"mensajes": "leer"}})
    await deliver(feed, item("Ana", text="ya llegué"))
    await deliver(feed, item("Luis en Los Compas", True, "Los Compas", text="qué onda"))
    assert [(level, "ya llegué" in line) for _, level, line in heard] == [("leer", True), ("notch", False)]
    assert not {"group", "chat"} & set(heard[0][0])
    save(Reading(si=("Los Compas",)))
    await deliver(feed, item("Luis en Los Compas", True, "Los Compas", text="qué onda"))
    assert heard[-1][1] == "leer" and "qué onda" in heard[-1][2]


async def test_whatsapp_is_not_announced_twice(feed, heard, home):  # noqa: F811
    save_json(home / "config.json", {"avisos": {"mensajes": "leer"}})
    feed.whatsapp = lambda: True
    await feed.tell([item("Ana")])
    assert not heard
    feed.whatsapp = lambda: False
    await feed.tell([item("Ana")])
    assert len(heard) == 1


async def test_linked_whatsapp_brings_only_new_messages_from_others(home):
    wa = WhatsApp(home / "whatsapp")
    wa.path.mkdir()
    wa.store = Chats()
    wa.store.person(ANA, "Ana", True)
    wa.store.chat(COMPAS, "Los Compas", 10)
    got = []
    wa.on_mail = got.extend

    def msg(mid, chat, sender, text, mine=False, ago=0):
        return {"id": mid, "chat": chat, "alt": "", "sender": sender, "name": "", "mine": mine, "ts": int(time.time()) - ago, "text": text}

    await wa.on({"ev": "msgs", "live": True, "items": [msg("1", ANA, ANA, "hola"), msg("2", ANA, "", "yo", True), msg("3", COMPAS, ANA, "a todos"), msg("4", NADIE, NADIE, "soy nuevo"), msg("5", ANA, ANA, "viejo", ago=9000)]})
    await wa.on({"ev": "msgs", "live": False, "items": [msg("6", ANA, ANA, "historial")]})
    assert [(n["title"], n["text"], n["group"]) for n in got] == [("Ana", "hola", False), ("Ana en Los Compas", "a todos", True), ("Un número sin guardar", "soy nuevo", False)]
    assert datetime.fromisoformat(got[0]["at"])


async def test_the_brain_takes_the_order(make_brain, outbox):
    from tests.test_recado import Quiet

    brain = make_brain(Quiet())
    await brain.on_chat("léeme los mensajes q me manden")
    assert level() == "leer" and any(m["type"] == "say" and "leo" in m["text"] for m in outbox)
    await asyncio.sleep(0)
