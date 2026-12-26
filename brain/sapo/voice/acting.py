import logging
import random
import re
import threading
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import numpy as np

from ..animo import LAUGH

log = logging.getLogger("sapo.voice")

RATE = 24000
WINDOW = 480
LOUD = 0.16
QUIET = 0.012
WORDY = re.compile(r"\w")
LAUGH_ASKS = (
    "[divertido; suelta una risa real y cortita, de un segundo, sin palabras]",
    "[se le escapa una risa real y breve, de un segundo, sin palabras]",
    "[algo le dio gracia; una sola risa real y corta, de un segundo, sin palabras]",
    "[risita traviesa y burlona, real y corta, de un segundo, sin palabras]",
)


def pieces(text: str) -> list[tuple[bool, str]]:
    out: list[tuple[bool, str]] = []
    last = 0
    for m in LAUGH.finditer(text):
        before = text[last : m.start()].strip()
        if WORDY.search(before):
            out.append((False, before))
        out.append((True, m.group(0).strip()))
        last = m.end()
    rest = text[last:].strip()
    if WORDY.search(rest):
        out.append((False, rest))
    return out


def seconds(laugh: str) -> float:
    n = len(re.sub(r"\W", "", laugh))
    return 0.7 if n <= 4 else 0.9 if n <= 6 else 1.2


def longest(text: str) -> float:
    return 3.0 + 0.14 * len(text)


def levels(samples: np.ndarray) -> np.ndarray:
    n = samples.size // WINDOW
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    return np.sqrt(np.mean(samples[: n * WINDOW].reshape(n, WINDOW) ** 2, axis=1))


def loudness(samples: np.ndarray) -> float:
    e = levels(samples)
    e = e[e > QUIET]
    return float(np.sqrt(np.mean(e * e))) if e.size else 0.0


def soft(samples: np.ndarray, knee: float = 0.8, top: float = 0.97) -> np.ndarray:
    size = np.abs(samples)
    if size.size == 0 or float(size.max()) <= knee:
        return samples
    room = top - knee
    return np.where(size > knee, np.sign(samples) * (knee + room * np.tanh((size - knee) / room)), samples).astype(np.float32)


class Level:
    def __init__(self, target: float = LOUD, hold: int = 20, most: int = 50, slope: float = 3.0) -> None:
        self.target, self.hold, self.most, self.slope = target, hold, most, slope
        self.power, self.voiced = 0.0, 0
        self.gain = 0.0
        self.data = np.zeros(0, dtype=np.float32)

    def want(self) -> float:
        if not self.voiced:
            return 1.0
        return min(2.8, max(0.35, self.target / (self.power / self.voiced) ** 0.5))

    def feed(self, block: np.ndarray, last: bool = False) -> np.ndarray:
        old = self.data.size // WINDOW
        self.data = np.concatenate([self.data, np.asarray(block, dtype=np.float32).reshape(-1)])
        e = levels(self.data)[old:]
        e = e[e > QUIET]
        self.power += float(np.sum(e * e))
        self.voiced += int(e.size)
        if not last and not self.gain and self.voiced < self.hold and self.data.size < self.most * WINDOW:
            return self.data[:0]
        n = self.data.size if last else self.data.size // WINDOW * WINDOW
        out, self.data = self.data[:n], self.data[n:]
        goal = self.want()
        step = 10 ** (self.slope * n / RATE / 20)
        end = min(self.gain * step, max(self.gain / step, goal)) if self.gain else goal
        ramp = np.linspace(self.gain or goal, end, n, dtype=np.float32)
        self.gain = end
        return soft(out * ramp)

    def run(self, blocks: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        for block in blocks:
            out = self.feed(block)
            if out.size:
                yield out
        out = self.feed(np.zeros(0, dtype=np.float32), last=True)
        if out.size:
            yield out


def bursts(samples: np.ndarray) -> list[tuple[int, int]]:
    e = levels(samples)
    if e.size == 0:
        return []
    loud = np.flatnonzero(e > max(0.012, 0.12 * float(e.max())))
    out: list[tuple[int, int]] = []
    for i in loud.tolist():
        if out and i - out[-1][1] <= 2:
            out[-1] = (out[-1][0], i + 1)
        else:
            out.append((i, i + 1))
    return out


def giggle(samples: np.ndarray) -> np.ndarray:
    groups: list[list[tuple[int, int]]] = []
    for burst in bursts(samples):
        if groups and burst[0] - groups[-1][-1][1] <= 11:
            groups[-1].append(burst)
        else:
            groups.append([burst])
    best = max(groups, key=len, default=[])
    if len(best) < 3:
        return samples[:0]
    return samples[max(0, best[0][0] - 2) * WINDOW : (best[-1][1] + 4) * WINDOW]


def trim(samples: np.ndarray, target: float) -> np.ndarray:
    samples = np.asarray(samples, dtype=np.float32)
    loud = np.flatnonzero(levels(samples) > 0.012)
    if loud.size == 0:
        return samples[:0]
    out = samples[loud[0] * WINDOW : (loud[-1] + 1) * WINDOW]
    e = levels(out)
    per = RATE / WINDOW
    lo, hi = int(target * 0.75 * per), min(int(target * 1.2 * per), e.size)
    if e.size > hi > lo:
        smooth = np.convolve(e, np.ones(4) / 4, "same")
        out = out[: (lo + int(np.argmin(smooth[lo:hi]))) * WINDOW]
    out = out.copy()
    fade = min(2400, out.size)
    if fade:
        out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    return out


def only_laugh(said: str) -> bool:
    return not WORDY.search(re.sub(r"\b(?:[jh]?[aeiou]*[jh]+[aeiou]*(?:[jh]+[aeiou]*)*|[aeiou]+|uf+|ay)\b", " ", said.lower()))


class Laughs:
    def __init__(self, root: Path, voice: Callable[[], str], record: Callable[[str], tuple[np.ndarray, str]], want: int = 6, rng: random.Random | None = None) -> None:
        self.root = root
        self.voice = voice
        self.record = record
        self.want = want
        self.rng = rng or random.Random()
        self.loaded: dict[str, list[np.ndarray]] = {}
        self.last: dict[str, int] = {}
        self.stopped = threading.Event()

    def folder(self, voice: str) -> Path:
        return self.root / (re.sub(r"\W", "", voice) or "voz")

    def takes(self, voice: str) -> list[np.ndarray]:
        if voice not in self.loaded:
            found = []
            for path in sorted(self.folder(voice).glob("*.npy")):
                try:
                    found.append(np.load(path, allow_pickle=False).astype(np.float32) / 32768.0)
                except (OSError, ValueError):
                    continue
            self.loaded[voice] = found
        return self.loaded[voice]

    def get(self, target: float, loud: float = LOUD) -> np.ndarray | None:
        voice = self.voice()
        takes = self.takes(voice)
        if not takes:
            return None
        options = [i for i in range(len(takes)) if i != self.last.get(voice)] or [0]
        pick = self.rng.choice(options)
        self.last[voice] = pick
        out = trim(giggle(takes[pick]), target)
        own = loudness(out)
        if own <= 0.0:
            return None
        return soft((out * min(3.0, loud / own)).astype(np.float32))

    def add(self) -> bool:
        voice = self.voice()
        takes = self.takes(voice)
        if len(takes) >= self.want:
            return True
        samples, said = self.record(LAUGH_ASKS[len(takes) % len(LAUGH_ASKS)])
        out = trim(samples, 2.0)
        if giggle(out).size < RATE // 2 or not only_laugh(said):
            log.info("risa descartada (%.1f s)", out.size / RATE)
            return False
        folder = self.folder(voice)
        folder.mkdir(parents=True, exist_ok=True)
        pcm = (np.clip(out, -1.0, 1.0) * 32767).astype("<i2")
        np.save(folder / f"{len(takes):02d}.npy", pcm)
        takes.append(out)
        return True

    def full(self) -> bool:
        return len(self.takes(self.voice())) >= self.want

    def start(self, ready: Callable[[], bool], first: float = 4.0, pause: float = 6.0, idle: float = 30.0) -> None:
        def loop() -> None:
            wait, fails = first, 0
            while not self.stopped.wait(wait):
                if not ready() or self.full():
                    wait = idle
                    continue
                try:
                    good = self.add()
                except Exception as e:
                    log.info("no pude grabar una risa: %s", type(e).__name__)
                    good = False
                fails = 0 if good else fails + 1
                wait = min(1800.0, pause * 2**fails)

        threading.Thread(target=loop, daemon=True).start()

    def stop(self) -> None:
        self.stopped.set()
