import json

import numpy as np
import pytest

from sapo.config import VoiceConfig
from sapo.protocol import ProtocolError, decode
from sapo.voice.client import Settled, Speaker
from sapo.voice.warp import Warp

RATE = 24000


def tone(seconds=2.0, hz=200.0):
    return (np.sin(2 * np.pi * hz * np.arange(int(RATE * seconds)) / RATE) * 0.4).astype(np.float32)


def through(samples, pitch, speed, block=1920):
    return np.concatenate(list(Warp(pitch, speed).run(samples[i : i + block] for i in range(0, samples.size, block))))


def pitch_of(samples):
    mid = samples[samples.size // 4 : samples.size // 4 + RATE // 2]
    return np.argmax(np.abs(np.fft.rfft(mid * np.hanning(mid.size)))) * RATE / mid.size


@pytest.mark.parametrize("pitch,speed", [(0, 1.3), (0, 0.75), (4, 1.0), (-4, 1.0), (6, 1.2), (8, 0.7), (-6, 1.5)])
def test_pitch_and_speed_are_independent(pitch, speed):
    out = through(tone(), pitch, speed)
    assert out.size / RATE == pytest.approx(2.0 / speed, abs=0.06)
    assert pitch_of(out) == pytest.approx(200 * 2 ** (pitch / 12), rel=0.02)
    body = out[2400:-2400]
    level = [np.sqrt(np.mean(body[i : i + 1200] ** 2)) for i in range(0, body.size - 1200, 1200)]
    assert min(level) > 0.8 * max(level)


def test_natural_is_untouched_and_blocks_do_not_matter():
    x = tone(0.5)
    assert np.array_equal(through(x, 0, 1), x)
    assert np.allclose(through(x, 3, 1.1, 777), through(x, 3, 1.1, 12000), atol=1e-4)


@pytest.mark.parametrize("size", [0, 1, 50, 900, 1500])
def test_tiny_audio_is_safe(size):
    out = np.concatenate([np.zeros(0), *Warp(5, 1.2).run([np.ones(size, dtype=np.float32) * 0.1])])
    assert np.isfinite(out).all() and out.size <= size


class Out:
    active = True

    def __init__(self):
        self.size = 0

    def write(self, data):
        self.size += len(data)

    def close(self):
        pass

    abort = close


class Voz:
    cache = None

    def __init__(self, engine):
        self.name = engine
        self.asked = []

    def engine(self):
        return self.name

    def human(self):
        return self.name == "gemini"

    def synth(self, text):
        self.asked.append(text)
        return tone(1.0), RATE


class Live:
    voice = "Zephyr"
    last_score = 1.0

    def __init__(self):
        self.said = []

    def speak(self, text):
        self.said.append(text)
        yield tone(1.0)


def test_local_engine_talks_with_the_local_voice():
    voz, live, out = Voz("local"), Live(), Out()
    Speaker(voz, live=live, output=lambda rate: out, tune=lambda: (0, 2.0)).say("Hola, jajaja.", mood="laugh")
    assert live.said == [] and voz.asked == ["Hola, jajaja."]
    assert out.size > RATE


def test_speed_reaches_the_speaker():
    sizes = []
    for speed in (1.0, 2.0):
        out = Out()
        Speaker(Voz("gemini"), live=Live(), output=lambda rate, out=out: out, tune=lambda speed=speed: (0, speed)).say("Hola.")
        sizes.append(out.size - RATE // 4)
    assert sizes[1] < 0.6 * sizes[0]


def test_config_reads_gemini_tuning_and_chosen_voice():
    v = VoiceConfig.parse({"voice": "Kore", "gemini_voice": "Puck", "gemini_pitch": 3, "gemini_speed": 9})
    assert (v.gemini_voice, v.gemini_pitch, v.gemini_speed) == ("Kore", 3.0, 1.0)
    assert VoiceConfig.parse({"voice": "ef_dora", "gemini_voice": "Puck"}).gemini_voice == "Puck"


def test_try_voice_message():
    msg = decode(json.dumps({"type": "try_voice", "text": " hola   sapo ", "mood": "angry"}))
    assert msg == {"type": "try_voice", "text": "hola sapo", "mood": "angry"}
    assert decode(json.dumps({"type": "try_voice", "text": "x", "mood": ["a"]}))["mood"] == "sarcastic"
    with pytest.raises(ProtocolError):
        decode(json.dumps({"type": "try_voice", "text": " "}))


def test_settled_waits_after_a_change():
    now, voice = [0.0], ["a"]
    s = Settled(lambda: voice[0], wait=90, clock=lambda: now[0])
    assert s()
    voice[0] = "b"
    assert not s()
    now[0] = 91
    assert s()
