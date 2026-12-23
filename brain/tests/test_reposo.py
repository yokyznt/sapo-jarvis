import threading

import numpy as np
import pytest

from sapo.energia import memory_load
from sapo.voice import client, engine
from sapo.voice.fin import bare, commands, doubtful, mend


@pytest.mark.parametrize(
    ("heard", "fixed"),
    [
        ("Sabre Discord", "abre Discord"),
        ("Sabrila calculadora", "abre la calculadora"),
        ("Sierra Spotify", "cierra Spotify"),
        ("Pony Música de Luis Miguel", "pon Música de Luis Miguel"),
        ("bajo el brillo", "baja el brillo"),
        ("Sable la calculadora", "abre la calculadora"),
    ],
)
def test_arregla_el_verbo_pegado_al_nombre(heard, fixed):
    assert mend(heard) == fixed


@pytest.mark.parametrize("text", ["", "qué hora es", "sobre la reunión de mañana", "sabes contar chistes", "abre la calculadora", "cuéntame de la sierra"])
def test_no_toca_lo_que_ya_se_entiende(text):
    assert mend(text) == text


def test_verbo_solo_espera_y_lo_dudoso_se_reconoce():
    assert bare("Sube.") and not bare("sube el volumen") and not bare("pausa")
    assert doubtful("la calculadora") and doubtful("Sabadek Discord")
    assert not doubtful("abre la calculadora") and not doubtful("cuéntame un chiste")
    assert commands("abre la") and not commands("la calculadora")


def precise():
    p = engine.PreciseStt.__new__(engine.PreciseStt)
    p.prepare(None)
    return p


def test_el_oido_preciso_se_duerme_y_despierta_solo(monkeypatch):
    p, opened = precise(), []

    class Stream:
        result = type("R", (), {"text": " hola "})()

        def accept_waveform(self, rate, samples):
            pass

    class Rec:
        def create_stream(self):
            return Stream()

        def decode_stream(self, stream):
            pass

    monkeypatch.setattr(engine.models, "model_path", lambda *a: "x")
    monkeypatch.setattr(p, "open", lambda path: opened.append(path) or Rec())
    p.asleep = True
    assert p.ready and p.cold
    assert p.transcribe(np.zeros(16, np.float32)) == "hola"
    assert not p.cold and len(opened) == 1
    assert not p.nap(60)
    assert p.nap(0) and p.ready and p.cold
    p.warm()
    p.waking.join(5)
    assert not p.cold and len(opened) == 2


def test_si_no_despierta_lo_dice_y_no_truena(monkeypatch):
    p = precise()

    def boom(*a):
        raise OSError("sin modelo")

    monkeypatch.setattr(engine.models, "model_path", boom)
    p.asleep = True
    assert p.transcribe(np.zeros(16, np.float32)) == ""
    assert "sin modelo" in p.failed and not p.ready and not p.nap(0)


def test_la_voz_no_se_duerme_hablando():
    t = engine.Tts.__new__(engine.Tts)
    t._tts, t._lock, t.busy, t.used = object(), threading.Lock(), 1, 0.0
    assert not t.nap(0)
    t.busy = 0
    assert t.nap(0) and t.cold


@pytest.mark.parametrize(("load", "after"), [(40, client.LONG_REST), (client.TIGHT, client.REST)])
def test_descansa_antes_si_falta_memoria(load, after):
    asked, naps = [], []

    class Stop(Exception):
        pass

    class Model:
        def nap(self, seconds):
            asked.append(seconds)
            return False

    def sleep(seconds):
        naps.append(seconds)
        if len(naps) > 1:
            raise Stop

    with pytest.raises(Stop):
        client.rest([Model()], sleep=sleep, load=lambda: load)
    assert asked == [after]


def test_lee_la_memoria_ocupada():
    assert 0 <= memory_load() <= 100
