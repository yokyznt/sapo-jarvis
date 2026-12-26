import numpy as np
import pytest

from sapo.animo import Temper, feeds, hears
from sapo.personality import Sentences, settle
from sapo.protocol import say
from sapo.voice import acting
from sapo.voice.client import Speaker

RATE = 24000


@pytest.mark.parametrize("text", ["eres un inútil", "pinche sapo", "Cállate la boca", "pendejo", "sapo feo", "no sirves para nada", "chinga tu madre", "eres una basura", "estás bien tonto"])
def test_insults_are_heard(text):
    assert hears(text) == "insult"


@pytest.mark.parametrize("text", ["¿qué significa pendejo?", "abre spotify", "soy un tonto", "mi jefe es un idiota", "¿estás en la barra fea?", "no eres tonto", "vacía la basura", "qué es una burra", "estoy solo en casa, pon música"])
def test_not_every_bad_word_is_for_him(text):
    assert hears(text) == ""


@pytest.mark.parametrize("text,key", [("me siento muy triste", "blue"), ("se murió mi perro", "blue"), ("perdón, me pasé", "sorry"), ("te quiero sapito", "love"), ("te voy a desinstalar", "threat"), ("ya no te quiero", "dumped"), ("nadie te quiere", "dumped"), ("jajajaja", "funny")])
def test_other_feelings(text, key):
    assert hears(text) == key


def test_temper_escalates_holds_grudge_and_forgives():
    now = [0.0]
    t = Temper(clock=lambda: now[0], lasts=60)
    assert t.feel("eres un inútil").key == "insult"
    again = t.feel("pinche sapo")
    assert (again.key, again.mood, again.times) == ("insult_again", "angry", 2)
    assert t.feel("qué hora es").mood == "annoyed"
    assert t.feel("perdón").key == "sorry"
    assert t.feel("qué hora es").key == ""
    t.feel("eres un inútil")
    now[0] = 61
    assert t.feel("qué hora es").key == ""


@pytest.mark.parametrize("text", ["toma una galleta", "ten sapito, una mosca", "te doy de comer", "come algo", "quieres una fresa", "te traje sushi", "perdón, toma una galleta"])
def test_offers_of_food(text):
    assert feeds(text)


@pytest.mark.parametrize("text", ["qué hago de comer", "toma una captura", "ten cuidado", "receta de galletas", "quieres jugar", "toma nota: comprar manzanas", "ya comí", "dónde venden sushi"])
def test_talk_about_food_is_not_an_offer(text):
    assert not feeds(text)


@pytest.mark.parametrize(
    ("text", "tender", "color"),
    [
        ("qué hora es", False, ""),
        ("jajajaja", False, ""),
        ("eres un inútil", False, "angry"),
        ("eres un inútil", True, "sad"),
        ("ya no te quiero", False, "sad"),
        ("me siento muy triste", False, "sad"),
        ("te voy a desinstalar", False, "scared"),
        ("te quiero sapito", False, "love"),
    ],
)
def test_what_you_say_picks_the_color(text, tender, color):
    t = Temper(clock=lambda: 0.0)
    t.feel(text, tender=tender)
    assert t.humor()[0] == color
    assert t.fed() == color and t.humor() == ("", 0.0)


async def test_food_makes_peace(make_brain):
    from tests.test_stream import StreamLLM

    brain = make_brain(StreamLLM(["[angry] Inútil tu contraseña."]))
    sent = []

    async def keep(msg):
        sent.append(msg)

    brain.send = keep
    await brain.handle({"type": "chat", "text": "eres un inútil"})
    assert [m["name"] for m in sent if m["type"] == "humor"] == ["angry"]
    await brain.handle({"type": "chat", "text": "toma una galleta"})
    assert sent[-1] == {"type": "feed"} and brain.temper.humor()[0] == "angry"
    await brain.handle({"type": "event", "name": "fed"})
    assert [m["name"] for m in sent if m["type"] == "humor"] == ["angry", ""]
    assert sent[-1]["type"] == "say" and sent[-1]["mood"] == "happy"


async def test_reconnecting_frog_recovers_its_color(make_brain):
    from tests.test_stream import StreamLLM

    brain = make_brain(StreamLLM([]))
    sent = []

    async def keep(msg):
        sent.append(msg)

    brain.send = keep
    await brain.handle({"type": "hello"})
    assert sent == []
    brain.temper.feel("ya no te quiero")
    await brain.handle({"type": "hello"})
    assert sent[0]["name"] == "sad" and sent[0]["seconds"] > 0


def test_tender_frog_gets_hurt():
    assert Temper().feel("eres un inútil", tender=True).mood == "sad"


def test_settle_keeps_the_feeling():
    assert settle("sarcastic", "angry") == "angry"
    assert settle("happy", "angry") == "happy"
    assert settle("sad", "sarcastic") == "sad"
    assert say("x", "angry")["mood"] == "angry"


async def test_insult_reaches_prompt_and_mood(make_brain):
    from tests.test_stream import StreamLLM

    llm = StreamLLM(["[sarcastic] Inútil tu contraseña."])
    brain = make_brain(llm)
    sent = brain.sent if hasattr(brain, "sent") else []
    await brain.handle({"type": "chat", "text": "eres un inútil"})
    assert "Te acaba de insultar" in llm.streams[0][-1]["content"]
    assert brain.feeling.mood == "angry"
    assert all(m.get("mood") == "angry" for m in sent if m.get("type") in ("say", "say_start"))


def test_pieces_split_laughs_from_words():
    assert acting.pieces("Se te borró, jajaja, y ni guardaste.") == [(False, "Se te borró,"), (True, "jajaja,"), (False, "y ni guardaste.")]
    assert acting.pieces("Jajajaja") == [(True, "Jajajaja")]
    assert acting.pieces("Trabaja en Jalisco con jamón.") == [(False, "Trabaja en Jalisco con jamón.")]


def tone(seconds, level=0.3):
    return (np.sin(np.arange(int(RATE * seconds)) * 0.05) * level).astype(np.float32)


def test_trim_is_safe_and_short():
    assert acting.trim(np.zeros(0, dtype=np.float32), 2.0).size == 0
    assert acting.trim(np.zeros(RATE, dtype=np.float32), 2.0).size == 0
    out = acting.trim(np.concatenate([np.zeros(RATE), tone(6)]), 2.0)
    assert 1.4 * RATE < out.size < 2.7 * RATE and abs(out[-1]) < 1e-3


def ha(times=8, on=0.12, off=0.1):
    return np.concatenate([np.concatenate([tone(on), np.zeros(int(RATE * off), dtype=np.float32)]) for _ in range(times)])


def bank(tmp_path, said="Ja, ja, ja.", want=2):
    return acting.Laughs(tmp_path, lambda: "Zephyr", lambda ask: (ha(), said), want=want)


def test_laughs_record_reload_and_vary(tmp_path):
    b = bank(tmp_path)
    assert b.get(2.0) is None
    assert b.add() and b.add() and b.full()
    again = bank(tmp_path)
    assert again.full() and again.get(2.0, 0.1) is not None
    first = again.last["Zephyr"]
    again.get(2.0)
    assert again.last["Zephyr"] != first


def test_laughs_reject_words(tmp_path):
    b = bank(tmp_path, said="Claro que sí, me río mucho")
    assert not b.add() and not b.takes("Zephyr")


class Live:
    last_score = 1.0

    def __init__(self, seconds=0.3):
        self.said = []
        self.seconds = seconds

    def name(self):
        return "m|Zephyr|lee"

    def speak(self, text):
        self.said.append(text)
        for _ in range(int(self.seconds * 10)):
            yield np.full(2400, 0.2, dtype=np.float32)


class Out:
    active = True

    def __init__(self):
        self.size = 0

    def write(self, data):
        self.size += len(data)

    def close(self):
        pass

    abort = close


class Mute:
    cache = None


def test_speaker_swaps_written_laugh_for_real_one(tmp_path):
    b = bank(tmp_path)
    b.add()
    live, out = Live(1.2), Out()
    Speaker(Mute(), live=live, output=lambda rate: out, laughs=b).say_parts(["Se te borró, jajaja, y ni guardaste."])
    assert live.said == ["Se te borró,", "y ni guardaste."]
    assert RATE * 2.7 < out.size < RATE * 4.0


def test_speaker_without_takes_skips_the_laugh(tmp_path):
    live = Live(0.9)
    Speaker(Mute(), live=live, output=lambda rate: Out(), laughs=bank(tmp_path)).say_parts(["Se te borró, jajaja."])
    assert live.said == ["Se te borró."]


def test_laughs_are_as_loud_as_the_voice(tmp_path):
    b = acting.Laughs(tmp_path, lambda: "Zephyr", lambda ask: (ha() * 0.4, "Ja, ja, ja."), want=1)
    assert b.add()
    assert 20 * np.log10(acting.loudness(b.get(2.0)) / acting.LOUD) == pytest.approx(0.0, abs=0.6)


def test_giggle_keeps_the_run_and_ends_between_bursts():
    clip = np.concatenate([tone(0.15), np.zeros(RATE), ha(10), np.zeros(RATE)])
    out = acting.giggle(clip)
    assert len(acting.bursts(out)) == 10 and out.size < 2.6 * RATE
    short = acting.trim(out, 0.9)
    assert acting.levels(short)[-1] < 0.05 and 0.6 * RATE < short.size < 1.3 * RATE
    assert acting.giggle(tone(2)).size == 0 and acting.giggle(np.zeros(0, dtype=np.float32)).size == 0


def test_speaker_cuts_endless_audio():
    out = Out()
    Speaker(Mute(), live=Live(seconds=40), output=lambda rate: out).say_parts(["Hola."])
    assert out.size < RATE * 5


def test_prompt_strings_have_every_feeling(make_brain):
    from tests.test_stream import StreamLLM

    feelings = make_brain(StreamLLM([])).persona.strings["feelings"]
    assert {"insult", "insult_again", "hurt", "grudge", "sorry", "threat", "blue", "love", "funny", "dumped", "mope"} <= set(feelings)


def test_new_moods_are_read_from_tags():
    cut = Sentences()
    list(cut.feed("[angry] Ya estuvo. "))
    assert cut.mood == "angry"


@pytest.mark.parametrize("first,said", [(["[angry] No mames wey, ", "te"], "No mames, ya bájale."), (["[angry] No"], "ya bájale.")])
async def test_broken_reply_is_picked_up_again(make_brain, first, said):
    from sapo.gemini import GeminiError
    from tests.test_stream import StreamLLM

    class Broken(StreamLLM):
        async def stream(self, messages, factual=False):
            self.streams.append(messages)
            for part in first if len(self.streams) == 1 else ["ya bájale."]:
                yield part
            if len(self.streams) == 1:
                raise GeminiError("gemini caído (503)")

    llm = Broken([])
    brain = make_brain(llm)
    await brain.handle({"type": "chat", "text": "eres un inútil"})
    assert len(llm.streams) == 2
    assert brain.memory.recent_said(1)[-1] == said
