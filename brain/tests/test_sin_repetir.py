import time
import numpy as np
import pytest

from sapo.protocol import caption, relayed
from sapo.sinrepetir import Once, once, smooth
from sapo.voice.client import TAKES, Speaker
from sapo.voice.speech import GEMINI_RATE, TtsCache, cut_short, review, twice, whole

from .test_voice_stream import Dialer, FakeLive, FakeOut, FakeVoice, phrases_of, session_with


@pytest.mark.parametrize("text,want", [
    ("Pues que que te digo", "Pues que te digo"),
    ("Yo te aviso, yo te aviso cuando acabe.", "Yo te aviso cuando acabe."),
    ("Sí, sí, claro.", "Sí, claro."),
    ("Ja, ja, ja, qué risa.", "Ja, ja, ja, qué risa."),
    ("Marca 55 55 12.", "Marca 55 55 12."),
    ("Vete a Bora Bora.", "Vete a Bora Bora."),
    ("Poco a poco, paso a paso.", "Poco a poco, paso a paso."),
    ("Me gusta Python. Python es fácil.", "Me gusta Python. Python es fácil."),
    ("Va. Va. Ya quedó.", "Va. Ya quedó."),
    ("Si quieres, va; si no, no.", "Si quieres, va; si no, no."),
])
def test_words_are_never_said_twice_in_a_row(text, want):
    assert smooth(text) == want


def test_a_phrase_is_said_once_per_reply():
    fresh = Once()
    parts = ["Ya quedó.", "El lunes hay clase de mate.", "El martes hay clase de mate.", "Ya quedó.", "Ya quedó el recordatorio para mañana.", "Ya te quedó el recordatorio para mañana."]
    assert [p for p in map(fresh, parts) if p] == ["Ya quedó.", "El lunes hay clase de mate.", "El martes hay clase de mate.", "Ya quedó el recordatorio para mañana."]


def test_a_phrase_that_restarts_continues_where_it_was():
    fresh = Once()
    assert fresh("yo te aviso cuando acabe") and fresh("cuando acabe la descarga.") == "la descarga."
    assert once("Me gusta Python. Python es fácil.") == "Me gusta Python. Python es fácil."
    assert once("Claro que sí. Claro que sí. Va.") == "Claro que sí. Va."
    assert once("Sí hay clases mañana. No hay clases mañana.") == "Sí hay clases mañana. No hay clases mañana."


def talk(seed, seconds=1.5, speed=1.0):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(int(seconds / 0.1)):
        n = int(GEMINI_RATE * 0.1 * speed)
        t = np.arange(n) / GEMINI_RATE
        out.append(sum(rng.uniform(0.02, 0.2) * np.sin(2 * np.pi * f * t) for f in rng.uniform(150, 4000, 5)))
    return np.concatenate(out).astype(np.float32)


HUSH = np.zeros(int(GEMINI_RATE * 0.4), dtype=np.float32)


def test_audio_read_twice_keeps_only_the_first():
    once_said = talk(1)
    double = np.concatenate([HUSH, once_said, HUSH, talk(1, speed=1.06), HUSH])
    cut = twice(double)
    assert cut is not None and HUSH.size + once_said.size <= cut <= HUSH.size * 2 + once_said.size
    samples, grade = review("yo te aviso cuando acabe la descarga", double, "yo te aviso cuando acabe la descarga")
    assert samples.size == cut and grade == 1.0
    assert twice(np.concatenate([talk(1), HUSH, talk(2)])) is None
    assert twice(np.zeros(10, dtype=np.float32)) is None


@pytest.mark.parametrize("said,seconds,good", [
    ("yo te aviso cuando acabe.", 1.8, True),
    ("yo te aviso —", 1.8, False),
    ("yo te", 1.8, False),
    ("", 0.7, False),
    ("yo te yo te aviso cuando acabe.", 1.8, False),
])
def test_a_broken_phrase_is_noticed(said, seconds, good):
    assert (review("yo te aviso cuando acabe.", talk(3, seconds), said)[1] >= 1.0) is good


class Flaky(FakeLive):
    def __init__(self, bad):
        super().__init__()
        self.bad = bad
        self.last_said = ""

    def speak(self, text):
        self.calls.append((0.0, text))
        cut = len(self.calls) <= self.bad
        self.last_said = "yo te —" if cut else text
        yield talk(4, 0.6 if cut else 1.8)


@pytest.mark.parametrize("bad,calls,kept", [(0, 1, True), (1, 2, True), (9, TAKES, False)])
def test_a_broken_phrase_is_asked_again_before_it_sounds(bad, calls, kept):
    live, cache, out, sent = Flaky(bad), TtsCache(), FakeOut(), []
    spk = Speaker(FakeVoice(cache=cache), live=live, output=out, on_mouth=sent.append)
    spk.say_parts(["yo te aviso cuando acabe."])
    assert len(live.calls) == calls and bool(cache.items) is kept
    assert [m["type"] for m in sent].count("speaking") == 2
    assert [m["text"] for m in sent if m["type"] == "caption"] == ["yo te aviso cuando acabe."]


def test_caption_comes_with_each_phrase_and_its_length():
    sent = []
    spk = Speaker(FakeVoice(), live=FakeLive(seconds=0.6), output=FakeOut(), on_mouth=sent.append)
    spk.say_parts(["Es Canberra", "No es Sídney"])
    shown = [m for m in sent if m["type"] == "caption"]
    assert [m["text"] for m in shown] == ["Es Canberra", "No es Sídney"] and all(m["seconds"] == 0.6 for m in shown)


def test_two_connections_take_turns_and_keep_the_order():
    a, b = FakeLive({"uno dos.": 300, "cinco seis.": 900}, seconds=0.9, delay=0.05), FakeLive({"tres cuatro.": 600}, seconds=0.9, delay=0.01)
    out = FakeOut()
    Speaker(FakeVoice(), live=a, spare=b, output=out).say_parts(["uno dos.", "tres cuatro.", "cinco seis."])
    assert phrases_of(out) == [300, 600, 900]
    assert [t for _, t in a.calls] == ["uno dos.", "cinco seis."] and [t for _, t in b.calls] == ["tres cuatro."]
    a, b, out = FakeLive(fail=9), FakeLive({"uno dos.": 300}), FakeOut()
    Speaker(FakeVoice(), live=a, spare=b, output=out).say_parts(["uno dos."])
    assert phrases_of(out) == [300]


def test_caption_is_checked_before_it_reaches_the_body():
    assert relayed(caption("  hola   sapo ", 1.234)) == {"type": "caption", "text": "hola sapo", "seconds": 1.23}
    assert relayed({"type": "caption", "text": "x", "seconds": 10**9})["seconds"] == 120.0
    for bad in ({"text": "", "seconds": 1}, {"text": 4, "seconds": 1}, {"text": "a", "seconds": True}, {"text": "a", "seconds": float("nan")}):
        assert relayed({"type": "caption", **bad}) is None


def test_each_phrase_gets_a_clean_connection():
    dialer = Dialer()
    live = session_with(dialer, uses=1)
    live.later = lambda: None
    list(live.speak("uno"))
    list(live.speak("dos"))
    assert live.opens == 2 and dialer.made[0].closed


def test_a_retry_uses_the_free_connection_instead_of_queueing():
    class Slow(FakeLive):
        def speak(self, text):
            self.last_said = text
            yield from super().speak(text)

    class Once(Flaky):
        def speak(self, text):
            time.sleep(0.1)
            yield from super().speak(text)

    first, second, out = Once(1), Slow(seconds=0.9, delay=0.5), FakeOut()
    Speaker(FakeVoice(), live=first, spare=second, output=out).say_parts(["yo te aviso cuando acabe.", "tres cuatro."])
    assert [t for _, t in first.calls] == ["yo te aviso cuando acabe."] * 2
    assert [t for _, t in second.calls] == ["tres cuatro."]


@pytest.mark.parametrize("heard,good", [
    ("Mañana llueve en la tarde, llévate chamarra", True),
    ("manana yueve en la tarde llevate chamara", True),
    ("Mañana llueve en la tarde, llévate", False),
    ("Mañana llueve en la", False),
    ("chamarra", False),
    ("", False),
])
def test_the_whole_phrase_is_told_from_a_cut_one(heard, good):
    assert whole("Mañana llueve en la tarde, llévate chamarra.", heard) is good


def test_only_a_short_transcript_deserves_a_second_look():
    text = "yo te aviso cuando acabe."
    assert cut_short(text, "yo te aviso")
    assert not any(cut_short(text, said) for said in ("", "yo te aviso —", text, "otra cosa"))


@pytest.mark.parametrize("heard,calls", [("yo te aviso cuando acabe", 1), ("yo te aviso", TAKES), ("", TAKES)])
def test_a_complete_phrase_with_a_short_transcript_is_not_asked_again(heard, calls):
    class Short(FakeLive):
        def speak(self, text):
            yield from super().speak(text)
            self.last_said = "yo te aviso"

    live, out = Short(seconds=1.8), FakeOut()
    Speaker(FakeVoice(), live=live, output=out, hear=lambda samples: heard).say("yo te aviso cuando acabe.")
    assert len(live.calls) == calls and out.audio().size


@pytest.mark.parametrize("heard,calls", [("dime que traes en mente", 1), ("", 1), ("hoy estuve descansando bajo las hojas", TAKES)])
def test_an_answer_instead_of_the_text_is_asked_again(heard, calls):
    live = FakeLive(seconds=1.8)
    Speaker(FakeVoice(), live=live, output=FakeOut(), hear=lambda samples: heard).say("Dime qué traes en mente.")
    assert len(live.calls) == calls
