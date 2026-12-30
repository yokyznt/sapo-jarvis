import numpy as np
import pytest

from sapo.voice.client import Listener
from sapo.voice.engine import RATE, Vad, WakeMatcher
from sapo.voice.fin import mend, order


def burst(seconds, level=0.2):
    return np.full(int(seconds * RATE), level, dtype=np.float32)


class Lost:
    closed = (RATE, RATE * 2)

    def __init__(self, lead):
        self.lead = lead

    def before(self):
        return self.lead


class Ear:
    def __init__(self, whole, head):
        self.whole, self.head, self.size = whole, head, 0

    def transcribe(self, samples):
        return self.whole if samples.size > 1.5 * RATE else self.head


def hear(lead, whole, head):
    ear = Listener(Lost(lead), Ear(whole, head), WakeMatcher("sapo"))
    return [m["text"] for m in ear.handle(burst(2)) if m["type"] == "chat"]


@pytest.mark.parametrize("whole", ["pon música", "cómo andas", "ando bien aburrido"])
def test_a_name_the_detector_skipped_still_calls(whole):
    assert hear(burst(3), whole, "Sapo") == [whole]


@pytest.mark.parametrize("head", ["Pablo", "el sapo", "Sapo verde", "", "tapo"])
def test_another_sound_before_the_phrase_does_not_call(head):
    assert hear(burst(3), "pon música", head) == []


def test_talk_without_a_sound_before_is_left_alone():
    assert hear(None, "ando bien aburrido", "Sapo") == []


def test_the_sound_before_is_only_what_nobody_used_yet():
    vad = Vad.__new__(Vad)
    vad.offset, vad.floor = 0, 0
    vad.store = np.concatenate([burst(0.4), np.zeros(RATE // 2, np.float32), burst(1)])
    vad.size = vad.store.size
    start = int(0.9 * RATE)
    vad.closed = (start, vad.size)
    assert vad.before().size == vad.size
    vad.floor = RATE // 2
    assert vad.before() is None


def test_a_glued_music_order_is_split():
    assert order(mend("Ponmusica")) and mend("Ponmusica de Caifanes") == "pon música de Caifanes"
