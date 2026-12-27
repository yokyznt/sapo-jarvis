import logging
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import numpy as np

from ..listen import listen_state

log = logging.getLogger("sapo.gate")


def listening(on: bool, soft: bool = False) -> dict[str, Any]:
    return {"type": "listening", "on": on, "soft": True} if soft else {"type": "listening", "on": on}


TAP = 0.4


class Gate:
    def __init__(
        self,
        conf: Any,
        listener: Any,
        ptt_down: Callable[[], bool] = lambda: False,
        now: Callable[[], datetime] = datetime.now,
        clock: Callable[[], float] = time.monotonic,
        every: float = 1.0,
    ) -> None:
        self.conf = conf
        self.listener = listener
        self.ptt_down = ptt_down
        self.now = now
        self.clock = clock
        self.every = every
        self.mode = "siempre"
        self.held = False
        self.since = 0.0
        self.busy = False
        self.spoke = False
        self.cut = False
        self.checked = float("-inf")

    def refresh(self) -> None:
        stamp = self.clock()
        if stamp - self.checked < self.every:
            return
        self.checked = stamp
        try:
            self.conf.poll()
        except Exception as e:
            log.warning("no pude releer la config: %r", e)

    def state(self) -> str:
        self.refresh()
        return listen_state(self.conf, self.now())

    def called(self) -> bool:
        self.cut = self.state() != "apagado" and bool(self.ptt_down())
        return self.cut

    def press(self) -> list[dict[str, Any]]:
        self.busy = not self.cut and bool(self.listener.armed or self.listener.prefix)
        self.spoke = False
        self.since = self.clock()
        self.listener.armed_until = None
        self.listener.chatting = False
        self.listener.prefix = ""
        self.listener.reset()
        self.listener.direct = True
        self.held = True
        return self.listener.notify(listening(True))

    def release(self, tap: bool = True) -> list[dict[str, Any]]:
        out = self.listener.flush()
        self.listener.direct = False
        self.held = False
        self.listener.reset()
        quick = self.clock() - self.since < TAP
        if tap and quick and not self.busy and not self.spoke and not out:
            self.listener.armed_until = self.listener.clock() + self.listener.timeout
            log.info("me llamaron con la tecla")
            return out
        return out + self.listener.notify(listening(False))

    def change(self, old: str, new: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.held:
            out += self.release(False)
        if new == "apagado":
            was = self.listener.armed or self.listener.prefix
            self.listener.armed_until = None
            self.listener.chatting = False
            self.listener.prefix = ""
            self.listener.reset()
            if was:
                out += self.listener.notify(listening(False, True))
        self.listener.report = new == "siempre"
        log.info("modo de escucha: %s -> %s", old, new)
        return out

    def step(self, chunk: np.ndarray | None) -> list[dict[str, Any]]:
        mode = self.state()
        out: list[dict[str, Any]] = []
        if mode != self.mode:
            old, self.mode = self.mode, mode
            out += self.change(old, mode)
        if mode == "apagado":
            return out
        down = bool(self.ptt_down())
        if down and not self.held:
            out += self.press()
        elif not down and self.held:
            out += self.release()
        self.cut = self.cut and down
        if mode == "ptt" and not self.held and not self.listener.engaged:
            return out
        if chunk is None:
            return out + self.listener.tick()
        heard = self.listener.feed(chunk)
        self.spoke = self.spoke or any(m.get("type") == "chat" for m in heard)
        return out + heard
