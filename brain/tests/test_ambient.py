import json

from sapo.ambient import Ambient, for_hermes, gist, laughing, toggle
from sapo.attention import MicWatch
from sapo.protocol import ProtocolError, decode

from tests.conftest import FakeLLM


def test_laughs_and_toggles_and_hermes_phrases():
    assert laughing("jajaja no mames")
    assert laughing("jsjsjs")
    assert laughing("XD")
    assert not laughing("ya voy a jugar fortnite")
    assert toggle("oye sapo deja de escucharme") is False
    assert toggle("ya no me escuches porfa") is False
    assert toggle("escúchame siempre") is True
    assert toggle("pon música") is None
    assert for_hermes("dile a Hermes que arregle el bug del login") == "Arregle el bug del login"
    assert for_hermes("escribe en el chat de Hermes: sigue con el sapo") == "Sigue con el sapo"
    assert for_hermes("pregúntale a hermes cómo va la tarea") == "Cómo va la tarea"
    assert for_hermes("dile a mi mamá que ya voy") is None


def test_gist_prefers_result_line_and_drops_markdown():
    text = "Para que te llegue el aviso corre algo.\n\nresult: el sapo ya ve **toda** tu biblioteca [PR](https://x.y)\n- uno"
    assert gist(text) == "el sapo ya ve toda tu biblioteca PR"
    assert gist("## Hecho\n\nYa quedó. Todo bien. Otra cosa larga") .startswith("Hecho Ya quedó.")


def test_ambient_writes_daily_file(tmp_path):
    from datetime import datetime
    amb = Ambient(tmp_path / "recuerdos", clock=lambda: 0.0)
    amb.note("hoy me compré unos tenis", datetime(2026, 11, 17, 15, 4))
    day = (tmp_path / "recuerdos" / "2026-11-17.md").read_text(encoding="utf-8")
    assert "- 15:04 hoy me compré unos tenis" in day and day.startswith("# Lo que te oí")
    assert amb.recent() == ["hoy me compré unos tenis"]


def test_protocol_accepts_heard_and_hermes():
    assert decode(json.dumps({"type": "heard", "text": "  hola   wey "})) == {"type": "heard", "text": "hola wey"}
    msg = decode(json.dumps({"type": "hermes_done", "text": "listo", "seconds": 40, "focused": True}))
    assert msg["seconds"] == 40.0 and msg["focused"] is True
    try:
        decode(json.dumps({"type": "heard", "text": " "}))
    except ProtocolError:
        pass
    else:
        raise AssertionError


def test_mic_watch_sees_running_call_apps_only():
    users = {"c:\\users\\yo\\appdata\\local\\discord\\app-1\\discord.exe", "c:\\viejo\\discord-0\\discord.exe", "c:\\voicemod\\voicemod.exe"}
    running = {"c:\\users\\yo\\appdata\\local\\discord\\app-1\\discord.exe", "c:\\voicemod\\voicemod.exe"}
    w = MicWatch(users=lambda: users, running=lambda: running, clock=lambda: 0.0)
    assert w.busy() and w.app == "discord"
    w2 = MicWatch(users=lambda: {"c:\\voicemod\\voicemod.exe", "c:\\viejo\\discord-0\\discord.exe"}, running=lambda: running, clock=lambda: 0.0)
    assert not w2.busy()


async def test_heard_is_saved_and_roasted_once(make_brain, outbox, memory, clock):
    llm = FakeLLM([json.dumps({"say": "¿Otra vez tacos? Ya eres medio taco, wey.", "mood": "sarcastic", "action": "none"})])
    brain = make_brain(llm)
    clock.now = 1000.0
    await brain.handle({"type": "heard", "text": "hoy vamos a comer tacos otra vez"})
    assert memory.heard_count() == 1
    said = [m for m in outbox if m["type"] == "say"]
    assert said and "taco" in said[0]["text"]
    assert "comer tacos" in llm.calls[0][-1]["content"]
    outbox.clear()
    await brain.handle({"type": "heard", "text": "y luego vamos al cine con mis amigos"})
    assert memory.heard_count() == 2 and not [m for m in outbox if m["type"] == "say"]


async def test_heard_personal_fact_is_kept(make_brain, memory, clock):
    brain = make_brain(FakeLLM())
    brain.ambient.last_roast = clock.now = 50.0
    await brain.handle({"type": "heard", "text": "me gusta mucho el rap argentino"})
    assert any("rap argentino" in f for f in memory.all_facts())


async def test_heard_stays_quiet_in_call_and_when_turned_off(make_brain, outbox, memory, clock):
    class Att:
        call = True
        fullscreen = False
        quiet = True

    brain = make_brain(FakeLLM(), attention=Att())
    clock.now = 1000.0
    await brain.handle({"type": "heard", "text": "no mames ya perdimos otra vez la partida"})
    assert memory.heard_count() == 1 and not [m for m in outbox if m["type"] in ("say", "croak")]
    brain.set_ambient(False)
    await brain.handle({"type": "heard", "text": "esto ya no se debería guardar nunca"})
    assert memory.heard_count() == 1


async def test_laugh_makes_it_laugh_back(make_brain, outbox, clock):
    brain = make_brain(FakeLLM())
    brain.ambient.last_roast = clock.now = 1000.0
    await brain.handle({"type": "heard", "text": "jajajaja"})
    assert {"type": "croak", "kind": "feliz"} in outbox


async def test_voice_toggle_turns_listening_off(make_brain, outbox, tmp_path):
    brain = make_brain(FakeLLM(), ambient_state=tmp_path / "oido_apagado")
    await brain.handle({"type": "chat", "text": "oye deja de escucharme"})
    assert not brain.listening_all() and (tmp_path / "oido_apagado").is_file()
    await brain.handle({"type": "chat", "text": "escúchame siempre"})
    assert brain.listening_all() and not (tmp_path / "oido_apagado").exists()


async def test_hermes_summary_is_spoken_urgent(make_brain, outbox, clock):
    llm = FakeLLM([json.dumps({"say": "ya lee toda tu biblioteca de Spotify y no tienes que hacer nada", "mood": "happy", "action": "none"})])
    brain = make_brain(llm)
    await brain.handle({"type": "hermes_done", "text": "result: biblioteca completa", "seconds": 120, "focused": False})
    said = [m for m in outbox if m["type"] == "say"]
    assert said and said[0]["urgent"] and said[0]["text"].startswith("Hermes terminó: ya lee toda")


async def test_hermes_short_turn_while_looking_is_skipped(make_brain, outbox):
    brain = make_brain(FakeLLM())
    await brain.handle({"type": "hermes_done", "text": "hola", "seconds": 4, "focused": True})
    assert not [m for m in outbox if m["type"] == "say"]


async def test_hermes_summary_waits_for_call_to_end(make_brain, outbox):
    class Att:
        call = True
        fullscreen = False
        quiet = True

    att = Att()
    brain = make_brain(FakeLLM(fail=True), attention=att)
    await brain.handle({"type": "hermes_done", "text": "result: quedó el PR", "seconds": 90, "focused": False})
    assert not [m for m in outbox if m["type"] == "say"]
    att.call = att.quiet = False
    await brain.sync_quiet()
    said = [m for m in outbox if m["type"] == "say"]
    assert said and "quedó el PR" in said[0]["text"]


async def test_tell_hermes_needs_the_plugin(make_brain, outbox, clock):
    brain = make_brain(FakeLLM())
    await brain.handle({"type": "chat", "text": "dile a hermes que siga con el sapo"})
    assert not [m for m in outbox if m["type"] == "hermes_write"]
    assert "No veo a Hermes" in [m for m in outbox if m["type"] == "say"][-1]["text"]
    outbox.clear()
    await brain.handle({"type": "hermes_status", "composer": True, "sent": None})
    await brain.handle({"type": "chat", "text": "dile a hermes que siga con el sapo"})
    assert {"type": "hermes_write", "text": "Siga con el sapo"} in outbox
