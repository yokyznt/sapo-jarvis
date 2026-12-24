import io
import json
import shutil
import sys
import threading
import time
from collections import Counter, deque
from pathlib import Path
from typing import Any

import numpy as np
from comun import FPS, HOME, NAMES, STEP, TALL, WIDE, Inputs, Screen, place, shrink

HOLD = 2.0
ROOM = 5 * 1024**3


def say(**what: Any) -> None:
    print(json.dumps(what, ensure_ascii=False), flush=True)


class Take:
    def __init__(self, home: Path, game: str):
        self.folder = home / "partidas" / game / time.strftime("%Y%m%d-%H%M%S")
        self.folder.mkdir(parents=True)
        self.frames = (self.folder / "cuadros.bin").open("wb")
        self.steps = (self.folder / "pasos.bin").open("wb")
        (self.folder / "meta.json").write_text(json.dumps({"juego": game, "fps": FPS, "ancho": WIDE, "alto": TALL, "teclas": NAMES}), encoding="utf-8")
        self.pending: deque[tuple[float, bytes, tuple]] = deque()
        self.at = self.count = 0

    def add(self, t: float, image: bytes, action: tuple) -> None:
        self.pending.append((t, image, action))
        while self.pending and t - self.pending[0][0] > HOLD:
            self.write(*self.pending.popleft())

    def write(self, t: float, image: bytes, action: tuple) -> None:
        self.frames.write(image)
        self.steps.write(np.array([(t, self.at, len(image), *action)], dtype=STEP).tobytes())
        self.at += len(image)
        self.count += 1

    def wipe(self) -> None:
        self.pending.clear()

    def close(self) -> int:
        while self.pending:
            self.write(*self.pending.popleft())
        self.frames.close()
        self.steps.close()
        if not self.count:
            shutil.rmtree(self.folder, ignore_errors=True)
        return self.count


class Recorder:
    def __init__(self, screen: Any, hwnd: int, inputs: Inputs, home: Path = HOME):
        self.screen, self.hwnd, self.inputs, self.home = screen, hwnd, inputs, home
        self.crop = screen.crop(hwnd)
        self.image = b""
        self.closed = threading.Event()
        self.lost: Counter[str] = Counter()

    def frame(self, data: np.ndarray) -> None:
        from PIL import Image

        buf = io.BytesIO()
        Image.fromarray(shrink(data, self.crop)).save(buf, "JPEG", quality=85)
        self.image = buf.getvalue()

    def capture(self) -> Any:
        from windows_capture import WindowsCapture

        cap = WindowsCapture(cursor_capture=False, draw_border=False, minimum_update_interval=1000 // FPS, window_hwnd=self.hwnd)

        @cap.event
        def on_frame_arrived(frame: Any, control: Any) -> None:
            self.frame(frame.frame_buffer)

        @cap.event
        def on_closed() -> None:
            self.closed.set()

        return cap.start_free_threaded()

    def step(self, take: Take, now: float) -> bool:
        action = self.inputs.take()
        if self.inputs.wipe:
            self.inputs.wipe = False
            take.wipe()
        why = "chat" if self.inputs.typing else "sin imagen" if not self.image else "" if self.inputs.focused() else "otra ventana"
        if why:
            self.lost[why] += 1
            return False
        take.add(now, self.image, (*action, *self.screen.cursor(self.hwnd)))
        return True

    def run(self, game: Any = place, seconds: float = 4 * 3600) -> str:
        control = self.capture()
        current = game()
        take, total, why = Take(self.home, current), 0, "tiempo"
        say(estado="grabando", juego=current)
        begin = tick = time.monotonic()
        checked = begin
        try:
            while time.monotonic() - begin < seconds:
                tick += 1 / FPS
                time.sleep(max(0.0, tick - time.monotonic()))
                now = time.monotonic()
                tick = max(tick, now - 0.2)
                self.step(take, now)
                if self.inputs.stop or self.closed.is_set() or not self.screen.alive(self.hwnd):
                    why = "f8" if self.inputs.stop else "cerrado"
                    break
                if now - checked > 5:
                    checked = now
                    self.crop = self.screen.crop(self.hwnd)
                    if shutil.disk_usage(self.home).free < ROOM:
                        why = "disco"
                        break
                    if game() != current:
                        total += take.close()
                        current = game()
                        take = Take(self.home, current)
                        say(estado="grabando", juego=current)
        finally:
            total += take.close()
            control.stop()
            say(estado="fin", motivo=why, minutos=round(total / FPS / 60, 1), juego=current, sin_grabar={k: round(v / FPS) for k, v in self.lost.items()})
        return why


def main() -> int:
    import psutil

    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    HOME.mkdir(parents=True, exist_ok=True)
    screen = Screen()
    hwnd = screen.roblox()
    if not hwnd:
        say(estado="fin", motivo="sin roblox", minutos=0)
        return 1
    inputs = Inputs(lambda: screen.front() == hwnd)
    inputs.listen()
    threading.Thread(target=lambda: (sys.stdin.read(), setattr(inputs, "stop", True)), daemon=True).start()
    Recorder(screen, hwnd, inputs).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
