import pytest

from sapo.brillo import BrilloError
from sapo.obs import ObsError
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


class FakeObs:
    def __init__(self, recording=False, scenes=("Charla", "Juego"), down=False):
        self.recording = recording
        self.scenes = list(scenes)
        self.log = []
        self.closed = 0
        self.down = down

    def __call__(self):
        if self.down:
            raise ObsError("no pude conectar")
        return self

    def request(self, kind, data=None):
        self.log.append((kind, data))
        if kind == "GetRecordStatus":
            return {"outputActive": self.recording}
        if kind == "StopRecord":
            return {"outputPath": "D:/rec/a.mkv"}
        if kind == "GetSceneList":
            return {"scenes": [{"sceneName": s} for s in self.scenes]}
        return {}

    def close(self):
        self.closed += 1


async def test_obs_grabar_y_parar(pc):
    obs = FakeObs()
    box = hacer(pc, obs=obs)
    assert (await box.run("obs_record", {"action": "start"})).text == "ok: empecé a grabar en OBS"
    assert ("StartRecord", None) in obs.log
    obs.recording = True
    assert (await box.run("obs_record", {"action": "start"})).text == "ya estoy grabando"
    assert "D:/rec/a.mkv" in (await box.run("obs_record", {"action": "stop"})).text
    obs.recording = False
    assert (await box.run("obs_record", {"action": "stop"})).text == "no estoy grabando nada"
    assert obs.closed == 4
    assert not (await box.run("obs_record", {"action": "x"})).ok


async def test_obs_escena(pc):
    obs = FakeObs()
    box = hacer(pc, obs=obs)
    assert (await box.run("obs_scene", {"name": "charla"})).text == "ok: escena Charla"
    assert ("SetCurrentProgramScene", {"sceneName": "Charla"}) in obs.log
    r = await box.run("obs_scene", {"name": "cocina"})
    assert not r.ok and "Charla, Juego" in r.text


async def test_obs_cerrado_responde_claro(pc):
    box = hacer(pc, obs=FakeObs(down=True))
    r = await box.run("obs_record", {"action": "start"})
    assert not r.ok and "¿está abierto?" in r.text


def test_obs_se_despacha():
    n = {"obs_record", "obs_scene"}
    assert despachar("empieza a grabar", n)[0]["function"] == {"name": "obs_record", "arguments": {"action": "start"}}
    assert despachar("deja de grabar", n)[0]["function"]["arguments"] == {"action": "stop"}
    assert despachar("cambia a la escena de charla", n)[0]["function"] == {"name": "obs_scene", "arguments": {"name": "charla"}}
