import base64
import json
import threading
import urllib.error

import pytest

from sapo_prefs import cable, gemini, secrets, store, system, voicetest
from sapo_prefs.api import Api


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(cable, "reach", lambda timeout=0.6: None)
    return tmp_path


class Spy:
    def __init__(self, fail=None, hold=None):
        self.synth_calls = []
        self.played = []
        self.fail = fail
        self.hold = hold

    def synth(self, key, voice, text):
        self.synth_calls.append((key, voice, text))
        if self.hold:
            self.hold.wait(3)
        if self.fail:
            raise self.fail
        return b"RIFFfake"

    def play(self, data):
        self.played.append(data)


def make(spy, key="clave-falsa"):
    return Api(voice_test=voicetest.VoiceTest(synth=spy.synth, play=spy.play, key=lambda: key))


def run(api, voice=None):
    r = api.test_voice(voice)
    api._voice_test.wait()
    return r


def test_voices_are_the_gemini_list():
    assert len(system.GEMINI_VOICES) == 30
    assert "Zephyr" in system.GEMINI_VOICES
    assert store.effective()["voice"]["voice"] == "Zephyr"


def test_nothing_plays_until_button(sapo_home):
    spy = Spy()
    api = make(spy)
    assert spy.synth_calls == [] and spy.played == []
    assert api.test_voice_state() == {"state": "idle", "message": ""}


def test_one_wav_generated_and_played_once():
    spy = Spy()
    api = make(spy)
    r = run(api, "Kore")
    assert r == {"ok": True, "voice": "Kore"}
    assert spy.synth_calls == [("clave-falsa", "Kore", voicetest.TEXT)]
    assert spy.played == [b"RIFFfake"]
    assert api.test_voice_state() == {"state": "done", "message": "Listo."}


def test_uses_saved_voice_by_default():
    spy = Spy()
    api = make(spy)
    api.set("voice", "voice", "Puck")
    run(api)
    assert spy.synth_calls[0][1] == "Puck"


def test_runs_in_a_thread():
    spy = Spy(hold=threading.Event())
    api = make(spy)
    main = threading.get_ident()
    seen = []
    orig = spy.synth
    spy.synth = lambda *a: (seen.append(threading.get_ident()), orig(*a))[1]
    api._voice_test._synth = spy.synth
    assert api.test_voice("Leda")["ok"]
    assert api.test_voice_state()["state"] == "busy"
    assert api.test_voice("Leda") == {"ok": False, "error": "Ya estoy probando una voz."}
    spy.hold.set()
    api._voice_test.wait()
    assert seen and seen[0] != main and len(spy.played) == 1


@pytest.mark.parametrize("voice", ["ef_dora", "Nadie", ""])
def test_rejects_unknown_voice(voice):
    spy = Spy()
    r = make(spy).test_voice(voice)
    assert not r["ok"] and spy.synth_calls == []


def test_local_engine_is_not_tested():
    spy = Spy()
    api = make(spy)
    api.set("voice", "engine", "local")
    assert not api.test_voice("Zephyr")["ok"] and spy.synth_calls == []


def test_needs_key():
    spy = Spy()
    r = make(spy, key=None).test_voice("Zephyr")
    assert not r["ok"] and "key" in r["error"] and spy.synth_calls == []


def test_error_message_hides_key():
    spy = Spy(fail=gemini.VoiceError("falló con clave-falsa"))
    api = make(spy)
    run(api, "Zephyr")
    st = api.test_voice_state()
    assert st["state"] == "error" and "clave-falsa" not in st["message"] and spy.played == []


def test_unexpected_error_is_reported():
    api = make(Spy(fail=RuntimeError("x")))
    run(api, "Zephyr")
    assert api.test_voice_state()["state"] == "error"


def test_uses_stored_key(sapo_home):
    secrets.save_key("AIzaFalsa123")
    spy = Spy()
    api = Api(voice_test=voicetest.VoiceTest(synth=spy.synth, play=spy.play))
    run(api, "Zephyr")
    assert spy.synth_calls[0][0] == "AIzaFalsa123"


class Resp:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def audio(raw, mime="audio/L16;codec=pcm;rate=24000"):
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": mime, "data": base64.b64encode(raw).decode()}}]}}]}


def test_synth_wav_wraps_pcm(monkeypatch):
    seen = []

    def fake(req, timeout=0):
        seen.append(req)
        return Resp(audio(b"\x01\x00" * 2400))

    monkeypatch.setattr("urllib.request.urlopen", fake)
    wav = gemini.synth_wav("k", "Zephyr", "hola")
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE" and len(wav) == 44 + 4800
    assert int.from_bytes(wav[24:28], "little") == 24000
    body = json.loads(seen[0].data)
    assert body["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Zephyr"
    assert seen[0].get_header("X-goog-api-key") == "k"


def test_synth_wav_falls_back_on_next_model(monkeypatch):
    calls = []

    def fake(req, timeout=0):
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 503, "x", {}, None)
        return Resp(audio(b"\x01\x00" * 2400, "audio/L16;rate=16000"))

    monkeypatch.setattr("urllib.request.urlopen", fake)
    wav = gemini.synth_wav("k", "Zephyr", "hola")
    assert len(calls) == 2 and int.from_bytes(wav[24:28], "little") == 16000


def test_synth_wav_errors(monkeypatch):
    def denied(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 403, "x", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", denied)
    with pytest.raises(gemini.VoiceError, match="llave"):
        gemini.synth_wav("k", "Zephyr", "hola")

    def offline(req, timeout=0):
        raise urllib.error.URLError("x")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    with pytest.raises(gemini.VoiceError, match="internet"):
        gemini.synth_wav("k", "Zephyr", "hola")

    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: Resp({"candidates": []}))
    with pytest.raises(gemini.VoiceError):
        gemini.synth_wav("k", "Zephyr", "hola")


def test_effective_fits_voice_to_engine(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"voice": {"engine": "gemini", "voice": "ef_dora"}}), "utf-8")
    assert store.effective()["voice"]["voice"] == "Zephyr"
    (sapo_home / "config.json").write_text(json.dumps({"voice": {"engine": "local", "voice": "Zephyr"}}), "utf-8")
    assert store.effective()["voice"]["voice"] == "ef_dora"
    (sapo_home / "config.json").write_text(json.dumps({"voice": {"engine": "gemini", "voice": "kore"}}), "utf-8")
    assert store.effective()["voice"]["voice"] == "Kore"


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


def frog(line, spy=None):
    spy = spy or Spy()
    return Api(voice_test=voicetest.VoiceTest(synth=spy.synth, play=spy.play, key=lambda: "k", reach=lambda: line))


def test_open_frog_says_it_himself():
    spy, line = Spy(), Line([{"type": "speaking", "on": False}, {"type": "mouth", "level": 0.2}, {"type": "speaking", "on": True}, {"type": "speaking", "on": False}])
    api = frog(line, spy)
    assert api.test_voice("Kore", "  ¿Inútil   yo? ", "angry")["ok"]
    api._voice_test.wait()
    assert line.sent == [{"type": "try_voice", "text": "¿Inútil yo?", "mood": "angry"}]
    assert spy.synth_calls == [] and api.test_voice_state()["state"] == "done" and not line.open


def test_stop_hushes_the_frog():
    line = Line([{"type": "speaking", "on": True}])
    api = frog(line)
    api.test_voice("Kore")
    api.test_voice_stop()
    api._voice_test.wait()
    assert line.sent[-1] == {"type": "hush"} and api.test_voice_state()["state"] == "done"


def test_silent_frog_is_reported(monkeypatch):
    monkeypatch.setattr(voicetest, "START", 0.05)
    api = frog(Line([]))
    api.test_voice("Kore")
    api._voice_test.wait()
    assert api.test_voice_state()["state"] == "error"


def test_local_voice_needs_the_frog():
    line = Line([{"type": "speaking", "on": True}, {"type": "speaking", "on": False}])
    api = frog(line)
    api.set("voice", "engine", "local")
    assert api.test_voice("em_alex")["ok"]
    api._voice_test.wait()
    assert api.test_voice_state()["state"] == "done"
    closed = make(Spy())
    r = closed.test_voice("em_alex")
    assert not r["ok"] and "sapo" in r["error"] and closed.test_voice_state()["state"] == "idle"


def test_closed_frog_still_acts():
    spy = Spy()
    api = make(spy)
    api.test_voice("Kore", "Se borró, jajaja, todo.", "laugh")
    api._voice_test.wait()
    assert spy.synth_calls[0][2] == "[laughing] Se borró, [laughs], todo."


def test_gemini_tuning_is_saved(sapo_home):
    api = make(Spy())
    assert store.effective()["voice"]["gemini_pitch"] == 0.0
    assert api.set("voice", "gemini_pitch", 4)["ok"] and api.set("voice", "gemini_speed", 1.2)["ok"]
    assert not api.set("voice", "gemini_speed", 9)["ok"]
