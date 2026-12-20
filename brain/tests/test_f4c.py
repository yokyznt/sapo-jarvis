import asyncio
import pytest

from sapo.brillo import BrilloError
from sapo.obs import ObsError
from sapo.despacho import despachar, llamada
from sapo.tools import Toolbox
from tests.test_tools import NOW, FakePC, instant, yes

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


def aplanar(r):
    return r.text


@pytest.fixture
def caja(pc, tmp_path):
    d = tmp_path / "disco"
    d.mkdir()
    return hacer(pc, extra_roots=[d])


def crear(pc, key, name, text="x"):
    p = pc.folder(key) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


async def test_buscar_en_carpetas_del_usuario(pc, caja):
    crear(pc, "documents", "Tarea de Historia.docx")
    crear(pc, "downloads", "tarea historia vieja.pdf")
    crear(pc, "downloads", "fotos.zip")
    r = await caja.run("file_search", {"query": "tarea de historia"})
    assert r.text.startswith("encontré 2:") and "Tarea de Historia.docx" in r.text
    r = await caja.run("file_search", {"query": "tarea", "folder": "descargas"})
    assert r.text.startswith("encontré 1:") and "documents" not in r.text
    assert "no encontré nada" in (await caja.run("file_search", {"query": "zzz"})).text
    assert not (await caja.run("file_search", {"query": "x", "folder": "marte"})).ok


async def test_copiar_no_pisa_ni_borra(pc, caja):
    src = crear(pc, "downloads", "fotos.zip", "abc")
    r = await caja.run("file_copy", {"source": "fotos", "dest": "documentos"})
    assert r.ok and (pc.folder("documents") / "fotos.zip").read_text() == "abc" and src.exists()
    again = await caja.run("file_copy", {"source": "fotos", "dest": "documentos"})
    assert not again.ok and "ya hay algo" in again.text


async def test_mover_pide_confirmar_y_se_deshace(pc, caja):
    src = crear(pc, "downloads", "reporte.docx", "r")
    r = await caja.run("file_move", {"source": "reporte", "dest": "escritorio"})
    assert "no confirmó" in r.text and src.exists()
    no = await caja.run("file_move", {"source": "reporte", "dest": "escritorio"}, ask=yes(False))
    assert "no confirmó" in no.text and src.exists()
    preguntas = []
    ok = await caja.run("file_move", {"source": "reporte", "dest": "escritorio"}, ask=yes(True, preguntas))
    assert ok.ok and not src.exists() and (pc.folder("desktop") / "reporte.docx").read_text() == "r"
    assert preguntas and "reporte.docx" in preguntas[0]
    back = await caja.run("file_undo", {})
    assert back.ok and src.exists() and not (pc.folder("desktop") / "reporte.docx").exists()
    assert not (await caja.run("file_undo", {})).ok


async def test_renombrar_conserva_extension_y_se_deshace(pc, caja):
    src = crear(pc, "documents", "examen.pdf")
    assert "no confirmó" in (await caja.run("file_rename", {"path": "examen", "new_name": "examen final"})).text
    assert src.exists()
    r = await caja.run("file_rename", {"path": "examen", "new_name": "examen final"}, ask=yes())
    assert r.ok and (pc.folder("documents") / "examen final.pdf").exists() and not src.exists()
    assert (await caja.run("file_undo", {})).ok and src.exists()


async def test_no_toca_rutas_fuera_ni_raices_ni_pisa(pc, caja, tmp_path):
    fuera = tmp_path / "fuera.txt"
    fuera.write_text("x")
    for args in ({"source": str(fuera), "dest": "escritorio"}, {"source": "documentos", "dest": "escritorio"}):
        r = await caja.run("file_move", args, ask=yes())
        assert not r.ok and fuera.exists()
    crear(pc, "documents", "a.txt")
    crear(pc, "desktop", "a.txt")
    r = await caja.run("file_move", {"source": str(pc.folder("documents") / "a.txt"), "dest": "escritorio"}, ask=yes())
    assert not r.ok and "ya hay algo" in r.text
    await caja.run("file_rename", {"path": str(pc.folder("documents") / "a.txt"), "new_name": "../x"}, ask=yes())
    assert (pc.folder("documents") / "x.txt").exists() and not (tmp_path / "x.txt").exists()


async def test_disco_d_y_privados(pc, caja, tmp_path):
    d = caja.archivos.extra[0]
    (d / "partida.mkv").write_text("v")
    assert "partida.mkv" in (await caja.run("file_search", {"query": "partida", "folder": "disco d"})).text
    crear(pc, "documents", ".env")
    assert "no encontré nada" in (await caja.run("file_search", {"query": "env"})).text


def test_archivos_se_despachan():
    n = {"file_search", "file_copy", "file_move", "file_rename"}
    assert despachar("busca mi tarea de historia", n)[0]["function"] == {"name": "file_search", "arguments": {"query": "tarea de historia"}}
    assert despachar("copia fotos a documentos", n)[0]["function"] == {"name": "file_copy", "arguments": {"source": "fotos", "dest": "documentos"}}
    assert despachar("mueve el reporte al escritorio", n)[0]["function"]["name"] == "file_move"
    assert despachar("renombra examen a examen final", n)[0]["function"] == {"name": "file_rename", "arguments": {"path": "examen", "new_name": "examen final"}}


async def test_listar_recordatorios(pc):
    gate = asyncio.Event()

    async def lento(_s):
        await gate.wait()

    box = Toolbox(pc, now=lambda: NOW, sleep=lento, brightness=FakeBrillo())
    assert (await box.run("list_timers", {})).text == "no tienes recordatorios pendientes"
    await box.run("set_timer", {"minutes": 5, "text": "sacar la pizza"})
    await box.run("set_timer", {"at": "07:30", "text": "junta"})
    r = await box.run("list_timers", {})
    assert r.text == "tienes 2: 08:05: sacar la pizza; 07:30 de mañana: junta"
    gate.set()
    await asyncio.sleep(0.05)
    assert (await box.run("list_timers", {})).text == "no tienes recordatorios pendientes"


def test_listar_recordatorios_se_despacha():
    assert despachar("qué recordatorios tengo", {"list_timers"})[0]["function"] == {"name": "list_timers", "arguments": {}}
