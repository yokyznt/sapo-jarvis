import asyncio
import json
import queue

import numpy as np
import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from sapo.protocol import relayed
from sapo.silencio import calla
from sapo.voice.client import Barge, Listener, Speaker, listening, session
from sapo.voice.engine import RATE, WakeMatcher
from tests.test_platica import Ear, Says
from tests.test_voice_stream import FakeLive, FakeMic, FakeOut, FakeVoice

LOUD = np.full(RATE // 10, 0.5, np.float32)
SPEECH = [{"type": "say_start", "id": "1"}, {"type": "say_part", "id": "1", "text": "larga."}, {"type": "say_end", "id": "1"}]


async def until(check, tries=300):
    for _ in range(tries):
        if check():
            return True
        await asyncio.sleep(0.01)
    return False


async def room(first=(), texts=(), over=lambda s: "", ear=None):
    mic = FakeMic()
    mic.barge = queue.Queue()
    ear = ear or Ear()
    lis = Listener(ear, Says(*texts), WakeMatcher("sapo"))
    got, peers = [], []

    async def brain(ws):
        peers.append(ws)
        for msg in first:
            await ws.send(json.dumps(msg))
        async for raw in ws:
            got.append(json.loads(raw))

    async with serve(brain, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}") as ws:
            spk = Speaker(FakeVoice(), live=FakeLive(seconds=2.0, chunks=20), output=FakeOut(pace=1.0))
            task = asyncio.create_task(session(ws, asyncio.get_running_loop(), mic, lis, spk, barge=Barge(lambda: lis.wake, over)))
            await asyncio.sleep(0.05)
            yield got, lis, mic, ear, lambda msg: peers[0].send(json.dumps(msg))
            task.cancel()


def still(got):
    return [m["on"] for m in got if m["type"] == "listening"][-1:] == [True]


async def test_name_and_shut_up_over_its_voice_leaves_the_ear_closed():
    heard = iter(["sapo", "sapo cállate"])
    async for got, lis, mic, _, _ in room(SPEECH, over=lambda s: next(heard, "")):
        assert await until(lambda: mic.muted.is_set())
        for _ in range(8):
            mic.barge.put(LOUD)
        assert await until(lambda: {"type": "hush"} in got)
        assert await until(lambda: not mic.muted.is_set())
        for _ in range(12):
            mic.queue.put(LOUD)
        assert await until(lambda: any(m["type"] == "chat" and calla(m["text"]) for m in got))
        await asyncio.sleep(0.5)
        assert not lis.armed and not still(got)


async def test_name_over_its_voice_still_listens():
    async for got, lis, mic, _, _ in room(SPEECH, over=lambda s: "sapo"):
        assert await until(lambda: mic.muted.is_set())
        for _ in range(8):
            mic.barge.put(LOUD)
        assert await until(lambda: lis.armed and still(got))
        for _ in range(12):
            mic.queue.put(LOUD)
        await asyncio.sleep(0.2)
        assert lis.armed and not any(m["type"] == "chat" for m in got)


async def test_the_circle_closes_the_ear():
    async for got, lis, mic, ear, tell in room(texts=["sapo"]):
        ear.next = [np.zeros(10, np.float32)]
        mic.queue.put(np.zeros(10, np.float32))
        assert await until(lambda: lis.armed and still(got))
        await tell({"type": "unlisten"})
        assert await until(lambda: not lis.armed and not still(got))
        assert not any(m["type"] == "chat" for m in got)


async def test_what_was_being_heard_is_dropped_when_you_stop_it():
    class Slow(Says):
        busy = False

        def transcribe(self, samples):
            import time

            self.busy = True
            time.sleep(0.4)
            return super().transcribe(samples)

    async for got, lis, mic, ear, tell in room():
        lis.stt = Slow("sapo abre chrome")
        ear.next = [np.zeros(10, np.float32)]
        mic.queue.put(np.zeros(10, np.float32))
        assert await until(lambda: lis.stt.busy)
        await tell({"type": "unlisten"})
        await asyncio.sleep(0.9)
        assert not lis.armed and not still(got) and not any(m["type"] == "chat" for m in got)


def test_the_circle_travels_from_the_frog_to_the_ear():
    assert relayed({"type": "unlisten", "x": 1}) == {"type": "unlisten"}
    assert listening(False, True)["on"] is False


@pytest.mark.parametrize("text", ["que te calles", "te puedes callar", "puedes callarte sapo", "cállate gracias", "cállate un ratito", "cállate plis", "ya cállate cabrón", "que se calle", "deja de estar escuchando", "cállate, ya no quiero nada"])
def test_more_ways_to_shut_it_up(text):
    assert calla(text)


@pytest.mark.parametrize("text", ["cállate y pon música", "dile a Juan que se calle", "la boca cállate es una canción", "gracias", "ya no quiero nada", "calla todo"])
def test_not_every_mention_shuts_it_up(text):
    assert not calla(text)
