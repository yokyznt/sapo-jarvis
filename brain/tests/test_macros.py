import dataclasses

import pytest

from sapo.config import LiveConfig, Macro, norm_phrase, parse_macros
from sapo.tools import Toolbox
from tests.conftest import FakeLLM
from tests.test_tools import NOW, FakePC, ToolLLM, answer, instant


def write(tmp_path, data):
    import json

    path = tmp_path / "config.json"
    path.write_text(json.dumps(data), "utf-8")
    return path


def test_norm_phrase_ignores_accents_case_and_punctuation():
    assert norm_phrase("  ¡Modo   Trabajo!  ") == "modo trabajo"
    assert norm_phrase("Pónme música") == norm_phrase("ponme musica")


def test_parse_macros_validates():
    raw = [
        {"frase": "modo trabajo", "pasos": ["abre spotify", " baja el volumen "]},
        {"frase": "Modo Trabajo", "pasos": ["otra cosa"]},
        {"frase": "ab", "pasos": ["x"]},
        {"frase": "a" * 61, "pasos": ["x"]},
        {"frase": "sin pasos", "pasos": []},
        {"frase": "demasiados", "pasos": ["p"] * 9},
        {"frase": "mala", "pasos": "abre spotify"},
        "texto",
        {"frase": "noche buena", "pasos": ["bloquea la compu", 4, ""]},
    ]
    got = parse_macros(raw)
    assert got == (Macro("modo trabajo", ("abre spotify", "baja el volumen")), Macro("noche buena", ("bloquea la compu",)))
    assert parse_macros("no") == ()
    many = [{"frase": f"macro número {i}", "pasos": ["x"]} for i in range(30)]
    assert len(parse_macros(many)) == 20


def test_live_config_reads_macros(tmp_path):
    path = write(tmp_path, {"macros": [{"frase": "buenas noches", "pasos": ["bloquea la compu"]}]})
    conf = LiveConfig(path)
    assert [m.phrase for m in conf.macros] == ["buenas noches"]
    write(tmp_path, {"macros": []})
    conf.stamp = None
    conf.poll()
    assert conf.macros == ()


@pytest.fixture
def box(tmp_path):
    return Toolbox(FakePC(tmp_path), now=lambda: NOW, sleep=instant)


def with_macros(brain, *macros):
    brain.config.macros = tuple(macros)
    return brain


async def test_macro_runs_steps_in_order_through_normal_path(make_brain, outbox, box, memory):
    llm = ToolLLM([answer("Uno."), answer("Dos.")])
    brain = with_macros(make_brain(llm, tools=box, router=True), Macro("modo noche", ("pon el volumen al 30", "silencia la compu")))
    await brain.handle({"type": "chat", "text": "¡Modo   noche!"})
    assert llm.tool_calls == []
    assert [c[0] for c in box.pc.calls] == ["set_volume", "set_mute"]
    users = [t for r, t in memory.recent_messages(10) if r == "user"]
    assert users == ["pon el volumen al 30", "silencia la compu"]
    assert [m["text"] for m in outbox if m["type"] == "say"] == ["Uno.", "Dos."]


async def test_macro_accepts_wake_prefix_and_ignores_other_text(make_brain, outbox, box, memory):
    llm = ToolLLM([answer("Listo."), answer("Hola.")])
    brain = with_macros(make_brain(llm, tools=box, router=True), Macro("modo noche", ("qué hora es",)))
    await brain.handle({"type": "chat", "text": "sapo modo noche"})
    assert [t for r, t in memory.recent_messages(10) if r == "user"] == ["qué hora es"]
    await brain.handle({"type": "chat", "text": "modo noche y algo más"})
    assert [t for r, t in memory.recent_messages(10) if r == "user"][-1] == "modo noche y algo más"


async def test_macro_steps_are_not_expanded_again(make_brain, outbox, box, memory):
    llm = ToolLLM([answer("Ok.")])
    a = Macro("macro a", ("macro b",))
    b = Macro("macro b", ("qué hora es",))
    brain = with_macros(make_brain(llm, tools=box, router=True), a, b)
    await brain.handle({"type": "chat", "text": "macro a"})
    assert [t for r, t in memory.recent_messages(10) if r == "user"] == ["macro b"]


async def test_no_macros_means_normal_chat(make_brain, outbox, memory):
    llm = FakeLLM()
    brain = make_brain(llm)
    await brain.handle({"type": "chat", "text": "modo noche"})
    assert len(llm.calls) == 1
