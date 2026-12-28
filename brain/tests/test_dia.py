import json
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from sapo.attention import Foreground
from sapo.dia import KEEP, Dia, label, parse, spoken
from sapo.rapidas import wants


def window(process, title="", full=False):
    return Foreground(title=title, process=process, pid=999_999, fullscreen=full)


class Desk:
    def __init__(self, path):
        self.now, self.date, self.path = 1000.0, date(2026, 3, 11), path
        self.dia = self.open()

    def open(self):
        return Dia(self.path, lambda: self.now, lambda: self.date)

    def use(self, fg, seconds, private=False, idle=0.0):
        for _ in range(int(seconds // 10)):
            self.dia.see(fg, private, idle)
            self.now += 10
        self.dia.see(None, False, 0.0)


@pytest.fixture
def desk(tmp_path):
    return Desk(tmp_path / "dia.json")


def test_only_the_program_is_kept_never_the_page(desk):
    desk.use(window("chrome.exe", "Mi banco - saldo - Google Chrome"), 600)
    desk.use(window("javaw.exe", "Minecraft 1.21"), 1200)
    assert desk.dia.on() == {"Chrome": 600.0, "Minecraft": 1200.0}
    desk.dia.flush()
    raw = desk.path.read_text("utf-8")
    assert "sealed" in json.loads(raw) and "Chrome" not in raw and "banco" not in raw
    assert desk.open().on() == {"Chrome": 600.0, "Minecraft": 1200.0}


def test_private_idle_and_sleep_do_not_count(desk):
    desk.use(window("chrome.exe"), 300, private=True)
    desk.use(window("chrome.exe"), 300, idle=400.0)
    assert desk.dia.on() == {}
    desk.use(window("vlc.exe", "VLC", full=True), 300, idle=400.0)
    assert desk.dia.on() == {"VLC": 300.0}
    desk.dia.see(window("chrome.exe"), False, 0.0)
    desk.now += 8 * 3600
    desk.dia.see(window("chrome.exe"), False, 0.0)
    assert desk.dia.on()["Chrome"] == 15.0


def test_days_change_at_midnight_and_old_ones_leave(desk):
    for _ in range(KEEP + 3):
        desk.use(window("chrome.exe"), 120)
        desk.date += timedelta(days=1)
    desk.use(window("chrome.exe"), 120)
    assert len(desk.dia.days) == KEEP and desk.date.isoformat() in desk.dia.days


def test_pack_has_the_week_in_order(desk):
    assert desk.dia.pack() is None
    desk.use(window("chrome.exe"), 600)
    desk.date += timedelta(days=1)
    desk.use(window("discord.exe", "Discord"), 1200)
    assert desk.dia.pack() == {"total": 20, "apps": [["Discord", 20]], "week": [["V", 0], ["S", 0], ["D", 0], ["L", 0], ["M", 0], ["M", 10], ["J", 20]]}


def test_answers(desk):
    assert desk.dia.answer() == "Hoy casi no has usado la PC."
    desk.use(window("javaw.exe", "Minecraft 1.21"), 5400)
    desk.use(window("chrome.exe"), 600)
    assert desk.dia.answer() == "Hoy llevas 1 hora y 40 minutos en la PC. Lo que más: Minecraft, 1 hora y 30 minutos; Chrome, 10 minutos."
    assert desk.dia.answer("minecraft") == "Hoy llevas 1 hora y 30 minutos en Minecraft."
    assert desk.dia.answer("roblox") == "Hoy no te vi usar roblox."
    desk.date += timedelta(days=1)
    assert desk.dia.answer("chrome", 1) == "Ayer estuviste 10 minutos en Chrome."
    assert desk.dia.answer("chrome") == "Hoy no te vi usar chrome."


def test_warns_once_when_the_time_is_reached_even_after_restarting(desk):
    assert desk.dia.cap("minecraft", 1200) == "Va, te aviso cuando lleves 20 minutos hoy en minecraft."
    desk.use(window("javaw.exe", "Minecraft 1.21"), 600)
    desk.dia.flush()
    assert desk.dia.due() == []
    desk.dia = desk.open()
    desk.use(window("javaw.exe", "Minecraft 1.21"), 660)
    assert desk.dia.due() == ["Ya llevas 21 minutos en Minecraft"]
    assert desk.dia.due() == []
    assert desk.dia.cap("minecraft", 600) == "Hoy ya llevas 21 minutos en Minecraft."
    assert desk.dia.cap("", 3600).endswith("hoy en la PC. Vas en 21 minutos.")
    desk.date += timedelta(days=1)
    desk.use(window("chrome.exe"), 7200)
    assert desk.dia.due() == [] and desk.dia.caps == {}


@pytest.mark.parametrize(("said", "app", "mins"), [
    ("avísame cuando lleve 2 horas en minecraft", "minecraft", 120), ("oye sapo avisame si llevo mas de 1 hora jugando a roblox", "roblox", 60),
    ("avisame cuando lleve media hora en youtube", "youtube", 30), ("dime cuando lleve 3 horas en la compu", "", 180), ("cuando lleve 2 horas en la pc me avisas", "", 120), ("avisame cuando pase de 2 horas en discord", "discord", 120),
])
def test_warning_asked(said, app, mins):
    assert wants(said) == ("quick_private", {"kind": "dia_tope", "app": app, "minutes": mins})


@pytest.mark.parametrize("said", ["avísame cuando lleve 2 horas en la escuela", "avisame cuando llegue ana", "avisame cuando acabe la descarga", "avisame cuando lleve la comida"])
def test_warning_not_asked(said):
    assert (wants(said) or ("", {}))[1].get("kind") != "dia_tope"


def test_a_page_is_not_promised(desk):
    assert "no páginas" in desk.dia.answer("youtube") and "no páginas" in desk.dia.cap("youtube", 1800)
    assert desk.dia.caps == {}


def test_a_broken_file_is_ignored():
    assert parse(None) == {} and parse({"x": {}, "2026-03-11": {"A": "1", "B": 5, "C": -1, "D": 1e9}, "2026-03-10": 3}) == {"2026-03-11": {"B": 5.0}}


@pytest.mark.parametrize(("process", "title", "name"), [("msedge.exe", "algo - Edge", "Edge"), ("Code.exe", "secreto.py - VS Code", "VS Code"), ("notepad.exe", "carta.txt: Bloc", "Notepad")])
def test_label(process, title, name):
    assert label(window(process, title)) == name


@pytest.mark.parametrize(("seconds", "said"), [(20, "menos de un minuto"), (60, "1 minuto"), (3600, "1 hora"), (7320, "2 horas y 2 minutos")])
def test_spoken(seconds, said):
    assert spoken(seconds) == said


@pytest.mark.parametrize(("said", "app", "back"), [
    ("cuánto llevo en minecraft", "minecraft", 0), ("oye sapo cuanto tiempo llevo jugando a roblox", "roblox", 0), ("cuanto jugué ayer a minecraft", "minecraft", 1),
    ("q apps use hoy", "", 0), ("en q se me fue el día", "", 0), ("cuanto llevo en la compu", "", 0), ("en qué gasté mi tiempo ayer", "", 1), ("cuánto usé ayer chrome", "chrome", 1),
])
def test_asked(said, app, back):
    assert wants(said) == ("quick_private", {"kind": "dia", "app": app, "back": back})


@pytest.mark.parametrize("said", ["cuanto llevo en la escuela", "cuanto gasté en amazon", "cuanto he usado de datos", "cuanto llevo esperando", "cuanto tiempo llevo con ana", "cuanto tiempo he estado con mi novia", "cuanto llevo en el proyecto", "en qué gasté mi dinero"])
def test_not_asked(said):
    assert wants(said) is None


@pytest.mark.parametrize(("said", "kind", "loud"), [("cuanto llevo en la pc", "dia", True), ("que notas tengo", "notas", False)])
async def test_only_the_day_is_said_aloud_and_it_stays_out_of_the_chat(make_brain, outbox, said, kind, loud):
    llm = MagicMock()
    brain = make_brain(llm, router=True)
    done = [({"function": {"name": "quick_private", "arguments": {"kind": kind}}}, SimpleNamespace(ok=True, blocked=False, text="ok: hoy llevas 5 minutos en Brave"))]
    brain.tools = SimpleNamespace(tools={"quick_private": SimpleNamespace(private=True)})
    reply = brain.secret(done)
    brain.memory.add_message = MagicMock()
    await brain.deliver(reply)
    sent = [m for m in outbox if m["type"] == "say"][-1]
    assert "Brave" in sent["text"] and bool(sent.get("private")) is not loud
    brain.memory.add_message.assert_not_called()
