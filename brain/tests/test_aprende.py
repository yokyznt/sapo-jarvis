import asyncio
import sys

import pytest
from sapo.aprende import Learner

from tests.conftest import FakeLLM

RECORDER = """
import json, sys
print(json.dumps({"estado": "grabando", "juego": "1"}), flush=True)
sys.stdin.read()
print(json.dumps({"estado": "fin", "motivo": "f8", "minutos": 12.5}), flush=True)
"""
NO_GAME = 'import json\nprint(json.dumps({"estado": "fin", "motivo": "sin roblox", "minutos": 0}), flush=True)\n'


@pytest.fixture
def learner(tmp_path):
    def make(code):
        heard = []

        async def notice(title, text, aloud):
            heard.append((title, text, aloud))

        (tmp_path / "g.py").write_text(code, encoding="utf-8")
        one = Learner(notice, sys.executable, tmp_path / "g.py")
        one.heard = heard
        return one

    return make


async def test_records_until_told_to_stop(learner):
    one = learner(RECORDER)
    assert (await one.hears("Sapo, aprende cómo juego")).startswith("Va, te veo jugar")
    assert one.watching and await one.hears("mira cómo juego") == "Ya te estoy viendo jugar."
    assert await one.hears("ya deja de grabar") == "Va, ya no grabo."
    await asyncio.wait_for(one.task, 10)
    assert not one.watching and one.heard == [("Dejé de grabar", "12.5 minutos de partida guardados", False)]


async def test_asks_for_roblox_when_closed(learner):
    assert "Abre Roblox" in await learner(NO_GAME).hears("aprende cómo juego")


async def test_a_broken_recorder_is_said(learner):
    assert await learner("raise SystemExit(3)").hears("aprende cómo juego") == "No pude prender la grabadora."


@pytest.mark.parametrize("text", ["deja de grabar", "graba la partida", "ve a jugar roblox", "juega roblox", "mira cómo juega Messi", "¿cómo juego mejor?", "graba eso", "aprende mi nombre"])
async def test_other_orders_are_left_alone(learner, text):
    one = learner(NO_GAME)
    assert await one.hears(text) == "" and one.proc is None


async def test_the_brain_answers_and_skips_the_model(make_brain, learner, outbox):
    llm = FakeLLM([])
    brain = make_brain(llm)
    brain.learner = learner(NO_GAME)
    await brain.handle({"type": "chat", "text": "aprende cómo juego"})
    assert "Abre Roblox" in str(outbox)
