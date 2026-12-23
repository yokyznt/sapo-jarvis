import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any


class Worker:
    def __init__(self, name: str) -> None:
        self.name = name
        self.jobs: queue.SimpleQueue = queue.SimpleQueue()
        self.thread: threading.Thread | None = None

    def submit(self, fn: Callable[..., Any], *args: Any) -> Future:
        job: Future = Future()
        self.jobs.put((job, fn, args))
        if self.thread is None:
            self.thread = threading.Thread(target=self.loop, name=self.name, daemon=True)
            self.thread.start()
        return job

    def loop(self) -> None:
        while True:
            job, fn, args = self.jobs.get()
            if not job.set_running_or_notify_cancel():
                continue
            try:
                job.set_result(fn(*args))
            except Exception as e:
                job.set_exception(e)
