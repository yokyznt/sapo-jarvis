import json
import re
import time

import pytest

from sapo_prefs import gemini, modelos, secrets, store
from sapo_prefs.api import Api


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SAPO_MODELS", str(tmp_path / "models"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    return tmp_path


@pytest.mark.parametrize("status, saved", [("ok", True), ("limit", True), ("bad", False), ("wait", False), ("net", False)])
def test_key_is_saved_only_if_google_accepts_it(home, monkeypatch, status, saved):
    monkeypatch.setattr(gemini, "probe", lambda key, timeout=12: (status, f"dijo {key}"))
    r = Api().setup_key(" llave-de-prueba ")
    assert r["ok"] is saved and secrets.has_key() is saved and "llave-de-prueba" not in json.dumps(r)


def test_odd_key_never_reaches_google(home, monkeypatch):
    monkeypatch.setattr(gemini, "probe", lambda *a: pytest.fail("no debió llamar"))
    for key in ("", "con espacio", "ñandú", "x" * 301):
        assert not Api().setup_key(key)["ok"]


def test_tour_state(home):
    assert store.effective()["startup"]["tour"] == "pendiente"
    assert Api().set("startup", "tour", "listo")["ok"] and not Api().set("startup", "tour", "otro")["ok"]


def test_tour_can_be_skipped():
    from sapo_prefs.app import UI

    html, js = (UI / "index.html").read_text("utf-8"), (UI / "app.js").read_text("utf-8")
    steps = re.findall(r'class="tour-step" data-step="(\w+)"', html)
    assert steps == json.loads(re.search(r"const TOUR = (\[.*?\]);", js).group(1))
    assert [int(n) for n in re.findall(r'<h1 id="tour-t(\d)"', html)] == list(range(len(steps)))
    assert html.split('class="tour-bar"')[1].split("</ol>")[0].count("<li>") == len(steps)
    assert 'id="tour-skip"' in html and '$("#tour-skip").onclick = tourEnd' in js


def test_window_fits_the_screen():
    from sapo_prefs.app import fit

    assert fit((0, 0, 1920, 1032)) == {"width": 1000, "height": 720, "x": 460, "y": 156}
    small = fit((0, 0, 1024, 720))
    assert small["x"] >= 0 and small["x"] + small["width"] <= 1024
    assert small["y"] >= 0 and small["y"] + small["height"] <= 720
    assert fit((0, -1080, 1920, -48))["y"] == -924
    assert fit((0, 0, 2880, 1728), 1.5)["x"] == 460


class Proc:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


def test_models_download(home):
    calls = []

    def spawn(args, **kw):
        calls.append((args, kw))
        return Proc()

    exe = home / "sapo-voice.exe"
    m = modelos.Models(spawn, lambda: exe)
    assert not m.state()["ready"] and not m.state()["running"]
    assert m.start()["running"] and m.start()["running"]
    assert len(calls) == 1 and calls[0][0] == [str(exe), "--descargar"] and calls[0][1]["creationflags"]
    folder = modelos.folder()
    status = folder / "descarga.json"
    status.write_text(json.dumps({"at": time.time(), "done": 50, "total": 200, "error": ""}), "utf-8")
    assert modelos.Models(spawn, lambda: exe).state()["percent"] == 25
    status.write_text(json.dumps({"at": time.time(), "done": 50, "total": 200, "error": "red"}), "utf-8")
    m.proc = Proc(1)
    assert "conexión" in m.state()["error"] and not m.state()["running"]
    for name, marker in modelos.NEEDED:
        (folder / name).mkdir()
        (folder / name / marker).write_bytes(b"x")
    assert m.state()["ready"]


def test_models_need_space_and_program(home, monkeypatch):
    assert not modelos.Models(None, lambda: None).start()["ok"]
    monkeypatch.setattr(modelos, "FREE", 10**18)
    assert "GB" in modelos.Models(None, lambda: home / "x.exe").start()["error"]
