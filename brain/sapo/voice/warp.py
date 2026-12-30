from typing import Iterable, Iterator

import numpy as np

SIZE = 960
HOP = SIZE // 2
SEEK = 200
FADE = np.hanning(SIZE + 1)[:SIZE].astype(np.float32)


class Warp:
    def __init__(self, speed: float = 1.0) -> None:
        self.speed = speed
        self.idle = abs(speed - 1.0) < 0.005
        self.step = HOP * speed
        self.data = np.zeros(0, dtype=np.float32)
        self.base = 0
        self.frame = 0
        self.last = 0
        self.tail = np.zeros(HOP, dtype=np.float32)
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

    def feed(self, block: np.ndarray) -> np.ndarray:
        block = np.asarray(block, dtype=np.float32).reshape(-1)
        if self.idle:
            return block
        self.heard += block.size
        self.data = np.concatenate([self.data, block])
        out = self.stretch()
        self.given += out.size
        return out

    def flush(self) -> np.ndarray:
        if self.idle or not self.heard:
            return np.zeros(0, dtype=np.float32)
        self.data = np.concatenate([self.data, np.zeros(2 * (SIZE + SEEK), dtype=np.float32)])
        out = np.concatenate([self.stretch(self.heard), self.tail])
        return out[: max(0, int(self.heard / self.speed) - self.given)]

    def run(self, blocks: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
        for block in blocks:
            out = self.feed(block)
            if out.size:
                yield out
        out = self.flush()
        if out.size:
            yield out


HUSH_STEP = 240
HUSH_MOST = 16
HUSH_LEVEL = 0.012


def brisk(blocks: Iterable[np.ndarray]) -> Iterator[np.ndarray]:
    rest = np.zeros(0, dtype=np.float32)
    quiet = 0
    for block in blocks:
        data = np.concatenate([rest, np.asarray(block, dtype=np.float32).reshape(-1)])
        count = data.size // HUSH_STEP
        rest = data[count * HUSH_STEP :]
        if not count:
            continue
        frames = data[: count * HUSH_STEP].reshape(count, HUSH_STEP)
        keep = np.ones(count, dtype=bool)
        for i, soft in enumerate(np.sqrt((frames**2).mean(1)) < HUSH_LEVEL):
            quiet = quiet + 1 if soft else 0
            keep[i] = quiet <= HUSH_MOST
        if keep.any():
            yield frames[keep].reshape(-1)
    if rest.size:
        yield rest
