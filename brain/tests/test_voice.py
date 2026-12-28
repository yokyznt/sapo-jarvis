import difflib
import asyncio
import json
import os
import time

import numpy as np
import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from sapo.server import Hub, make_handler
from sapo.voice import models
from sapo.voice.client import Listener, Speaker, chat, listening, session
from sapo.voice.engine import RATE, WakeMatcher, normalize, resample, shift
from sapo.voice.g2p import number, phonemize

HAVE_MODELS = all((models.model_path(k) / m.marker).exists() for k, m in models.MODELS.items() if k not in models.OPTIONAL)
needs_models = pytest.mark.skipif(
    not HAVE_MODELS and not os.environ.get("SAPO_VOICE_DOWNLOAD"),
    reason="faltan modelos de voz: uv run sapo-voice --descargar",
)


def test_normalize():
    assert normalize("¡Oye, Sapo! ¿Qué hora es?") == "oye sapo que hora es"


@pytest.mark.parametrize(
    "text,rest",
    [
        ("Oye, sapo, qué hora es.", "qué hora es"),
        ("oye sapo", ""),
        ("Hoy sapo, apaga la luz", "apaga la luz"),
        ("oyesapo cuéntame un chiste", "cuéntame un chiste"),
    ],
)
def test_wake_matches(text, rest):
    hit = WakeMatcher().match(text)
    assert hit.found
    assert hit.rest == rest


@pytest.mark.parametrize("text", ["qué hora es", "el perro come pan", "vamos a jugar", ""])
def test_wake_ignores(text):
    assert not WakeMatcher().match(text).found


def test_wake_configurable():
    assert WakeMatcher("hola rana").match("hola rana baila").rest == "baila"
    assert not WakeMatcher("hola rana").match("oye sapo baila").found


def test_g2p():
    assert "".join(phonemize("oye sapo, ¿qué hora es?")[0]) == "ˈoʝe sˈapo, kˈe ˈoɾa ˈes?"
    assert "".join(phonemize("guerra")[0]) == "gˈera"
    assert "".join(phonemize("chiste")[0]) == "ʧˈiste"
    assert len(phonemize("Hola. ¡Adiós!")) == 2
    assert phonemize("🐸 ...") == []


def test_numbers():
    assert number(21) == "veintiuno"
    assert number(45) == "cuarenta y cinco"
    assert number(100) == "cien"
    assert number(1999) == "mil novecientos noventa y nueve"
    assert "".join(phonemize("las 3:45")[0]) == "las tɾˈes i kwaɾˈenta i sˈinko"


def test_shift_and_resample():
    tone = np.sin(np.arange(24000) / 24000 * 2 * np.pi * 200).astype(np.float32)
    assert abs(len(shift(tone, 2.0)) - 12000) <= 1
    assert abs(len(resample(tone, 24000)) - RATE) <= 1


class FakeVad:
    def __init__(self):
        self.segments = []

    def feed(self, samples):
        out, self.segments = self.segments, []
        return out

    def flush(self):
        return []

    def speaking(self):
        return False

    def reset(self):
        pass


class FakeStt:
    def __init__(self, texts):
        self.texts = list(texts)

    def transcribe(self, samples):
        return self.texts.pop(0)


def test_listener_one_breath():
    vad = FakeVad()
    lis = Listener(vad, FakeStt(["Oye sapo, qué hora es"]), WakeMatcher())
    vad.segments = [np.zeros(10)]
    assert lis.feed(np.zeros(10)) == [listening(True), listening(False), chat("qué hora es")]


def test_listener_two_steps_and_timeout():
    now = [0.0]
    vad = FakeVad()
    lis = Listener(vad, FakeStt(["oye sapo", "baila", "oye sapo"]), WakeMatcher(), timeout=5, clock=lambda: now[0])
    vad.segments = [np.zeros(10)]
    assert lis.feed(np.zeros(10)) == [listening(True)]
    vad.segments = [np.zeros(10)]
    assert lis.feed(np.zeros(10)) == [listening(False), chat("baila")]
    vad.segments = [np.zeros(10)]
    assert lis.feed(np.zeros(10)) == [listening(True)]
    now[0] = 6
    assert lis.feed(np.zeros(10)) == [listening(False, True)]
    assert not lis.armed


def test_listener_passes_chatter_as_heard_not_chat():
    vad = FakeVad()
    lis = Listener(vad, FakeStt(["la tele está hablando"]), WakeMatcher())
    vad.segments = [np.zeros(10)]
    assert lis.feed(np.zeros(10)) == [{"type": "heard", "text": "la tele está hablando"}]


class FakeBrain:
    def __init__(self):
        self.got = []

    async def handle(self, msg):
        self.got.append(msg)


async def test_server_relays_listening():
    brain = FakeBrain()
    hub = Hub()
    async with serve(make_handler(brain, hub), "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as voice, connect(f"ws://127.0.0.1:{port}") as frog:
            while len(hub.clients) < 2:
                await asyncio.sleep(0.01)
            await voice.send(json.dumps({"type": "listening", "on": True}))
            assert json.loads(await asyncio.wait_for(frog.recv(), 2)) == {"type": "listening", "on": True}
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(voice.recv(), 0.3)
            await voice.send(json.dumps({"type": "chat", "text": "hola", "source": "voice"}))
            for _ in range(100):
                if brain.got:
                    break
                await asyncio.sleep(0.01)
    assert brain.got == [{"type": "chat", "text": "hola"}]


@pytest.fixture(scope="module")
def engines():
    from sapo.voice.engine import Stt, Tts, Vad

    start = time.perf_counter()
    tts, stt = Tts(pitch=0.0), Stt()
    load = time.perf_counter() - start
    return tts, stt, Vad, load


def utterance(tts, text, noise=0.003, seed=0):
    samples, rate = tts.synth(text)
    audio = resample(samples, rate)
    gap = np.zeros(int(RATE * 1.2), dtype=np.float32)
    rng = np.random.default_rng(seed)
    full = np.concatenate([gap[: RATE // 2], audio, gap])
    return (full + rng.normal(0, noise, len(full))).astype(np.float32)


def chunks(audio, size=RATE // 10):
    for i in range(0, len(audio), size):
        yield audio[i : i + size]


@needs_models
def test_tts_stt_round_trip(engines):
    tts, stt, _, load = engines
    start = time.perf_counter()
    for _ in range(3):
        samples, rate = tts.synth("oye sapo, ¿qué hora es?")
        t_tts = time.perf_counter() - start
        audio = resample(samples, rate)
        start = time.perf_counter()
        text = stt.transcribe(audio)
        t_stt = time.perf_counter() - start
        if WakeMatcher().match(text).found:
            break
        start = time.perf_counter()
    print(f"\ncarga {load:.2f}s | tts {t_tts * 1000:.0f} ms para {len(samples) / rate:.2f}s | stt {t_stt * 1000:.0f} ms | {text!r}")
    assert difflib.SequenceMatcher(None, normalize(text), "oye sapo que hora es").ratio() >= 0.85
    hit = WakeMatcher().match(text)
    assert hit.found and normalize(hit.rest) == "que hora es"


@needs_models
def test_pipeline_one_breath(engines):
    tts, stt, Vad, _ = engines
    lis = Listener(Vad(), stt, WakeMatcher())
    audio = utterance(tts, "oye sapo, ¿qué hora es?")
    msgs = []
    for chunk in chunks(audio):
        msgs.extend(lis.feed(chunk))
    assert [m["type"] for m in msgs] == ["listening", "listening", "chat"]
    assert normalize(msgs[2]["text"]) == "que hora es"
    assert msgs[2]["source"] == "voice"


@needs_models
def test_pipeline_two_steps(engines):
    tts, stt, Vad, _ = engines
    lis = Listener(Vad(), stt, WakeMatcher())
    audio = np.concatenate([utterance(tts, "oye sapo", seed=1), utterance(tts, "cuéntame un chiste de ranas", seed=2)])
    msgs = []
    for chunk in chunks(audio):
        msgs.extend(lis.feed(chunk))
    assert msgs[0] == listening(True)
    assert msgs[1] == listening(False)
    assert msgs[2]["type"] == "chat" and "chiste" in normalize(msgs[2]["text"])


@needs_models
def test_pipeline_ignores_other_speech(engines):
    tts, stt, Vad, _ = engines
    lis = Listener(Vad(), stt, WakeMatcher())
    msgs = []
    for chunk in chunks(utterance(tts, "hoy vamos a comer tacos con mi familia")):
        msgs.extend(lis.feed(chunk))
    assert [m["type"] for m in msgs] == ["heard"] and "tacos" in msgs[0]["text"].lower()


class FakeMic:
    def __init__(self):
        import queue
        import threading

        self.queue = queue.Queue()
        self.muted = threading.Event()
        self.muted_while_playing = []

    def drain(self):
        while not self.queue.empty():
            self.queue.get_nowait()


class SilentSpeaker(Speaker):
    def __init__(self, tts, mic):
        super().__init__(tts)
        self.mic = mic
        self.played = []

    def play(self, samples, rate):
        self.mic.muted_while_playing.append(self.mic.muted.is_set())
        self.played.append(len(samples))


@needs_models
async def test_voice_client_end_to_end(engines):
    tts, stt, Vad, _ = engines
    received = []
    replied = asyncio.Event()

    async def fake_brain(ws):
        async for raw in ws:
            msg = json.loads(raw)
            received.append((time.perf_counter(), msg))
            if msg["type"] == "chat":
                await ws.send(json.dumps({"type": "say", "text": "Son las tres, croac.", "mood": "happy"}))
                replied.set()

    mic = FakeMic()
    speaker = SilentSpeaker(tts, mic)
    lis = Listener(Vad(), stt, WakeMatcher())
    audio = utterance(tts, "oye sapo, ¿qué hora es?")
    async with serve(fake_brain, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            loop = asyncio.get_running_loop()
            task = asyncio.create_task(session(ws, loop, mic, lis, speaker))
            for chunk in chunks(audio):
                mic.queue.put(chunk)
            end_of_speech = time.perf_counter()
            await asyncio.wait_for(replied.wait(), 30)
            for _ in range(300):
                if speaker.played and not mic.muted.is_set():
                    break
                await asyncio.sleep(0.05)
            task.cancel()
    kinds = [m["type"] for _, m in received]
    first = kinds.index("chat")
    heard = [m["on"] for _, m in received[:first]]
    assert set(kinds[:first]) == {"listening"} and heard[0] is True and heard[-1] is False
    assert normalize(received[first][1]["text"]) == "que hora es"
    assert speaker.played and all(speaker.mic.muted_while_playing)
    assert not mic.muted.is_set()
    print(f"\nchat enviado {received[first][0] - end_of_speech:.2f}s tras encolar el audio | tts primer audio {speaker.last_first_audio * 1000:.0f} ms")


def speech_like(seconds, fade=0.3, seed=0):
    rng = np.random.default_rng(seed)
    n = int(RATE * seconds)
    env = np.ones(n, dtype=np.float32)
    k = int(RATE * fade)
    env[-k:] = np.linspace(1, 0.05, k)
    return (0.3 * env * rng.standard_normal(n)).astype(np.float32)


def test_falling_detects_energy_drop():
    from sapo.voice.engine import falling
    assert falling(speech_like(2.0))
    flat = (0.3 * np.random.default_rng(1).standard_normal(RATE * 2)).astype(np.float32)
    assert not falling(flat)
    assert not falling(np.zeros(100, dtype=np.float32))


def test_vad_hold_is_quick_only_for_long_falling_turns():
    from sapo.voice.engine import Turn, Vad
    vad = object.__new__(Vad)
    vad.silence, vad.quick, vad.long = 0.8, 0.45, 1.2
    vad.turn = None
    assert vad.hold() == 0.8
    vad.turn = Turn(0, RATE * 2, RATE * 2, True)
    assert vad.hold() == 0.45
    vad.turn = Turn(0, RATE, RATE, True)
    assert vad.hold() == 0.8
    vad.turn = Turn(0, RATE * 2, RATE * 2, False)
    assert vad.hold() == 0.8


class SpecVad(FakeVad):
    def __init__(self):
        super().__init__()
        self.cand = None

    def candidate(self):
        return self.cand


class CountStt:
    def __init__(self, text):
        self.text = text
        self.calls = 0

    def transcribe(self, samples):
        self.calls += 1
        return self.text


def test_speculative_stt_reused_when_audio_unchanged():
    vad = SpecVad()
    stt = CountStt("oye sapo qué hora es")
    lis = Listener(vad, stt, WakeMatcher())
    audio = np.ones(RATE, dtype=np.float32)
    vad.cand = ((0, RATE), audio)
    assert lis.feed(np.zeros(10)) == []
    vad.cand = None
    vad.segments = [audio.copy()]
    out = lis.feed(np.zeros(10))
    assert out == [listening(True), listening(False), chat("qué hora es")]
    assert stt.calls == 1 and lis.last_reused and lis.reused == 1


def test_speculative_stt_dropped_when_more_audio_arrives():
    vad = SpecVad()
    stt = CountStt("oye sapo baila")
    lis = Listener(vad, stt, WakeMatcher())
    vad.cand = ((0, RATE), np.ones(RATE, dtype=np.float32))
    lis.feed(np.zeros(10))
    vad.cand = None
    vad.segments = [np.ones(RATE * 2, dtype=np.float32)]
    out = lis.feed(np.zeros(10))
    assert out[-1] == chat("baila")
    assert stt.calls == 2 and not lis.last_reused


def test_listening_stays_on_until_there_is_a_command():
    events = []
    vad = FakeVad()

    class SlowStt:
        def transcribe(self, samples):
            events.append("stt")
            return "pon música"

    lis = Listener(vad, SlowStt(), WakeMatcher(), on_event=lambda m: events.append(m))
    lis.armed_until = lis.clock() + 5
    vad.segments = [np.zeros(10)]
    out = lis.feed(np.zeros(10))
    assert events[0] == "stt" and events[1] == listening(False)
    assert out == [chat("pon música")]


@needs_models
def test_pipeline_cuts_long_phrase_faster(engines):
    tts, stt, Vad, _ = engines
    text = "oye sapo, cuéntame un chiste muy largo de ranas que viven en el estanque"
    audio = utterance(tts, text)
    speech_end = len(audio) - int(RATE * 1.2)

    def cut_at(vad):
        lis = Listener(vad, stt, WakeMatcher())
        fed = 0
        for chunk in chunks(audio, RATE // 50):
            fed += len(chunk)
            if any(m["type"] in ("chat", "heard") for m in lis.feed(chunk)):
                return (fed - speech_end) / RATE
        return None

    for _ in range(4):
        slow, fast = cut_at(Vad(silence=0.8, quick=0.8)), cut_at(Vad(silence=0.8))
        if slow is not None and fast is not None:
            break
        audio = utterance(tts, text)
        speech_end = len(audio) - int(RATE * 1.2)
    assert slow is not None and fast is not None
    assert fast < slow - 0.15


def test_wake_accepts_several_phrases():
    w = WakeMatcher("oye sapo, jarvis")
    assert w.match("jarvis abre spotify").found and w.match("jarvis abre spotify").rest == "abre spotify"
    assert w.match("oye sapo qué hora es").rest == "qué hora es"
    assert not w.match("hola cómo estás").found


def test_listener_follows_new_wake_and_uses_precise_text():
    from sapo.voice.client import Listener

    class FakeStt:
        def __init__(self):
            self.text = ""

        def transcribe(self, samples):
            return self.text

    class FakeVad:
        def feed(self, samples):
            return [samples]

        def flush(self):
            return []

        def speaking(self):
            return False

        def reset(self):
            pass

    stt = FakeStt()
    phrase = {"v": "oye sapo"}
    listener = Listener(FakeVad(), stt, WakeMatcher("oye sapo"), phrase=lambda: phrase["v"], precise=lambda s: {"jarvis abres potitis": "jarvis abre spotify"}.get(stt.text, stt.text))
    phrase["v"] = "jarvis"
    stt.text = "jarvis abres potitis"
    out = listener.feed(np.zeros(1600, np.float32))
    chats = [m for m in out if m["type"] == "chat"]
    assert chats and chats[0]["text"] == "abre spotify"
    stt.text = "oye sapo abre spotify"
    assert not [m for m in listener.feed(np.zeros(1600, np.float32)) if m["type"] == "chat"]


def test_pick_mic_prefers_default_api_and_handles_duplicates():
    from sapo.voice.client import pick_mic
    devs = [
        {"name": "Asignador de sonido Microsoft - Input", "max_input_channels": 2, "hostapi": 0},
        {"name": "Micrófono (Voicemod)", "max_input_channels": 2, "hostapi": 0},
        {"name": "Altavoces", "max_input_channels": 0, "hostapi": 0},
        {"name": "Micrófono (Voicemod)", "max_input_channels": 2, "hostapi": 1},
        {"name": "Micrófono (Voicemod)", "max_input_channels": 2, "hostapi": 2},
    ]
    assert pick_mic("Micrófono (Voicemod)", devs, 0) == 1
    assert pick_mic("Micrófono (Voicemod)", devs, 2) == 4
    assert pick_mic("", devs, 0) is None
    assert pick_mic("No existe", devs, 0) is None


def test_listener_joins_a_phrase_cut_by_a_pause():
    from sapo.voice.client import Listener

    class FakeStt:
        text = ""

        def transcribe(self, samples):
            return self.text

    class FakeVad:
        def feed(self, samples):
            return [samples]

        def flush(self):
            return []

        def speaking(self):
            return False

        def reset(self):
            pass

    now = [0.0]
    stt = FakeStt()
    listener = Listener(FakeVad(), stt, WakeMatcher("oye sapo"), clock=lambda: now[0])
    stt.text = "oye sapo ponme una canción de"
    first = listener.feed(np.zeros(1600, np.float32))
    assert not [m for m in first if m["type"] == "chat"] and listener.armed
    stt.text = "víctor mendivil en spotify"
    second = [m for m in listener.feed(np.zeros(1600, np.float32)) if m["type"] == "chat"]
    assert [m["text"] for m in second] == ["ponme una canción de víctor mendivil en spotify"]
    stt.text = "oye sapo abre spotify y"
    listener.feed(np.zeros(1600, np.float32))
    now[0] = 10.0
    late = [m for m in listener.tick() if m["type"] == "chat"]
    assert [m["text"] for m in late] == ["abre spotify y"]


def test_listener_lights_up_while_you_are_still_talking():
    import time as _t
    from sapo.voice.client import Listener

    class FakeStt:
        def transcribe(self, samples):
            return "oye sapo pon"

    class FakeVad:
        def __init__(self):
            self.n = 0

        def feed(self, samples):
            self.n += len(samples)
            return []

        def partial(self):
            return 0, np.zeros(self.n, np.float32)

        def flush(self):
            return []

        def speaking(self):
            return True

        def reset(self):
            pass

    listener = Listener(FakeVad(), FakeStt(), WakeMatcher("oye sapo"))
    got = []
    for _ in range(30):
        got += listener.feed(np.zeros(1600, np.float32))
        if got:
            break
        _t.sleep(0.02)
    assert {"type": "listening", "on": True} in got
