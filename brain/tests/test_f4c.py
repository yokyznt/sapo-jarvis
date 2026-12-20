import pytest

from sapo.brillo import BrilloError
from sapo.despacho import despachar, llamada
from sapo.tools import Toolbox
from tests.test_tools import NOW, FakePC, instant

class FakeBrillo:
    def __init__(self, level=50, fail=False):
        self.level = level
        self.fail = fail
        self.sets = []

    def get(self):
        if self.fail:
            raise BrilloError("este monitor no deja controlar el brillo desde aquí")
        return self.level

    def set(self, percent):
        if self.fail:
            raise BrilloError("este monitor no deja controlar el brillo desde aquí")
        self.sets.append(percent)
        self.level = percent


@pytest.fixture
def pc(tmp_path):
    return FakePC(tmp_path)


def hacer(pc, **kw):
    return Toolbox(pc, now=lambda: NOW, sleep=instant, **kw)


async def test_brillo_sube_baja_y_fija(pc):
    b = FakeBrillo(50)
    box = hacer(pc, brightness=b)
    assert (await box.run("brightness", {"action": "up"})).text == "brillo: 60%"
    assert (await box.run("brightness", {"action": "down", "percent": 80})).text == "brillo: 0%"
    assert (await box.run("brightness", {"action": "set", "percent": 150})).text == "brillo: 100%"
    assert (await box.run("brightness", {"action": "get"})).text == "brillo: 100%"
    assert not (await box.run("brightness", {"action": "set"})).ok
    assert not (await box.run("brightness", {"action": "x"})).ok


async def test_brillo_sin_soporte_responde_texto(pc):
    box = hacer(pc, brightness=FakeBrillo(fail=True))
    r = await box.run("brightness", {"action": "up"})
    assert r.ok and "no pude cambiar el brillo" in r.text


def test_brillo_se_despacha():
    nombres = {"brightness"}
    assert despachar("bájale al brillo", nombres)[0]["function"] == {"name": "brightness", "arguments": {"action": "down", "percent": 10}}
    assert despachar("pon el brillo al 50", nombres)[0]["function"]["arguments"] == {"action": "set", "percent": 50}
    assert llamada("sistema.brillo", {}) is None
