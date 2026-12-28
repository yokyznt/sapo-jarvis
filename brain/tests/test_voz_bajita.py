import numpy as np
import pytest

from sapo.voice.client import Listener
from sapo.voice.engine import RATE, WINDOW, Boost, WakeMatcher


def tone(peak, seconds=1.0):
    return (peak * np.sin(np.arange(int(RATE * seconds)) * 2 * np.pi * 200 / RATE)).astype(np.float32)


def windows(samples):
    return [samples[i : i + WINDOW] for i in range(0, len(samples) - WINDOW + 1, WINDOW)]


@pytest.mark.parametrize(("peak", "least", "most"), [(0.02, 0.15, 0.21), (0.06, 0.25, 0.31), (0.6, 0.55, 0.61)])
def test_a_low_voice_is_raised_and_a_loud_one_is_left_alone(peak, least, most):
    boost = Boost()
    out = [boost(w) for w in windows(tone(peak))][-1]
    assert least <= float(np.abs(out).max()) <= most


def test_silence_stays_quiet_and_the_audio_is_not_touched():
    boost = Boost()
    quiet = tone(0.001)
    before = quiet.copy()
    assert max(float(np.abs(boost(w)).max()) for w in windows(quiet)) <= 0.011
    assert np.array_equal(quiet, before)


class OneShot:
    def feed(self, samples):
        return [samples]

    def flush(self):
        return []

    def reset(self):
        pass

    def speaking(self):
        return False


class Says:
    def __init__(self, text):
        self.text = text

    def transcribe(self, samples):
        return self.text


@pytest.mark.parametrize(("exact", "armed", "sent"), [("Oye, Sapo.", True, []), ("Oye, Sapo, abre Spotify.", False, ["abre Spotify"])])
def test_only_the_name_keeps_listening_when_the_quick_ear_heard_more(exact, armed, sent):
    ear = Listener(OneShot(), Says("Sapo hoy es"), WakeMatcher("sapo"), precise=lambda audio: exact, confirm=lambda audio: exact)
    out = ear.feed(np.zeros(RATE, dtype=np.float32))
    assert ear.armed is armed
    assert [m["text"] for m in out if m["type"] == "chat"] == sent
