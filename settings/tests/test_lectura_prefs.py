import pytest

from sapo_prefs import api, lectura


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_who_gets_read_is_sealed(sapo_home):
    a = api.Api()
    assert lectura.state() == {"de": "personas", "si": [], "no": []}
    assert a.reading_set("si", ["Ana", " ana ", "Los Compas"])["reading"]["si"] == ["Ana", "Los Compas"]
    assert a.reading_set("no", ["ANA"])["reading"] == {"de": "personas", "si": ["Los Compas"], "no": ["ANA"]}
    assert a.reading_set("de", "elegidos")["ok"] and lectura.state()["de"] == "elegidos"
    assert b"Compas" not in (sapo_home / "lectura.json").read_bytes()
    for key, bad in (("de", "nadie"), ("si", "Ana"), ("otro", [])):
        assert not a.reading_set(key, bad)["ok"]
