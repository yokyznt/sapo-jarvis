import json

import pytest

from sapo_prefs import store
from sapo_prefs.api import Api


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_apps_default_empty():
    assert store.lists()["apps"] == []


def test_save_lowercases_and_keeps_macros(sapo_home):
    store.update_list("macros", [{"frase": "hola mundo", "pasos": ["di hola"]}])
    got = store.update_list("apps", [{"proceso": " OBS64.exe ", "accion": "callado"}, {"proceso": "excel.exe", "accion": "sin_comentarios"}, {"proceso": "game.exe", "accion": "ocultar"}])
    assert got[0] == {"proceso": "obs64.exe", "accion": "callado"}
    data = json.loads((sapo_home / "config.json").read_text("utf-8"))
    assert data["apps"] == got and data["macros"][0]["frase"] == "hola mundo"


@pytest.mark.parametrize(
    "bad",
    [
        [{"proceso": "", "accion": "callado"}],
        [{"proceso": r"C:\x\obs64.exe", "accion": "callado"}],
        [{"proceso": "obs64.exe", "accion": "gritar"}],
        [{"proceso": "obs64.exe"}],
        [{"proceso": "obs64.exe", "accion": "callado"}, {"proceso": "OBS64.EXE", "accion": "ocultar"}],
        [{"proceso": f"a{i}.exe", "accion": "callado"} for i in range(51)],
        ["obs64.exe"],
        {"obs64.exe": "callado"},
    ],
)
def test_rejects_invalid(bad, sapo_home):
    with pytest.raises(ValueError):
        store.update_list("apps", bad)
    assert not (sapo_home / "config.json").exists()


def test_api_exposes_and_saves(sapo_home):
    api = Api()
    r = api.set_list("apps", [{"proceso": "obs64.exe", "accion": "callado"}])
    assert r["ok"]
    assert api.state()["config"]["apps"] == [{"proceso": "obs64.exe", "accion": "callado"}]
    assert not api.set_list("apps", [{"proceso": "obs64.exe", "accion": "x"}])["ok"]
    assert api.state()["config"]["apps"] == r["value"]


