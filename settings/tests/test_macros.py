import json

import pytest

from sapo_prefs import store
from sapo_prefs.api import Api


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def read(home):
    return json.loads((home / "config.json").read_text("utf-8"))


def test_macros_default_empty():
    assert store.lists()["macros"] == []


def test_save_and_normalize(sapo_home):
    got = store.update_list("macros", [{"frase": "  Modo   trabajo ", "pasos": [" abre spotify ", "", "baja el volumen"]}])
    assert got == [{"frase": "Modo trabajo", "pasos": ["abre spotify", "baja el volumen"]}]
    assert read(sapo_home)["macros"] == got
    assert store.lists()["macros"] == got


def test_keeps_other_sections(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"pc": {"skin": "rosa"}, "futuro": 1}), "utf-8")
    store.update_list("macros", [{"frase": "hola mundo", "pasos": ["di hola"]}])
    data = read(sapo_home)
    assert data["pc"] == {"skin": "rosa"} and data["futuro"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        [{"frase": "ab", "pasos": ["x"]}],
        [{"frase": "a" * 61, "pasos": ["x"]}],
        [{"frase": "valida", "pasos": []}],
        [{"frase": "valida", "pasos": ["  "]}],
        [{"frase": "valida", "pasos": ["p"] * 9}],
        [{"frase": "valida", "pasos": "abre"}],
        [{"frase": "¡Modo Noche!", "pasos": ["x"]}, {"frase": "modo noche", "pasos": ["y"]}],
        [{"frase": "???", "pasos": ["x"]}],
        [{"frase": f"macro número {i}", "pasos": ["x"]} for i in range(21)],
        ["texto"],
        "no",
    ],
)
def test_rejects_invalid(bad, sapo_home):
    with pytest.raises(ValueError):
        store.update_list("macros", bad)
    assert not (sapo_home / "config.json").exists()


def test_limits_are_inclusive():
    ok = [{"frase": f"macro número {i}", "pasos": ["x"] * 8} for i in range(20)]
    assert len(store.update_list("macros", ok)) == 20
    assert store.update_list("macros", [{"frase": "abc", "pasos": ["x"]}, {"frase": "a" * 60, "pasos": ["x"]}])


def test_effective_skips_bad_entries(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"macros": [{"frase": "ok bien", "pasos": ["a"]}, {"frase": "x", "pasos": []}, {"frase": "OK, bien", "pasos": ["b"]}, 3]}), "utf-8")
    assert store.lists()["macros"] == [{"frase": "ok bien", "pasos": ["a"]}]


def test_api_set_list(sapo_home):
    api = Api()
    r = api.set_list("macros", [{"frase": "buenas noches", "pasos": ["bloquea la compu"]}])
    assert r["ok"] and r["value"][0]["frase"] == "buenas noches"
    assert api.state()["config"]["macros"] == r["value"]
    bad = api.set_list("macros", [{"frase": "x", "pasos": []}])
    assert not bad["ok"] and bad["error"]
    assert not api.set_list("nada", [])["ok"]
    assert api.state()["config"]["macros"] == r["value"]
