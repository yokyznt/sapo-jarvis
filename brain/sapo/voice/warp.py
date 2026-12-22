from typing import Iterable, Iterator

import numpy as np

SIZE = 960
HOP = SIZE // 2
SEEK = 200
FADE = np.hanning(SIZE + 1)[:SIZE].astype(np.float32)


class Warp:
    def __init__(self, pitch: float = 0.0, speed: float = 1.0) -> None:
        self.factor = 2 ** (pitch / 12)
        self.speed = speed
        self.idle = abs(pitch) < 0.01 and abs(speed - 1.0) < 0.005
        self.step = HOP * speed / self.factor
        self.data = np.zeros(0, dtype=np.float32)
        self.base = 0
        self.frame = 0
        self.last = 0
        self.tail = np.zeros(HOP, dtype=np.float32)
        self.wave = np.zeros(0, dtype=np.float32)
        self.at = 0.0
        self.heard = 0
        self.given = 0

    def cut(self, start: int) -> np.ndarray:
        i = start - self.base
        return self.data[i : i + SIZE]

    def pick(self, near: int) -> int:
        low = max(self.base, near - SEEK)
        region = self.data[low - self.base : near + SEEK + SIZE - self.base]
        goal = self.cut(self.last + HOP)
        score = np.correlate(region, goal, "valid")
        power = np.concatenate([[0.0], np.cumsum(region.astype(np.float64) ** 2)])
        return low + int(np.argmax(score / np.sqrt(power[SIZE:] - power[:-SIZE] + 1e-6)))

    def stretch(self, end: int | None = None) -> np.ndarray:
        out = []
        while True:
            near = int(self.frame * self.step)
            if end is not None and near >= end:
                break
            if max(near + SEEK, self.last + HOP) + SIZE > self.base + self.data.size:
                break
            start = self.pick(near) if self.frame else 0
            piece = self.cut(start)
            head = piece[:HOP] * FADE[:HOP] if self.frame else piece[:HOP]
            out.append(self.tail + head)
            self.tail = piece[HOP:] * FADE[HOP:]
            self.last = start
            self.frame += 1
            keep = max(self.base, min(int(self.frame * self.step) - SEEK, self.last + HOP))
            self.data = self.data[keep - self.base :]
            self.base = keep
        return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)

    def bend(self, samples: np.ndarray) -> np.ndarray:
        self.wave = np.concatenate([self.wave, samples])
        if self.wave.size < 2:
            return np.zeros(0, dtype=np.float32)
        spots = np.arange(self.at, self.wave.size - 1, self.factor)
        out = np.interp(spots, np.arange(self.wave.size), self.wave).astype(np.float32)
        self.at += spots.size * self.factor
        drop = min(int(self.at), self.wave.size - 1)
        self.wave = self.wave[drop:]
        self.at -= drop
        return out

    def feed(self, block: np.ndarray) -> np.ndarray:
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        if self.idle:
            return block
        self.heard += block.size
        self.data = np.concatenate([self.data, block])
        out = self.bend(self.stretch())
        self.given += out.size
        return out

    def flush(self) -> np.ndarray:
        if self.idle or not self.heard:
            return np.zeros(0, dtype=np.float32)
        self.data = np.concatenate([self.data, np.zeros(2 * (SIZE + SEEK), dtype=np.float32)])
        out = self.bend(np.concatenate([self.stretch(self.heard), self.tail]))
        return out[: max(0, int(self.heard / self.speed) - self.given)]

    def run(self, blocks: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        for block in blocks:
            out = self.feed(block)
            if out.size:
                yield out
        out = self.flush()
        if out.size:
            yield out
