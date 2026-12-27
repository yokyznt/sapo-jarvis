import ctypes
import logging
import os

log = logging.getLogger("sapo.energia")

THROTTLING = 4
SPEED = 1
TIMER = 4
LEAK = 100_000
SPARE = 3 * 2**30


class PowerState(ctypes.Structure):
    _fields_ = [("version", ctypes.c_ulong), ("control", ctypes.c_ulong), ("state", ctypes.c_ulong)]


class MemoryState(ctypes.Structure):
    _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"part{n}", ctypes.c_ulonglong) for n in range(7)]


def memory_load() -> int:
    if os.name != "nt":
        return 0
    state = MemoryState()
    state.length = ctypes.sizeof(state)
    try:
        done = ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(state))
    except (AttributeError, OSError):
        return 0
    return int(state.load) if done else 0


class Performance(ctypes.Structure):
    _fields_ = (
        [("size", ctypes.c_ulong)]
        + [(n, ctypes.c_size_t) for n in ("used", "limit", "peak", "ram", "free", "cache", "kernel", "paged", "fixed", "page")]
        + [(n, ctypes.c_ulong) for n in ("handles", "processes", "threads")]
    )


def commit() -> tuple[int, int] | None:
    if os.name != "nt":
        return None
    state = Performance()
    state.size = ctypes.sizeof(state)
    try:
        done = ctypes.WinDLL("psapi").GetPerformanceInfo(ctypes.byref(state), state.size)
    except (AttributeError, OSError):
        return None
    return (state.used * state.page, state.limit * state.page) if done and state.limit else None


def leaker() -> tuple[str, int] | None:
    import psutil

    worst = ("", 0)
    for p in psutil.process_iter(["name", "num_handles"]):
        name, count = p.info["name"] or "", p.info["num_handles"] or 0
        if p.pid > 4 and count > worst[1]:
            worst = (name.removesuffix(".exe"), count)
    return worst if worst[1] >= LEAK else None


def shortage(used: int, limit: int, warned: bool) -> bool:
    return limit - used < max(SPARE, limit * 0.06) * (1.6 if warned else 1)


def full_speed() -> bool:
    if os.name != "nt":
        return False
    state = PowerState(1, SPEED | TIMER, 0)
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
        done = bool(kernel.SetProcessInformation(kernel.GetCurrentProcess(), THROTTLING, ctypes.byref(state), ctypes.sizeof(state)))
    except (AttributeError, OSError) as e:
        log.info("no pude quitar el ahorro de energía: %r", e)
        return False
    if not done:
        log.info("no pude quitar el ahorro de energía: error %d", ctypes.get_last_error())
    return done
