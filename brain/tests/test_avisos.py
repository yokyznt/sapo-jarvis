import json

import pytest

from sapo import avisos
from sapo.config import AvisosConfig, LiveConfig
from sapo.ia_usage import crossings
from sapo.notch import NotchFeed
from sapo.protocol import ProtocolError, decode

from tests.conftest import FakeLLM


def item(app="Discord", title="Ana", text="hola", at="1", **kw):
    return {"id": 1, "app": app, "title": title, "text": text, "at": at, **kw}


def test_messages_are_read_or_named():
    one = [item(text="mira https://x.com/abc ya")]
    assert avisos.message_line(one, "leer") == "Ana dice: mira un enlace ya."
    assert avisos.message_line(one, "quien") == "Te escribió Ana por Discord."
    assert avisos.message_line(one, "notch") == ""
    assert avisos.message_line([item(at="2", text="dos"), item(at="1", text="uno")], "leer") == "Ana dice: uno. dos."
    assert avisos.message_line([item(at=str(i)) for i in range(4)], "leer") == "Ana te mandó 4 mensajes por Discord."


def test_codes_are_never_read():
    line = avisos.message_line([item(title="Banco", text="Tu código es 482913")], "leer")
    assert "482913" not in line and "Banco" in line
    assert avisos.other_line(item(app="Steam", title="Código 99812"), False) == "Aviso de Steam."


def test_config_ignores_bad_values():
    c = AvisosConfig.parse({"hermes": "gritar", "mensajes": "leer", "ia_limite": 5, "segundos": 9, "silencio": [" Steam ", 3]})
    assert (c.hermes, c.mensajes, c.ia_limite, c.segundos, c.silencio) == ("voz", "leer", 80, 9, ("steam",))


def feed_with(tmp_path, conf):
    (tmp_path / "config.json").write_text(json.dumps({"avisos": conf}), "utf-8")
    got = []

    async def send(msg):
        got.append(msg)

    async def speak(alert, level, line="", mood="happy", keep=False):
        got.append((alert["kind"], level, line))

    feed = NotchFeed(send, home=tmp_path)
    feed.speak = speak
    return feed, got


async def test_feed_routes_by_kind(tmp_path):
    feed, got = feed_with(tmp_path, {"mensajes": "leer", "otras": "voz", "silencio": ["steam"]})
    await feed.tell([item()])
    await feed.tell([item(app="Steam")])
    await feed.tell([item(app="Calendario", title="Junta")])
    assert got == [("message", "leer", "Ana dice: hola."), ("notice", "voz", "Calendario: Junta.")]


async def test_feed_skips_what_the_bridge_already_told(tmp_path):
    feed, got = feed_with(tmp_path, {})
    feed.bridged = lambda: True
    await feed.tell([item(app="Hermes", title="Listo")])
    assert got == []


async def test_hermes_reaches_the_notch(make_brain, outbox):
    brain = make_brain(FakeLLM(fail=True))
    brain.hermes_gap = brain.hermes_window = 0.05
    await brain.handle({"type": "hermes_done", "text": "en Proyectos/sapo-jarvis listo", "seconds": 90, "focused": False, "session": "abc"})
    alert = next(m for m in outbox if m["type"] == "notch_alert")
    assert alert["kind"] == "hermes" and alert["ref"] == "abc" and "sapo-jarvis" in alert["title"]
    await brain.hermes_task


async def test_hermes_ask_speaks_and_waits_for_the_call(make_brain, outbox):
    class Att:
        call = quiet = True
        fullscreen = False

    att = Att()
    brain = make_brain(FakeLLM(), attention=att)
    await brain.handle({"type": "hermes_ask", "title": "Portafolio", "session": "k"})
    assert [m["type"] for m in outbox if m["type"] in ("say", "notch_alert")] == ["notch_alert"]
    att.call = att.quiet = False
    await brain.sync_quiet()
    assert [m["text"] for m in outbox if m["type"] == "say"] == ["Hermes necesita que le contestes en Portafolio."]


@pytest.mark.parametrize("level,alerts,says", [("voz", 1, 1), ("notch", 1, 0), ("no", 0, 0)])
async def test_levels(make_brain, outbox, level, alerts, says):
    brain = make_brain(FakeLLM())
    await brain.give_notice({"kind": "ia", "app": "Claude", "title": "x", "text": ""}, level, "Claude: x.")
    kinds = [m["type"] for m in outbox]
    assert (kinds.count("notch_alert"), kinds.count("say")) == (alerts, says)


async def test_try_notice_plays_the_chosen_level(make_brain, outbox):
    brain = make_brain(FakeLLM())
    for source in ("hermes", "permiso", "mensajes", "ia", "recordatorios", "bateria", "otras"):
        await brain.handle(decode(json.dumps({"type": "try_notice", "source": source})))
    assert len([m for m in outbox if m["type"] == "notch_alert"]) == 7
    with pytest.raises(ProtocolError):
        decode(json.dumps({"type": "try_notice", "source": "x"}))


def test_ia_limit_and_exhausted():
    acc = {"name": "Claude", "five_hour": 71.0, "seven_day": 1.0, "resets_at": "2099-01-01T05:00:00Z"}
    news, warned = crossings([acc], {}, warn=70)
    assert [n[1] for n in news] == ["Llevas 71% del límite de 5 horas"]
    news, warned = crossings([{**acc, "five_hour": 100.0}], warned, warn=70)
    assert [n[1] for n in news] == ["Se acabó el límite de 5 horas"] and news[0][2].startswith("vuelve")
    assert crossings([{**acc, "five_hour": 100.0}], warned, warn=70)[0] == []


def test_live_config_reads_section(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"avisos": {"jugando": "no"}}), "utf-8")
    assert LiveConfig(p).avisos.jugando == "no"
