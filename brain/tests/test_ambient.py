import pytest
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


def fast(brain):
    brain.hermes_gap = 0.05
    brain.hermes_window = 0.3
    return brain


async def settle(brain):
    if brain.hermes_task is not None:
        await brain.hermes_task


async def test_hermes_summary_is_spoken_urgent(make_brain, outbox, clock):
    brain = fast(make_brain(FakeLLM(fail=True)))
    await brain.handle({"type": "hermes_done", "text": "Listo en C:\\Users\\x\\Trabajos\\Proyectos\\sapo-jarvis\n\nresult: biblioteca completa", "seconds": 120, "focused": False})
    await settle(brain)
    said = [m for m in outbox if m["type"] == "say"]
    assert said and said[0]["urgent"] and said[0]["text"] == "Hermes terminó sapo-jarvis."


async def test_hermes_done_is_short(make_brain, outbox):
    long = "## Resumen\n" + "Cambié muchísimas cosas en el código y en la documentación del proyecto. " * 40 + "\nresult: el PR quedó listo en github.com/yokyznt/roadmap"
    brain = fast(make_brain(FakeLLM(fail=True)))
    await brain.handle({"type": "hermes_done", "text": long, "seconds": 300, "focused": False})
    await settle(brain)
    said = [m["text"] for m in outbox if m["type"] == "say"]
    assert len(said) == 1 and len(said[0].split()) <= 12 and "roadmap" in said[0]


async def test_hermes_done_uses_title_then_llm(make_brain, outbox):
    brain = fast(make_brain(FakeLLM([json.dumps({"say": "la página escolar", "mood": "happy", "action": "none"})])))
    await brain.handle({"type": "hermes_done", "text": "Ya quedó todo.", "seconds": 90, "focused": False, "title": "Portafolio nuevo"})
    await settle(brain)
    await brain.handle({"type": "hermes_done", "text": "Ya quedó todo.", "seconds": 90, "focused": False})
    await settle(brain)
    said = [m["text"] for m in outbox if m["type"] == "say"]
    assert said == ["Hermes terminó Portafolio nuevo.", "Hermes terminó la página escolar."]


async def test_hermes_done_reports_pending(make_brain, outbox):
    brain = fast(make_brain(FakeLLM(fail=True)))
    await brain.handle({"type": "hermes_done", "text": "Avance en Proyectos/uniship\nresult: falló el build, quedó pendiente", "seconds": 90, "focused": False})
    await settle(brain)
    said = [m["text"] for m in outbox if m["type"] == "say"]
    assert said == ["Hermes terminó uniship, pero quedó algo pendiente."]


async def test_hermes_done_batches(make_brain, outbox):
    brain = fast(make_brain(FakeLLM(fail=True)))
    await brain.handle({"type": "hermes_done", "text": "en Proyectos/sapo-jarvis listo", "seconds": 90, "focused": False})
    await brain.handle({"type": "hermes_done", "text": "en Proyectos/roadmap listo", "seconds": 90, "focused": False})
    await settle(brain)
    said = [m["text"] for m in outbox if m["type"] == "say"]
    assert said == ["Hermes terminó sapo-jarvis y roadmap."]


async def test_hermes_detail_on_request(make_brain, outbox):
    llm = FakeLLM([json.dumps({"say": "Arregló el oído y dejó el PR listo, solo falta que lo revises.", "mood": "happy", "action": "none"})])
    brain = fast(make_brain(llm))
    brain.llm = FakeLLM(fail=True)
    await brain.handle({"type": "hermes_done", "text": "en Proyectos/sapo-jarvis\nresult: oído arreglado, PR listo", "seconds": 90, "focused": False})
    await settle(brain)
    brain.llm = llm
    await brain.handle({"type": "chat", "text": "oye sapo qué hizo hermes"})
    said = [m["text"] for m in outbox if m["type"] in ("say", "say_end")] + [m.get("text", "") for m in outbox if m["type"] == "say_part"]
    assert any("revises" in t for t in said)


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
    brain = fast(make_brain(FakeLLM(fail=True), attention=att))
    await brain.handle({"type": "hermes_done", "text": "Proyectos/sapo-jarvis\nresult: quedó el PR", "seconds": 90, "focused": False})
    await settle(brain)
    assert not [m for m in outbox if m["type"] == "say"]
    att.call = att.quiet = False
    await brain.sync_quiet()
    said = [m for m in outbox if m["type"] == "say"]
    assert said and said[0]["text"] == "Hermes terminó sapo-jarvis."


async def test_tell_hermes_needs_the_plugin(make_brain, outbox, clock):
    brain = make_brain(FakeLLM())
    await brain.handle({"type": "chat", "text": "dile a hermes que siga con el sapo"})
    assert not [m for m in outbox if m["type"] == "hermes_write"]
    assert "No veo a Hermes" in [m for m in outbox if m["type"] == "say"][-1]["text"]
    outbox.clear()
    await brain.handle({"type": "hermes_status", "composer": True, "sent": None})
    await brain.handle({"type": "chat", "text": "dile a hermes que siga con el sapo"})
    assert {"type": "hermes_write", "text": "Siga con el sapo"} in outbox


ORDERS = [
    "abre spotify por favor",
    "apaga la compu ahorita mismo",
    "oye sapo pon música de los beatles",
    "oye sapa abre el navegador porfa",
    "hey zapo cierra todo lo que tengo abierto",
    "toma una captura de pantalla y guárdala",
    "sube el volumen al máximo ya mismo",
]


class SpyTools:
    def __init__(self):
        self.reads = []
        self.calls = []
        self.notify = None
        self.emit = None

    @property
    def tools(self):
        self.reads.append("tools")
        return {}

    def __getattr__(self, name):
        self.reads.append(name)

        async def run(*a, **k):
            self.calls.append(name)

        return run


def trap(brain, monkeypatch, seen):
    for name in ("route", "fast", "act", "attempt", "think_tools", "respond", "respond_stream", "respond_full", "quick_clip", "on_chat"):
        def boom(*a, _n=name, **k):
            seen.append(_n)
            raise AssertionError(_n)

        monkeypatch.setattr(brain, name, boom)
    import sapo.brain as mod

    for name in ("despachar", "wants_tools", "wants_clip"):
        monkeypatch.setattr(mod, name, lambda *a, _n=name, **k: seen.append(_n))


@pytest.mark.parametrize("router", [False, True])
async def test_ambient_never_acts_even_if_it_sounds_like_an_order(make_brain, outbox, memory, clock, monkeypatch, router):
    spy = SpyTools()
    brain = make_brain(FakeLLM(), router=router, tools=spy)
    seen = []
    trap(brain, monkeypatch, seen)
    spy.reads.clear()
    for i, text in enumerate(ORDERS):
        clock.now = 1000.0 * (i + 1)
        brain.ambient.last_roast = clock.now - 10_000
        await brain.on_heard(text)
        await brain.handle({"type": "heard", "text": text})
    assert seen == [] and spy.calls == [] and spy.reads == []
    assert memory.heard_count() == len(ORDERS) * 2
    assert not [m for m in outbox if m["type"] in ("confirm", "event", "tool")]


async def test_ambient_roast_path_never_touches_tools(make_brain, outbox, clock, monkeypatch):
    spy = SpyTools()
    llm = FakeLLM(['{"say": "abre spotify tú solito", "mood": "happy", "action": "none", "tool_calls": [{"function": {"name": "spotify.play"}}]}'])
    brain = make_brain(llm, router=True, tools=spy)
    seen = []
    trap(brain, monkeypatch, seen)
    spy.reads.clear()
    brain.ambient.last_roast = clock.now = 0.0
    clock.now = 10_000.0
    await brain.on_heard("oye sapo abre spotify y pon algo de rock")
    assert llm.calls and seen == [] and spy.calls == [] and spy.reads == []
