import asyncio
import json
import queue
from dataclasses import replace

import numpy as np
import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from sapo.personality import Sentences
from sapo.protocol import decode, relayed
from sapo.voice.client import LEAD, LIMIT, TALK, Barge, Listener, Speaker, chat, heard, listening, session
from sapo.voice.engine import RATE, WakeMatcher
from tests.test_stream import StreamLLM, kinds
from tests.test_voice_stream import FakeLive, FakeMic, FakeOut, FakeVoice


class Ear:
    closed = None

    def __init__(self):
        self.next = []
        self.loud = False

    def feed(self, samples):
        out, self.next = self.next, []
        return out

    def flush(self):
        return []

    def speaking(self):
        return self.loud

    def reset(self):
        self.closed = None


class Says:
    def __init__(self, *texts):
        self.texts = list(texts)

    def transcribe(self, samples):
        return self.texts.pop(0)


class Quick:
    def __init__(self, text):
        self.text = text

    def submit(self, fn, *args):
        return self

    def done(self):
        return True

    def cancel(self):
        return False

    def result(self):
        return self.text


def make(*texts, wake="sapo", **kw):
    now = [100.0]
    ear = Ear()
    return ear, Listener(ear, Says(*texts), WakeMatcher(wake), clock=lambda: now[0], **kw), now


def hear(ear, lis, closed=None):
    ear.next = [np.zeros(10, np.float32)]
    ear.closed = closed
    return lis.feed(np.zeros(10, np.float32))


@pytest.mark.parametrize("text,rest", [
    ("Sapo, qué hora es", "qué hora es"),
    ("zapo abre chrome", "abre chrome"),
    ("Oye sapito, qué hora es", "qué hora es"),
    ("sapo, sapo, abre chrome", "abre chrome"),
    ("sapo", ""),
])
def test_the_name_calls(text, rest):
    hit = WakeMatcher("sapo").match(text)
    assert hit.found and hit.rest == rest


@pytest.mark.parametrize("text", [
    "supo la respuesta", "tapó el hoyo", "se safó", "sí po", "saco la basura", "los sapos cantan", "la sopa está lista",
    "Zapopan está lejos", "el sapo es verde", "ayer vi un sapo", "ese sapo está feo", "dile a sapo que no", "sepa la bola", "",
])
def test_what_sounds_alike_or_only_mentions_it_does_not_call(text):
    assert not WakeMatcher("sapo").match(text).found
    ear, lis, _ = make(text)
    assert [m for m in hear(ear, lis) if m["type"] != "heard"] == [] and not lis.armed


def test_one_letter_away_asks_the_precise_ear():
    asked = []
    ear, lis, _ = make("supo abre chrome", "supo la respuesta", "tapo", precise=lambda s: "", confirm=lambda s: asked.append(1) or answers.pop(0))
    answers = ["Sapo, abre Chrome.", "Supo la respuesta.", ""]
    assert hear(ear, lis) == [listening(True), listening(False), chat("abre Chrome")]
    assert hear(ear, lis) == [heard("Supo la respuesta.")]
    assert hear(ear, lis) == [heard("tapo")] and len(asked) == 3 and not lis.armed


def test_a_mention_followed_by_an_order_calls():
    ear, lis, _ = make("el sapo pon música", "ayer vi un sapo pon música")
    assert hear(ear, lis) == [listening(True), listening(False), chat("pon música")]
    assert hear(ear, lis) == [heard("ayer vi un sapo pon música")]


def test_the_name_at_the_end_uses_what_came_before():
    ear, lis, _ = make("pon música, sapo", "abre chrome, sapo, por favor")
    assert hear(ear, lis) == [listening(True), listening(False), chat("pon música")]
    assert hear(ear, lis)[-1] == chat("abre chrome")


@pytest.mark.parametrize("text,opens", [("ayer yo sapo", False), ("sapo pon", True), ("ayer yo supo pon", False)])
def test_half_a_phrase_only_opens_with_the_whole_name(text, opens):
    ear, lis, _ = make()
    ear.ongoing = lambda: (0, np.zeros(RATE, np.float32))
    lis.pool = Quick(text)
    out = lis.feed(np.zeros(10, np.float32)) + lis.feed(np.zeros(10, np.float32))
    assert out == ([listening(True)] if opens else [])


def test_the_talk_goes_on_without_the_name():
    ear, lis, _ = make("¿y mañana?", "¿y pasado mañana?")
    assert lis.converse() == [listening(True, True)] and lis.armed
    assert hear(ear, lis) == [listening(False), chat("¿y mañana?", True)]
    assert not lis.armed and hear(ear, lis) == [heard("¿y pasado mañana?")]


def test_the_talk_closes_softly_in_silence():
    ear, lis, now = make("la tele sigue hablando")
    lis.converse()
    now[0] += TALK - 0.1
    assert lis.feed(np.zeros(10, np.float32)) == [] and lis.armed
    now[0] += 0.2
    assert lis.feed(np.zeros(10, np.float32)) == [listening(False, True)] and not lis.armed
    assert hear(ear, lis) == [heard("la tele sigue hablando")]


def test_noise_does_not_keep_it_open():
    ear, lis, now = make("eh", "", "mm", "este")
    lis.converse()
    for _ in range(4):
        now[0] += TALK / 5
        assert hear(ear, lis) == [] and lis.armed
    now[0] += TALK / 4
    assert lis.feed(np.zeros(10, np.float32)) == [listening(False, True)]


def test_endless_sound_has_a_limit():
    ear, lis, now = make()
    ear.loud = True
    lis.converse()
    now[0] += TALK + LIMIT - 0.1
    assert lis.feed(np.zeros(10, np.float32)) == []
    now[0] += 0.2
    assert lis.feed(np.zeros(10, np.float32)) == [listening(False, True)] and not lis.armed


@pytest.mark.parametrize("text", ["No, gracias.", "Es todo", "adiós"])
def test_a_goodbye_closes_it(text):
    ear, lis, _ = make(text)
    lis.converse()
    assert hear(ear, lis) == [listening(False, True)] and not lis.armed and not lis.chatting


def test_the_name_inside_the_talk_is_a_call():
    ear, lis, _ = make("sapo, abre chrome", "sapo", "qué hora es")
    lis.converse()
    assert hear(ear, lis) == [listening(False), chat("abre chrome")]
    lis.converse()
    assert hear(ear, lis) == [] and lis.armed and not lis.chatting
    assert hear(ear, lis) == [listening(False), chat("qué hora es")]


def test_it_does_not_answer_its_own_echo():
    ear, lis, _ = make("otra sí, pon rock", "otra")
    lis.converse("Ya la puse, ¿quieres otra?")
    assert hear(ear, lis, (0, int(0.5 * RATE))) == [] and lis.armed
    assert hear(ear, lis, (0, 2 * RATE)) == [listening(False), chat("sí, pon rock", True)]
    lis.converse("Ya la puse, ¿quieres otra?")
    assert hear(ear, lis, (RATE, 2 * RATE)) == [listening(False), chat("otra", True)]


def burst(at, seconds=0.9):
    sound = np.full(int(seconds * RATE), 0.01, np.float32)
    sound[int(at * RATE) : int((at + 0.1) * RATE)] = 0.3
    return sound


@pytest.mark.parametrize("loudest,answers", [(0.05, False), (0.15, False), (0.4, True), (0.6, True)])
def test_a_quick_yes_is_not_taken_for_echo(loudest, answers):
    ear, lis, _ = make("sí")
    lis.converse("Ya la puse, ¿quieres otra?")
    ear.closed = (0, int(0.9 * RATE))
    ear.next = [burst(loudest)]
    assert lis.feed(np.zeros(512, np.float32)) == ([listening(False), chat("sí", True)] if answers else [])


def test_without_echo_a_quick_yes_counts():
    ear, lis, _ = make("sí")
    lis.converse()
    assert hear(ear, lis, (0, int(0.5 * RATE))) == [listening(False), chat("sí", True)]


def test_the_tail_keeps_the_start_of_what_you_say():
    barge = Barge(lambda: WakeMatcher(), lambda s: "")
    pending = queue.Queue()
    barge.feed(np.full(RATE, 0.1, np.float32))
    pending.put(np.full(1600, 0.7, np.float32))
    tail = barge.tail(pending, LEAD)
    assert tail.size == int(LEAD * RATE) and np.allclose(tail[-1600:], 0.7) and np.allclose(tail[:-1600], 0.1) and pending.empty()


class Conf:
    def __init__(self, listen="siempre"):
        from sapo.config import VoiceConfig

        self.voice = VoiceConfig(listen=listen, engine="local")

    def poll(self):
        return False


async def talk(first, texts, conf=None, after=()):
    out = FakeOut()
    mic = FakeMic()
    mic.barge = queue.Queue()
    ear = Ear()
    lis = Listener(ear, Says(*texts), WakeMatcher("sapo"))
    barge = Barge(lambda: lis.wake, lambda s: "")
    got = []
    answers = ["Son las tres.", "Mañana llueve."]

    async def answer(ws, text):
        for msg in ({"type": "say_start", "id": text}, {"type": "say_part", "id": text, "text": text}, {"type": "say_end", "id": text}):
            await ws.send(json.dumps(msg))

    async def brain(ws):
        nonlocal after
        for msg in first:
            await ws.send(json.dumps(msg))
        async for raw in ws:
            msg = json.loads(raw)
            got.append(msg)
            if msg["type"] == "chat":
                await answer(ws, answers.pop(0))
            if msg == SOFT and after:
                for later in after:
                    await ws.send(json.dumps(later))
                after = ()

    def say():
        ear.next = [np.zeros(10, np.float32)]
        mic.queue.put(np.zeros(10, np.float32))

    async def until(check, tries=300):
        for _ in range(tries):
            if check():
                return True
            await asyncio.sleep(0.01)
        return False

    async with serve(brain, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            spk = Speaker(FakeVoice(), live=FakeLive(), output=out)
            task = asyncio.create_task(session(ws, asyncio.get_running_loop(), mic, lis, spk, conf=conf, barge=barge))
            await asyncio.sleep(0.05)
            yield got, say, until, lis, mic, out
            task.cancel()


SOFT = {"type": "listening", "on": True, "soft": True}


async def test_session_opens_the_talk_after_answering_by_voice():
    async for got, say, until, lis, mic, _ in talk([], ["sapo qué hora es", "¿y mañana?"]):
        say()
        assert await until(lambda: SOFT in got)
        assert lis.chatting and not mic.muted.is_set()
        say()
        assert await until(lambda: got.count(SOFT) == 2)
    assert [m for m in got if m["type"] == "chat"] == [chat("qué hora es"), chat("¿y mañana?", True)]


async def test_a_notice_after_the_answer_does_not_reopen_the_talk():
    async for got, say, until, lis, mic, out in talk([], ["sapo qué hora es"], after=[{"type": "say", "text": "Ya van dos horas."}]):
        say()
        assert await until(lambda: SOFT in got)
        assert await until(lambda: len(out.writes) > 1 and not mic.muted.is_set() and got[-1] != SOFT)
        assert not await until(lambda: got.count(SOFT) > 1, 60) and not lis.armed


async def test_a_question_from_the_cursor_opens_the_ear():
    async for got, _, until, lis, mic, _ in talk([{"type": "say", "text": "¿Cuál Luis?", "listen": True}], []):
        assert await until(lambda: SOFT in got)
        assert lis.chatting


async def test_a_confirmation_is_spoken_and_takes_a_yes():
    async for got, say, until, _, _, _ in talk([{"type": "confirm", "id": "a", "text": "¿Le mando a Ana: «Hola»?", "say": "¿Lo mando?"}], ["sí"]):
        assert await until(lambda: SOFT in got)
        say()
        assert await until(lambda: any(m["type"] == "chat" for m in got))
    assert [m for m in got if m["type"] == "chat"] == [chat("sí", True)]


async def test_session_stays_closed_when_nobody_asked():
    async for got, _, until, lis, mic, out in talk([{"type": "say", "text": "Ya van dos horas."}], []):
        assert await until(lambda: {"type": "speaking", "on": False} in got and not mic.muted.is_set())
        assert not await until(lambda: SOFT in got, 30) and not lis.armed and out.writes


@pytest.mark.parametrize("first,conf", [([{"type": "quiet", "on": True, "reason": "call"}], None), ([], Conf("apagado"))])
async def test_session_does_not_open_in_a_call_or_with_the_mic_off(first, conf):
    async for got, say, until, lis, mic, _ in talk(first, ["sapo qué hora es"], conf):
        if conf is not None:
            conf.voice = replace(conf.voice, listen="siempre")
        say()
        assert await until(lambda: any(m["type"] == "chat" for m in got))
        if conf is not None:
            conf.voice = replace(conf.voice, listen="apagado")
        assert await until(lambda: {"type": "speaking", "on": False} in got and not mic.muted.is_set())
        assert not await until(lambda: SOFT in got and conf is None, 30) and (conf is not None or not lis.armed)


async def test_session_opens_while_playing():
    async for got, say, until, _, _, _ in talk([{"type": "quiet", "on": True, "reason": "game"}], ["sapo qué hora es"]):
        say()
        assert await until(lambda: SOFT in got)


def test_follow_and_soft_travel():
    assert decode(json.dumps(chat("¿y mañana?", True))) == {"type": "chat", "text": "¿y mañana?", "follow": True}
    assert decode(json.dumps({"type": "chat", "text": "hola", "follow": "sí"})) == {"type": "chat", "text": "hola"}
    assert relayed(listening(True, True)) == SOFT and relayed(listening(False)) == {"type": "listening", "on": False}


@pytest.mark.parametrize("text,skips,skipped,parts", [
    ("[nada]", True, True, []),
    ("[nada] Eso no es conmigo.", True, True, []),
    ("nada", True, True, []),
    ("[happy] Nada.", True, False, ["Nada."]),
    ("[happy] Nada más eso, ya quedó.", True, False, ["Nada más eso,", "ya quedó."]),
    ("Nada.", False, False, ["Nada."]),
])
def test_only_a_bare_nothing_is_silence(text, skips, skipped, parts):
    cut = Sentences(skips=skips)
    out = [p for c in text for p in cut.feed(c)] + cut.flush()
    assert (cut.skipped, out) == (skipped, parts)


async def test_brain_stays_quiet_when_it_was_not_for_him(make_brain, outbox, memory, persona):
    llm = StreamLLM(["[na", "da]"])
    brain = make_brain(llm)
    await brain.handle({"type": "chat", "text": "Mi equipo favorito va perdiendo", "follow": True})
    assert kinds(outbox) == ["thinking", "thinking"] and outbox[-1]["on"] is False
    assert memory.recent_messages(5) == [] and memory.facts() == []
    assert persona.strings["follow"] in llm.streams[0][-1]["content"]


async def test_brain_answers_and_remembers_what_follows(make_brain, outbox, memory, persona):
    llm = StreamLLM(["[happy] Va, le voy al mismo."])
    brain = make_brain(llm)
    await brain.handle({"type": "chat", "text": "Me gusta el América y va perdiendo", "follow": True})
    assert "say_part" in kinds(outbox) and len(memory.facts()) == 1
    assert memory.recent_messages(5) == [("user", "Me gusta el América y va perdiendo"), ("sapo", "Va, le voy al mismo.")]
    await brain.handle({"type": "chat", "text": "¿y quién gana?"})
    assert persona.strings["follow"] not in llm.streams[1][-1]["content"]


async def test_a_call_inside_a_game_counts_as_a_call(make_brain, outbox):
    class Att:
        call = quiet = True
        fullscreen = False

    att = Att()
    brain = make_brain(StreamLLM([]), attention=att)
    brain.game = "Roblox"
    brain.gaming = True
    if brain.quiet_cause() != "game":
        pytest.skip("sin juego de prueba")
    await brain.sync_quiet()
    assert [m["reason"] for m in outbox if m["type"] == "quiet"] == ["call"]
