import json

import pytest

from sapo_prefs import store, system


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_accessories_have_green_previews():
    items = system.accessories()
    ids = [s["id"] for s in items]
    assert ids[0] == "none" and {"gorro", "lentes", "corona", "mono", "audifonos", "leaf"} <= set(ids)
    for s in items:
        assert s["svg"].startswith("<svg")


def test_every_accessory_can_be_saved(sapo_home):
    for s in system.accessories():
        store.update("pc", "accessory", s["id"])
        assert json.loads((sapo_home / "config.json").read_text("utf-8"))["pc"]["accessory"] == s["id"]
        assert store.effective()["pc"]["accessory"] == s["id"]
