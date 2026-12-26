import json
from types import SimpleNamespace

import numpy as np
import pytest

from sapo.config import LiveConfig, VoiceConfig
from sapo.protocol import mouth, quiet, relayed
from sapo.voice.acting import LOUD, RATE, Level, loudness, soft
from sapo.voice.client import Speaker, build_voice, should_speak
from sapo.voice.speech import LIVE_READER, TtsCache, Voice, calm, live_setup, mouth_levels, reader


class FakeLocal:
    rate = 24000

    def __init__(self):
        self.calls = 0

    def synth(self, text):
        self.calls += 1
        return np.zeros(2400, dtype=np.float32), self.rate


def test_local_voice_does_not_read_tags():
    class Reads(FakeLocal):
        def synth(self, text):
            self.text = text
            return super().synth(text)

    local = Reads()
    Voice(local, lambda: "local").synth("[laughing] Hola, sapo.")
    assert local.text == "Hola, sapo." and local.calls == 1


def test_the_voice_is_always_asked_the_same_way():
    setup = live_setup("m", "Zephyr", reader("mexicano"))["setup"]
    assert setup["generationConfig"]["temperature"] == 0.0
    assert setup["systemInstruction"]["parts"][0]["text"] == LIVE_READER
    assert "el mismo tono, el mismo volumen" in LIVE_READER
    assert VoiceConfig().gemini_voice == "Zephyr"


def test_cache_roundtrip_and_limit():
    c = TtsCache(limit=60_000)
    s = np.linspace(-0.5, 0.5, 24000, dtype=np.float32)
    assert c.get("gemini", "Puck", "uno") is None
    c.put("gemini", "Puck", "uno", s, 24000)
    got, rate = c.get("gemini", "Puck", "uno")
    assert rate == 24000 and np.allclose(got, s, atol=1e-3)
    assert c.get("gemini", "Kore", "uno") is None
    for i in range(5):
        c.put("gemini", "Puck", f"frase {i}", s, 24000)
    assert c.size() <= 60_000
    assert c.get("gemini", "Puck", "frase 4") is not None


def test_mouth_levels_range_and_rate():
    rate = 24000
    t = np.arange(rate) / rate
    s = np.concatenate([np.sin(2 * np.pi * 200 * t) * 0.6, np.zeros(rate)]).astype(np.float32)
    levels = [lv for _, lv in mouth_levels(s, rate)]
    assert 59 <= len(levels) <= 61
    assert all(0.0 <= lv <= 1.0 for lv in levels)
    assert max(levels[:30]) > 0.8 and levels[-1] < 0.05


def test_speaker_emits_speaking_and_mouth():
    sent = []

    class Quiet(Speaker):
        def play(self, samples, rate):
            for _, lv in mouth_levels(samples, rate):
                self.on_mouth(mouth(lv))

    Quiet(FakeLocal(), on_mouth=sent.append).say("hola")
    kinds = [m["type"] for m in sent]
    assert kinds[0] == "speaking" and sent[0]["on"] is True
    assert kinds[-1] == "speaking" and sent[-1]["on"] is False
    assert kinds.count("mouth") >= 3 and sent[-2] == {"type": "mouth", "level": 0.0}


def test_should_speak_respects_quiet_and_replies(tmp_path):
    conf = LiveConfig(tmp_path / "config.json")
    now = 1000.0
    assert should_speak({"quiet": False, "asked": 0.0}, conf, now)
    assert not should_speak({"quiet": True, "asked": 0.0}, conf, now)
    assert should_speak({"quiet": True, "asked": now - 5}, conf, now)
    (tmp_path / "config.json").write_text(json.dumps({"voice": {"enabled": False}}), encoding="utf-8")
    assert not should_speak({"quiet": False, "asked": now}, conf, now)


def test_relay_messages_are_clean():
    assert relayed({"type": "mouth", "level": 3}) == {"type": "mouth", "level": 1.0}
    assert relayed({"type": "mouth", "level": "x"}) is None
    assert relayed({"type": "quiet", "on": True, "reason": "raro"}) == quiet(True, "game")
    assert relayed({"type": "croak", "kind": "inexistente"}) == {"type": "croak", "kind": "corto"}


def test_smooth_edges_no_jump_at_ends():
    from sapo.voice.client import smooth_edges
    s = np.full(2400, 0.8, dtype=np.float32)
    out = smooth_edges(s, 24000)
    assert out[0] == 0.0 and abs(out[-1]) < 1e-6
    assert np.abs(np.diff(out)).max() < 0.01
    assert out[1200] == pytest.approx(0.8)


@pytest.mark.parametrize("text,said", [
    ("¡Ay, qué miedo! ¿Qué fue ese ruido?", "Ay, qué miedo. ¿Qué fue ese ruido?"),
    ("¡¡Gol!!", "Gol."),
    ("¡Uy!... ya ni modo.", "Uy. ya ni modo."),
    ("¿¡Qué!? No.", "¿Qué? No."),
    ("¡Hola!, ¿cómo estás?", "Hola, ¿cómo estás?"),
    ("Son las 8:15, ya vete.", "Son las 8:15, ya vete."),
])
def test_shouts_are_read_calmly(text, said):
    assert calm(text) == said


def test_without_key_the_voice_is_always_the_local_one():
    key = {"v": None}
    voice = build_voice(SimpleNamespace(voz="ef_dora"), SimpleNamespace(voice=VoiceConfig()), lambda: key["v"])
    assert voice.engine() == "local"
    key["v"] = "k"
    assert voice.engine() == "gemini"


def speech(seconds, level, hz=180.0):
    t = np.arange(int(RATE * seconds)) / RATE
    return (np.sin(2 * np.pi * hz * t) * (0.55 + 0.45 * np.sin(6 * np.pi * t)) * level).astype(np.float32)


def leveled(samples, block=1920):
    return np.concatenate(list(Level().run(samples[i : i + block] for i in range(0, samples.size, block))))


@pytest.mark.parametrize("level", [0.15, 0.3, 0.6, 0.95])
def test_every_phrase_is_equally_loud(level):
    out = leveled(speech(2.0, level))
    assert out.size == 2 * RATE
    assert 20 * np.log10(loudness(out) / LOUD) == pytest.approx(0.0, abs=1.0)


def test_level_never_jumps_inside_a_phrase():
    x = np.concatenate([np.full(RATE, 0.1), np.full(RATE * 2, 0.4)]).astype(np.float32)
    db = 20 * np.log10(leveled(x) / x)[::480]
    assert np.abs(np.diff(db)).max() < 0.07 and db[0] - db[-1] > 3


def test_peaks_are_rounded_instead_of_cut():
    x = np.array([0.0, 0.5, -0.7, 1.2, 3.0, -3.0], dtype=np.float32)
    out = soft(x)
    assert np.array_equal(out[:3], x[:3])
    assert 0.8 < out[3] < out[4] < 0.98 and out[5] == -out[4]


@pytest.mark.parametrize("size", [0, 1, 479, 500, 30000])
def test_level_keeps_every_sample(size):
    assert sum(o.size for o in Level().run([np.zeros(size, dtype=np.float32)])) == size


def test_half_written_config_does_not_change_the_voice(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    good = json.dumps({"voice": {"gemini_voice": "Leda"}})
    path.write_text(good[:12], encoding="utf-8")
    naps = []

    def nap(seconds):
        naps.append(seconds)
        if len(naps) == 2:
            path.write_text(good, encoding="utf-8")

    monkeypatch.setattr("sapo.config.time", SimpleNamespace(sleep=nap))
    conf = LiveConfig(path)
    assert conf.voice.gemini_voice == "Leda" and len(naps) == 2
    path.write_text("", encoding="utf-8")
    assert not conf.poll() and conf.voice.gemini_voice == "Leda"
    path.write_text(json.dumps({"voice": {"gemini_voice": "Iapetus"}}), encoding="utf-8")
    assert conf.poll() and conf.voice.gemini_voice == "Iapetus"


def test_locked_config_is_read_again(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"voice": {"gemini_voice": "Leda"}}), encoding="utf-8")
    read, fails = type(path).read_text, [PermissionError("ocupado"), PermissionError("ocupado")]

    def locked(self, *args, **kw):
        if self == path and fails:
            raise fails.pop()
        return read(self, *args, **kw)

    monkeypatch.setattr(type(path), "read_text", locked)
    assert LiveConfig(path).voice.gemini_voice == "Leda" and not fails
