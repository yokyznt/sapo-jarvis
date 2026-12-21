from types import SimpleNamespace

import numpy as np

from sapo.voice import engine


class Model:
    def __init__(self, *segments):
        self.segments = segments
        self.kwargs = {}

    def transcribe(self, samples, **kwargs):
        self.kwargs = kwargs
        return iter(SimpleNamespace(text=t, no_speech_prob=p, avg_logprob=l) for t, p, l in self.segments), None


def stt(model):
    s = engine.WhisperStt.__new__(engine.WhisperStt)
    s.rec, s.backup, s.lock = model, None, engine.threading.Lock()
    return s


def test_whisper_forces_spanish_and_joins_segments():
    model = Model((" Ponme una canción", 0.01, -0.2), (" de Víctor Mendívil.", 0.02, -0.3))
    assert stt(model).transcribe(np.zeros(16000, np.float32)) == "Ponme una canción de Víctor Mendívil."
    assert model.kwargs["language"] == "es"


def test_whisper_drops_silence_hallucinations():
    assert stt(Model((" Gracias.", 0.9, -1.2))).transcribe(np.zeros(160, np.float32)) == ""
    assert stt(Model((" Subtítulos realizados por la comunidad de Amara.org", 0.1, -0.4))).transcribe(np.zeros(160, np.float32)) == ""
    assert stt(Model((" Sapo, Spotify, Discord.", 0.1, -0.4))).transcribe(np.zeros(160, np.float32)) == ""
    assert stt(Model((" Thank you.", 0.0, -0.5))).transcribe(np.zeros(160, np.float32)) == ""
    assert stt(Model((" All right.", 0.0, -1.47))).transcribe(np.zeros(160, np.float32)) == ""
    assert stt(Model((" 焦, Dyn, c.", 0.0, -0.3))).transcribe(np.zeros(160, np.float32)) == ""


def test_whisper_falls_back_to_parakeet():
    s = stt(None)
    s.backup = SimpleNamespace(ready=True, transcribe=lambda samples, rate: "hola sapo")
    assert s.ready and s.name == "parakeet"
    assert s.transcribe(np.zeros(160, np.float32)) == "hola sapo"
