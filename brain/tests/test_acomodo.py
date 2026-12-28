import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from sapo.acomodo import Acomodos, fit
from sapo.brain import Brain
from sapo.despacho import despachar
from sapo.pc import Window
from sapo.rapidas import wants
from sapo.pesados import heavy
from sapo.salud import heavy as apart
from sapo.salud import verdict
from sapo.tools import Toolbox

GB = 2**30
AREAS = [(0, 0, 1920, 1040), (0, -1080, 1920, 1040)]


@pytest.mark.parametrize(("said", "tool", "args"), [
    ("guarda este acomodo como tarea", "quick_pc", {"kind": "acomodo", "do": "guarda", "name": "tarea"}),
    ("oye sapo guarda mis ventanas como juego", "quick_pc", {"kind": "acomodo", "do": "guarda", "name": "juego"}),
    ("guarda mi acomodo", "quick_pc", {"kind": "acomodo", "do": "guarda", "name": ""}),
    ("pon mi acomodo de tarea", "quick_pc", {"kind": "acomodo", "do": "pon", "name": "tarea"}),
    ("ponme el acomodo para la escuela porfa", "quick_pc", {"kind": "acomodo", "do": "pon", "name": "escuela"}),
    ("acomoda mis ventanas", "quick_pc", {"kind": "acomodo", "do": "pon", "name": ""}),
    ("borra el acomodo de tarea", "quick_pc", {"kind": "acomodo", "do": "borra", "name": "tarea"}),
    ("q acomodos tengo", "quick", {"kind": "acomodo", "do": "lista", "name": ""}),
    ("por q va tan lenta la compu", "quick", {"kind": "lenta"}),
    ("¿por qué mi compu está muy lenta?", "quick", {"kind": "lenta"}),
    ("por que se traba la pc", "quick", {"kind": "lenta"}),
    ("la compu esta muy lenta", "quick", {"kind": "lenta"}),
    ("que tiene mi compu", "quick", {"kind": "lenta"}),
    ("que programa no responde", "quick", {"kind": "trabado"}),
    ("cierra lo que no responde", "quick_pc", {"kind": "trabado", "end": True}),
    ("mata el programa que se trabo", "quick_pc", {"kind": "trabado", "end": True}),
    ("q apps se abren con windows", "quick", {"kind": "arranque"}),
    ("abre las apps de inicio", "quick_pc", {"kind": "ajustes", "page": "inicio"}),
    ("que ocupa mas espacio en el disco d", "quick_private", {"kind": "pesados", "drive": "d", "folder": ""}),
    ("que ocupa mas en mis descargas", "quick_private", {"kind": "pesados", "drive": "", "folder": "descargas"}),
    ("que me llena el disco", "quick_private", {"kind": "pesados", "drive": "", "folder": ""}),
])
def test_orders(said, tool, args):
    assert despachar(said) == [{"function": {"name": tool, "arguments": args}}]


@pytest.mark.parametrize("said", [
    "por que va lento mi internet", "por que esta tan lento el dia", "que tiene mi mama", "me acomodo en la silla", "guarda este mensaje", "acomoda mi cuarto",
    "que ocupa una casa", "mi hermano no responde", "por que no responde ana", "guarda las ventanas del carro", "que se abre a las 8",
])
def test_talk_is_left_alone(said):
    assert wants(said) is None


def test_a_lost_monitor_brings_the_window_back():
    assert fit((100, -900, 800, 600), AREAS) == (100, -900, 800, 600)
    x, y, w, h = fit((100, -900, 800, 600), AREAS[:1])
    assert (w, h) == (800, 600) and 0 <= x and 0 <= y


class Stage:
    def __init__(self):
        self.at = {7: ((0, 0, 960, 1040), "normal"), 9: ((0, -1080, 1920, 1040), "max"), 11: ((5, 5, 50, 50), "min"), 13: ((9, 9, 300, 300), "normal")}
        self.dead, self.launched = set(), []

    def state(self, hwnd):
        return self.at[hwnd][1]

    def rect(self, hwnd):
        return self.at[hwnd][0]

    def exe(self, hwnd):
        return __file__

    def place(self, hwnd, rect, state):
        if hwnd in self.dead:
            return False
        self.at[hwnd] = (rect, state)
        return True

    def launch(self, exe):
        self.launched.append(exe)


CHROME, DISCORD, NOTES, BANK, SAPO = Window(7, "YouTube", "chrome.exe"), Window(9, "Discord", "Discord.exe"), Window(11, "x", "code.exe"), Window(13, "Mi banco", "banco.exe"), Window(15, "Sapo", "Sapo.exe")


@pytest.fixture
def box(tmp_path):
    pc = MagicMock()
    pc.folder.side_effect = lambda k: tmp_path / k
    pc.windows.return_value = [SAPO, CHROME, DISCORD, NOTES, BANK]
    out = Toolbox(pc, notes_dir=tmp_path / "notas")
    out.quick.machine = MagicMock()
    out.quick.machine.areas.return_value = (AREAS[0], AREAS)

    async def now(_s):
        await asyncio.sleep(0)

    out.quick.layouts = Acomodos(pc, lambda: AREAS, lambda: ("banco",), tmp_path / "acomodos.json", Stage(), now)
    return out


async def yes(_q):
    return True


async def no(_q):
    return False


async def do(box, said, ask=yes, game=False):
    return await box.run(*wants(said), game=game, ask=ask)


async def test_saves_only_open_windows_and_never_private_ones(box):
    r = await do(box, "guarda este acomodo como tarea")
    assert r.ok and "chrome" in r.text and "Discord" in r.text and "banco" not in r.text and "code" not in r.text
    assert [s["app"] for s in box.quick.layouts.load()["tarea"]] == ["chrome.exe", "Discord.exe"]
    raw = box.quick.layouts.path.read_text("utf-8")
    assert "YouTube" not in raw


async def test_puts_them_back_and_can_be_undone(box):
    await do(box, "guarda este acomodo como tarea")
    stage = box.quick.layouts.stage
    stage.at[7], stage.at[9] = ((500, 500, 400, 400), "normal"), ((10, 10, 300, 300), "normal")
    assert (await do(box, "pon mi acomodo de tarea")).ok
    assert stage.at[7] == ((0, 0, 960, 1040), "normal") and stage.at[9] == ((0, -1080, 1920, 1040), "max")
    assert (await box.run("undo", {})).ok and stage.at[7] == ((500, 500, 400, 400), "normal")


async def test_opens_what_is_missing_and_places_it(box):
    await do(box, "guarda este acomodo como tarea")
    rooms = box.quick.layouts
    box.pc.windows.return_value = [CHROME]
    r = await do(box, "pon mi acomodo de tarea")
    assert "abriendo Discord" in r.text and rooms.stage.launched == [__file__]
    rooms.stage.at[9] = ((1, 1, 1, 1), "normal")
    box.pc.windows.return_value = [CHROME, DISCORD]
    await asyncio.gather(*rooms.waiting)
    assert rooms.stage.at[9] == ((0, -1080, 1920, 1040), "max")


async def test_a_stuck_window_is_told_and_others_still_move(box):
    await do(box, "guarda este acomodo como tarea")
    box.quick.layouts.stage.dead.add(9)
    r = await do(box, "pon mi acomodo de tarea")
    assert r.ok and "No pude con Discord" in r.text


async def test_unknown_layout_lists_yours_and_games_are_not_touched(box):
    await do(box, "guarda este acomodo como tarea")
    r = await do(box, "pon mi acomodo de cine")
    assert not r.ok and "tarea" in r.text
    assert not (await do(box, "pon mi acomodo de tarea", game=True)).ok


async def test_deleting_asks_and_saving_again_can_be_undone(box):
    await do(box, "guarda este acomodo como tarea")
    await do(box, "borra el acomodo de tarea", no)
    assert box.quick.layouts.names() == ["tarea"]
    box.pc.windows.return_value = [CHROME]
    assert "Cambié" in (await do(box, "guarda este acomodo como tarea")).text
    await box.run("undo", {})
    assert len(box.quick.layouts.load()["tarea"]) == 2
    await do(box, "borra el acomodo de tarea")
    assert box.quick.layouts.names() == []


def seen(**change):
    return {"commit": (13 * GB, 63 * GB), "leaker": None, "cpu": 10.0, "top": [("chrome", 3.0)], "ram": 40.0, "hung": [], "days": 1.0, **change}


@pytest.mark.parametrize(("state", "disks", "want"), [
    ({}, [("C", 50 * GB, 200 * GB)], "nada raro"),
    ({"commit": (90 * GB, 91 * GB), "leaker": ("MaonoAiServices", 320_000)}, [], "MaonoAiServices no la suelta"),
    ({"leaker": ("MaonoAiServices", 150_000)}, [], "150 mil recursos"),
    ({"cpu": 95.0, "top": [("blender", 80.0)]}, [], "blender se lleva 80"),
    ({"ram": 93.0}, [], "lo que más usa es chrome"),
    ({"hung": [(5, "Paint")]}, [], "Paint no responde"),
    ({"days": 6.0}, [], "6 días sin reiniciarla"),
    ({}, [("D", 6 * GB, 112 * GB)], "D con 6 gigas libres"),
])
def test_verdict(state, disks, want):
    assert want in verdict(seen(**state), disks, "chrome")


async def test_stuck_apps_are_closed_only_with_permission(box):
    health = box.quick.health = MagicMock()
    health.hung.return_value = [(5, "Paint")]
    health.end.return_value = True
    await do(box, "cierra lo que no responde", no)
    health.end.assert_not_called()
    assert "cerré Paint" in (await do(box, "cierra lo que no responde")).text
    health.end.assert_called_once_with(5, "Paint")
    health.hung.return_value = []
    assert "respondiendo" in (await do(box, "que programa no responde")).text


async def test_a_long_disk_scan_answers_now_and_tells_later(box, monkeypatch):
    monkeypatch.setattr("sapo.rapidas.PATIENCE", 0.02)
    gate, told = asyncio.Event(), []

    async def heavy(_root):
        await gate.wait()
        return [("Juegos", 60 * GB)], True

    async def tell(text):
        told.append(text)

    box.quick.health = MagicMock(heavy=heavy)
    box.quick.tell = tell
    assert "te aviso" in (await do(box, "que ocupa mas en el disco d")).text
    assert "Todavía" in (await do(box, "que ocupa mas en el disco d")).text
    gate.set()
    await box.quick.scanning
    assert told == ["Lo que más ocupa en el disco D: Juegos con 60 gigas."]


async def test_the_scan_runs_in_its_own_process(tmp_path):
    (tmp_path / "ñandú").mkdir()
    (tmp_path / "ñandú" / "x").write_bytes(b"1" * 500)
    assert await apart(tmp_path) == ([("ñandú", 500)], True)


async def test_layout_answers_skip_the_model(box):
    assert (await do(box, "que acomodos tengo")).text.startswith("exacto: ")
    assert (await do(box, "guarda este acomodo como tarea")).text.startswith("exacto: ")


@pytest.mark.parametrize("hushed", [False, True])
async def test_folder_names_are_shown_but_never_spoken(hushed):
    sent = []

    async def send(msg):
        sent.append(msg)

    brain = SimpleNamespace(hushed=lambda: hushed, shut=lambda: False, away=None, config=SimpleNamespace(avisos=SimpleNamespace(segundos=5)), send=send)
    brain.give_notice = lambda *a, **k: Brain.give_notice(brain, *a, **k)
    await Brain.disk_notice(brain, "Lo que más ocupa: Carpeta Secreta con 60 gigas.")
    assert "Carpeta Secreta" in sent[0]["text"] and sent[0]["type"] == "notch_alert"
    spoken = [m for m in sent if m["type"] == "say"]
    assert len(spoken) == (0 if hushed else 1) and "Carpeta Secreta" not in str(spoken)


def test_heavy_adds_up_folders(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "x").write_bytes(b"1" * 500)
    (tmp_path / "y.bin").write_bytes(b"1" * 100)
    assert heavy(tmp_path) == ([("a", 500), ("y.bin", 100)], True)
    ticks = iter([0.0, *[999.0] * 9])
    assert heavy(tmp_path, clock=lambda: next(ticks))[1] is False
