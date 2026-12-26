import sys
import threading
import types
from pathlib import Path

import numpy as np
import pytest

from sapo.energia import full_speed
from sapo.voice import engine
from sapo.voice.client import Listener
from sapo.voice.engine import RATE, WakeMatcher
from sapo.voice.fin import ORDEN, completes, continues, order, patience, unfinished
from sapo.voice.worker import Worker


@pytest.mark.parametrize("text", ["pausa la música", "qué hora es", "toma una captura de pantalla", "siguiente canción"])
def test_closed_orders_do_not_wait(text):
    assert order(text) == "cerrada"
    assert patience(text, 0.45) == ORDEN


@pytest.mark.parametrize("text", ["abre", "pon la", "abre la calculadora y", "busca", "pon música de"])
def test_half_said_orders_keep_waiting(text):
    assert unfinished(text)
    assert order(text) == ""
    assert patience(text, 0.45) is None


@pytest.mark.parametrize("text", ["cuéntame un chiste de gatos", "recuérdame en diez minutos sacar la basura", "apaga la computadora"])
def test_chat_and_delicate_orders_are_never_rushed(text):
    assert order(text) != "cerrada"


def test_vague_names_are_left_open():
    assert order("abre la carpeta") != "cerrada"
    assert order("abre todo") != "cerrada"


def test_continues_only_after_a_link():
    assert continues("y sube el volumen") == "sube el volumen"
    assert continues("sube el volumen") == ""
    assert continues("y") == ""


@pytest.mark.parametrize(("before", "late", "whole"), [
    ("sube el volumen.", "al cincuenta por ciento", "sube el volumen al cincuenta por ciento"),
    ("baja el brillo", "al treinta", "baja el brillo al treinta"),
    ("pon música", "de Luis Miguel", "pon música de Luis Miguel"),
    ("abre YouTube", "en Chrome", "abre YouTube en Chrome"),
])
def test_late_detail_joins_the_order(before, late, whole):
    assert completes(before, late) == whole


@pytest.mark.parametrize(("before", "late"), [
    ("abre YouTube", "en la cocina"),
    ("abre Discord", "en Chrome"),
    ("qué hora es", "en la cocina"),
    ("sube el volumen", "de la tele de la sala"),
    ("sube el volumen", "mañana comemos"),
    ("", "al cincuenta por ciento"),
])
def test_other_talk_does_not_repeat_the_order(before, late):
    assert completes(before, late) == ""


def test_hint_waits_while_there_is_still_voice():
    vad = engine.Vad.__new__(engine.Vad)
    vad.turn, vad.hint = engine.Turn(0, RATE, RATE, False), (RATE, ORDEN)
    vad.quick, vad.silence, vad.long = 0.45, 0.8, 1.2
    vad.pos, vad.loud = RATE + RATE // 2, RATE + RATE // 2
    assert vad.hold() == 0.8
    vad.loud = RATE
    assert vad.hold() == ORDEN


def test_misheard_name_is_removed_from_the_order():
    listener, vad = ready("Sabu. Sube el volumen")
    assert listener.addressed("Sabu. Sube el volumen", True).rest == "Sube el volumen"


def test_worker_runs_in_order_and_reports_failures():
    worker = Worker("prueba")
    seen = []
    jobs = [worker.submit(seen.append, n) for n in range(5)]
    broken = worker.submit(lambda: 1 / 0)
    after = worker.submit(lambda: "sigo")
    assert after.result(2) == "sigo"
    assert [j.result(2) for j in jobs] == [None] * 5 and seen == list(range(5))
    with pytest.raises(ZeroDivisionError):
        broken.result(2)
    assert worker.thread is not None and worker.thread.daemon


def test_worker_skips_cancelled_jobs():
    worker = Worker("prueba")
    gate = threading.Event()
    worker.submit(gate.wait, 2)
    seen = []
    late = worker.submit(seen.append, 1)
    assert late.cancel()
    gate.set()
    worker.submit(lambda: None).result(2)
    assert seen == []


class Quiet:
    quick = 0.45

    def __init__(self, start, loud, pos):
        self.start, self.loud, self.pos = start, loud, pos
        self.closed = None
        self.cuts = 0

    def lull(self):
        return self.start, self.pos

    def candidate(self):
        return None

    def audio(self, a, b):
        return np.zeros(b - a, np.float32)

    def cut(self):
        self.cuts += 1
        self.closed = (self.start, self.pos)
        return [self.audio(self.start, self.pos)]


def ready(text, quiet=0.5):
    loud = 2 * RATE
    vad = Quiet(0, loud, loud + int(quiet * RATE))
    listener = Listener(vad, None, WakeMatcher("sapo"), precise=lambda samples: text)
    listener.woke = 0
    listener.foresee()
    listener.exact[2].result(2)
    return listener, vad


def test_complete_order_closes_the_turn_early():
    listener, vad = ready("sapo, pausa la música")
    assert len(listener.hurry()) == 1 and vad.cuts == 1
    assert listener.foreseen() == "sapo, pausa la música"


@pytest.mark.parametrize("text", ["sapo, abre la", "sapo, cuéntame un chiste", "sapo"])
def test_anything_else_waits_for_silence(text):
    listener, vad = ready(text)
    assert listener.hurry() == [] and vad.cuts == 0


def test_short_pause_is_not_enough():
    listener, vad = ready("sapo, pausa la música", quiet=0.2)
    assert listener.hurry() == []


def test_new_voice_discards_the_early_text():
    listener, vad = ready("sapo, pausa la música")
    vad.loud = vad.pos = vad.pos + RATE
    assert listener.hurry() == []
    vad.closed = (0, vad.pos)
    assert listener.foreseen() == ""


@pytest.mark.parametrize("text", ["Sabor. Pausa la música", "Sabón, pausa la música", "Pausa la música"])
def test_misheard_name_still_counts_once_it_woke(text):
    listener, vad = ready(text)
    hit = listener.addressed(text, True)
    assert hit.found and hit.rest.lower() == "pausa la música"
    assert not listener.addressed(text, False).found
    assert len(listener.hurry()) == 1


@pytest.mark.parametrize("text", ["zapatos nuevos para la fiesta", "mañana comemos en casa"])
def test_plain_talk_is_ignored_even_after_a_false_wake(text):
    listener, vad = ready(text)
    assert not listener.addressed(text, True).found


def test_reset_forgets_the_previous_turn():
    listener, vad = ready("sapo, pausa la música")
    vad.reset = lambda: None
    listener.peeked, listener.fired = (0, 900), 5
    listener.reset()
    assert (listener.woke, listener.fired, listener.peeked, listener.exact) == (None, None, (None, 0), None)
    vad.speaking = lambda: False
    assert [m["type"] for m in listener.tick()] == ["listening"]
    assert listener.tick() == []


def test_full_speed_turns_off_power_saving():
    assert full_speed() is (sys.platform == "win32")


def test_nothing_is_transcribed_ahead_without_the_wake_word():
    vad = Quiet(0, RATE, 2 * RATE)
    listener = Listener(vad, None, WakeMatcher("sapo"), precise=lambda samples: "no")
    listener.foresee()
    assert listener.exact is None


def test_whisper_without_cuda_libraries_falls_back(monkeypatch, tmp_path):
    class Model:
        def __init__(self, *args, **kw):
            pass

        def transcribe(self, *args, **kw):
            raise RuntimeError("Library cublas64_12.dll is not found or cannot be loaded")

    class Backup:
        def __init__(self, *args, **kw):
            self.ready, self.failed = True, ""

        def prepare(self, root):
            self.ready = True

        def load(self, download=True):
            pass

        def transcribe(self, samples, rate=RATE):
            return "respaldo"

    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    monkeypatch.setattr(engine, "PreciseStt", Backup)
    whisper = engine.WhisperStt(tmp_path, download=False)
    assert "cublas64_12" in whisper.failed
    assert whisper.name == "parakeet"
    assert whisper.transcribe(np.zeros(RATE, np.float32)) == "respaldo"


def test_light_hkdf_matches_the_rfc():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer"))
    try:
        import ligero
    finally:
        sys.path.pop(0)
    key = bytes.fromhex("0b" * 22)
    out = ligero.HKDF(ligero.SHA256(), 42, bytes.fromhex("000102030405060708090a0b0c"), bytes.fromhex("f0f1f2f3f4f5f6f7f8f9")).derive(key)
    assert out.hex() == "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865"
