import os
import threading
from datetime import datetime

import pytest

from sapo.apuntes import MAX_NOTE, Apuntes, NoteError
from sapo.brillo import RECHECK, Brillo, BrilloError, insist
from sapo.notch import NotchFeed, pc_config
from sapo.protocol import decode
from sapo.reminders import Reminders
from sapo.vault import save_json


@pytest.fixture
def notes(tmp_path):
    copied, trashed = [], []

    def trash(p):
        trashed.append(p.name)
        p.unlink()

    n = Apuntes(lambda: tmp_path / "Sapo", trash, copied.append, lambda: datetime(2026, 12, 29, 10, 0))
    n.copied, n.trashed = copied, trashed
    return n


def test_notes_live_as_plain_files(notes):
    assert notes.read() == []
    path = notes.add("comprar: leche y pan\npara hoy")
    assert path.name == "2026-12-29 1000 comprar leche y pan para.txt"
    assert notes.add("comprar: leche y pan\npara hoy").name.endswith(" 2.txt")
    row = next(r for r in notes.read() if r["id"] == path.name)
    assert row["text"] == "comprar: leche y pan\npara hoy" and not row["long"]
    notes.save(path.name, "comprar huevos")
    notes.copy(path.name)
    assert notes.copied == ["comprar huevos"]
    notes.drop(path.name)
    assert notes.trashed == [path.name] and len(notes.read()) == 1


def test_only_listed_notes_can_be_touched(notes, tmp_path):
    notes.add("hola")
    (tmp_path / "fuera.txt").write_text("x", "utf-8")
    for name in ("../fuera.txt", str(tmp_path / "fuera.txt"), "", "nada.txt"):
        for act in (notes.drop, notes.copy, notes.open, lambda n: notes.save(n, "y")):
            with pytest.raises(NoteError):
                act(name)
    assert (tmp_path / "fuera.txt").read_text("utf-8") == "x"
    with pytest.raises(NoteError):
        notes.add("   ")


def test_long_notes_are_marked_and_unchanged_ones_are_not_read_again(notes, monkeypatch):
    path = notes.add("a" * (MAX_NOTE + 50))
    assert notes.read()[0]["long"]
    monkeypatch.setattr(type(path), "open", lambda *a, **k: pytest.fail("se volvió a leer"))
    assert len(notes.read()) == 1


def test_config_is_read_only_when_it_changes(tmp_path, monkeypatch):
    save_json(tmp_path / "config.json", {"pc": {"notch": "arriba"}})
    assert pc_config(tmp_path)["notch"] == "arriba"
    with monkeypatch.context() as m:
        m.setattr("sapo.notch.load_json", lambda p: pytest.fail("se volvió a leer"))
        assert pc_config(tmp_path)["notch"] == "arriba"
    save_json(tmp_path / "config.json", {"pc": {"notch": "apagado"}})
    os.utime(tmp_path / "config.json", (1, 1))
    assert pc_config(tmp_path)["notch"] == "apagado"


def test_brightness_is_asked_once_in_a_while(monkeypatch):
    now, asked = [0.0], []
    b = Brillo(lambda: now[0])
    monkeypatch.setattr("sapo.brillo.ddc_get", lambda: asked.append(1) or 40)
    assert [b.glance(), b.glance()] == [40, 40] and len(asked) == 1
    now[0] = RECHECK + 1
    assert b.glance() == 40 and len(asked) == 2

    def bad(*a):
        raise BrilloError("no")

    monkeypatch.setattr("sapo.brillo.ddc_get", lambda: None)
    monkeypatch.setattr("sapo.brillo.powershell", bad)
    now[0] += RECHECK + 1
    assert b.glance() is None


class FakeMic:
    off = False

    def read(self):
        return self.off

    def mute(self, off):
        self.off = off
        return True


async def test_the_notch_writes_notes_and_mutes_the_mic(notes, tmp_path):
    sent = []

    async def send(msg):
        sent.append(msg)

    feed = NotchFeed(send, Reminders(tmp_path / "r.json"), home=tmp_path)
    feed.apuntes, feed.mic = notes, FakeMic()
    await feed.handle(decode('{"type":"notch","do":"note_add","text":"línea uno\\nlínea dos"}'))
    assert feed.state["notes"][0]["text"] == "línea uno\nlínea dos"
    await feed.handle(decode('{"type":"notch","do":"note_del","id":"no-existe.txt"}'))
    assert sent[-1]["type"] == "notch_alert" and "ya no está" in sent[-1]["title"]
    await feed.handle(decode('{"type":"notch","do":"mic","value":1}'))
    assert feed.mic.off and feed.state["mic"] is True


def test_a_slow_monitor_is_asked_again(monkeypatch):
    monkeypatch.setattr("sapo.brillo.REST", 0)
    answers = [False, False, True]
    assert insist(lambda: answers.pop(0)) and not answers
    assert not insist(lambda: False)


async def test_a_deaf_monitor_is_told_in_the_notch(tmp_path):
    sent = []

    async def send(msg):
        sent.append(msg)

    class Deaf:
        level = 40

        def set(self, percent):
            raise BrilloError("no")

        def glance(self):
            return self.level

    feed = NotchFeed(send, Reminders(tmp_path / "r.json"), home=tmp_path)
    feed.brightness = Deaf()
    await feed.handle(decode('{"type":"notch","do":"bright","value":80}'))
    assert sent[0]["type"] == "notch_alert" and sent[-1] == {"type": "notch", "bright": 40}


def test_only_the_last_brightness_of_a_drag_is_applied(monkeypatch):
    b, done = Brillo(), []
    monkeypatch.setattr("sapo.brillo.ddc_set", lambda v: done.append(v) or True)
    with b.lock:
        jobs = [threading.Thread(target=b.set, args=(v,)) for v in (30, 40, 50)]
        for j in jobs:
            j.start()
            while b.want != j._args[0]:
                pass
    for j in jobs:
        j.join()
    assert done == [50] and b.level == 50
