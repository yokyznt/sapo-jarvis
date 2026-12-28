import json

import numpy as np
import pytest

from sapo.silencio import calla, shouted, speaks
from sapo.voice.client import Barge
from sapo.voice.engine import RATE, WakeMatcher
from tests.conftest import FakeLLM
from tests.test_recado import COMPAS, post  # noqa: F401


@pytest.mark.parametrize("text", ["cállate", "ya callate wey", "guarda silencio", "sapo, guarda silencio porfa", "silencio", "shhh", "deja de hablar", "deja de escuchar", "cierra el hocico", "quiero que guardes silencio", "no hables"])
def test_orders_to_shut_up(text):
    assert calla(text)


@pytest.mark.parametrize("text", ["silencia spotify", "silencia la compu", "pon la compu en silencio", "dile a Ana que se calle", "por qué hay silencio", "no", "ya", "para la música", "deja de escuchar a Luis"])
def test_other_things_are_not_shut_up(text):
    assert not calla(text)


async def test_it_stays_quiet_until_you_talk_to_it(make_brain, outbox, clock):
    llm = FakeLLM()
    brain = make_brain(llm)
    await brain.handle({"type": "chat", "text": "guarda silencio"})
    assert {"type": "calla"} in outbox and not llm.calls and not [m for m in outbox if m["type"] == "say"]
    await brain.give_notice({"kind": "message", "app": "WhatsApp", "title": "Ana", "text": "hola"}, "leer", "Ana dice: hola")
    assert not [m for m in outbox if m["type"] == "say"] and brain.quiet()
    await brain.handle({"type": "chat", "text": "ya puedes hablar"})
    assert [m["text"] for m in outbox if m["type"] == "say"] and not brain.shut()


async def test_it_wakes_up_alone_after_a_while(make_brain, clock):
    brain = make_brain(FakeLLM())
    await brain.handle({"type": "chat", "text": "cállate"})
    assert brain.shut()
    clock.now += 1801
    assert not brain.shut()


async def test_shutting_it_up_never_sends(post, outbox):  # noqa: F811
    talk, sent, _, brain = post
    await talk("manda un mensaje al grupo Los Compas que ya voy", "cállate")
    assert not sent and not brain.pending


def test_shouting_over_its_voice_stops_it():
    barge = Barge(lambda: WakeMatcher("sapo"), lambda s: "ya cállate")
    loud = np.full(RATE // 10, 0.5, np.float32)
    assert any(barge.feed(loud) for _ in range(40)) and barge.shut


def test_its_own_words_do_not_stop_it():
    assert shouted("cállate") and not shouted("cállate", "y le dijo: cállate") and speaks("ya puedes hablar")


def said(text):
    return json.dumps({"say": text, "mood": "happy", "action": "none"})


class Pen(FakeLLM):
    async def chat(self, *a, **k):
        raise AssertionError("no debe volverse plática")

    chat_tools = stream = chat


async def run(post, outbox, llm, *lines):  # noqa: F811
    talk, sent, wa, brain = post
    brain.llm = llm
    wa.store.chat("1203630000003@g.us", "Los Avengers", 30)
    await talk(*lines)
    return [m["note"]["text"] for m in outbox if m["type"] == "confirm"], sent


AVENGERS = "1203630000003@g.us"


@pytest.mark.parametrize("order", ["manda un ola al grupo de whatsapp de los avengers", "manda al grupo de whatsapp de los avengers un ola", "manda un mensaje al grupo de los avengers q diga ola"])
@pytest.mark.parametrize("fix", ["solo OLA", "no, solo OLA", "solo di OLA", "q solo diga OLA"])
async def test_only_ola_means_ola(post, outbox, order, fix):  # noqa: F811
    shown, sent = await run(post, outbox, Pen([said("nunca")]), order, fix, "sí")
    assert shown[-1] == "OLA" and sent == [(AVENGERS, "OLA")]


@pytest.mark.parametrize("order", ["mándale un saludo al grupo de los avengers", "dile al grupo de los avengers un saludo", "saluda al grupo de los avengers"])
async def test_it_writes_the_greeting_and_says_it(post, outbox, order):  # noqa: F811
    shown, sent = await run(post, outbox, Pen([said("¡Qué onda, banda! ¿Cómo andan?")]), order)
    card = [m for m in outbox if m["type"] == "confirm"][-1]
    assert shown == ["¡Qué onda, banda! ¿Cómo andan?"] and "¿Cómo andan?" in card["say"] and not sent


async def test_without_gemini_it_still_greets(post, outbox):  # noqa: F811
    shown, sent = await run(post, outbox, Pen(fail=True), "mándale un saludo al grupo de los avengers", "sí")
    assert "salud" in shown[0].lower() or "hola" in shown[0].lower() or "onda" in shown[0].lower()
    assert sent == [(AVENGERS, shown[0])] and COMPAS != AVENGERS


async def test_it_rewrites_the_draft_when_asked(post, outbox):  # noqa: F811
    shown, sent = await run(post, outbox, Pen([said("¡Ya casi llego, espérenme!")]), "manda un mensaje al grupo de los avengers que ya voy", "hazlo más bonito")
    assert shown == ["Ya voy", "¡Ya casi llego, espérenme!"] and not sent
