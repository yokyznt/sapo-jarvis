import json
import time
import types

import pytest

from sapo_prefs import mic, system
from sapo_prefs.api import Api

DEVICES = [
    {"name": "Asignador de sonido Microsoft - Input", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 44100.0},
    {"name": "Microfono (USB Audio Device Pro Max)", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 44100.0},
    {"name": "Altavoces (Realtek)", "hostapi": 0, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 44100.0},
    {"name": "Microfono (USB Audio Device Pro Max)", "hostapi": 1, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 48000.0},
    {"name": "Microfono (USB Audio Device Pro", "hostapi": 2, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 48000.0},
    {"name": "Mic", "hostapi": 0, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 44100.0},
    {"name": "Mic 2", "hostapi": 2, "max_input_channels": 1, "max_output_channels": 0, "default_samplerate": 44100.0},
]


class Block(list):
    def __init__(self, value, n=800):
        super().__init__([[value] for _ in range(n)])


class FakeStream:
    made = []

    def __init__(self, **kw):
        self.kw = kw
        self.started = self.stopped = self.closed = False
        FakeStream.made.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def close(self):
        self.closed = True


def fake_sd(default_api=1):
    FakeStream.made = []
    return types.SimpleNamespace(
        default=types.SimpleNamespace(hostapi=default_api),
        query_devices=lambda i=None: DEVICES if i is None else DEVICES[i],
        InputStream=FakeStream,
    )


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_inputs_dedupe_keeping_default_hostapi():
    got = mic.input_devices(fake_sd(1))
    assert [d["index"] for d in got] == [3, 5, 6]
    assert got[0]["name"] == "Microfono (USB Audio Device Pro Max)"


def test_inputs_other_default_hostapi_and_short_names_kept():
    got = mic.input_devices(fake_sd(0))
    assert [d["index"] for d in got] == [1, 5, 6]


def test_pick_matches_truncated_name():
    sd = fake_sd(1)
    assert mic.pick("Microfono (USB Audio Device Pro", sd) == 3
    assert mic.pick("Mic", sd) == 5
    assert mic.pick("", sd) is None
    assert mic.pick("No existe", sd) is None


def test_audio_devices_uses_dedupe(monkeypatch):
    sd = fake_sd(1)
    monkeypatch.setitem(__import__("sys").modules, "sounddevice", sd)
    got = system.audio_devices()
    assert got["inputs"] == ["Microfono (USB Audio Device Pro Max)", "Mic", "Mic 2"]


@pytest.mark.parametrize("rms,low,high", [(0, 0, 0), (0.01, 0.3, 0.4), (0.05, 0.5, 0.6), (1.0, 1.0, 1.0)])
def test_level_mapping(rms, low, high):
    assert low <= mic.to_level(rms) <= high


def test_meter_opens_on_first_poll_and_reports_peak():
    sd = fake_sd(1)
    meter = mic.Meter(sd=sd)
    assert not meter.active()
    r = meter.level("Mic")
    assert r == {"ok": True, "level": 0.0}
    stream = FakeStream.made[0]
    assert stream.started and stream.kw["device"] == 5 and stream.kw["samplerate"] == 44100
    stream.kw["callback"](Block(0.1), 800, None, None)
    stream.kw["callback"](Block(0.01), 800, None, None)
    assert meter.level("Mic")["level"] == mic.to_level(0.1)
    assert meter.level("Mic")["level"] == 0.0
    assert len(FakeStream.made) == 1
    meter.stop()
    assert stream.stopped and stream.closed and not meter.active()


def test_meter_reopens_when_device_changes():
    meter = mic.Meter(sd=fake_sd(1))
    meter.level("Mic")
    meter.level("Mic 2")
    first, second = FakeStream.made
    assert first.closed and second.started and second.kw["device"] == 6
    meter.stop()


def test_meter_default_device_and_open_failure():
    meter = mic.Meter(sd=fake_sd(1))
    meter.level("")
    assert FakeStream.made[0].kw["device"] is None
    meter.stop()

    sd = fake_sd(1)

    def boom(**kw):
        raise OSError("sin micro")

    sd.InputStream = boom
    r = mic.Meter(sd=sd).level("Mic")
    assert r["ok"] is False and r["level"] == 0.0 and r["error"]


def test_meter_closes_itself_when_nobody_polls():
    meter = mic.Meter(sd=fake_sd(1), idle=0.2)
    meter.level("Mic")
    stream = FakeStream.made[0]
    deadline = time.time() + 3
    while meter.active() and time.time() < deadline:
        time.sleep(0.05)
    assert not meter.active() and stream.closed


def test_api_mic_level_uses_saved_mic_and_stop(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps({"voice": {"mic": "Mic 2"}}), "utf-8")
    api = Api(meter=mic.Meter(sd=fake_sd(1)))
    assert api.mic_level()["ok"]
    assert FakeStream.made[0].kw["device"] == 6
    assert api.mic_level("Mic")["ok"]
    assert FakeStream.made[1].kw["device"] == 5
    assert api.mic_stop() == {"ok": True}
    assert FakeStream.made[1].closed


def test_api_saves_mic_in_voice_section(sapo_home):
    api = Api(meter=mic.Meter(sd=fake_sd(1)))
    assert api.set("voice", "mic", "Mic 2")["ok"]
    assert json.loads((sapo_home / "config.json").read_text("utf-8"))["voice"]["mic"] == "Mic 2"
