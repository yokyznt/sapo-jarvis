import logging
import random
import re
import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ..animo import LAUGH

log = logging.getLogger("sapo.voice")

RATE = 24000
WINDOW = 480
WORDY = re.compile(r"\w")
DIRECTIONS = {
    "happy": "de buen humor, relajado",
    "laugh": "divertido, con una sonrisa ligera, sin reírse",
    "angry": "enojado y ofendido, con la voz firme",
    "annoyed": "un poco fastidiado, seco",
    "sad": "triste, con la voz bajita, despacio",
    "scared": "asustado, hablando rápido",
    "sleepy": "con sueño, tranquilo y lento",
    "curious": "con curiosidad",
}
TAGS = {
    "happy": "cheerful",
    "laugh": "laughing",
    "angry": "furious, shouting",
    "annoyed": "annoyed, curt",
    "sad": "sad, voice breaking",
    "scared": "scared, trembling",
    "sleepy": "very sleepy, yawning",
    "curious": "curious",
}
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


def where(text: str) -> str:
    spots = []
    for m in LAUGH.finditer(text):
        spots.append("al empezar" if m.start() < 3 else "al terminar" if m.end() >= len(text) - 2 else "a la mitad")
    return " y ".join(dict.fromkeys(spots))


def directed(text: str, mood: str = "") -> str:
    notes = [DIRECTIONS[mood]] if mood in DIRECTIONS else []
    spot = where(text)
    if spot:
        notes.append(f"suelta una risa real y cortita, de un segundo, {spot}")
    return f"[{'; '.join(notes)}] {text}" if notes else text


def tagged(text: str, mood: str = "") -> str:
    text = LAUGH.sub(" [laughs] ", text).strip()
    return f"[{TAGS[mood]}] {text}" if mood in TAGS else text


def longest(text: str) -> float:
    return 3.0 + 0.14 * len(text) + 1.8 * len(LAUGH.findall(text))


def levels(samples: np.ndarray) -> np.ndarray:
    n = samples.size // WINDOW
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    return np.sqrt(np.mean(samples[: n * WINDOW].reshape(n, WINDOW) ** 2, axis=1))


def loudness(samples: np.ndarray) -> float:
    e = levels(samples)
    e = e[e > 0.012]
    return float(np.sqrt(np.mean(e * e))) if e.size else 0.0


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

    def get(self, target: float, loud: float = 0.1) -> np.ndarray | None:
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
        gain = min(3.0, 1.15 * loud / own, 0.97 / max(float(np.max(np.abs(out))), 1e-6))
        return (out * gain).astype(np.float32)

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
