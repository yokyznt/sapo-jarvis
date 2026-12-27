import ctypes
import json
from ctypes import wintypes

import pytest

from sapo_prefs import app, chrome, store, system
from sapo_prefs.api import Api


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def read_config(home):
    return json.loads((home / "config.json").read_text("utf-8"))


def test_new_defaults(sapo_home):
    cfg = store.effective()
    assert cfg["brain"]["chatty"] is False
    assert cfg["brain"]["ambient"] is True
    assert cfg["voice"]["listen"] == "siempre"
    assert cfg["voice"]["wake_engine"] == "texto"
    assert cfg["voice"]["wake_sense"] == 60
    assert cfg["voice"]["quiet_hours"] == ""
    assert cfg["pc"]["notch"] == "principal"


def test_new_keys_go_to_their_section(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"pc": {"futuro": 1}, "x": {"y": 2}}), "utf-8")
    api = Api()
    assert api.set("brain", "chatty", True)["ok"]
    assert api.set("voice", "wake_engine", "oww")["ok"]
    assert api.set("voice", "wake_sense", 80)["ok"]
    assert api.set("voice", "quiet_hours", "23:00-7:30")["value"] == "23:00-07:30"
    assert api.set("pc", "notch", "arriba")["ok"]
    data = read_config(sapo_home)
    assert data["brain"] == {"chatty": True}
    assert data["voice"] == {"wake_engine": "oww", "wake_sense": 80, "quiet_hours": "23:00-07:30"}
    assert data["pc"] == {"futuro": 1, "notch": "arriba"}
    assert data["x"] == {"y": 2}
    assert not (sapo_home / "config.json.tmp").exists()


@pytest.mark.parametrize("section,key,value", [
    ("voice", "wake_engine", "porcupine"),
    ("voice", "wake_sense", -1),
    ("voice", "wake_sense", 101),
    ("voice", "quiet_hours", "25:00-07:00"),
    ("voice", "quiet_hours", "23:00"),
    ("voice", "quiet_hours", "07:00-07:00"),
    ("voice", "listen", "a veces"),
    ("pc", "notch", "abajo"),
    ("brain", "chatty", "si"),
])
def test_new_keys_reject_bad_values(sapo_home, section, key, value):
    assert not Api().set(section, key, value)["ok"]
    assert not (sapo_home / "config.json").exists()


def test_quiet_hours_empty_turns_off(sapo_home):
    api = Api()
    api.set("voice", "quiet_hours", "22:15-06:00")
    assert api.set("voice", "quiet_hours", " ")["value"] == ""
    assert read_config(sapo_home)["voice"]["quiet_hours"] == ""


@pytest.mark.parametrize("mode,ambient", [("siempre", True), ("palabra", False), ("apagado", False), ("ptt", False)])
def test_listen_mode_maps_to_ambient(sapo_home, mode, ambient):
    (sapo_home / "config.json").write_text(json.dumps({"brain": {"vision": False}, "voice": {"mic": "x"}}), "utf-8")
    r = Api().set_listen(mode)
    assert r == {"ok": True, "value": mode, "ambient": ambient}
    data = read_config(sapo_home)
    assert data["brain"] == {"vision": False, "ambient": ambient}
    assert data["voice"] == {"mic": "x", "listen": mode}


def test_ptt_key_default_and_validation(sapo_home):
    assert store.effective()["voice"]["ptt_key"] == "F9"
    api = Api()
    assert api.set("voice", "ptt_key", "f10")["value"] == "F10"
    assert api.set("voice", "ptt_key", "Alt derecho")["value"] == "Alt derecho"
    assert api.set("voice", "ptt_key", "XBUTTON1")["value"] == "Botón lateral 1"
    for bad in ("Ctrl+Shift+Space", "ctrl shift espacio", "space", "F25", "", "a+b", "hola", "k", "Shift+K", "Ctrl+C", "Win+L", "Ctrl+Ctrl+J", "Ctrl+", "Alt+F4"):
        assert not api.set("voice", "ptt_key", bad)["ok"], bad
    assert read_config(sapo_home)["voice"]["ptt_key"] == "Botón lateral 1"


@pytest.mark.parametrize("given,kept", [
    ("ctrl+alt+j", "Ctrl+Alt+J"),
    ("Shift+Ctrl+k", "Ctrl+Shift+K"),
    ("alt + espacio", "Alt+Espacio"),
    ("control+f8", "Ctrl+F8"),
    ("ctrl+Botón lateral 2", "Ctrl+Botón lateral 2"),
    ("alt+inicio", "Alt+Inicio"),
])
def test_key_combinations_are_kept_in_one_form(sapo_home, given, kept):
    assert Api().set("voice", "ptt_key", given)["value"] == kept


def test_key_already_used_by_the_frog_says_so(sapo_home):
    r = Api().set("voice", "ptt_key", "Ctrl+Alt+S")
    assert not r["ok"] and "calma o despierta" in r["error"]


def test_listen_mode_rejects_unknown(sapo_home):
    assert not Api().set_listen("nunca")["ok"]
    assert not (sapo_home / "config.json").exists()


def test_listen_derived_from_ambient_when_missing(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"brain": {"ambient": False}}), "utf-8")
    assert store.effective()["voice"]["listen"] == "palabra"


def test_update_many_is_one_atomic_write(sapo_home, monkeypatch):
    calls = []
    real = store.write_json
    monkeypatch.setattr(store, "write_json", lambda p, d: (calls.append(1), real(p, d)))
    store.update_many([("voice", "listen", "palabra"), ("brain", "ambient", False)])
    assert len(calls) == 1
    with pytest.raises(ValueError):
        store.update_many([("voice", "listen", "palabra"), ("brain", "ambient", "no")])
    assert len(calls) == 1


def test_zephyr_is_offered():
    assert "Zephyr" in system.GEMINI_VOICES


def test_window_api_without_frame():
    api = Api()
    assert api.win("close") == {"ok": False}
    assert api.win_drag("caption") is False
    assert api.win_state() == {"maximized": False}


def test_maximize_fits_work_area():
    info = chrome.MINMAXINFO()
    chrome.fit_to_work_area(info, wintypes.RECT(0, -1080, 1920, 0), wintypes.RECT(0, -1080, 1920, -48))
    assert (info.ptMaxPosition.x, info.ptMaxPosition.y) == (0, 0)
    assert (info.ptMaxSize.x, info.ptMaxSize.y) == (1920, 1032)
    assert ctypes.sizeof(info) == 40


def test_page_embeds_local_fonts():
    html = app.page()
    assert "{{CSS}}" not in html and "{{JS}}" not in html
    assert html.count("@font-face") == 1
    assert "font/ttf;base64," in html
    assert "googleapis" not in html and "gstatic" not in html
