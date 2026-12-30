import asyncio
import base64
import json
import logging
import queue
import threading
import time

import numpy as np
import pytest
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect

from sapo.voice.client import Barge, Listener, Speaker, Utterance, session
from sapo.voice.engine import WakeMatcher
from sapo.voice.speech import LIVE_READER, LiveSession, NoVoice, Onset, TtsCache, TtsError, Voice, reader

KEY = "FAKE-key-para-pruebas-0000"
RATE = 24000


def pcm(value, n):
    return (np.full(n, value, dtype=np.float32) * 32767).astype("<i2").tobytes()


class FakeWs:
    def __init__(self, chunks=3, size=2400, said=None, broken=False, real=True, late=False, leftover=""):
        self.chunks = chunks
        self.size = size
        self.said = said
        self.broken = broken
        self.real = real
        self.late = late
        self.leftover = leftover
        self.playing = False
        self.sent = []
        self.out = queue.Queue()
        self.closed = False

    def send(self, raw):
        if self.closed:
            raise ConnectionError("cerrado")
        msg = json.loads(raw)
        self.sent.append(msg)
        if "setup" in msg:
            self.out.put({"setupComplete": {}})
            return
        if self.broken:
            raise ConnectionError("roto")
        text = msg["realtimeInput"]["text"].removeprefix("Guion: «").removesuffix("»")
        if self.playing:
            if self.leftover:
                self.out.put({"serverContent": {"outputTranscription": {"text": self.leftover}}})
            self.out.put({"serverContent": {"interrupted": True}})
            self.out.put({"serverContent": {"turnComplete": True}})
            self.playing = False
        for i in range(self.chunks):
            data = base64.b64encode(pcm(0.1 * (i + 1), self.size)).decode()
            self.out.put({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": data}}]}}})
        self.out.put({"serverContent": {"outputTranscription": {"text": self.said if self.said is not None else text}}})
        if self.real:
            self.out.put({"serverContent": {"generationComplete": True}})
            if self.late:
                self.out.put({"serverContent": {"turnComplete": True}})
            else:
                self.playing = True
        else:
            self.out.put({"serverContent": {"turnComplete": True}})

    def recv(self, timeout=None):
        try:
            return json.dumps(self.out.get(timeout=timeout))
        except queue.Empty:
            raise TimeoutError from None

    def close(self):
        self.closed = True


class Dialer:
    def __init__(self, *socks):
        self.queue = list(socks)
        self.made = []

    def __call__(self, url, key):
        ws = self.queue.pop(0) if self.queue else FakeWs()
        self.made.append(ws)
        return ws


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def session_with(dialer, clock=None, **kw):
    kw.setdefault("uses", 99)
    return LiveSession(lambda: KEY, "gemini-3.8-live", "Aoede", connect=dialer, clock=clock or time.monotonic, **kw)


def test_live_session_streams_blocks_in_order_on_one_socket():
    dialer = Dialer()
    live = session_with(dialer)
    assert live.warm()
    blocks = list(live.speak("hola sapito"))
    assert [round(float(b[0]), 2) for b in blocks] == [0.1, 0.2, 0.3]
    assert all(b.dtype == np.float32 and b.size == 2400 for b in blocks)
    list(live.speak("¡Otra frase!"))
    assert live.opens == 1 and len(dialer.made) == 1
    setup = dialer.made[0].sent[0]["setup"]
    assert setup["model"] == "models/gemini-3.8-live"
    assert setup["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Aoede"
    assert [m["realtimeInput"]["text"] for m in dialer.made[0].sent[1:]] == ["Guion: «hola sapito»", "Guion: «Otra frase.»"]


def test_live_session_ends_turn_at_generation_complete():
    dialer = Dialer(FakeWs(leftover="en Roblox."))
    live = session_with(dialer)
    assert len(list(live.speak("Ya llevas dos horas en Roblox."))) == 3
    assert live.pending
    assert len(list(live.speak("¿No te duelen los ojos?"))) == 3
    assert live.last_said == "¿No te duelen los ojos?" and live.last_score == 1.0
    assert live.opens == 1


def test_live_session_skips_late_turn_complete_and_old_servers():
    for ws in (FakeWs(late=True), FakeWs(real=False)):
        live = session_with(Dialer(ws))
        list(live.speak("uno dos tres"))
        assert len(list(live.speak("cuatro cinco seis"))) == 3
        assert live.last_score == 1.0 and live.opens == 1


def test_live_transcript_tags_are_ignored():
    live = session_with(Dialer(FakeWs(said="🧠[es-MX]<already es>Hola sapito, ya")))
    list(live.speak("Hola sapito, ya llegué a la casa."))
    assert live.last_said.endswith("Hola sapito, ya") and live.last_score >= 0.6


def test_live_session_reopens_after_eight_minutes_and_on_changes():
    clock = Clock()
    dialer = Dialer()
    conf = {"v": (True, "gemini-3.8-live", "Aoede")}
    live = session_with(dialer, clock, settings=lambda: conf["v"])
    list(live.speak("uno"))
    clock.now = 479.0
    list(live.speak("dos"))
    assert live.opens == 1
    clock.now = 481.0
    list(live.speak("tres"))
    assert live.opens == 2 and dialer.made[0].closed
    conf["v"] = (True, "gemini-3.8-live", "Kore")
    list(live.speak("cuatro"))
    assert live.opens == 3 and dialer.made[2].sent[0]["setup"]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Kore"
    conf["v"] = (False, "gemini-3.8-live", "Kore")
    with pytest.raises(TtsError):
        list(live.speak("cinco"))


def test_live_session_tick_reopens_in_background_when_old():
    clock = Clock()
    dialer = Dialer()
    live = session_with(dialer, clock)
    assert live.warm()
    clock.now = 500.0
    assert live.warm(wait=False)
    assert live.opens == 2 and dialer.made[0].closed and not dialer.made[1].closed


def test_live_session_reconnects_after_dead_socket():
    dialer = Dialer(FakeWs(broken=True), FakeWs())
    live = session_with(dialer)
    assert live.warm()
    blocks = list(live.speak("hola"))
    assert len(blocks) == 3 and live.opens == 2 and live.fails == 0


def test_live_session_failure_backs_off():
    def boom(url, key):
        raise ConnectionError("sin red")

    live = session_with(boom)
    with pytest.raises(TtsError):
        list(live.speak("hola"))
    assert not live.available() and not live.warm()


def test_live_session_warns_when_reading_differs(caplog):
    live = session_with(Dialer(FakeWs(said="Claro, con gusto te ayudo con lo que quieras")))
    with caplog.at_level(logging.WARNING, logger="sapo.voice"):
        blocks = list(live.speak("ya son las cinco"))
    assert blocks and live.last_score < 0.6
    assert any("leyó distinto" in r.message for r in caplog.records)


def test_live_session_abandoned_turn_drops_socket():
    dialer = Dialer()
    live = session_with(dialer)
    stream = live.speak("hola")
    next(stream)
    stream.close()
    assert dialer.made[0].closed
    assert list(live.speak("de nuevo"))
    assert dialer.made[-1] is not dialer.made[0]


class FakeOut:
    def __init__(self, pace=0.0):
        self.pace = pace
        self.writes = []
        self.active = True
        self.aborted = 0

    def __call__(self, rate):
        self.active = True
        return self

    def write(self, data):
        self.writes.append((time.perf_counter(), np.asarray(data, dtype=np.float32).ravel().copy()))
        if self.pace:
            time.sleep(len(data) / RATE * self.pace)

    def abort(self):
        self.aborted += 1
        self.active = False

    def close(self):
        self.active = False

    def audio(self):
        return np.concatenate([w for _, w in self.writes]) if self.writes else np.zeros(0, dtype=np.float32)


class FakeLive:
    def __init__(self, hz=None, seconds=0.3, chunks=3, delay=0.0, fail=0):
        self.hz = hz or {}
        self.seconds = seconds
        self.chunks = chunks
        self.delay = delay
        self.fail = fail
        self.last_score = 1.0
        self.calls = []

    def name(self):
        return "gemini-3.8-live|Aoede|lee"

    def speak(self, text):
        self.calls.append((time.perf_counter(), text))
        if len(self.calls) <= self.fail:
            raise TtsError("live caído")
        n = int(RATE * self.seconds / self.chunks)
        wave = np.sin(2 * np.pi * self.hz.get(text, 1500) * np.arange(n * self.chunks) / RATE) * 0.5
        for i in range(self.chunks):
            if self.delay:
                time.sleep(self.delay)
            yield wave[i * n : (i + 1) * n].astype(np.float32)


class FakeVoice:
    def __init__(self, cache=None):
        self.cache = cache


class FakeLocal:
    def __init__(self):
        self.calls = 0

    def synth(self, text):
        self.calls += 1
        return np.full(2400, 0.5, dtype=np.float32), RATE


def speaker_with(live, voice=None, out=None, sent=None, **kw):
    out = out or FakeOut()
    sent = sent if sent is not None else []
    return Speaker(voice or FakeVoice(), live=live, output=out, on_mouth=sent.append, **kw), out, sent


def pitch(w):
    if not w.size or float(np.max(np.abs(w))) < 0.01:
        return 0
    return round(int(np.argmax(np.abs(np.fft.rfft(w)))) * RATE / w.size / 100) * 100


def phrases_of(out):
    seen = []
    for _, w in out.writes:
        hz = pitch(w)
        if hz and (not seen or seen[-1] != hz):
            seen.append(hz)
    return seen


def test_stream_plays_parts_in_order_with_mouth():
    live = FakeLive({"uno.": 300, "dos.": 600, "tres.": 900})
    spk, out, sent = speaker_with(live)
    spk.say_parts(["uno.", "dos.", "tres."])
    assert phrases_of(out) == [300, 600, 900]
    assert [t for _, t in live.calls] == ["uno.", "dos.", "tres."]
    kinds = [m["type"] for m in sent]
    assert kinds[:2] == ["caption", "speaking"] and sent[1]["on"] and sent[-1] == {"type": "speaking", "on": False}
    assert kinds.count("speaking") == 2 and kinds.count("mouth") >= 20
    assert sent[-2] == {"type": "mouth", "level": 0.0}
    assert out.audio().size >= int(RATE * 0.9) + int(RATE * 0.25) - 2400


def test_stream_trims_leading_silence():
    spk, out, _ = speaker_with(None)
    spk.stream_say(iter([np.zeros(4800, dtype=np.float32), np.zeros(2400, dtype=np.float32), np.full(2400, 0.5, dtype=np.float32)]))
    audio = out.audio()
    assert np.flatnonzero(np.abs(audio) > 0.01)[0] <= 480
    assert abs(audio[0]) < 0.01
    on = Onset()
    assert on(np.zeros(1000, dtype=np.float32)).size == 0


def test_stream_requests_only_one_phrase_ahead():
    live = FakeLive({"uno.": 300, "dos.": 600, "tres.": 900}, seconds=0.3)
    spk, out, _ = speaker_with(live, out=FakeOut(pace=1.0))
    spk.say_parts(["uno.", "dos.", "tres."])
    started = {t: at for at, t in live.calls}
    uno = [at for at, w in out.writes if pitch(w) == 300]
    assert min(uno) - 0.05 <= started["dos."] < max(uno)
    assert started["tres."] >= max(uno) - 0.05
    assert phrases_of(out) == [300, 600, 900]


def test_hush_cuts_audio_fast():
    live = FakeLive(seconds=3.0, chunks=30)
    spk, out, sent = speaker_with(live, out=FakeOut(pace=1.0))
    talk = Utterance("1")
    talk.add("larga.")
    talk.add("otra.")
    worker = threading.Thread(target=spk.say_parts, args=(talk,))
    worker.start()
    while not out.writes:
        time.sleep(0.005)
    time.sleep(0.3)
    hushed = time.perf_counter()
    spk.hush()
    talk.end()
    worker.join(1.0)
    assert not worker.is_alive()
    assert time.perf_counter() - hushed < 0.1
    assert all(at < hushed + 0.1 for at, _ in out.writes)
    assert out.aborted >= 1
    assert sent[-1] == {"type": "speaking", "on": False}
    assert [t for _, t in live.calls] == ["larga.", "otra."] or [t for _, t in live.calls] == ["larga."]
    assert out.audio().size < RATE


def test_cache_hit_plays_without_network():
    cache = TtsCache()
    live = FakeLive()
    cache.put("live", live.name(), "Hola sapito.", np.full(4800, 0.3, dtype=np.float32), RATE)
    spk, out, _ = speaker_with(live, voice=FakeVoice(cache=cache))
    spk.say("Hola sapito.")
    assert live.calls == [] and spk.last_engine == "cache"
    assert round(float(np.max(out.audio())), 2) == 0.3


def test_live_phrase_is_saved_to_cache():
    cache = TtsCache()
    live = FakeLive()
    spk, _, _ = speaker_with(live, voice=FakeVoice(cache=cache))
    spk.say_parts(["Ya llegué."])
    hit = cache.get("live", live.name(), "Ya llegué.")
    assert hit is not None and hit[0].size == int(RATE * 0.3) // 3 * 3
    spk.say_parts(["Ya llegué."])
    assert len(live.calls) == 1 and spk.last_engine == "cache"


def test_same_voice_is_tried_again_before_giving_up():
    live = FakeLive({"hola.": 300}, fail=2)
    spk, out, sent = speaker_with(live)
    spk.say_parts(["hola."])
    assert len(live.calls) == 3 and phrases_of(out) == [300] and spk.last_engine == "live"
    assert sent[0]["type"] == "caption" and sent[1] == {"type": "speaking", "on": True}


def test_silence_before_another_voice():
    local = FakeLocal()
    live = FakeLive(fail=float("inf"))
    spk, out, sent = speaker_with(live, voice=Voice(local, lambda: "gemini", TtsCache()), patience=0.5)
    start = time.perf_counter()
    spk.say_parts(["uno.", "dos.", "tres."])
    assert time.perf_counter() - start < 1.5
    assert out.writes == [] and local.calls == 0
    assert [(m["type"], m["text"], m["seconds"]) for m in sent] == [("caption", t, 0.0) for t in ("uno.", "dos.", "tres.")]
    assert spk.last_engine == "silencio"
    assert [t for _, t in live.calls][-2:] == ["dos.", "tres."]
    spk, out, sent = speaker_with(live, voice=Voice(local, lambda: "local", TtsCache()))
    spk.say("hola.")
    assert out.writes and local.calls == 1


class CutLive(FakeLive):
    def __init__(self, seconds):
        super().__init__()
        self.first = seconds

    def speak(self, text):
        if self.calls:
            yield from super().speak(text)
            return
        self.calls.append((time.perf_counter(), text))
        yield np.full(int(RATE * self.first), 0.3, dtype=np.float32)
        raise TtsError("live se cortó")


@pytest.mark.parametrize("seconds", [1.0, 0.1])
def test_a_phrase_cut_by_the_network_is_never_heard_in_halves(seconds):
    cache = TtsCache()
    live = CutLive(seconds)
    spk, out, _ = speaker_with(live, voice=FakeVoice(cache=cache))
    spk.say_parts(["hola."])
    assert len(live.calls) == 2 and phrases_of(out) == [1500] and cache.items


def test_without_key_it_is_silent_at_once():
    live = LiveSession(lambda: None, "gemini-3.8-live", "Aoede", connect=Dialer())
    with pytest.raises(NoVoice):
        list(live.speak("hola"))
    spk, out, _ = speaker_with(live)
    start = time.perf_counter()
    spk.say_parts(["hola."])
    assert time.perf_counter() - start < 1.0 and out.writes == []


def test_live_session_rests_longer_each_time():
    clock = Clock()
    live = session_with(Dialer(), clock)
    rests = []
    for _ in range(8):
        live.fail()
        rests.append(live.down_until - clock())
    assert rests == [0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0]


def test_cache_tells_voice_and_accent_apart():
    conf, accent = {"v": (True, "m", "Zephyr")}, {"v": "mexicano"}
    live = session_with(Dialer(), settings=lambda: conf["v"], reader=lambda: reader(accent["v"]))
    names = {live.name()}
    accent["v"] = "chileno"
    names.add(live.name())
    conf["v"] = (True, "m", "Leda")
    names.add(live.name())
    assert len(names) == 3


def test_real_session_feeds_speaker():
    live = session_with(Dialer())
    cache = TtsCache()
    spk, out, _ = speaker_with(live, voice=FakeVoice(cache=cache))
    spk.say_parts(["uno.", "dos."])
    assert spk.last_engine == "live" and out.audio().size >= 2 * 7200 - 480
    assert cache.get("live", live.name(), "dos.") is not None


class FakeMic:
    def __init__(self):
        self.queue = queue.Queue()
        self.muted = threading.Event()

    def drain(self):
        while not self.queue.empty():
            self.queue.get_nowait()


class FakeVad:
    def feed(self, samples):
        return []

    def flush(self):
        return []

    def speaking(self):
        return False

    def reset(self):
        pass


async def run_session(script, live, pace=0.0, settle=None):
    out = FakeOut(pace=pace)
    spk = Speaker(FakeVoice(), live=live, output=out)
    mic = FakeMic()
    muted = []
    got = []

    async def brain(ws):
        for msg in script:
            if isinstance(msg, float):
                await asyncio.sleep(msg)
            else:
                await ws.send(json.dumps(msg))
        async for raw in ws:
            got.append(json.loads(raw))

    async with serve(brain, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            loop = asyncio.get_running_loop()
            task = asyncio.create_task(session(ws, loop, mic, Listener(FakeVad(), None, WakeMatcher()), spk))
            for _ in range(400):
                await asyncio.sleep(0.01)
                if out.writes:
                    muted.append(mic.muted.is_set())
                if settle and settle(out, got) and not mic.muted.is_set():
                    break
            task.cancel()
    return out, got, muted


async def test_session_streams_parts_and_the_mood_never_reaches_the_voice():
    live = FakeLive({"Es Canberra.": 300, "No Sídney.": 600}, seconds=0.9)
    script = [
        {"type": "say_start", "id": "1", "mood": "angry"},
        {"type": "say_part", "id": "1", "text": "Es Canberra."},
        0.1,
        {"type": "say_part", "id": "1", "text": "No Sídney."},
        {"type": "say_end", "id": "1", "action": "none"},
    ]
    out, got, muted = await run_session(script, live, settle=lambda o, g: any(m == {"type": "speaking", "on": False} for m in g))
    assert phrases_of(out) == [300, 600]
    assert [said for _, said in live.calls] == ["Es Canberra.", "No Sídney."]
    assert muted and all(muted[:3])
    assert {"type": "speaking", "on": True} in got and got[-1] == {"type": "speaking", "on": False}


async def test_session_hush_empties_queue():
    live = FakeLive({"larga.": 600, "después.": 900, "suelta": 1200}, seconds=2.0, chunks=20)
    script = [
        {"type": "say_start", "id": "7"},
        {"type": "say_part", "id": "7", "text": "larga."},
        {"type": "say_part", "id": "7", "text": "después."},
        {"type": "say", "text": "suelta"},
        0.4,
        {"type": "hush"},
    ]
    out, got, _ = await run_session(script, live, pace=1.0, settle=lambda o, g: any(m == {"type": "speaking", "on": False} for m in g))
    assert phrases_of(out) == [600]
    assert out.audio().size < RATE
    assert "suelta" not in [t for _, t in live.calls]


def test_barge_hears_the_wake_word_over_the_frog():
    heard = []
    barge = Barge(lambda: WakeMatcher(), lambda s: heard.append(s.size) or "oye sapo")
    loud = np.full(1600, 0.1, np.float32)
    assert not barge.feed(np.zeros(1600, np.float32))
    assert not any(barge.feed(np.zeros(1600, np.float32)) for _ in range(10)) and not heard
    assert any(barge.feed(loud) for _ in range(10))
    barge.said = ["Soy el sapo más guapo."]
    assert not any(barge.feed(loud) for _ in range(10))


async def test_session_wake_word_interrupts_and_listens_again():
    live = FakeLive(seconds=2.0, chunks=20)
    out = FakeOut(pace=1.0)
    spk = Speaker(FakeVoice(), live=live, output=out)
    mic = FakeMic()
    mic.barge = queue.Queue()
    lis = Listener(FakeVad(), None, WakeMatcher())
    barge = Barge(lambda: WakeMatcher(), lambda s: "oye sapo")
    got = []

    async def brain(ws):
        for msg in ({"type": "say_start", "id": "1"}, {"type": "say_part", "id": "1", "text": "larga."}, {"type": "say_part", "id": "1", "text": "otra."}, {"type": "say_end", "id": "1"}):
            await ws.send(json.dumps(msg))
        async for raw in ws:
            got.append(json.loads(raw))

    async with serve(brain, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            task = asyncio.create_task(session(ws, asyncio.get_running_loop(), mic, lis, spk, barge=barge))
            for _ in range(100):
                await asyncio.sleep(0.02)
                if out.writes:
                    break
            for _ in range(10):
                mic.barge.put(np.full(1600, 0.1, np.float32))
            for _ in range(200):
                await asyncio.sleep(0.02)
                if {"type": "listening", "on": True} in got:
                    break
            task.cancel()
    assert {"type": "hush"} in got
    assert got.index({"type": "hush"}) < got.index({"type": "listening", "on": True})
    assert lis.armed and not mic.muted.is_set()
    assert out.audio().size < 2 * RATE


def test_live_session_reader_follows_accent_and_reopens():
    accent = {"v": "mexicano"}
    dialer = Dialer()
    live = session_with(dialer, reader=lambda: reader(accent["v"]))
    list(live.speak("hola"))
    assert dialer.made[0].sent[0]["setup"]["systemInstruction"]["parts"][0]["text"] == LIVE_READER
    accent["v"] = "argentino"
    assert live.stale()
    list(live.speak("che"))
    prompt = dialer.made[-1].sent[0]["setup"]["systemInstruction"]["parts"][0]["text"]
    assert len(dialer.made) == 2 and "rioplatense" in prompt and "México" not in prompt
    assert live.shape == ("gemini-3.8-live", "Aoede", prompt)
    assert reader("klingon") == LIVE_READER


class MuteWs(FakeWs):
    def send(self, raw):
        if "setup" in json.loads(raw):
            super().send(raw)


def test_a_connection_that_does_not_start_hands_the_phrase_to_the_other():
    first, second = Dialer(MuteWs()), Dialer()
    live, spare = (session_with(d, quick=0.1, first=3.0) for d in (first, second))
    live.warm()
    spare.warm()
    start = time.perf_counter()
    samples, grade = Speaker(FakeVoice(), live=live, spare=spare, output=FakeOut()).read("hola sapito", 0, 5.0)
    assert time.perf_counter() - start < 1.0
    assert samples.size and grade == 1.0 and live.fails == 0
    assert len(second.made[0].sent) == 2


def test_when_both_are_slow_it_waits_instead_of_jumping_forever():
    dialers = [Dialer(*(MuteWs() for _ in range(40))) for _ in range(2)]
    live, spare = (session_with(d, quick=0.05, first=0.3) for d in dialers)
    start = time.perf_counter()
    with pytest.raises(TtsError):
        Speaker(FakeVoice(), live=live, spare=spare, output=FakeOut()).read("hola sapito", 0, 0.2)
    assert time.perf_counter() - start < 2.5


def test_a_single_connection_keeps_its_patience():
    live = session_with(Dialer(FakeWs()), quick=0.0)
    Speaker(FakeVoice(), live=live, output=FakeOut())
    assert not live.hasty and len(list(live.speak("hola sapito"))) == 3
