import base64
import json
from pathlib import Path

import pytest

from sapo_prefs import ia, secrets, store, system
from sapo_prefs.api import Api

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def code(**kw):
    data = {"provider": "claude", "name": "Laptop", "token": "t" * 40}
    data.update(kw)
    return "sapo-ia:" + base64.b64encode(json.dumps(data).encode()).decode()


def test_notch_defaults():
    pc = store.effective()["pc"]
    assert "notch_puntos" not in pc
    assert pc["notch_pos"] == "auto" and pc["notch_pegar"] is True
    assert pc["notch_opacidad"] == 1 and pc["notch_escala"] == 1 and pc["notch_auto_ocultar"] is False
    zones = pc["notch_layout"]
    assert set(zones) == {"izq", "der", "abajo"}
    flat = sum(zones.values(), [])
    assert len(flat) == len(set(flat))


@pytest.mark.parametrize("value", [
    {"izq": [], "der": []},
    {"izq": ["a"], "der": ["a"], "abajo": []},
    {"izq": ["A"], "der": [], "abajo": []},
    {"izq": ["a", "a"], "der": [], "abajo": []},
    {"izq": [f"w{i}" for i in range(13)], "der": [], "abajo": []},
    {"izq": [1], "der": [], "abajo": []},
    "x",
])
def test_layout_rejects(value):
    with pytest.raises(ValueError):
        store.validate("pc", "notch_layout", value)


def test_layout_accepts():
    v = {"izq": ["reloj"], "der": ["cpu", "ram_2"], "abajo": []}
    assert store.validate("pc", "notch_layout", v) == v


def test_layout_drops_retired():
    v = {"izq": ["reloj"], "der": ["semana"], "abajo": ["cerebro", "energia", "encendida"]}
    assert store.validate("pc", "notch_layout", v) == {"izq": ["reloj"], "der": [], "abajo": ["energia"]}


def test_pages_and_food():
    pc = store.effective()["pc"]
    assert pc["notch_paginas"] == list(store.PAGES)
    assert pc["notch_claude"] is True and pc["notch_codex"] is True
    assert pc["food"] == "normal" and pc["food_monitor"] == "auto"
    assert store.validate("pc", "notch_paginas", ["ia", "inicio"]) == ["ia", "inicio"]
    for bad in ([], ["ia", "ia"], ["otra"], "ia", [1]):
        with pytest.raises(ValueError):
            store.validate("pc", "notch_paginas", bad)
    for key, bad in (("food", "siempre"), ("food_monitor", "abajo"), ("notch_claude", "si")):
        with pytest.raises(ValueError):
            store.validate("pc", key, bad)


def test_default_widgets_exist():
    known = {w["id"] for w in json.loads((ROOT / "pc" / "notch_widgets.json").read_text("utf-8"))}
    assert set(sum(store.DEFAULTS["pc"]["notch_layout"].values(), [])) <= known


def test_pos_and_ranges():
    assert store.validate("pc", "notch_pos", "auto") == "auto"
    assert store.validate("pc", "notch_pos", {"x": 0.5, "y": 0}) == {"x": 0.5, "y": 0.0}
    assert store.validate("pc", "notch_pos", "centro") == "auto"
    for bad in ({"x": 2, "y": 0}, {"x": 0.1}, "otro", True):
        with pytest.raises(ValueError):
            store.validate("pc", "notch_pos", bad)
    for key, bad in (("notch_opacidad", 0.1), ("notch_opacidad", 2), ("notch_escala", 0.5), ("notch_escala", 3)):
        with pytest.raises(ValueError):
            store.validate("pc", key, bad)


def test_puntos_dropped(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"pc": {"notch_puntos": True, "notch_color": "azul"}}))
    store.drop_legacy()
    assert json.loads((sapo_home / "config.json").read_text("utf-8")) == {"pc": {"notch_color": "azul"}}
    with pytest.raises(KeyError):
        store.validate("pc", "notch_puntos", True)


def test_notch_widgets_missing_and_present(tmp_path, monkeypatch):
    monkeypatch.setattr(system, "resource_root", lambda: tmp_path)
    assert system.notch_widgets() == []
    (tmp_path / "pc").mkdir()
    (tmp_path / "pc" / "notch_widgets.json").write_text(json.dumps([{"id": "reloj", "name": "Reloj", "desc": "Hora"}, {"x": 1}]))
    assert system.notch_widgets() == [{"id": "reloj", "name": "Reloj", "desc": "Hora"}]
    monkeypatch.setattr(system, "resource_root", lambda: tmp_path)
    assert Api().state()["notch_widgets"][0]["id"] == "reloj"


def test_ia_add_remove_encrypted(sapo_home):
    api = Api()
    r = api.ia_add(code())
    assert r["ok"] and r["ia"]["remote"][0]["name"] == "Laptop"
    raw = (sapo_home / "secrets.json").read_text("utf-8")
    assert "t" * 40 not in raw
    assert "t" * 40 not in json.dumps(r)
    assert secrets.load_ia()[0]["token"] == "t" * 40
    assert not (sapo_home / "config.json").exists() or "t" * 40 not in (sapo_home / "config.json").read_text("utf-8")
    api.ia_add(code(name="Laptop", token="u" * 40))
    assert len(secrets.load_ia()) == 1
    assert api.ia_remove(r["ia"]["remote"][0]["id"])["ia"]["remote"] == []
    assert "ia_accounts" not in json.loads((sapo_home / "secrets.json").read_text("utf-8"))


@pytest.mark.parametrize("bad", ["", "hola", "sapo-ia:@@@", "sapo-ia:" + base64.b64encode(b"[]").decode(), code(provider="gpt"), code(token="corto"), code(name="")])
def test_ia_add_rejects(bad):
    assert Api().ia_add(bad)["ok"] is False


def test_ia_command():
    api = Api()
    for p in ("claude", "codex"):
        r = api.ia_command(p)
        assert r["ok"] and "sapo-ia:" in r["command"] and "powershell" in r["command"]
    assert api.ia_command("x")["ok"] is False


def test_ia_state_reads_usage(sapo_home):
    (sapo_home / "ia.json").write_text(json.dumps({"accounts": [{"name": "a", "provider": "claude", "five_hour": 3}]}))
    assert ia.state()["usage"][0]["five_hour"] == 3
