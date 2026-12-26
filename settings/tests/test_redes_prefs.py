from pathlib import Path

import pytest
from sapo_prefs import api, redes, store

UI = Path(redes.__file__).parent / "ui"


def test_every_network_has_its_switch_and_its_door():
    html = (UI / "index.html").read_text("utf-8")
    assert set(redes.SITES) == set(store.DEFAULTS["redes"])
    for name in redes.SITES:
        assert f'data-net="{name}"' in html and f'data-bind="redes.{name}"' in html


def test_only_known_networks_open(monkeypatch):
    opened = []
    monkeypatch.setattr(redes.os, "startfile", opened.append, raising=False)
    monkeypatch.setattr(redes, "installed", lambda scheme: scheme == "discord")
    assert api.Api().network_open("discord")["ok"] and api.Api().network_open("x")["ok"]
    assert opened == ["discord://", "https://x.com/"]
    assert not api.Api().network_open("https://malo.com")["ok"] and len(opened) == 2


def test_the_switches_only_take_booleans():
    with pytest.raises(ValueError):
        store.clean("redes", "discord", "si") if hasattr(store, "clean") else store.update("redes", "discord", "si")
