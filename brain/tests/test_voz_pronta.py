import queue
import threading
import time

import numpy as np
import pytest

from sapo.voice.client import Early, Speaker
from sapo.voice.speech import GEMINI_RATE, TtsCache, TtsError, begins
from .test_voice_stream import FakeOut, FakeVoice

TEXT = "Los pulpos tienen tres corazones y la sangre azul, y se meten por cualquier rendija."


class Streaming:
    def __init__(self, said=TEXT, seconds=6.0, stop_at=None, hold=None):
        self.said, self.seconds, self.stop_at, self.hold = said, seconds, stop_at, hold
        self.calls, self.partial, self.last_said, self.last_score = 0, "", "", 1.0

    def name(self):
        return "x"

    def speak(self, text):
        self.calls += 1
        self.partial = self.last_said = ""
        tone = 0.2 * np.sin(np.arange(int(GEMINI_RATE * self.seconds)) * 2 * np.pi * 220 / GEMINI_RATE).astype(np.float32)
        for i in range(0, tone.size, 4800):
            self.partial = self.said[: 10 + i // 400]
            if self.stop_at and i > self.stop_at * GEMINI_RATE:
                raise TtsError("se cortó")
            if self.hold and i > 2 * GEMINI_RATE:
                self.hold.wait(5)
            yield tone[i : i + 4800]
        self.last_said = self.said
        self.last_score = 1.0 if self.said == TEXT else 0.2


def run(live, cache=None):
    out, sent = FakeOut(), []
    spk = Speaker(FakeVoice(cache=cache), live=live, output=out, on_mouth=sent.append, patience=0.0)
    return spk, out, sent


def test_it_talks_before_the_whole_phrase_arrives():
    gate = threading.Event()
    spk, _, sent = run(Streaming(hold=gate))
    job = threading.Thread(target=spk.say_parts, args=([TEXT],), daemon=True)
    job.start()
    until = time.monotonic() + 4
    while time.monotonic() < until and not any(m["type"] == "speaking" and m["on"] for m in sent):
        time.sleep(0.01)
    early = any(m["type"] == "speaking" and m["on"] for m in sent)
    gate.set()
    job.join(10)
    assert early and [m["text"] for m in sent if m["type"] == "caption"] == [TEXT]


def test_an_early_start_is_kept_whole_and_not_repeated():
    cache = TtsCache()
    live = Streaming()
    spk, _, sent = run(live, cache)
    spk.say_parts([TEXT])
    assert live.calls == 1 and cache.items
    assert [m["on"] for m in sent if m["type"] == "speaking"] == [True, False]


def test_a_wrong_start_never_sounds_and_is_asked_again():
    live = Streaming(said="Hola, soy tu asistente y con gusto te ayudo en lo que quieras hoy mismo, dime.")
    seen = []
    spk, _, _ = run(live)
    blocks = queue.Queue()
    spk.once(TEXT, spk.gen, 0, Early(TEXT, blocks))
    while not blocks.empty():
        seen.append(blocks.get())
    assert seen == []


def test_a_break_after_starting_does_not_start_over():
    live = Streaming(stop_at=3.0)
    spk, _, sent = run(live)
    spk.say_parts([TEXT])
    assert live.calls == 1 and [m["on"] for m in sent if m["type"] == "speaking"] == [True, False]


@pytest.mark.parametrize(("said", "ok"), [("Los pulpos tienen tres", True), ("<noise> los pulpos, tienen tres cora", True), ("Los pulpos", False), ("Claro, los pulpos tienen", False), ("", False)])
def test_begins(said, ok):
    assert begins(TEXT, said) is ok
