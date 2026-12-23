import json

import pytest

from sapo_prefs import api, store


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_notice_settings(sapo_home):
    assert store.effective()["avisos"]["mensajes"] == "notch"
    assert store.update("avisos", "mensajes", "leer") == "leer"
    assert store.update("avisos", "silencio", ["Steam", "steam"]) == ["steam"]
    for key, bad in (("mensajes", "voz"), ("ia_limite", 10), ("segundos", 99), ("recordatorios", "no")):
        with pytest.raises(ValueError):
            store.update("avisos", key, bad)


def test_notice_apps(sapo_home):
    assert store.notice_apps() == []
    (sapo_home / "avisos_apps.json").write_text(json.dumps({"apps": ["Steam", "Discord", 4]}), "utf-8")
    assert store.notice_apps() == ["Discord", "Steam"]


def test_try_notice(sapo_home, monkeypatch):
    monkeypatch.setattr(api.cable, "reach", lambda: None)
    assert not api.Api().try_notice("ia")["ok"]
    sent = []

    class Line:
        send = sent.append
        read = close = lambda self, *a: None

    monkeypatch.setattr(api.cable, "reach", lambda: Line())
    assert api.Api().try_notice("ia")["ok"] and sent == [{"type": "try_notice", "source": "ia"}]
