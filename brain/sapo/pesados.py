from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any


def scan(top: str, path: str) -> tuple[str, int, list[str]]:
    size, below = 0, []
    try:
        with os.scandir(path) as entries:
            for e in entries:
                try:
                    if e.is_symlink() or e.is_junction():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        below.append(e.path)
                    else:
                        size += e.stat(follow_symlinks=False).st_size
                except OSError:
                    continue
    except OSError:
        pass
    return top, size, below


def heavy(root: Path, seconds: float = 300.0, clock: Any = time.monotonic) -> tuple[list[tuple[str, int]], bool]:
    until, sizes = clock() + seconds, {}
    try:
        tops = list(os.scandir(root))
    except OSError:
        return [], True
    with ThreadPoolExecutor(8) as pool:
        jobs = set()
        for e in tops:
            try:
                if e.is_symlink() or e.is_junction():
                    continue
                if e.is_dir(follow_symlinks=False):
                    jobs.add(pool.submit(scan, e.name, e.path))
                else:
                    sizes[e.name] = e.stat(follow_symlinks=False).st_size
            except OSError:
                continue
        while jobs and clock() <= until:
            done, jobs = wait(jobs, 0.5, FIRST_COMPLETED)
            for job in done:
                top, size, below = job.result()
                sizes[top] = sizes.get(top, 0) + size
                jobs |= {pool.submit(scan, top, path) for path in below}
        whole = not jobs
        pool.shutdown(cancel_futures=True)
    return sorted(((n, s) for n, s in sizes.items() if s), key=lambda i: -i[1])[:4], whole


def main(root: str) -> None:
    top, whole = heavy(Path(root))
    print(json.dumps({"top": top, "whole": whole}))


if __name__ == "__main__":
    main(sys.argv[1])
