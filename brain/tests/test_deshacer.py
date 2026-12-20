import pytest

from sapo.deshacer import Pila
from sapo.despacho import despachar
from sapo.tools import Toolbox

from .test_tools import NOW, FakePC, ToolLLM, instant, yes


class PCConVentanas(FakePC):
    def __init__(self, root):
        super().__init__(root)
        self.rects = {1: (10, 20, 800, 600), 2: (0, 0, 400, 300), 3: (5, 5, 500, 500)}

    def window_rect(self, hwnd):
        return self.rects[hwnd]

    def window_move(self, hwnd, x, y, w, h):
        self.calls.append(("move", hwnd, x, y, w, h))
        self.rects[hwnd] = (x, y, w, h)


@pytest.fixture
def pc(tmp_path):
    return PCConVentanas(tmp_path)


@pytest.fixture
def caja(pc):
    return Toolbox(pc, now=lambda: NOW, sleep=instant)


async def test_deshace_el_volumen_con_su_valor_anterior(caja, pc):
    await caja.run("volume", {"action": "set", "percent": 80})
    assert pc.level == 80
    r = await caja.run("undo", {})
    assert r.ok and pc.level == 50 and not pc.muted


async def test_deshace_el_silencio(caja, pc):
    await caja.run("volume", {"action": "mute"})
    assert pc.muted
    await caja.run("undo", {})
    assert not pc.muted and pc.level == 50


async def test_volumen_en_orden_inverso(caja, pc):
    for n in (60, 70, 80):
        await caja.run("volume", {"action": "set", "percent": n})
    for esperado in (70, 60, 50):
        await caja.run("undo", {})
        assert pc.level == esperado


async def test_consultar_volumen_no_se_apila(caja):
    await caja.run("volume", {"action": "get"})
    assert len(caja.pila) == 0
    r = await caja.run("undo", {})
    assert not r.ok and "nada que deshacer" in r.text


async def test_pila_de_diez(caja, pc):
    for n in range(1, 13):
        await caja.run("volume", {"action": "set", "percent": n})
    assert len(caja.pila) == 10
    for _ in range(10):
        assert (await caja.run("undo", {})).ok
    assert pc.level == 2
    assert not (await caja.run("undo", {})).ok


@pytest.mark.parametrize("action", ["minimize", "maximize"])
async def test_minimizar_y_maximizar_no_se_deshacen_y_lo_dice(caja, pc, action):
    await caja.run("volume", {"action": "set", "percent": 90})
    await caja.run("window", {"action": action, "title": "chrome"})
    r = await caja.run("undo", {})
    assert not r.ok and "no se deshace" in r.text and "chrome" in r.text.lower()
    assert pc.level == 90
    assert (await caja.run("undo", {})).ok and pc.level == 50


async def test_cerrar_no_se_deshace(caja, pc):
    await caja.run("close_window", {"title": "notas"}, ask=yes())
    r = await caja.run("undo", {})
    assert not r.ok and "no se deshace" in r.text
    assert ("window", 2, "close") in pc.calls and not any(c[0] == "window" and c[2] == "restore" for c in pc.calls)


async def test_cerrar_cancelado_no_apila(caja):
    await caja.run("close_window", {"title": "notas"}, ask=yes(False))
    assert len(caja.pila) == 0


async def test_minimizar_todo_no_se_deshace(caja):
    await caja.run("minimize_all", {})
    r = await caja.run("undo", {})
    assert not r.ok and "no se deshace" in r.text


async def test_mover_ventana_y_deshacer(caja, pc):
    r = await caja.run("move_window", {"title": "chrome", "x": 300, "y": 200})
    assert r.ok and pc.rects[1] == (300, 200, 800, 600)
    r = await caja.run("undo", {})
    assert r.ok and pc.rects[1] == (10, 20, 800, 600)


async def test_mover_ventana_inexistente(caja):
    r = await caja.run("move_window", {"title": "zzzz", "x": 1, "y": 1})
    assert not r.ok and len(caja.pila) == 0


async def test_deshacer_no_se_apila_a_si_mismo(caja, pc):
    await caja.run("volume", {"action": "set", "percent": 70})
    await caja.run("undo", {})
    assert not (await caja.run("undo", {})).ok


def test_pila_acotada():
    p = Pila(3)
    for i in range(5):
        p.meter(str(i))
    assert [p.sacar().texto for _ in range(3)] == ["4", "3", "2"] and p.sacar() is None


@pytest.mark.parametrize("frase", ["deshaz eso", "Deshaz eso", "regrésalo", "deshazlo sapo", "ctrl z"])
def test_frases_de_deshacer_van_directo(frase):
    assert despachar(frase, {"undo"}) == [{"function": {"name": "undo", "arguments": {}}}]


async def test_brain_deshace_por_voz(make_brain, outbox, caja, pc):
    brain = make_brain(ToolLLM([]), tools=caja, router=True)
    await brain.handle({"type": "chat", "text": "pon el volumen a 20"})
    assert pc.level == 20
    await brain.handle({"type": "chat", "text": "deshaz eso"})
    assert pc.level == 50
    await brain.handle({"type": "chat", "text": "regrésalo"})
    assert pc.level == 50
    assert outbox[-1]["type"] == "say"


async def test_brain_dice_que_no_se_deshace(make_brain, outbox, caja, pc):
    brain = make_brain(ToolLLM([]), tools=caja, router=True)
    await brain.handle({"type": "chat", "text": "maximiza chrome"})
    await brain.handle({"type": "chat", "text": "deshaz eso"})
    dichos = [m["text"] for m in outbox if m["type"] == "say"]
    assert "eso no se deshace" in dichos[-1]
    assert not any(c[0] == "window" and c[2] == "restore" for c in pc.calls)
