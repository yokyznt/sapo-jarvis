import numpy as np
import pytest

from sapo.config import VoiceConfig
from sapo.voice import kws as kws_mod
from sapo.voice.client import Listener, build_kws

ort = pytest.importorskip("onnxruntime")
MODEL = kws_mod.locate("tools/wake/salida/oye_sapo.onnx")
pytestmark = pytest.mark.skipif(not MODEL.is_file(), reason="sin modelo oye_sapo.onnx")


@pytest.fixture(scope="module")
def spotter():
    return kws_mod.Kws(MODEL)


def test_loads(spotter):
    assert spotter.threshold == 0.9
    assert spotter.refractory == int(1.5 * 16000)
    assert len(spotter.feats) > 16


def test_silence_never_fires(spotter):
    spotter.reset()
    silence = np.zeros(1280, np.int16)
    assert not any(spotter.feed(silence) for _ in range(60))
    assert spotter.score < 0.9


def test_noise_never_fires(spotter):
    spotter.reset()
    rng = np.random.default_rng(1)
    for _ in range(40):
        assert not spotter.feed(rng.integers(-3000, 3000, 1600).astype(np.int16))


def test_float_blocks_and_odd_sizes(spotter):
    spotter.reset()
    spotter.feed(np.zeros(500, np.float32))
    assert spotter.clock == 0
    spotter.feed(np.zeros(780, np.float32))
    assert spotter.clock == 1280


def test_refractory(spotter):
    spotter.reset()
    spotter.threshold = 0.0
    try:
        hits = [spotter.feed(np.zeros(1280, np.int16)) for _ in range(40)]
    finally:
        spotter.threshold = 0.9
    fired = [i for i, h in enumerate(hits) if h]
    assert len(fired) >= 2
    assert all(b - a >= 19 for a, b in zip(fired, fired[1:]))


def test_missing_model_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        kws_mod.Kws(tmp_path / "no.onnx")


def test_config_parse():
    d = VoiceConfig.parse({})
    assert (d.wake_engine, d.wake_threshold) == ("texto", 0.9)
    v = VoiceConfig.parse({"wake_engine": " OWW ", "wake_model": "x.onnx", "wake_threshold": 0.7})
    assert (v.wake_engine, v.wake_model, v.wake_threshold) == ("oww", "x.onnx", 0.7)
    bad = VoiceConfig.parse({"wake_engine": "otro", "wake_threshold": 5, "wake_model": " "})
    assert (bad.wake_engine, bad.wake_threshold) == ("texto", 0.9)
    assert bad.wake_model == d.wake_model


class Conf:
    def __init__(self, voice):
        self.voice = voice


def test_build_falls_back(caplog):
    conf = Conf(VoiceConfig.parse({"wake_engine": "oww", "wake_model": "no/existe.onnx"}))
    with caplog.at_level("WARNING", logger="sapo.voice"):
        assert build_kws(conf) is None
    assert any("texto" in r.message for r in caplog.records)
    assert build_kws(Conf(VoiceConfig())) is None


class Fake:
    score = 0.99

    def __init__(self, hits):
        self.hits = list(hits)

    def feed(self, samples):
        return self.hits.pop(0) if self.hits else False


class Quiet:
    def feed(self, samples):
        return []

    def speaking(self):
        return False

    def flush(self):
        return []

    def reset(self):
        pass


def test_listener_arms_on_kws():
    t = [0.0]
    lis = Listener(Quiet(), None, None, clock=lambda: t[0], kws=Fake([True, True]))
    out = lis.feed(np.zeros(1600, np.float32))
    assert out == [{"type": "listening", "on": True}]
    assert lis.armed
    assert lis.feed(np.zeros(1600, np.float32)) == []
    t[0] = 100.0
    assert lis.feed(np.zeros(1600, np.float32)) == [{"type": "listening", "on": False, "soft": True}]


def test_listener_survives_kws_error():
    class Boom:
        def feed(self, samples):
            raise RuntimeError("x")

    lis = Listener(Quiet(), None, None, kws=Boom())
    assert lis.feed(np.zeros(1600, np.float32)) == []
    assert lis.kws is None


class Words:
    def __init__(self, segments):
        self.segments = list(segments)

    def feed(self, samples):
        return [self.segments.pop(0)] if self.segments else []

    def speaking(self):
        return False

    def flush(self):
        return []

    def reset(self):
        pass


class Said:
    def __init__(self, texts):
        self.texts = list(texts)

    def transcribe(self, samples):
        return self.texts.pop(0)


def test_wake_only_segment_keeps_listening():
    from sapo.voice.engine import WakeMatcher
    t = [0.0]
    seg = np.zeros(8000, np.float32)
    lis = Listener(Words([seg, seg]), Said(["oye sapo", "oye sapo qué hora es"]), WakeMatcher(), clock=lambda: t[0], kws=Fake([True]))
    first = lis.feed(np.zeros(1600, np.float32))
    assert first == [{"type": "listening", "on": True}]
    assert lis.armed
    t[0] = 1.0
    out = lis.feed(np.zeros(1600, np.float32))
    assert {"type": "listening", "on": False} in out
    assert any(m.get("type") == "chat" and "hora" in m["text"] for m in out)


def test_noise_while_armed_keeps_listening():
    from sapo.voice.engine import WakeMatcher
    t = [0.0]
    seg = np.zeros(8000, np.float32)
    lis = Listener(Words([seg]), Said([""]), WakeMatcher(), clock=lambda: t[0], kws=Fake([True]))
    lis.feed(np.zeros(1600, np.float32))
    t[0] = 1.0
    lis.feed(np.zeros(1600, np.float32))
    assert lis.armed
