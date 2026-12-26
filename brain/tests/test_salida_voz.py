import sys
import threading
import time

import numpy as np
import pytest

from sapo.voice.client import Output, open_output

RATE = 24000


class Stream:
    def __init__(self, **kw):
        self.kw = kw
        self.active = True

    def start(self):
        pass

    def abort(self):
        self.active = False

    close = abort

    def pull(self, frames):
        data = np.full((frames, 1), 9, dtype=np.float32)
        self.kw["callback"](data, frames, None, None)
        return data[:, 0]


class Sound:
    def __init__(self, apis):
        self.apis = apis
        self.made = []

    def query_hostapis(self):
        return [{"name": name, "default_output_device": dev} for name, dev in self.apis.items()]

    def OutputStream(self, **kw):
        self.made.append(Stream(**kw))
        return self.made[-1]


def speaker(**kw):
    sound = Sound({})
    return Output(sound, RATE, None, **kw), sound.made[0]


def write(out, samples):
    t = threading.Thread(target=out.write, args=(samples,), daemon=True)
    t.start()
    return t


def settle(out, t):
    while t.is_alive() and out.rest.size < out.limit:
        time.sleep(0.001)


@pytest.mark.parametrize(
    "apis,asked,used",
    [
        ({"MME": 5, "Windows DirectSound": 13, "Windows WASAPI": 20}, None, 13),
        ({"MME": 5, "Windows DirectSound": 13}, "Bocinas", "Bocinas"),
        ({"MME": 5, "Windows DirectSound": -1}, None, None),
        ({"ALSA": 0}, None, None),
    ],
)
def test_the_voice_opens_where_windows_can_move_it(monkeypatch, apis, asked, used):
    sound = Sound(apis)
    monkeypatch.setitem(sys.modules, "sounddevice", sound)
    open_output(asked)(RATE)
    assert sound.made[0].kw["device"] == used


def test_the_voice_goes_at_the_pace_of_the_speaker():
    out, stream = speaker()
    said = np.linspace(1, 2, RATE, dtype=np.float32)
    t = write(out, said)
    heard = []
    while t.is_alive():
        settle(out, t)
        if t.is_alive():
            heard.append(stream.pull(480))
    assert said.size - out.limit - 480 <= len(heard) * 480 <= said.size
    while out.rest.size:
        heard.append(stream.pull(480))
    heard = np.concatenate(heard)
    assert np.array_equal(heard[: said.size], said)
    assert not heard[said.size :].any()


def test_cutting_the_voice_drops_what_was_left():
    out, stream = speaker()
    t = write(out, np.ones(RATE, dtype=np.float32))
    settle(out, t)
    out.abort()
    t.join(2)
    assert not t.is_alive() and not out.active
    assert not stream.pull(480).any()


def test_a_speaker_that_stops_does_not_hang_the_voice():
    out, _ = speaker(patience=0.05)
    with pytest.raises(OSError):
        out.write(np.ones(RATE, dtype=np.float32))
    assert not out.active
