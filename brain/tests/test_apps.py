import json

import pytest

from sapo.attention import Attention, Foreground
from sapo.config import AppRule, LiveConfig, parse_apps, static_config
from tests.conftest import FakeLLM

OBS = Foreground("obs64.exe", "OBS 30.0 - Perfil: Sin título")
EXCEL = Foreground(r"C:\Program Files\Office\EXCEL.EXE", "presupuesto-octubre.xlsx - Excel")
CODE = Foreground("Code.exe", "brain.py - Visual Studio Code")


def says(outbox):
    return [m["text"] for m in outbox if m["type"] == "say"]


def test_parse_apps_validates():
    raw = [
        {"proceso": "OBS64.exe", "accion": "callado"},
        {"proceso": "obs64.exe", "accion": "ocultar"},
        {"proceso": "excel.exe", "accion": "sin_comentarios"},
        {"proceso": "x.exe", "accion": "gritar"},
        {"proceso": "", "accion": "callado"},
        {"accion": "callado"},
        "texto",
    ]
    assert parse_apps(raw) == (AppRule("obs64.exe", "callado"), AppRule("excel.exe", "sin_comentarios"))
    assert parse_apps(None) == ()


def test_live_config_reads_apps(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"apps": [{"proceso": "obs64.exe", "accion": "callado"}]}), "utf-8")
    assert LiveConfig(path).apps == (AppRule("obs64.exe", "callado"),)


def build(make_brain, clock, *rules, llm=None):
    att = Attention(clock=clock)
    conf = static_config(chatty=True)
    conf.apps = tuple(rules)
    brain = make_brain(llm or FakeLLM(), attention=att, config=conf)
    return brain, att


def test_app_action_matches_name_stem_and_path(make_brain, clock):
    brain, att = build(make_brain, clock, AppRule("obs64.exe", "callado"), AppRule("excel", "sin_comentarios"))
    assert brain.app_action() is None
    att.observe(OBS)
    assert brain.app_action() == "callado"
    att.observe(EXCEL)
    assert brain.app_action() == "sin_comentarios"
    att.observe(CODE)
    assert brain.app_action() is None


async def test_callado_stays_silent_but_answers_orders(make_brain, outbox, clock):
    llm = FakeLLM()
    brain, att = build(make_brain, clock, AppRule("obs64.exe", "callado"), llm=llm)
    clock.now = 10_000
    att.observe(OBS)
    assert brain.quiet() is True
    assert brain.spontaneous_ok() is False
    assert await brain.tick() is False
    assert await brain.attend() is False
    await brain.on_event("ignored", 0.9)
    await brain.on_win("focus")
    for _ in range(3):
        await brain.on_heard("oye que onda con el proyecto de la escuela hoy")
    assert llm.calls == [] and says(outbox) == []
    await brain.handle({"type": "chat", "text": "hola"})
    assert len(says(outbox)) == 1
    att.observe(CODE)
    assert brain.quiet() is False
    assert await brain.tick() is True


async def test_callado_holds_hermes_until_you_leave(make_brain, outbox, clock):
    brain, att = build(make_brain, clock, AppRule("obs64.exe", "callado"))
    att.observe(OBS)
    brain.hermes_batch = [("sapo-jarvis", False)]
    await brain.hermes_flush()
    assert says(outbox) == [] and len(brain.hermes_pending) == 1
    await brain.sync_quiet()
    assert says(outbox) == []
    att.observe(CODE)
    await brain.sync_quiet()
    assert len(says(outbox)) == 1 and brain.hermes_pending == []


async def test_sin_comentarios_skips_attention_only(make_brain, outbox, clock):
    llm = FakeLLM()
    brain, att = build(make_brain, clock, AppRule("excel.exe", "sin_comentarios"), llm=llm)
    att.observe(CODE)
    clock.now += 3
    att.observe(EXCEL)
    clock.now += 125
    att.observe(EXCEL)
    assert brain.quiet() is False
    assert await brain.attend() is False
    assert llm.calls == []
    assert await brain.tick() is True
    brain.interacted()
    att.observe(CODE)
    clock.now += 3600
    att.observe(CODE)
    assert await brain.attend() is True


async def test_ocultar_changes_nothing_in_the_brain(make_brain, outbox, clock):
    brain, att = build(make_brain, clock, AppRule("obs64.exe", "ocultar"))
    att.observe(OBS)
    assert brain.app_action() == "ocultar"
    assert brain.quiet() is False
    assert brain.spontaneous_ok() is True
