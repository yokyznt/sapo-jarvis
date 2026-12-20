import json

import pytest

from sapo_prefs import store, system


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_skins_expose_preview_colors():
    skins = system.skins()
    ids = [s["id"] for s in skins]
    assert {"clasico", "noche", "hojita"} <= set(ids)
    for s in skins:
        for key in ("body", "outline", "cheek", "mouth", "accent"):
            assert s[key].startswith("#") and len(s[key]) == 7
        assert s["accessory"] in ("none", "moon", "sparkle", "leaf", "drop")


def test_every_skin_can_be_saved(sapo_home):
    for s in system.skins():
        store.update("pc", "skin", s["id"])
        assert json.loads((sapo_home / "config.json").read_text("utf-8"))["pc"]["skin"] == s["id"]
        assert store.effective()["pc"]["skin"] == s["id"]
