import asyncio
import random
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from sapo.despacho import despachar
from sapo.pc import Window
from sapo.rapidas import human, minutes, wants
from sapo.tools import Toolbox

NOW = datetime(2026, 12, 26, 19, 0)


@pytest.mark.parametrize(("said", "tool", "args"), [
    ("q día es hoy", "quick", {"kind": "fecha"}),
    ("oye, ¿a cuántos estamos?", "quick", {"kind": "fecha"}),
    ("cuánta ram estoy usando", "quick", {"kind": "ram"}),
    ("qué está usando más memoria", "quick", {"kind": "tragones"}),
    ("cómo está la compu", "quick", {"kind": "pc"}),
    ("cuánto espacio me queda", "quick", {"kind": "disco"}),
    ("cuánto espacio tengo en el disco d", "quick", {"kind": "disco", "drive": "d"}),
    ("cuánta batería tienen mis audífonos", "quick", {"kind": "bateria", "name": "audifonos"}),
    ("cuánta pila le queda al mouse", "quick", {"kind": "bateria", "name": "mouse"}),
    ("qué canción es esta", "quick", {"kind": "cancion"}),
    ("quién canta esta", "quick", {"kind": "cancion"}),
    ("cancela el timer porfa", "quick", {"kind": "timer_quita"}),
    ("cuánto falta para que suene el timer", "quick", {"kind": "timer_falta"}),
    ("tira un dado", "quick", {"kind": "dado"}),
    ("lanza una moneda", "quick", {"kind": "moneda"}),
    ("dime un número del 1 al 10", "quick", {"kind": "numero", "low": 1, "high": 10}),
    ("apaga la compu en 30 minutos", "quick", {"kind": "apagado", "action": "shutdown", "minutes": 30}),
    ("en una hora apaga la compu", "quick", {"kind": "apagado", "action": "shutdown", "minutes": 60}),
    ("apaga la compu a las 11", "quick", {"kind": "apagado", "action": "shutdown", "at": "11:00", "loose": True}),
    ("cancela el apagado", "quick", {"kind": "apagado_no"}),
    ("pon un timer de 5 minutos", "set_timer", {"minutes": 5, "text": "se acabó el tiempo"}),
    ("ponme un timer de una hora y media para el pastel", "set_timer", {"minutes": 90, "text": "el pastel"}),
    ("recuérdame en una hora sacar la ropa", "set_timer", {"minutes": 60, "text": "sacar la ropa"}),
    ("recuérdame llamar a mamá en media hora", "set_timer", {"minutes": 30, "text": "llamar a mamá"}),
    ("recuérdame mañana a las 8 llevar la tarea", "set_timer", {"at": "08:00", "day": "mañana", "text": "llevar la tarea"}),
    ("recuérdame mañana a las 7:30 de la noche ver el juego", "set_timer", {"at": "19:30", "day": "mañana", "text": "ver el juego"}),
    ("pon el modo oscuro", "quick_pc", {"kind": "tema", "dark": True}),
    ("cierra la pestaña", "quick_pc", {"kind": "pestana", "do": "cierra"}),
    ("cierra la ventana", "quick_pc", {"kind": "ventana", "do": "cierra"}),
    ("pon la ventana a la izquierda", "quick_pc", {"kind": "ventana", "do": "izquierda"}),
    ("pasa discord al otro monitor", "quick_pc", {"kind": "ventana", "do": "monitor", "name": "discord"}),
    ("pon chrome en pantalla completa", "quick_pc", {"kind": "ventana", "do": "maximiza", "name": "chrome"}),
    ("apaga el bluetooth", "quick_pc", {"kind": "ajustes", "page": "bluetooth"}),
    ("sube spotify al 80", "app_volume", {"app": "spotify", "action": "set", "percent": 80}),
    ("está muy bajito", "volume", {"action": "up", "percent": 15}),
    ("se oye muy fuerte", "volume", {"action": "down", "percent": 15}),
    ("busca en youtube minecraft hardcore", "open_url", {"url": "https://www.youtube.com/results?search_query=minecraft+hardcore"}),
])
def test_everyday_orders_need_no_model(said, tool, args):
    assert despachar(said) == [{"function": {"name": tool, "arguments": args}}]


@pytest.mark.parametrize("said", [
    "ayer apagué la compu en 30 minutos", "mi mamá me dijo que le pusiera un timer de 5 minutos al pastel", "qué canción me recomiendas", "está muy fuerte el sol",
    "cuánta batería dura un iphone", "cómo está tu mamá", "me quedé sin batería", "tiré un dado y perdí", "quién canta mejor", "sube el volumen al 80", "pon el brillo al 50",
    "qué día es navidad", "cuánto espacio ocupa minecraft", "la ventana está abierta", "pon musica", "cierra discord", "apaga la compu", "recuérdame sacar la ropa", "",
])
def test_talk_and_other_orders_are_left_alone(said):
    assert wants(said) is None


@pytest.mark.parametrize("said", ["apaga la compu cuando termine la descarga", "apaga la compu al rato", "reinicia la compu mañana"])
def test_a_later_shutdown_never_becomes_a_shutdown_now(said):
    assert despachar(said) is None


@pytest.mark.parametrize(("span", "mins"), [("5 minutos", 5), ("una hora", 60), ("media hora", 30), ("dos horas y media", 150), ("una hora y 20 minutos", 80), ("30 segundos", 0.5), ("cuarenta y cinco minutos", 45)])
def test_spans(span, mins):
    assert minutes(span) == pytest.approx(mins)


def test_human_times():
    assert human(90) == "1 hora y 30 minutos" and human(1) == "1 minuto" and human(2.5) == "2 minutos y 30 segundos"


class Pc(MagicMock):
    pass


@pytest.fixture
def box(tmp_path):
    pc = Pc()
    pc.folder.side_effect = lambda k: tmp_path / k
    pc.windows.return_value = [Window(7, "YouTube - Chrome", "chrome.exe"), Window(9, "Discord", "Discord.exe")]
    pc.window_rect.return_value = (100, 100, 800, 600)
    out = Toolbox(pc, notes_dir=tmp_path / "notas", now=lambda: NOW)
    out.quick.rng = random.Random(1)
    m = out.quick.machine = MagicMock()
    m.memory.return_value = (12 * 1024**3, 32 * 1024**3)
    m.cpu.return_value = 12.0
    m.hogs.return_value = [("chrome", 3 * 1024**3)]
    m.disks.return_value = [("C", 50 * 1024**3, 200 * 1024**3), ("D", 300 * 1024**3, 900 * 1024**3)]
    m.batteries.return_value = [{"name": "Audífonos WH", "level": 80}, {"name": "Mouse MX", "level": 40}]
    m.front.return_value = 7
    m.areas.return_value = ((0, 0, 1920, 1040), [(0, 0, 1920, 1040), (0, -1080, 1920, 1040)])
    m.shutdown.return_value = True
    return out


async def yes(_q):
    return True


async def no(_q):
    return False


async def do(box, said, ask=yes, game=False):
    name, args = wants(said)
    return await box.run(name, args, game=game, ask=ask)


@pytest.mark.parametrize(("said", "want"), [
    ("qué día es hoy", "sábado 26 de diciembre de 2026"),
    ("cuánta ram estoy usando", "12 de 32 gigas"),
    ("qué está usando más memoria", "chrome con 3 gigas"),
    ("cómo está la compu", "procesador al 12%"),
    ("cuánto espacio me queda", "50 gigas libres en C y 300 gigas libres en D"),
    ("cuánta pila le queda al mouse", "Mouse MX: 40%."),
    ("cancela el timer", "No tienes ningún timer"),
])
async def test_answers(box, said, want):
    r = await do(box, said)
    assert r.ok and want in r.text


async def test_later_shutdown_asks_first_and_uses_the_right_time(box):
    assert "no la toco" in (await do(box, "apaga la compu en 30 minutos", no)).text
    box.quick.machine.shutdown.assert_not_called()
    await do(box, "apaga la compu en 30 minutos")
    box.quick.machine.shutdown.assert_called_once_with("/s", "/t", "1800")
    await do(box, "apaga la compu a las 11")
    assert box.quick.machine.shutdown.call_args.args == ("/s", "/t", str(4 * 3600))


async def test_timer_can_be_asked_about_and_removed(box):
    await do(box, "pon un timer de 5 minutos")
    assert "5 minutos" in (await do(box, "cuánto falta para que suene el timer")).text
    assert (await do(box, "cancela el timer")).ok
    await asyncio.sleep(0)
    assert "ningún timer" in (await do(box, "cuánto falta para el timer")).text


async def test_tomorrow_is_tomorrow_even_if_the_hour_is_still_ahead(box):
    await do(box, "recuérdame mañana a las 8 de la noche ver el juego")
    assert [d for d, _ in box.pending.values()] == [datetime(2026, 12, 27, 20, 0)]
    for t in list(box.timers):
        t.cancel()


async def test_windows_move_and_can_be_undone(box):
    await do(box, "pon la ventana a la derecha")
    assert box.pc.window_move.call_args.args == (7, 960, 0, 960, 1040)
    await do(box, "pasa discord al otro monitor")
    assert box.pc.window_move.call_args.args == (9, 0, -1080, 1920, 1040)
    assert (await box.run("undo", {})).ok and box.pc.window_move.call_args.args == (9, 100, 100, 800, 600)


async def test_tab_keys_only_reach_a_browser(box):
    assert (await do(box, "cierra la pestaña")).ok
    box.pc.combo.assert_called_once_with(0x11, 0x57)
    box.quick.machine.front.return_value = 9
    assert not (await do(box, "cierra la pestaña")).ok and box.pc.combo.call_count == 1


async def test_a_fresh_program_is_shown_but_never_run(box, tmp_path):
    folder = tmp_path / "downloads"
    folder.mkdir()
    (folder / "juego.exe").write_bytes(b"x")
    assert "solo te abrí la carpeta" in (await do(box, "abre lo último que descargué")).text
    box.pc.open_path.assert_called_once_with(folder)


async def test_bin_and_microphone_wait_for_a_yes(box):
    await do(box, "vacía la papelera", no)
    await do(box, "apaga el micrófono", no)
    box.quick.machine.empty_bin.assert_not_called()
    box.quick.machine.microphone.assert_not_called()


async def test_with_a_game_open_it_answers_but_does_not_touch_windows(box):
    assert (await do(box, "cuánta ram estoy usando", game=True)).ok
    assert (await do(box, "cierra la ventana", game=True)).blocked


async def test_song_playing_now(box):
    async def now():
        return {"now": "Un Verano Sin Ti - Bad Bunny"}

    box.spotify = SimpleNamespace(pages=lambda: [1], now=now)
    assert "«Un Verano Sin Ti», de Bad Bunny" in (await do(box, "qué canción es esta")).text


def test_the_model_never_sees_these_tools(box):
    assert not {"quick", "quick_pc", "quick_private"} & {s["function"]["name"] for s in box.specs()}


@pytest.mark.parametrize(("said", "private"), [("cuánta ram estoy usando", False), ("pon el modo oscuro", False), ("qué ip tengo", True), ("qué notas tengo", True), ("abre lo último que descargué", True)])
def test_only_personal_answers_stay_out_of_the_cloud_voice(box, said, private):
    assert box.tools[wants(said)[0]].private is private


async def test_the_brain_answers_without_any_model(make_brain, box, outbox):
    llm = MagicMock()
    brain = make_brain(llm, router=True, tools=box)
    await brain.respond_stream("cuánta ram estoy usando")
    assert llm.mock_calls == []
    said = [m for m in outbox if m.get("type") == "say"]
    assert "12 de 32 gigas" in said[-1]["text"] and not said[-1].get("private")
