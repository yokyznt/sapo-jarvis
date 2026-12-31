import asyncio
from datetime import datetime, timedelta

import httpx
import pytest

from sapo import ia_usage
from sapo.notch import NotchFeed, changed_music, locate, sky_icon, uses
from sapo.protocol import ProtocolError, decode
from sapo.reminders import Reminders
from sapo.tools import Toolbox
from sapo.vault import save_json

T0 = datetime(2026, 12, 21, 10, 0, 0)


class Clock:
    def __init__(self):
        self.t = T0

    def __call__(self):
        return self.t


class FakeMedia:
    def __init__(self):
        self.now = None
        self.done = []

    async def read(self):
        return self.now

    async def do(self, action, value=0):
        self.done.append((action, value))


class FakeNotices:
    def __init__(self):
        self.items = []
        self.dropped = []

    async def read(self):
        return list(self.items)

    async def drop(self, nid):
        self.dropped.append(nid)


def note(i):
    return {"id": i, "app": "Correo", "title": "Asunto", "text": "Cuerpo", "at": "2026-12-21T10:00:00"}


@pytest.fixture
def feed(tmp_path):
    clock, sent = Clock(), []

    async def send(msg):
        sent.append(msg)

    f = NotchFeed(send, Reminders(tmp_path / "r.json", clock), home=tmp_path, media=FakeMedia(), notices=FakeNotices())
    f.sent, f.clock = sent, clock
    return f


def test_reminders_persist_and_fire(tmp_path):
    clock = Clock()
    r = Reminders(tmp_path / "r.json", clock)
    r.add("agua", T0 + timedelta(minutes=5))
    r.add("junta", T0 + timedelta(minutes=1), "diario")
    assert [i["text"] for i in Reminders(tmp_path / "r.json", clock).items()] == ["junta", "agua"]
    assert r.take_due() == []
    clock.t += timedelta(minutes=2)
    assert [i["text"] for i in r.take_due()] == ["junta"]
    assert r.take_due() == []
    assert [(i["text"], i["due"]) for i in r.items()] == [("agua", "2026-12-21T10:05:00"), ("junta", "2026-12-22T10:01:00")]


def test_old_reminders_do_not_fire_but_repeat(tmp_path):
    clock = Clock()
    r = Reminders(tmp_path / "r.json", clock)
    r.add("viejo", T0)
    r.add("semana", T0, "semanal")
    clock.t += timedelta(days=9)
    assert r.take_due() == []
    assert [(i["text"], i["due"]) for i in r.items()] == [("semana", "2027-01-04T10:00:00")]


async def test_set_timer_uses_store(tmp_path):
    clock = Clock()
    box = Toolbox.__new__(Toolbox)
    box.now, box.reminders, box.pending = clock, Reminders(tmp_path / "r.json", clock), {}
    assert "10:20" in await box.set_timer({"minutes": 20, "text": "horno"}, None)
    assert "horno" in await box.list_timers({}, None)


async def test_reminder_alert(feed):
    await feed.handle({"do": "reminder_add", "value": 10, "text": "agua"})
    assert feed.sent[-1]["reminders"][0]["text"] == "agua"
    feed.clock.t += timedelta(minutes=11)
    await feed.step_reminders()
    assert [m for m in feed.sent if m["type"] == "notch_alert"][0]["title"] == "agua"
    assert feed.state["reminders"] == []


async def test_notices_only_alert_new_ones(feed):
    feed.notices.items = [note(1)]
    await feed.step_notices()
    assert not [m for m in feed.sent if m["type"] == "notch_alert"]
    feed.notices.items = [note(2), note(1)]
    await feed.step_notices()
    assert [m["id"] for m in feed.sent if m["type"] == "notch_alert"] == [2]
    await feed.handle({"do": "notice_drop", "id": "2"})
    await feed.handle({"do": "notice_clear"})
    assert feed.notices.dropped == [2, None]


@pytest.mark.parametrize("mode,count,title", [("todo", 1, "Asunto"), ("app", 1, ""), ("no", 0, None)])
async def test_notice_privacy(feed, mode, count, title):
    (feed.home / "config.json").write_text('{"pc": {"notch_avisos": "%s"}}' % mode, encoding="utf-8")
    feed.notices.items = [note(1)]
    await feed.step_notices()
    assert len(feed.state["notices"]) == count
    if count:
        assert feed.state["notices"][0]["title"] == title


async def test_music_sends_only_on_change(feed):
    song = {"title": "A", "artist": "B", "playing": True, "pos": 1.0, "len": 100.0, "cover": "", "app": "Spotify"}
    feed.media.now = song
    await feed.step_music()
    await feed.step_music()
    assert len(feed.sent) == 1
    assert not changed_music(song, {**song, "pos": 6.0}, 5)
    assert changed_music(song, {**song, "pos": 60.0}, 5)
    await feed.handle({"do": "next", "value": 0})
    assert feed.media.done == [("next", 0)]


def test_uses():
    assert uses({}, "musica")
    assert not uses({"notch": "apagado"}, "musica")
    pc = {"notch_layout": {"izq": ["reloj"], "der": [], "abajo": []}, "notch_paginas": ["sistema"]}
    assert not uses(pc, "musica", ("musica",))
    assert uses({**pc, "notch_paginas": ["musica"]}, "musica", ("musica",))
    assert uses({**pc, "notch_mini": "musica"}, "musica")
    assert not uses({**pc, "notch_paginas": ["musica"], "notch_contenido": {"musica": ["g_cpu"]}}, "musica", ("musica",))
    assert uses({**pc, "notch_contenido": {"sistema": ["reproductor"]}}, "musica", ("musica",))
    assert not uses({**pc, "notch_contenido": {"ia": ["reproductor"]}}, "musica", ("musica",))


def test_sky_icon():
    assert [sky_icon(0), sky_icon(0, False), sky_icon(61), sky_icon(95), sky_icon(3)] == ["sun", "moon", "cloud-rain", "cloud-lightning", "cloud"]


async def test_locate_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))

    async def second(url, params):
        if "ipapi" in url:
            raise httpx.ConnectError("no")
        return {"latitude": 20.5, "longitude": -100.4, "city": "Q"}

    async def down(url, params):
        raise httpx.ConnectError("no")

    assert await locate(second) == (20.5, -100.4, "Q")
    assert await locate(down) == (20.5, -100.4, "Q")


def test_protocol():
    assert decode('{"type":"notch","do":"seek","value":12}') == {"type": "notch", "do": "seek", "id": "", "value": 12.0, "text": ""}
    with pytest.raises(ProtocolError):
        decode('{"type":"notch","do":"format_c"}')


def test_provider_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    assert ia_usage.shown("claude")
    (tmp_path / "config.json").write_text('{"pc": {"notch_claude": false}}', encoding="utf-8")
    assert not ia_usage.shown("claude") and ia_usage.shown("codex")


def test_ia_alert_survives_restart(feed, tmp_path):
    acc = {"name": "Claude", "provider": "claude", "five_hour": 85.0, "seven_day": 5.0, "resets_at": "2999-01-01T00:00:00Z"}
    save_json(tmp_path / "ia.json", {"accounts": [acc]})
    asyncio.run(feed.step_ia())
    asyncio.run(feed.step_ia())
    assert [(m["kind"], m["title"]) for m in feed.sent] == [("ia", "Llevas 85% del límite de 5 horas")]
    save_json(tmp_path / "ia.json", {"accounts": [{**acc, "five_hour": 3.0}]})
    asyncio.run(feed.step_ia())
    assert feed.sent[-1]["title"] == "Se reinició el límite de 5 horas"


def test_low_battery_warns_once(feed):
    level = [15]
    feed.batteries = lambda: [{"name": "Buds", "level": level[0], "kind": "bluetooth"}]
    asyncio.run(feed.step_batteries())
    level[0] = 12
    asyncio.run(feed.step_batteries())
    assert [m["title"] for m in feed.sent if m["type"] == "notch_alert"] == ["Batería al 15%"]
    level[0] = 90
    asyncio.run(feed.step_batteries())
    level[0] = 10
    asyncio.run(feed.step_batteries())
    assert len([m for m in feed.sent if m["type"] == "notch_alert"]) == 2


def test_clip_view_copies_drops_and_reports(feed, tmp_path):
    from tests.test_portapapeles import Desk

    desk = Desk(tmp_path)
    feed.clips = desk.clips
    desk.user_copies("uno")
    desk.user_copies("dos  con\nsaltos")
    asyncio.run(feed.step_clips())
    rows = feed.sent[-1]["clips"]
    assert [r["text"] for r in rows] == ["dos con saltos", "uno"]
    asyncio.run(feed.handle({"do": "clip_copy", "id": rows[1]["id"]}))
    assert desk.pc.clip == "uno"
    asyncio.run(feed.handle({"do": "clip_drop", "id": rows[0]["id"]}))
    assert [r["text"] for r in feed.state["clips"]] == ["uno"]
    asyncio.run(feed.handle({"do": "clip_copy", "id": rows[0]["id"]}))
    assert feed.sent[-1]["kind"] == "clip"
    desk.keep = False
    asyncio.run(feed.step_clips())
    assert feed.state["clips"] is None


async def test_lyrics_follow_the_song_and_the_block(feed, tmp_path):
    asked = []

    class Lyrics:
        async def find(self, song):
            asked.append(song["title"])
            return [[1.0, song["title"]]]

    feed.lyrics = Lyrics()
    song = {"title": "A", "artist": "B", "playing": True, "pos": 1.0, "len": 100.0, "cover": "", "app": "Spotify"}
    feed.state["music"] = song
    await feed.step_lyrics()
    await feed.step_lyrics()
    assert feed.state["lyrics"] == {"song": "A|B", "lines": [[1.0, "A"]]} and asked == ["A"]
    feed.state["music"] = {**song, "title": "C"}
    await feed.step_lyrics()
    assert feed.state["lyrics"]["song"] == "C|B"
    feed.state["music"] = {**song, "app": "Chrome"}
    await feed.step_lyrics()
    assert feed.state["lyrics"] is None and asked == ["A", "C"]
    feed.state["music"] = song
    (tmp_path / "config.json").write_text('{"pc": {"notch": "apagado"}}')
    await feed.step_lyrics()
    assert feed.state["lyrics"] is None and asked == ["A", "C"]


async def test_live_lyrics_follow_the_button_without_the_block(feed, tmp_path):
    class Lyrics:
        async def find(self, song):
            return [[1.0, "hola"]]

    feed.lyrics = Lyrics()
    feed.state["music"] = {"title": "A", "artist": "B", "playing": True, "pos": 1.0, "len": 100.0, "cover": "", "app": "Spotify"}
    bare = '"notch_layout": {"izq": ["reloj"]}, "notch_paginas": []'
    (tmp_path / "config.json").write_text('{"pc": {' + bare + ', "notch_letra": true}}')
    await feed.step_lyrics()
    assert feed.state["lyrics"]["lines"] == [[1.0, "hola"]]
    (tmp_path / "config.json").write_text('{"pc": {' + bare + ', "notch_letra": false}}')
    await feed.step_lyrics()
    assert feed.state["lyrics"] is None


async def test_messages_are_noted_without_their_text_and_told_on_return(feed, tmp_path):
    now, idle = [1000.0], [0.0]
    feed.away.clock, feed.away.idle = lambda: now[0], lambda: idle[0]
    idle[0] = 700.0
    await feed.step_away()
    await feed.tell([{"id": 1, "app": "Discord", "title": "Ana", "text": "secreto", "at": ""}, {"id": 2, "app": "Steam", "title": "Oferta", "text": "", "at": ""}])
    assert "secreto" not in str(feed.away.kept) and "Oferta" not in str(feed.away.kept)
    feed.sent.clear()
    now[0], idle[0] = 1100.0, 1.0
    await feed.step_away()
    await feed.step_away()
    alerts = [m for m in feed.sent if m["type"] == "notch_alert"]
    assert [a["text"] for a in alerts] == ["Te escribió Ana por Discord. Hubo avisos de Steam."] and alerts[0]["title"] == "Mientras no estabas"


async def test_muted_messages_are_not_noted(feed, tmp_path):
    (tmp_path / "config.json").write_text('{"avisos": {"mensajes": "no", "silencio": ["Steam"]}}')
    await feed.tell([{"id": 1, "app": "Discord", "title": "Ana", "text": "x", "at": ""}, {"id": 2, "app": "Steam", "title": "y", "text": "", "at": ""}])
    assert not feed.away.kept


async def test_the_day_is_sent_only_when_the_block_is_shown(feed, tmp_path):
    class Day:
        def pack(self):
            return {"total": 20, "apps": [["Chrome", 20]], "week": []}

        def due(self):
            return ["Ya llevas 20 minutos en Chrome"]

    feed.day = Day()
    await feed.step_day()
    assert feed.state["day"]["total"] == 20
    assert feed.sent[-1]["title"] == "Ya llevas 20 minutos en Chrome" and feed.sent[-1]["kind"] == "reminder"
    (tmp_path / "config.json").write_text('{"pc": {"notch": "apagado"}}')
    await feed.step_day()
    assert feed.state["day"] is None
