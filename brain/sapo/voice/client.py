import argparse
import asyncio
import json
import logging
import os
import queue
import re
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from typing import Any

import numpy as np
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from ..animo import unlaugh
from ..config import LiveConfig, Settings, home_dir
from ..energia import full_speed, memory_load
from ..protocol import VERSION, caption, encode, mouth, speaking
from ..silencio import calla, closes, shouted
from ..vault import KeyStore
from . import acting, models
from .fin import bare, commands, completes, continues, doubtful, hold, mend, order, patience, site, strange, unfinished
from .gate import Gate
from .ptt import Ptt
from .engine import END_SILENCE, RATE, TAIL, VOICES, WAKE, WINDOW, Stt, Tts, Vad, Wake, WakeMatcher, WhisperStt, hails, normalize
from .speech import FPS, GEMINI_RATE, LAUGHER, Lips, LiveSession, NoVoice, Onset, Stuck, TtsCache, TtsError, Voice, at_rate, begins, cut_short, mouth_levels, reader, review, sounds_like, whole, words
from .warp import Warp, brisk
from .worker import Worker

log = logging.getLogger("sapo.voice")

MIN_COMMAND = 2
RUSH = 0.35
REST = 300.0
LONG_REST = 1800.0
TIGHT = 75
MARKS = " ,.;:!¡?¿"
REPLY_WINDOW = 60.0
TALK = 8.0
OUT_LATENCY = 0.12
OUT_TAIL = 0.35
TAKES = 3
EARLY_AUDIO = 0.5
EARLY_AHEAD = 1.2
EARLY_PACE = 0.066
EARLY_REST = 0.3
LEAD = 0.6
AFTER = 2.5
ECHO_PEAK = 0.27
LIMIT = 15.0
FILLERS = frozenset("m mm mmm mhm eh ah oh uh um este".split())
FAREWELLS = frozenset({
    "gracias", "muchas gracias", "ya gracias", "ok gracias", "bueno gracias", "no gracias", "nada gracias", "no nada", "nada mas", "es todo",
    "eso es todo", "ya es todo", "seria todo", "eso seria todo", "asi esta bien", "adios", "bye", "hasta luego", "nos vemos",
})
ENGLISH = {"the", "that", "that's", "it's", "is", "are", "was", "what", "what's", "you", "your", "i", "i'm", "and", "to", "of", "on", "in", "this", "it", "okay", "yeah", "yes", "oh", "my", "we", "they", "he", "she", "do", "don't", "can", "with", "for", "be", "have", "so", "just", "right", "now", "go", "get", "but", "all", "out", "up", "how", "why", "who", "where", "when", "please", "thanks", "thank", "hello", "hi", "hey"}
SPANISH_END = set("aeiouáéíóúnslrdzyjx")


def foreign_word(word: str) -> bool:
    if word in ENGLISH or "'" in word:
        return True
    if re.search(r"th|sh|w|k|ee|oo|ph", word):
        return True
    return word[-1] not in SPANISH_END


def foreign(text: str) -> bool:
    words = re.findall(r"[a-záéíóúüñ']+", text.lower())
    if not words or re.search(r"[áéíóúñ¿¡]", text.lower()):
        return False
    bad = sum(foreign_word(w) for w in words)
    return bad * 2 > len(words)


def chat(text: str, follow: bool = False) -> dict[str, Any]:
    msg = {"type": "chat", "text": text, "source": "voice"}
    return {**msg, "follow": True} if follow else msg


def heard(text: str) -> dict[str, Any]:
    return {"type": "heard", "text": text}


def listening(on: bool, soft: bool = False) -> dict[str, Any]:
    return {"type": "listening", "on": on, "soft": True} if soft else {"type": "listening", "on": on}


def wanted(hit: Wake) -> str:
    if not hit.before or len(hit.before.split()) > 12:
        return hit.rest
    if len(hit.rest) < MIN_COMMAND or (order(hit.before) and not order(hit.rest)):
        return hit.before
    return hit.rest


def heads(segment: np.ndarray) -> Iterator[np.ndarray]:
    step = RATE // 50
    frames = segment[: segment.size // step * step].reshape(-1, step)
    if not frames.size:
        return
    level = np.sqrt((frames**2).mean(1))
    start = int(np.argmax(level > 0.1 * level.max())) * step
    pad = np.zeros(RATE // 3, np.float32)
    for seconds in (0.45, 0.6):
        yield np.concatenate([pad, segment[max(0, start - RATE // 20) : start + int(seconds * RATE)], pad])


class Listener:
    def __init__(
        self,
        vad: Vad,
        stt: Stt,
        wake: WakeMatcher,
        timeout: float = 8.0,
        clock: Callable[[], float] = time.monotonic,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        phrase: Callable[[], str] | None = None,
        precise: Callable[[np.ndarray], str] | None = None,
        confirm: Callable[[np.ndarray], str] | None = None,
        kws: Any = None,
        cold: Callable[[], bool] | None = None,
        warm: Callable[[], None] | None = None,
        sense: Callable[[], int] | None = None,
    ) -> None:
        self.sense = sense
        self.cold = cold or (lambda: False)
        self.warm = warm or (lambda: None)
        self.vad = vad
        self.stt = stt
        self.wake = wake
        self.phrase = phrase
        self.precise = precise
        self.confirm = confirm or precise
        self.kws = kws
        self.heard = ""
        self.prefix = ""
        self.half: np.ndarray | None = None
        self.said: np.ndarray | None = None
        self.early: tuple[int, int, Future] | None = None
        self.woke: int | None = None
        self.timeout = timeout
        self.clock = clock
        self.on_event = on_event
        self.armed_until: float | None = None
        self.last_text = ""
        self.last_stt = 0.0
        self.last_reused = False
        self.reused = 0
        self.direct = False
        self.report = True
        self.lock = threading.Lock()
        self.decoding = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt-especulativo")
        self.spec: tuple[Any, np.ndarray, Future] | None = None
        self.exact_pool = Worker("stt-preciso")
        self.exact: tuple[int, int, Future] | None = None
        self.sure = False
        self.hint: tuple[int, bool] | None = None
        self.fired: int | None = None
        self.peeked: tuple[int | None, int] = (None, 0)
        self.midway = False
        self.loose = False
        self.chatting = False
        self.echo: list[str] = []

    @property
    def engaged(self) -> bool:
        return self.armed or self.direct or bool(self.prefix) or self.woke is not None

    @property
    def armed(self) -> bool:
        return self.armed_until is not None

    def feed(self, samples: np.ndarray) -> list[dict[str, Any]]:
        with self.lock:
            out = []
            out.extend(self.spot(samples))
            for segment in self.vad.feed(samples):
                out.extend(self.segment(segment))
            out.extend(self.peek())
            self.foresee()
            self.speculate()
            self.ripen()
            for segment in self.hurry():
                out.extend(self.segment(segment))
            out.extend(self.tick())
            return out

    def spot(self, samples: np.ndarray) -> list[dict[str, Any]]:
        if self.kws is None:
            return []
        try:
            hit = self.kws.feed(samples)
        except Exception as e:
            log.warning("kws falló, lo desactivo: %r", e)
            self.kws = None
            return []
        if not hit or self.armed or self.prefix or self.direct:
            return []
        log.info("palabra clave oída por kws (%.2f)", getattr(self.kws, "score", 0.0))
        self.armed_until = self.clock() + self.timeout
        return self.notify(listening(True))

    def flush(self) -> list[dict[str, Any]]:
        with self.lock:
            out = []
            for segment in self.vad.flush():
                out.extend(self.segment(segment))
            return out

    def tick(self) -> list[dict[str, Any]]:
        late = 0.0 if self.armed_until is None else self.clock() - self.armed_until
        if late > LIMIT or (late > 0 and not self.vad.speaking()):
            if not self.prefix:
                return self.leave()
            self.armed_until = None
            command, self.prefix = self.prefix, ""
            self.heard_line(command)
            return [listening(False), self.send(command)]
        if self.loose:
            self.loose = False
            if not self.engaged:
                return [listening(False, True)]
        return []

    def converse(self, echo: str = "", seconds: float = TALK) -> list[dict[str, Any]]:
        if self.prefix or self.direct or (self.armed and not self.chatting):
            return []
        self.armed_until = self.clock() + seconds
        self.chatting = True
        self.echo = normalize(echo).split()[-6:]
        return [listening(True, True)]

    def leave(self) -> list[dict[str, Any]]:
        self.armed_until = None
        self.chatting = False
        self.prefix = ""
        self.echo = []
        return [listening(False, True)]

    def send(self, command: str) -> dict[str, Any]:
        follow, self.chatting = self.chatting, False
        return chat(command, follow)

    def echoing(self, segment: np.ndarray) -> bool:
        closed = getattr(self.vad, "closed", None)
        if not self.echo or closed is None or closed[0] > 0.2 * RATE or closed[1] > (LEAD + 0.4) * RATE:
            return False
        whole = segment[: segment.size // 512 * 512].reshape(-1, 512)
        loudest = int(np.argmax(np.sum(whole**2, axis=1))) if whole.size else 0
        return closed[0] + loudest * 512 + 256 < ECHO_PEAK * RATE

    def unecho(self, text: str) -> str:
        closed = getattr(self.vad, "closed", None)
        if not self.echo or closed is None or closed[0] > 0.2 * RATE:
            return text
        raw = text.split()
        words = [normalize(w) for w in raw]
        for size in range(min(len(self.echo), len(words) - 1), 0, -1):
            first, *others = self.echo[-size:]
            if words[0] and first.endswith(words[0]) and words[1:size] == others:
                return " ".join(raw[size:])
        return text

    def reset(self) -> None:
        with self.lock:
            self.drop()
            self.vad.reset()
            if self.early is not None:
                self.early[2].cancel()
            self.early = None
            self.peeked = (None, 0)
            self.fired = None
            self.loose = self.loose or self.woke is not None
            self.woke = None
            self.hint = None

    def drop(self) -> None:
        if self.spec is not None:
            self.spec[2].cancel()
        self.spec = None
        if self.exact is not None:
            self.exact[2].cancel()
        self.exact = None

    def foresee(self) -> None:
        if not self.engaged:
            return
        self.warm()
        if self.precise is None or self.cold():
            return
        candidate = getattr(self.vad, "candidate", None)
        lull = getattr(self.vad, "lull", None)
        if candidate is None or lull is None:
            return
        if self.exact is not None and not self.exact[2].done():
            return
        found = candidate()
        if found is not None:
            (start, end), audio = found
            if not self.covers(start, end):
                self.exact = (start, end + TAIL, self.exact_pool.submit(self.precise, audio))
            return
        quiet = lull()
        if quiet is None or self.covers(quiet[0], self.vad.loud):
            return
        self.exact = (quiet[0], quiet[1], self.exact_pool.submit(self.precise, self.vad.audio(*quiet)))

    def covers(self, start: int, end: int) -> bool:
        if self.exact is None or self.exact[0] != start:
            return False
        return self.exact[1] >= min(end - TAIL // 2, getattr(self.vad, "loud", end))

    def ripen(self) -> None:
        suggest = getattr(self.vad, "suggest", None)
        candidate = getattr(self.vad, "candidate", None)
        if suggest is None or candidate is None or not self.engaged:
            return
        found = candidate()
        if found is None:
            return
        start, end = found[0]
        if self.covers(start, end) and self.exact is not None:
            job = self.exact[2]
        elif (self.precise is None or self.cold()) and self.spec is not None and self.spec[0] == found[0]:
            job = self.spec[2]
        else:
            return
        if not job.done() or job.cancelled() or job.exception() is not None:
            return
        text = job.result()
        hit = self.addressed(text, True)
        wait = patience(hit.rest if hit.found else text, self.vad.quick)
        if wait is not None:
            suggest(end, wait)

    def hurry(self) -> list[np.ndarray]:
        lull = getattr(self.vad, "lull", None)
        if self.precise is None or self.exact is None or lull is None or not self.engaged:
            return []
        quiet = lull()
        if quiet is None or not self.covers(quiet[0], self.vad.loud) or self.vad.pos - self.vad.loud < RUSH * RATE:
            return []
        job = self.exact[2]
        if not job.done() or job.cancelled() or job.exception() is not None:
            return []
        text = job.result()
        hit = self.addressed(text, True)
        if order(hit.rest if hit.found else text) != "cerrada":
            return []
        log.info("orden completa, no espero más silencio")
        return self.vad.cut()

    def foreseen(self) -> str:
        closed = getattr(self.vad, "closed", None)
        useful = closed is not None and self.covers(*closed)
        exact, self.exact = self.exact, None
        if exact is None or not useful:
            return ""
        try:
            text = exact[2].result()
        except Exception as e:
            log.info("stt preciso adelantado falló: %r", e)
            return ""
        return "" if foreign(text) else text

    def decode(self, samples: np.ndarray) -> str:
        with self.decoding:
            return self.stt.transcribe(samples)

    def speculate(self) -> None:
        candidate = getattr(self.vad, "candidate", None)
        found = candidate() if candidate is not None else None
        if found is None:
            return
        key, audio = found
        if self.spec is not None and self.spec[0] == key:
            return
        self.drop()
        self.spec = (key, audio, self.pool.submit(self.decode, audio))

    def guess(self, segment: np.ndarray) -> str | None:
        spec, self.spec = self.spec, None
        if spec is None:
            return None
        _, audio, job = spec
        if len(audio) != len(segment) or not np.array_equal(audio, segment):
            job.cancel()
            return None
        try:
            return job.result()
        except Exception as e:
            log.info("stt especulativo falló: %r", e)
            return None

    def transcribe(self, segment: np.ndarray) -> str:
        start = time.perf_counter()
        cold = self.cold()
        sure = "" if cold else self.foreseen()
        self.sure = bool(sure)
        if sure:
            self.drop()
            self.last_reused = True
            self.reused += 1
            self.last_stt = time.perf_counter() - start
            self.last_text = sure
            log.info("stt preciso adelantado, esperé %.0f ms (%.1f s de audio)", self.last_stt * 1000, len(segment) / RATE)
            return sure
        text = self.guess(segment)
        self.last_reused = text is not None
        if text is None:
            text = self.decode(segment)
        else:
            self.reused += 1
        self.last_stt = time.perf_counter() - start
        self.last_text = text
        self.sure = cold and self.clear(text)
        log.info("stt %.0f ms%s (%.1f s de audio)", self.last_stt * 1000, " especulativo" if self.last_reused else "", len(segment) / RATE)
        return text

    def clear(self, text: str) -> bool:
        hit = self.addressed(text, False)
        return (hit.found or self.armed or self.direct) and order(mend(hit.rest if hit.found else text)) == "cerrada"

    def angles(self, segment: np.ndarray) -> Iterator[np.ndarray]:
        for skip in (0.0, 0.65, 0.8):
            yield np.concatenate([np.zeros(int(0.4 * RATE), np.float32), segment[int(skip * RATE) :], np.zeros(RATE // 5, np.float32)])

    def fix(self, segment: np.ndarray, command: str) -> str:
        command = mend(command)
        if (command and not doubtful(command)) or segment.size > 6 * RATE:
            return command
        for audio in self.angles(segment):
            try:
                text = "" if self.precise is None else self.precise(audio)
                text = text or self.decode(audio)
            except Exception as e:
                log.info("no pude oír de nuevo: %r", e)
                return command
            hit = self.addressed(text, False)
            again = mend(hit.rest if hit.found else text)
            if commands(again):
                log.info("orden rescatada al oír de nuevo")
                return again
        return command

    def notify(self, msg: dict[str, Any]) -> list[dict[str, Any]]:
        if self.on_event is None:
            return [msg]
        self.on_event(msg)
        return []

    def peek(self) -> list[dict[str, Any]]:
        if self.armed or self.prefix or self.direct:
            return []
        part = getattr(self.vad, "partial", None)
        ongoing = getattr(self.vad, "ongoing", None)
        found = part() if part is not None else None
        talking = found is None
        if talking and ongoing is not None:
            found = ongoing()
        if found is None:
            return []
        start, audio = found
        if self.woke == start:
            return []
        if self.hint is not None and self.hint[0] != start:
            self.hint = None
        out: list[dict[str, Any]] = []
        if self.spec is not None and self.spec[0][0] == start and self.spec[2].done() and self.named(self.spec[2]):
            self.woke = start
            log.info("palabra clave oída a media frase")
            return self.notify(listening(True))
        if self.early is not None and self.early[2].done():
            key, _, job = self.early
            self.early = None
            try:
                text = job.result()
            except Exception:
                text = ""
            self.tune()
            hit = self.wake.match(text)
            if key == start and hit.found and not (hit.last and self.midway):
                self.woke = start
                log.info("palabra clave oída a media frase")
                return self.notify(listening(True))
            if key == start and self.wake.sense > 0 and (hit.found or hit.kind == "parece"):
                self.hint = (start, hails(text))
        size = len(audio)
        if self.early is None and (0.9 if talking else 0.5) * RATE <= size <= (2.2 if talking else 4) * RATE:
            last = self.peeked
            if last[0] != start or size - last[1] >= (0.6 if talking else 0.35) * RATE:
                self.peeked = (start, size)
                self.midway = talking
                self.early = (start, size, self.pool.submit(self.decode, audio))
        return out

    def named(self, job: Future) -> bool:
        if job.cancelled() or job.exception() is not None:
            return False
        return self.wake.match(job.result()).found

    def refresh(self) -> None:
        self.rename()
        self.tune()

    def tune(self) -> None:
        if self.sense is not None:
            self.wake.sense = self.sense()

    def rename(self) -> None:
        if self.phrase is None:
            return
        try:
            wanted = self.phrase() or WAKE
        except Exception:
            return
        if wanted != getattr(self.wake, "source", wanted):
            self.wake = WakeMatcher(wanted)
            log.info("palabra clave nueva: %r", wanted)

    def better(self, segment: np.ndarray, quick: str, armed: bool) -> str:
        if self.precise is None or self.sure:
            return quick
        start = time.perf_counter()
        try:
            text = self.precise(segment)
        except Exception as e:
            log.info("stt preciso falló: %r", e)
            return quick
        if not text:
            return quick
        log.info("stt preciso %.0f ms", (time.perf_counter() - start) * 1000)
        if foreign(text) and quick.strip():
            log.info("stt preciso en otro idioma, uso el rápido")
            return quick
        text = self.unecho(text)
        hit = self.addressed(text, False)
        if hit.found:
            return hit.rest
        return text if armed else quick

    def finish(self, command: str, out: list[dict[str, Any]]) -> list[dict[str, Any]]:
        command = " ".join(f"{self.prefix} {command}".split())
        self.prefix = ""
        command = mend(command)
        if (unfinished(command) or bare(command)) and not self.direct:
            self.prefix = command
            self.armed_until = self.clock() + hold(command)
            self.half = self.said
            log.info("frase a medias, espero el resto")
            return out + [listening(True)]
        if len(command) >= MIN_COMMAND:
            self.heard_line(command)
            closed = getattr(self.vad, "closed", None)
            self.fired = closed[1] if closed is not None else None
            self.half = self.said
            out.append(self.send(command))
        self.chatting = False
        return out

    def heard_line(self, command: str) -> None:
        self.heard = command

    def segment(self, segment: np.ndarray) -> list[dict[str, Any]]:
        self.refresh()
        woke, self.woke = self.woke, None
        if self.early is not None:
            self.early[2].cancel()
            self.early = None
        result = self.handle(segment, woke is not None)
        self.hint = None
        if woke is not None and not self.armed and not self.prefix and not any(m.get("type") == "chat" for m in result):
            result = result + [listening(False, True)]
        return result

    def addressed(self, text: str, woke: bool) -> Wake:
        hit = self.wake.match(text)
        if hit.found:
            return Wake(True, wanted(hit), hit.score, last=hit.last)
        if hit.kind == "parece":
            return Wake(bool(hit.before or order(hit.rest)), hit.rest, 0.0, "parece", hit.before, hit.last)
        if hit.kind == "mencion" and len(hit.before.split()) == 1 and order(hit.rest):
            return Wake(True, hit.rest, hit.score)
        if hit.kind == "quiza" and not hit.before and (woke or self.precise is None) and order(hit.rest):
            return Wake(True, hit.rest, hit.score)
        kind = order(text) if woke and not self.wake.someone(text) else ""
        if not kind:
            return hit
        raw = text.split()
        size = self.wake.size
        rest = " ".join(raw[size:]).strip(MARKS)
        if raw[size - 1][-1] in MARKS and order(rest) == kind:
            return Wake(True, rest, hit.score)
        return Wake(True, " ".join(raw), hit.score)

    def arbitrate(self, segment: np.ndarray, text: str, woke: bool) -> tuple[str, Wake]:
        hit = self.addressed(text, woke and self.sure)
        if self.sure or (hit.found and hit.kind != "parece"):
            return text, hit
        words = " ".join(text.split()[:3])
        if not woke and self.hint is None and not hit.kind and not hails(words) and self.wake.close(words) < 0.5 and not order(text):
            return text, hit
        if self.confirm is not None:
            try:
                better = self.confirm(segment)
            except Exception as e:
                log.info("stt preciso falló: %r", e)
                better = ""
            if better and not foreign(better):
                again = self.addressed(better, woke)
                if again.kind == "parece" and self.wake.someone(text):
                    return text, Wake(False, text)
                if not again.found and self.resembles(hit, better):
                    log.info("me sonó a mi nombre")
                    return text, hit
                self.sure = True
                return better, again if again.found else self.recall(better) or again
        if woke and hit.kind and not self.wake.someone(text):
            return text, Wake(True, hit.rest, hit.score)
        return text, hit if hit.found else self.recall(text) or hit

    def opens(self, segment: np.ndarray, text: str) -> bool:
        before = getattr(self.vad, "before", None)
        lost = before() if before is not None and normalize(text) else None
        if lost is None and not order(mend(text)):
            return False
        for head in heads(segment if lost is None else lost):
            try:
                hit = self.wake.match(self.decode(head))
            except Exception as e:
                log.info("no pude oír el principio: %r", e)
                return False
            if hit.found and not hit.before and not hit.rest:
                log.info("mi nombre se oyó solo al principio")
                return True
        return False

    def recall(self, text: str) -> Wake | None:
        raw = text.split()
        if self.hint is None or not raw or self.wake.match(text).kind == "mencion" or self.wake.denied(text):
            return None
        for skip in range(min(3, len(raw))):
            rest = mend(" ".join(raw[skip:]))
            if order(rest):
                log.info("mi nombre se oyó al principio de la frase")
                return Wake(True, rest)
        if not self.hint[1]:
            return None
        log.info("mi nombre se oyó al principio de la frase")
        return Wake(True, " ".join(raw[2:]) if hails(text) else text)

    def resembles(self, hit: Wake, better: str) -> bool:
        if not hit.found or hit.kind != "parece" or self.wake.match(better).kind == "mencion" or self.wake.denied(better):
            return False
        return hails(better) or bool(order(hit.rest))

    def follows(self, segment: np.ndarray, text: str) -> str:
        fired, self.fired = self.fired, None
        closed = getattr(self.vad, "closed", None)
        if fired is None or closed is None or closed[0] - fired > 1.5 * RATE:
            return ""
        return continues(text) or completes(self.heard, text) or self.reopens(segment, text)

    def reopens(self, segment: np.ndarray, text: str) -> str:
        if self.half is None or segment.size > 2 * RATE or not normalize(text).startswith("en") or not site(self.heard):
            return ""
        whole = self.together(self.half, segment)
        return whole if site(whole) == site(self.heard) and site(whole, True) else ""

    def together(self, half: np.ndarray, segment: np.ndarray) -> str:
        audio = np.concatenate([half, segment])
        try:
            text = ("" if self.precise is None else self.precise(audio)) or self.decode(audio)
        except Exception as e:
            log.info("no pude oír la frase junta: %r", e)
            return ""
        hit = self.addressed(text, True)
        return mend(hit.rest if hit.found else text)

    def rejoin(self, segment: np.ndarray, command: str) -> str:
        half, self.half = self.half, None
        if not self.prefix or half is None or not strange(f"{self.prefix} {command}"):
            return command
        whole = self.together(half, segment)
        if not order(whole) or strange(whole) or normalize(whole).split()[0] != normalize(self.prefix).split()[0]:
            return command
        log.info("orden entendida al juntar las dos partes")
        self.prefix = ""
        return whole

    def handle(self, segment: np.ndarray, woke: bool = False) -> list[dict[str, Any]]:
        self.said = segment
        if self.direct:
            text = self.transcribe(segment)
            hit = self.addressed(text, False)
            command = self.better(segment, hit.rest if hit.found else text, True)
            return self.finish(command, [])
        if self.armed:
            if self.chatting and self.echoing(segment):
                log.info("era mi propio eco")
                return []
            text = self.unecho(self.transcribe(segment))
            hit = self.addressed(text, False)
            rest = hit.rest if hit.found else " ".join(text.split())
            said = normalize(rest)
            if self.chatting and not hit.found and said in FAREWELLS:
                log.info("se despidió, cierro la plática")
                return self.leave()
            if not self.prefix and (len(rest) < MIN_COMMAND or (self.chatting and set(said.split()) <= FILLERS)):
                if hit.found:
                    self.chatting = False
                    self.armed_until = self.clock() + self.timeout
                log.info("solo oí la palabra clave o ruido, sigo escuchando")
                return []
            if hit.found:
                self.chatting = False
            self.armed_until = None
            out = self.notify(listening(False))
            command = self.better(segment, rest if hit.found else text, True)
            self.echo = []
            return self.finish(self.rejoin(segment, command), out)
        text = self.transcribe(segment)
        more = self.follows(segment, text)
        if more:
            log.info("la orden seguía")
            return self.finish(self.better(segment, more, False), [])
        text, hit = self.arbitrate(segment, text, woke)
        if not hit.found and hit.kind != "mencion" and self.opens(segment, text):
            hit = Wake(True, mend(text), 1.0)
        if not hit.found and woke:
            command = self.fix(segment, "")
            if command:
                self.sure = True
                hit = Wake(True, command, 1.0)
        if not hit.found:
            clean = " ".join(text.split())
            return [heard(clean)] if self.report and len(clean) >= 3 else []
        if len(hit.rest) >= MIN_COMMAND:
            out = self.notify(listening(True))
            command = self.fix(segment, self.better(segment, hit.rest, False))
            if len(command) < MIN_COMMAND:
                log.info("solo era mi nombre, sigo escuchando")
                self.armed_until = self.clock() + self.timeout
                return out
            if unfinished(command) or bare(command):
                return self.finish(command, out)
            return self.finish(command, out + [listening(False)])
        self.armed_until = self.clock() + self.timeout
        return [listening(True)]


class Barge:
    def __init__(self, wake: Callable[[], WakeMatcher], transcribe: Callable[[np.ndarray], str], window: float = 2.0, step: float = 0.4, floor: float = 0.004) -> None:
        self.wake = wake
        self.transcribe = transcribe
        self.size = int(RATE * window)
        self.step = int(RATE * step)
        self.floor = floor
        self.buf = np.zeros(0, np.float32)
        self.fresh = 0
        self.leaks = False
        self.said: list[str] = []
        self.shut = False
        self.after: np.ndarray | None = None
        self.left = 0
        self.new = 0
        self.before = ""

    def follow(self) -> None:
        self.after = self.buf
        self.left = int(RATE * AFTER)
        self.new = 0
        self.before = " ".join(self.said)

    def trail(self, samples: np.ndarray) -> bool:
        if self.after is None:
            return False
        self.after = np.concatenate([self.after, samples.astype(np.float32)])[-self.size :]
        self.left -= samples.size
        self.new += samples.size
        last = self.left <= 0
        if self.new < self.step and not last:
            return False
        self.new = 0
        audio = self.after
        if last:
            self.after = None
        if float(np.sqrt(np.mean(audio[-2 * self.step :] ** 2))) < self.floor:
            return False
        if not closes(self.transcribe(audio), self.before):
            return False
        log.info("me callaron al interrumpirme")
        self.after = None
        return True

    def reset(self) -> None:
        self.buf = np.zeros(0, np.float32)
        self.fresh = 0
        self.leaks = False
        self.said = []

    def tail(self, pending: queue.Queue, seconds: float) -> np.ndarray:
        parts = [self.buf]
        while True:
            try:
                parts.append(pending.get_nowait())
            except queue.Empty:
                return np.concatenate(parts).astype(np.float32)[-int(RATE * seconds) :]

    def feed(self, samples: np.ndarray) -> bool:
        self.buf = np.concatenate([self.buf, samples.astype(np.float32)])[-self.size :]
        self.fresh += samples.size
        if self.fresh < self.step or self.buf.size < 2 * self.step:
            return False
        self.fresh = 0
        if float(np.sqrt(np.mean(self.buf[-self.step :] ** 2))) < self.floor:
            return False
        self.leaks = True
        wake = self.wake()
        said = " ".join(self.said)
        near = wake.near(said)
        if near and shouted(said):
            return False
        text = self.transcribe(self.buf)
        if text and shouted(text, said):
            log.info("me callaron")
            self.reset()
            self.shut = True
            return True
        if near or not text or not wake.match(text).found:
            return False
        log.info("me interrumpieron")
        self.follow()
        self.reset()
        return True


class Mic:
    def __init__(self, device: int | str | None = None, block: float = WINDOW / RATE) -> None:
        import sounddevice as sd

        self.queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=600)
        self.barge: queue.Queue[np.ndarray] = queue.Queue(maxsize=300)
        self.muted = threading.Event()
        self.stream = sd.InputStream(
            samplerate=RATE, channels=1, dtype="float32", blocksize=int(RATE * block), device=device, callback=self.callback
        )

    def callback(self, data, frames, info, status) -> None:
        target = self.barge if self.muted.is_set() else self.queue
        try:
            target.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def drain(self) -> None:
        for q in (self.queue, self.barge):
            while not q.empty():
                q.get_nowait()

    def __enter__(self) -> "Mic":
        self.stream.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stream.stop()
        self.stream.close()


class Utterance:
    def __init__(self, id: str, wait: float = 20.0) -> None:
        self.id = id
        self.wait = wait
        self.parts: queue.Queue[str | None] = queue.Queue()
        self.closed = False

    def add(self, text: str) -> None:
        if not self.closed:
            self.parts.put(text)

    def end(self) -> None:
        if not self.closed:
            self.closed = True
            self.parts.put(None)

    def __iter__(self) -> Iterator[str]:
        while True:
            try:
                item = self.parts.get(timeout=self.wait)
            except queue.Empty:
                return
            if item is None:
                return
            yield item


class Output:
    def __init__(self, sd: Any, rate: int, device: int | str | None, patience: float = 2.0) -> None:
        self.limit = int(rate * OUT_LATENCY)
        self.patience = patience
        self.rest = np.zeros(0, dtype=np.float32)
        self.open = True
        self.room = threading.Condition()
        self.out = sd.OutputStream(samplerate=rate, channels=1, dtype="float32", device=device, latency=OUT_LATENCY, callback=self.feed)
        self.out.start()

    @property
    def active(self) -> bool:
        return self.open and self.out.active

    def feed(self, data: np.ndarray, frames: int, when: Any, status: Any) -> None:
        with self.room:
            ready, self.rest = self.rest[:frames], self.rest[frames:]
            self.room.notify_all()
        data[: ready.size, 0] = ready
        data[ready.size :] = 0

    def write(self, block: np.ndarray) -> None:
        samples = np.asarray(block, dtype=np.float32).ravel()
        while samples.size:
            with self.room:
                if not self.room.wait_for(lambda: self.rest.size < self.limit or not self.open, self.patience):
                    self.open = False
                    raise OSError("la salida de audio dejó de responder")
                if not self.open:
                    return
                take = self.limit - self.rest.size
                self.rest = np.concatenate([self.rest, samples[:take]])
            samples = samples[take:]

    def shut(self) -> None:
        with self.room:
            self.open = False
            self.rest = self.rest[:0]
            self.room.notify_all()

    def abort(self) -> None:
        self.shut()
        self.out.abort()

    def close(self) -> None:
        self.shut()
        self.out.close()


def movable(sd: Any) -> int | None:
    return next((h["default_output_device"] for h in sd.query_hostapis() if "DirectSound" in h["name"] and h["default_output_device"] >= 0), None)


def open_output(device: int | str | None) -> Callable[[int], Any]:
    def make(rate: int) -> Output:
        import sounddevice as sd

        return Output(sd, rate, movable(sd) if device is None else device)

    return make


class Early:
    def __init__(self, text: str, blocks: queue.Queue, clock: Callable[[], float] = time.monotonic) -> None:
        self.text, self.blocks, self.clock = text, blocks, clock
        self.level = acting.Level()
        self.on = False
        self.since = 0.0
        self.sent = 0

    def put(self, samples: np.ndarray, last: bool = False) -> None:
        piece = samples[self.sent :]
        self.sent += piece.size
        out = self.level.feed(piece, last)
        if out.size:
            self.blocks.put(out)

    def feed(self, got: list[np.ndarray], size: int, said: str) -> None:
        if not self.on:
            if size < EARLY_AUDIO * GEMINI_RATE or not begins(self.text, said):
                return
            self.on, self.since = True, self.clock()
            self.blocks.put(caption(self.text, len(" ".join(words(self.text))) * EARLY_PACE + len(re.findall(r"[,;:.!?](?=\s)", self.text)) * EARLY_REST))
        ahead = int((self.clock() - self.since + EARLY_AHEAD) * GEMINI_RATE)
        if min(ahead, size) - self.sent >= GEMINI_RATE // 10:
            self.put(np.concatenate(got)[:ahead])


class Speaker:
    def __init__(
        self,
        voice,
        device: int | str | None = None,
        on_mouth: Callable[[dict[str, Any]], None] | None = None,
        live: LiveSession | None = None,
        output: Callable[[int], Any] | None = None,
        poll: float = 0.02,
        laughs: acting.Laughs | None = None,
        speed: Callable[[], float] | None = None,
        patience: float = 8.0,
        spare: LiveSession | None = None,
        hear: Callable[[np.ndarray], str] | None = None,
    ) -> None:
        self.voice = voice
        self.hear = hear
        self.lanes = [(one, threading.Lock()) for one in (live, spare) if one is not None]
        for one, _ in self.lanes:
            one.hasty = len(self.lanes) > 1
        self.speed = speed or (lambda: 1.0)
        self.patience = patience
        self.laughs = laughs
        self.device = device
        self.on_mouth = on_mouth or (lambda msg: None)
        self.live = live
        self.output = output or open_output(device)
        self.poll = poll
        self.last_first_audio = 0.0
        self.last_engine = ""
        self.out = None
        self.out_rate = 0
        self.gen = 0
        self.talking = False
        self.began = 0.0

    def stream(self, rate: int):
        if self.out is not None and self.out_rate == rate and getattr(self.out, "active", True):
            return self.out
        self.close()
        self.out = self.output(rate)
        self.out_rate = rate
        return self.out

    def close(self) -> None:
        if self.out is not None:
            try:
                self.out.close()
            except Exception:
                pass
        self.out = None

    def cut(self) -> None:
        out = self.out
        if out is not None:
            try:
                out.abort()
            except Exception:
                pass
        self.close()

    def hush(self) -> None:
        self.gen += 1

    def play(self, samples: np.ndarray, rate: int) -> None:
        gen = self.gen
        out = self.stream(rate)
        for block, level in mouth_levels(smooth_edges(samples, rate), rate):
            if self.gen != gen:
                self.cut()
                return
            out.write(block.reshape(-1, 1).astype(np.float32))
            self.on_mouth(mouth(level))
        out.write(np.zeros((int(rate * OUT_TAIL), 1), dtype=np.float32))

    def say(self, text: str, gen: int | None = None) -> None:
        if gen is not None and gen != self.gen:
            return
        if self.live is not None:
            self.say_parts([text], gen)
            return
        start = time.perf_counter()
        samples, rate = self.voice.synth(text)
        self.last_first_audio = time.perf_counter() - start
        log.info("voz local %.0f ms", self.last_first_audio * 1000)
        self.on_mouth(speaking(True))
        self.on_mouth(caption(text, samples.size / rate))
        try:
            self.play(samples, rate)
        finally:
            self.on_mouth(mouth(0.0))
            self.on_mouth(speaking(False))

    def stream_say(self, blocks: Iterable[np.ndarray], rate: int = GEMINI_RATE, gen: int | None = None) -> bool:
        gen = self.gen if gen is None else gen
        self.talking = False
        self.began = time.perf_counter()
        try:
            played = self.play_blocks(blocks, rate, gen)
            if played and self.gen == gen:
                self.stream(rate).write(np.zeros((int(rate * OUT_TAIL), 1), dtype=np.float32))
            return played
        finally:
            self.quiet()

    def quiet(self) -> None:
        if self.talking:
            self.on_mouth(mouth(0.0))
            self.on_mouth(speaking(False))
        self.talking = False

    def play_blocks(self, blocks: Iterable[np.ndarray], rate: int, gen: int) -> bool:
        onset, lips = Onset(), Lips()
        step = max(1, rate // FPS)
        played = False
        for block in blocks:
            audio = onset(block)
            for i in range(0, audio.size, step):
                if self.gen != gen:
                    self.cut()
                    return played
                piece = audio[i : i + step]
                if not self.talking:
                    self.talking = True
                    self.last_first_audio = time.perf_counter() - self.began
                    self.on_mouth(speaking(True))
                self.stream(rate).write(piece.reshape(-1, 1))
                self.on_mouth(mouth(lips(piece)))
                played = True
        if self.gen != gen:
            self.cut()
        return played

    def local(self) -> bool:
        engine = getattr(self.voice, "engine", None)
        return callable(engine) and engine() == "local"

    def tuned(self, blocks: Iterable[np.ndarray]) -> Iterable[np.ndarray]:
        return blocks if self.local() else Warp(self.speed()).run(brisk(blocks))

    def say_parts(self, parts: Iterable[str], gen: int | None = None) -> None:
        gen = self.gen if gen is None else gen
        if self.gen != gen:
            return
        ready: queue.Queue = queue.Queue(maxsize=max(1, len(self.lanes)))
        threading.Thread(target=self.produce, args=(parts, ready, gen), daemon=True).start()
        self.talking = False
        self.began = time.perf_counter()
        try:
            while self.gen == gen:
                phrase = self.take(ready, gen)
                if phrase is None:
                    break
                text, waiting = phrase
                pace = 1.0 if self.local() else self.speed()
                coming = self.drain(waiting, gen)
                first = next(coming, None)
                if isinstance(first, dict):
                    self.on_mouth({**first, "seconds": round(first["seconds"] / pace, 2)})
                    self.play_blocks(self.tuned(coming), GEMINI_RATE, gen)
                    continue
                blocks = [] if first is None else [first, *coming]
                if not self.local():
                    blocks = list(brisk(blocks))
                if self.gen != gen:
                    self.cut()
                    break
                self.on_mouth(caption(text, sum(b.size for b in blocks) / GEMINI_RATE / pace))
                self.play_blocks(self.tuned(blocks), GEMINI_RATE, gen)
            if self.talking and self.gen == gen:
                self.stream(GEMINI_RATE).write(np.zeros((int(GEMINI_RATE * OUT_TAIL), 1), dtype=np.float32))
        finally:
            self.quiet()

    def take(self, q: queue.Queue, gen: int):
        while self.gen == gen:
            try:
                return q.get(timeout=self.poll)
            except queue.Empty:
                continue
        return None

    def drain(self, q: queue.Queue, gen: int) -> Iterator[np.ndarray]:
        while True:
            block = self.take(q, gen)
            if block is None:
                return
            yield block

    def offer(self, q: queue.Queue, item, gen: int) -> bool:
        while self.gen == gen:
            try:
                q.put(item, timeout=self.poll)
                return True
            except queue.Full:
                continue
        return False

    def split(self, parts: Iterable[str]) -> Iterator[tuple[np.ndarray | None, str]]:
        laughs = None if self.local() else self.laughs
        for text in parts:
            text = text.strip()
            if not text:
                continue
            found = acting.pieces(text) if laughs is not None else [(False, text)]
            takes = [laughs.get(acting.seconds(piece)) if laugh else None for laugh, piece in found]
            if any(laugh and take is None for (laugh, _), take in zip(found, takes)):
                yield None, unlaugh(text) or text
                continue
            for (_, piece), take in zip(found, takes):
                yield take, piece

    def produce(self, parts: Iterable[str], ready: queue.Queue, gen: int) -> None:
        lost = threading.Event()
        jobs: list[threading.Thread] = []
        try:
            for turn, (take, text) in enumerate(self.split(parts)):
                if self.gen != gen:
                    return
                blocks: queue.Queue = queue.Queue()
                if not self.offer(ready, (text, blocks), gen):
                    return
                if take is not None:
                    blocks.put(take)
                    blocks.put(None)
                elif len(self.lanes) < 2:
                    self.prepare(text, blocks, gen, lost, turn)
                else:
                    while len(jobs) >= len(self.lanes):
                        jobs.pop(0).join()
                    jobs.append(threading.Thread(target=self.prepare, args=(text, blocks, gen, lost, turn), daemon=True))
                    jobs[-1].start()
        finally:
            self.offer(ready, None, gen)

    def prepare(self, text: str, blocks: queue.Queue, gen: int, lost: threading.Event, turn: int) -> None:
        try:
            if self.fetch(text, blocks, gen, 0.0 if lost.is_set() else self.patience, turn):
                lost.clear()
            else:
                lost.set()
        except Exception as e:
            log.warning("no pude preparar la frase: %s", type(e).__name__)
        finally:
            blocks.put(None)

    def lane(self, turn: int, again: bool):
        mine = self.lanes[turn % len(self.lanes)]
        if again:
            for one in (mine, *self.lanes):
                if one[1].acquire(blocking=False):
                    return one
        mine[1].acquire()
        return mine

    def once(self, text: str, gen: int, turn: int, again: bool = False, early: Early | None = None) -> tuple[np.ndarray, float] | None:
        live, busy = self.lane(turn, again)
        limit = int(acting.longest(text) * GEMINI_RATE)
        got: list[np.ndarray] = []
        size = 0
        try:
            with closing(live.speak(text)) as stream:
                for block in stream:
                    if self.gen != gen:
                        return None
                    got.append(block)
                    size += block.size
                    if early is not None:
                        early.feed(got, size, getattr(live, "partial", ""))
                    if size > limit:
                        log.warning("live se alargó, corto en %.1f s", size / GEMINI_RATE)
                        break
            said, score = getattr(live, "last_said", ""), live.last_score
        except TtsError as e:
            if early is None or not early.on:
                raise
            log.warning("la voz se cortó a media frase: %s", e)
            return np.concatenate(got), 0.35
        finally:
            busy.release()
        if not got:
            return np.zeros(0, dtype=np.float32), 0.0
        samples, grade = review(text, np.concatenate(got), said, score)
        if grade == 0.5 and self.hear is not None and size <= limit and cut_short(text, said) and whole(text, self.hear(at_rate(samples, GEMINI_RATE, RATE))):
            grade = 1.0
        if grade >= 1.0 and not said and self.hear is not None and not (early is not None and early.on):
            if not sounds_like(text, self.hear(at_rate(samples, GEMINI_RATE, RATE))):
                log.warning("la voz dijo otra cosa")
                grade = 0.1
        return samples, grade

    def read(self, text: str, gen: int, patience: float, turn: int = 0, early: Early | None = None) -> tuple[np.ndarray, float]:
        until = time.monotonic() + patience
        best, kept, takes, begin = -1.0, np.zeros(0, dtype=np.float32), 0, turn
        while self.gen == gen and takes < TAKES:
            turn += 1
            try:
                take = self.once(text, gen, turn - 1, turn - 1 > begin, early)
            except NoVoice:
                raise
            except TtsError as e:
                if time.monotonic() >= until:
                    if kept.size:
                        break
                    raise
                if isinstance(e, Stuck):
                    log.info("live no arranca, paso la frase a la otra conexión")
                else:
                    time.sleep(0.2)
                continue
            if take is None:
                return kept[:0], 0.0
            takes += 1
            samples, grade = take
            if early is not None and early.on:
                return samples, grade
            if samples.size and grade > best:
                best, kept = grade, samples
            if grade >= 1.0:
                break
            log.info("la voz falló la frase (%.2f), la pido otra vez", grade)
        return kept, best

    def fetch(self, text: str, blocks: queue.Queue, gen: int, patience: float = 0.0, turn: int = 0) -> bool:
        if self.local():
            blocks.put(at_rate(*self.voice.synth(text)))
            self.last_engine = "local"
            return True
        self.last_engine = "silencio"
        if self.live is None:
            return False
        start, name = time.perf_counter(), self.live.name()
        cache = getattr(self.voice, "cache", None)
        hit = cache.get("live", name, text) if cache else None
        if hit is not None:
            blocks.put(hit[0])
            self.last_engine = "cache"
            return True
        early = Early(text, blocks) if turn == 0 else None
        try:
            samples, grade = self.read(text, gen, patience, turn, early)
        except TtsError as e:
            log.warning("no hablo esta vez: %s", e)
            return False
        if self.gen != gen:
            return True
        if not samples.size:
            return False
        log.info("live frase lista %.0f ms", (time.perf_counter() - start) * 1000)
        audio = np.concatenate(list(acting.Level().run(samples[i : i + 2400] for i in range(0, samples.size, 2400))))
        if early is not None and early.on:
            early.put(samples if grade >= 0.3 else samples[: early.sent], last=True)
        else:
            blocks.put(audio)
        self.last_engine = "live"
        if cache and grade >= 1.0:
            cache.put("live", name, text, audio, GEMINI_RATE)
        return True


def smooth_edges(samples: np.ndarray, rate: int, ms: float = 12.0) -> np.ndarray:
    n = min(len(samples) // 2, int(rate * ms / 1000))
    if n <= 1:
        return samples.astype(np.float32)
    out = samples.astype(np.float32).copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    out[:n] *= ramp
    out[-n:] *= ramp[::-1]
    return out


def build_voice(args: argparse.Namespace, conf: LiveConfig, key: Callable[[], str | None] | None = None) -> Voice:
    v, key = conf.voice, key or KeyStore().get
    local = Tts(voice=v.voice if v.voice[:3] in ("ef_", "em_") else args.voz, pitch=v.pitch, speed=v.speed)

    def engine() -> str:
        local.sid = VOICES.get(conf.voice.voice, local.sid)
        local.pitch, local.speed = conf.voice.pitch, conf.voice.speed
        return conf.voice.engine if key() else "local"

    return Voice(local, engine, TtsCache())


def build_live(conf: LiveConfig) -> LiveSession:
    v = conf.voice
    return LiveSession(
        KeyStore().get,
        v.live_model,
        v.gemini_voice,
        timeout=v.live_timeout,
        settings=lambda: (conf.voice.enabled and conf.voice.engine == "gemini", conf.voice.live_model, conf.voice.gemini_voice),
        reader=lambda: reader(conf.brain.accent),
    )


class Settled:
    def __init__(self, value: Callable[[], Any], wait: float = 90.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.value, self.wait, self.clock = value, wait, clock
        self.seen, self.since = value(), clock() - wait

    def __call__(self) -> bool:
        now = self.value()
        if now != self.seen:
            self.seen, self.since = now, self.clock()
        return self.clock() - self.since >= self.wait


def build_laughs(conf: LiveConfig) -> acting.Laughs:
    def record(ask: str) -> tuple[np.ndarray, str]:
        v = conf.voice
        one = LiveSession(KeyStore().get, v.live_model, v.gemini_voice, timeout=v.live_timeout, reader=lambda: LAUGHER, temperature=1.0)
        got: list[np.ndarray] = []
        try:
            stream = one.turn(ask) if one.warm() else iter(())
            for block in stream:
                got.append(block)
                if sum(b.size for b in got) > GEMINI_RATE * 6:
                    break
        finally:
            one.stop()
        return (np.concatenate(got) if got else np.zeros(0, dtype=np.float32)), one.last_said

    return acting.Laughs(home_dir() / "risas", lambda: conf.voice.gemini_voice, record)


def build_kws(conf: LiveConfig) -> Any:
    v = conf.voice
    if v.wake_engine != "oww":
        return None
    try:
        from .kws import Kws

        return Kws(v.wake_model)
    except Exception as e:
        log.warning("no pude cargar el modelo oww (%r), uso activación por texto", e)
        return None


def rest(models: list[Any], sleep: Callable[[float], None] = time.sleep, load: Callable[[], int] = memory_load) -> None:
    while True:
        sleep(20.0)
        after = REST if load() >= TIGHT else LONG_REST
        for model in models:
            if model.nap(after):
                log.info("%s en reposo", type(model).__name__)


async def run(args: argparse.Namespace) -> None:
    loop = asyncio.get_running_loop()
    print("Cargando modelos de voz...", flush=True)
    start = time.perf_counter()
    conf = LiveConfig()
    vad, stt = Vad(silence=args.silencio, quick=end_silence(conf, args.silencio_rapido)), Stt()
    precise = WhisperStt() if conf.voice.stt == "preciso" else None

    def phrase() -> str:
        if args.palabra:
            return args.palabra
        conf.poll()
        return conf.voice.wake

    voice = build_voice(args, conf)

    def usable() -> bool:
        return precise is not None and precise.ready and conf.voice.stt == "preciso"

    def exact(samples: np.ndarray) -> str:
        return precise.transcribe(samples) if usable() else ""

    def confirm(samples: np.ndarray) -> str:
        return precise.confirm(samples) if usable() else ""

    def cold() -> bool:
        return not usable() or precise.cold

    def warm() -> None:
        if usable():
            precise.warm()
        if conf.voice.engine == "local":
            voice.local.warm()

    listener = Listener(vad, stt, WakeMatcher(phrase()), timeout=args.espera, phrase=phrase, precise=exact, confirm=confirm, kws=build_kws(conf), cold=cold, warm=warm, sense=lambda: conf.voice.wake_sense)
    threading.Thread(target=rest, args=([m for m in (precise, voice.local) if m is not None],), name="reposo", daemon=True).start()

    def barge_text(samples: np.ndarray) -> str:
        return ("" if cold() else exact(samples)) or stt.transcribe(samples)

    barge = Barge(lambda: listener.wake, barge_text)
    live, spare = build_live(conf), build_live(conf)
    live.start()
    spare.start()
    laughs = build_laughs(conf)
    settled = Settled(lambda: conf.voice.gemini_voice)
    laughs.start(lambda: settled() and conf.voice.enabled and conf.voice.engine == "gemini" and bool(KeyStore().get()))
    speaker = Speaker(voice, args.salida, live=live, spare=spare, laughs=laughs, speed=lambda: conf.voice.gemini_speed, hear=stt.transcribe)
    print(f"Modelos listos en {time.perf_counter() - start:.1f} s. Di '{phrase()}'.", flush=True)
    mic_choice = args.mic if args.mic is not None else pick_mic(conf.voice.mic)
    ptt = Ptt(lambda: conf.voice.ptt_key)
    ptt.start()
    with Mic(mic_choice) as mic:
        while True:
            try:
                async with connect(args.url) as ws:
                    await ws.send(encode({"type": "hello", "version": VERSION}))
                    print(f"Conectado a {args.url}", flush=True)
                    await session(ws, loop, mic, listener, speaker, conf, ptt, barge)
            except (OSError, ConnectionClosed) as e:
                log.info("sin conexión (%r)", e)
                print(f"Esperando al cerebro en {args.url}...", flush=True)
                await asyncio.sleep(3)


async def session(ws, loop, mic: Mic, listener: Listener, speaker: Speaker, conf: LiveConfig | None = None, ptt: Ptt | None = None, barge: Barge | None = None) -> None:
    sayings: asyncio.Queue[tuple[int, str | Utterance]] = asyncio.Queue()
    talks: dict[str, Utterance] = {}
    state = {"quiet": False, "call": False, "asked": 0.0, "opened": 0.0, "barged": False, "closed": 0}
    spoken = getattr(mic, "barge", None) if barge is not None else None

    def emit(msg: dict[str, Any]) -> None:
        asyncio.run_coroutine_threadsafe(ws.send(encode(msg)), loop)

    speaker.on_mouth = emit
    listener.on_event = emit
    gate = Gate(conf, listener, ptt.pressed if ptt is not None else lambda: False) if conf is not None else None

    def next_chunk() -> tuple[bool, np.ndarray | None]:
        talking = spoken is not None and mic.muted.is_set()
        try:
            return talking, (spoken if talking else mic.queue).get(timeout=0.2 if talking else 0.5)
        except queue.Empty:
            return talking, None

    async def interrupt() -> None:
        state["barged"] = True
        print("oí: (me interrumpiste)", flush=True)
        hush()
        await ws.send(encode({"type": "hush"}))

    async def close() -> None:
        state["closed"] += 1
        state["barged"] = False
        state["opened"] = state["asked"]
        if barge is not None:
            barge.after = None
        for msg in listener.leave():
            await ws.send(encode(msg))

    async def shut() -> None:
        state["asked"] = 0.0
        hush()
        await close()

    async def quieted(chunk: np.ndarray | None) -> bool:
        if chunk is None or barge is None or barge.after is None:
            return False
        closed = state["closed"]
        if not await loop.run_in_executor(None, barge.trail, chunk) or closed != state["closed"]:
            return False
        await shut()
        listener.reset()
        await ws.send(encode({"type": "chat", "text": "cállate"}))
        return True

    async def hear() -> None:
        while True:
            talking, chunk = await loop.run_in_executor(None, next_chunk)
            if await quieted(chunk):
                continue
            if talking:
                if gate is not None and not state["barged"] and await loop.run_in_executor(None, gate.called):
                    await interrupt()
                    continue
                if chunk is not None and not state["barged"] and await loop.run_in_executor(None, barge.feed, chunk):
                    if barge.shut:
                        barge.shut = False
                        await shut()
                        await ws.send(encode({"type": "chat", "text": "cállate"}))
                    elif mic.muted.is_set():
                        await interrupt()
                    elif not listener.armed:
                        listener.armed_until = listener.clock() + listener.timeout
                        await ws.send(encode(listening(True)))
                continue
            if mic.muted.is_set():
                continue
            closed = state["closed"]
            if gate is not None:
                msgs = await loop.run_in_executor(None, gate.step, chunk)
            else:
                msgs = listener.tick() if chunk is None else await loop.run_in_executor(None, listener.feed, chunk)
            if closed != state["closed"]:
                listener.reset()
                await close()
                continue
            for msg in msgs:
                if msg["type"] == "listening" and msg["on"]:
                    await ws.send(encode({"type": "hush"}))
                if msg["type"] == "chat" and calla(msg["text"]):
                    await shut()
                elif msg["type"] == "chat":
                    state["asked"] = time.monotonic()
                await ws.send(encode(msg))

    def hush() -> None:
        for talk in talks.values():
            talk.end()
        talks.clear()
        while not sayings.empty():
            _, item = sayings.get_nowait()
            if isinstance(item, Utterance):
                item.end()
        speaker.hush()

    async def receive() -> None:
        async for raw in ws:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            kind = msg.get("type")
            if kind == "quiet":
                state["quiet"] = bool(msg.get("on"))
                state["call"] = state["quiet"] and msg.get("reason") == "call"
            elif kind == "hush":
                hush()
            elif kind == "calla":
                await shut()
            elif kind == "unlisten":
                log.info("pararon la escucha con el círculo")
                await close()
            elif kind == "say_start":
                hush()
                if should_speak(state, conf):
                    talk = Utterance(str(msg.get("id")))
                    talks[talk.id] = talk
                    await sayings.put((speaker.gen, talk))
            elif kind == "say_part" and isinstance(msg.get("text"), str) and msg["text"].strip():
                if barge is not None:
                    barge.said.append(msg["text"])
                talk = talks.get(str(msg.get("id")))
                if talk is not None:
                    talk.add(msg["text"])
                else:
                    await ws.send(encode(caption(msg["text"], 0.0)))
            elif kind == "say_end":
                talk = talks.pop(str(msg.get("id")), None)
                if talk is not None:
                    talk.end()
            elif kind == "confirm" and isinstance(msg.get("say"), str) and msg["say"]:
                state["asked"] = time.monotonic()
                if barge is not None:
                    barge.said.append(msg["say"])
                if should_speak(state, conf):
                    await sayings.put((speaker.gen, msg["say"]))
            elif kind == "say" and msg.get("text"):
                if msg.get("listen") is True:
                    state["asked"] = time.monotonic()
                if barge is not None:
                    barge.said.append(msg["text"])
                loud = not (msg.get("private") and speaker_in_cloud(conf)) and should_speak(state, conf, urgent=bool(msg.get("urgent")))
                if loud:
                    await sayings.put((speaker.gen, msg["text"]))
                else:
                    await ws.send(encode(caption(msg["text"], 0.0)))

    def inviting(gen: int) -> bool:
        if state["call"] or speaker.gen != gen or talks or not sayings.empty():
            return False
        return gate is None or gate.mode not in ("ptt", "apagado")

    async def speak() -> None:
        while True:
            gen, item = await sayings.get()
            mic.muted.set()
            answering = bool(state["asked"]) and state["asked"] != state["opened"] and time.monotonic() - state["asked"] < REPLY_WINDOW
            if listener.chatting:
                for msg in listener.leave():
                    await ws.send(encode(msg))
            was_armed = listener.armed
            opened: list[dict[str, Any]] = []
            try:
                if isinstance(item, Utterance):
                    await loop.run_in_executor(None, speaker.say_parts, item, gen)
                else:
                    await loop.run_in_executor(None, speaker.say, item, gen)
            finally:
                if not state["barged"]:
                    await asyncio.sleep(0.35)
                lead = barge.tail(spoken, LEAD) if spoken is not None else np.zeros(0, np.float32)
                echo = " ".join(barge.said) if barge is not None and barge.leaks else ""
                mic.drain()
                listener.reset()
                if answering and not was_armed and not state["barged"] and inviting(gen):
                    state["opened"] = state["asked"]
                    opened = listener.converse(echo)
                    if lead.size:
                        mic.queue.put_nowait(lead)
                if sayings.empty() and barge is not None:
                    barge.reset()
                mic.muted.clear()
            if state["barged"]:
                state["barged"] = False
                listener.armed_until = listener.clock() + listener.timeout
                await ws.send(encode(listening(True)))
            elif was_armed and not listener.armed:
                await ws.send(encode(listening(False, True)))
            for msg in opened:
                await ws.send(encode(msg))

    tasks = [asyncio.create_task(c()) for c in (hear, receive, speak)]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()


def speaker_in_cloud(conf: LiveConfig | None) -> bool:
    if conf is None:
        return True
    conf.poll()
    return conf.voice.engine != "local"


def should_speak(state: dict[str, Any], conf: LiveConfig | None, now: float | None = None, urgent: bool = False) -> bool:
    if conf is not None:
        conf.poll()
        if not conf.voice.enabled:
            return False
    if urgent:
        return True
    replying = (now if now is not None else time.monotonic()) - state.get("asked", 0.0) < REPLY_WINDOW
    return replying or not state.get("quiet")


def end_silence(conf: LiveConfig | None, given: float | None = None) -> float:
    if given is not None:
        return given
    value = getattr(conf.voice, "end_silence", None) if conf is not None else None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 0.2 <= value <= 2.0:
        return float(value)
    return END_SILENCE


def device(value: str | None) -> int | str | None:
    if value is None:
        return None
    return int(value) if value.isdigit() else value


def pick_mic(name: str, devices: list[dict] | None = None, default_api: int | None = None) -> int | None:
    name = (name or "").strip()
    if not name:
        return None
    if devices is None or default_api is None:
        try:
            import sounddevice as sd

            devices = [dict(d) for d in sd.query_devices()]
            default_api = int(sd.default.hostapi)
        except Exception:
            return None
    wanted = name.lower()
    found = [
        (i, d)
        for i, d in enumerate(devices)
        if d.get("max_input_channels", 0) > 0 and (d["name"].lower() == wanted or wanted.startswith(d["name"].lower()) or d["name"].lower().startswith(wanted))
    ]
    if not found:
        log.warning("no encontré el micrófono %r, uso el predeterminado", name)
        return None
    found.sort(key=lambda x: (x[1].get("hostapi") != default_api, x[0]))
    return found[0][0]


def main() -> None:
    full_speed()
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")
    settings = Settings.from_env()
    env = os.environ.get
    parser = argparse.ArgumentParser(prog="sapo-voice", description="Voz del sapo: palabra clave, voz a texto y texto a voz")
    parser.add_argument("--url", default=f"ws://{settings.host}:{settings.port}")
    parser.add_argument("--palabra", default=env("SAPO_WAKE"))
    parser.add_argument("--voz", default=env("SAPO_VOICE", "ef_dora"))
    parser.add_argument("--tono", type=float, default=float(env("SAPO_VOICE_PITCH", 2.5)))
    parser.add_argument("--velocidad", type=float, default=float(env("SAPO_VOICE_SPEED", 1.08)))
    parser.add_argument("--silencio", type=float, default=0.8)
    parser.add_argument("--silencio-rapido", type=float, default=None)
    parser.add_argument("--espera", type=float, default=8.0)
    parser.add_argument("--mic", type=device, default=device(env("SAPO_MIC")))
    parser.add_argument("--salida", type=device, default=device(env("SAPO_SPEAKER")))
    parser.add_argument("--dispositivos", action="store_true")
    parser.add_argument("--descargar", action="store_true")
    parser.add_argument("--decir")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(asctime)s %(name)s %(message)s")
    if args.dispositivos:
        import sounddevice as sd

        print(sd.query_devices())
        return
    if args.descargar:
        raise SystemExit(models.main())
    if args.decir:
        conf = LiveConfig()
        Speaker(build_voice(args, conf), args.salida, live=build_live(conf), speed=lambda: conf.voice.gemini_speed).say(args.decir)
        return
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass
