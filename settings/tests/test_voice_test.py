import json
import threading
from pathlib import Path

import pytest

from sapo_prefs import cable, secrets, store, system, voicetest
from sapo_prefs.api import Api

TALK = [{"type": "speaking", "on": False}, {"type": "mouth", "level": 0.2}, {"type": "speaking", "on": True}, {"type": "speaking", "on": False}]


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(cable, "reach", lambda timeout=0.6: None)
    return tmp_path


class Line:
    def __init__(self, msgs):
        self.msgs = list(msgs)
        self.sent = []
        self.open = True

    def send(self, msg):
        self.sent.append(msg)

    def read(self, wait):
        if self.msgs:
            return self.msgs.pop(0)
        threading.Event().wait(0.01)
        return None

    def close(self):
        self.open = False


def frog(line, key="k"):
    return Api(voice_test=voicetest.VoiceTest(key=lambda: key, reach=lambda: line))


def run(api):
    r = api.test_voice()
    api._voice_test.wait()
    return r


def test_only_steady_voices_are_offered():
    assert system.STEADY_VOICES == ["Zephyr", "Leda", "Iapetus", "Achird"]
    assert set(system.STEADY_VOICES) <= set(system.GEMINI_VOICES) and len(system.GEMINI_VOICES) == 30
    assert store.effective()["voice"]["voice"] == "Zephyr"


def test_every_offered_voice_is_described():
    js = (Path(system.__file__).parent / "ui" / "app.js").read_text("utf-8")
    block = js.split("const VOICES = {", 1)[1].split("};", 1)[0]
    assert all(f"{name}: [" in block for name in system.STEADY_VOICES + system.LOCAL_VOICES)


def test_a_voice_saved_before_still_works():
    api = frog(None)
    assert api.set("voice", "voice", "Kore")["ok"]
    assert store.effective()["voice"]["voice"] == "Kore"


def test_nothing_plays_until_button():
    line = Line(TALK)
    assert frog(line).test_voice_state() == {"state": "idle", "message": ""} and line.sent == []


def test_the_frog_says_it_himself():
    line = Line(TALK)
    api = frog(line)
    assert run(api) == {"ok": True}
    assert line.sent == [{"type": "try_voice", "text": voicetest.TEXT}]
    assert api.test_voice_state() == {"state": "done", "message": "Listo."} and not line.open


def test_one_at_a_time_and_stop_hushes():
    line = Line([{"type": "speaking", "on": True}])
    api = frog(line)
    assert api.test_voice()["ok"]
    assert api.test_voice() == {"ok": False, "error": "Ya estoy probando la voz."}
    api.test_voice_stop()
    api._voice_test.wait()
    assert line.sent[-1] == {"type": "hush"} and api.test_voice_state()["state"] == "done"


def test_closed_frog_is_asked_to_open():
    api = frog(None)
    r = api.test_voice()
    assert not r["ok"] and "Abre el sapo" in r["error"] and api.test_voice_state()["state"] == "idle"


def test_silent_frog_is_reported(monkeypatch):
    monkeypatch.setattr(voicetest, "START", 0.05)
    api = frog(Line([]))
    run(api)
    assert api.test_voice_state()["state"] == "error"


def test_lost_connection_is_reported():
    class Broken(Line):
        def send(self, msg):
            raise OSError("cerrado")

    api = frog(Broken([]))
    run(api)
    assert api.test_voice_state()["state"] == "error"


def test_only_gemini_needs_a_key():
    api = frog(Line(TALK), key=None)
    r = api.test_voice()
    assert not r["ok"] and "key" in r["error"]
    api.set("voice", "engine", "local")
    assert run(api)["ok"]


def test_uses_the_stored_key():
    secrets.save_key("AIzaFalsa123")
    assert run(Api(voice_test=voicetest.VoiceTest(reach=lambda: Line(TALK))))["ok"]


def test_muted_voice_is_not_tested():
    line = Line(TALK)
    api = frog(line)
    api.set("voice", "enabled", False)
    assert not api.test_voice()["ok"] and line.sent == []


def test_effective_fits_voice_to_engine(sapo_home):
    for saved, want in (({"engine": "gemini", "voice": "ef_dora"}, "Zephyr"), ({"engine": "local", "voice": "Zephyr"}, "ef_dora"), ({"engine": "gemini", "voice": "kore"}, "Kore")):
        (sapo_home / "config.json").write_text(json.dumps({"voice": saved}), "utf-8")
        assert store.effective()["voice"]["voice"] == want


def test_only_the_speed_can_be_tuned():
    api = frog(None)
    assert api.set("voice", "gemini_speed", 1.2)["ok"] and not api.set("voice", "gemini_speed", 9)["ok"]
    assert not api.set("voice", "gemini_pitch", 4)["ok"] and "gemini_pitch" not in store.effective()["voice"]
