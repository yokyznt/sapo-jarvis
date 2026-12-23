import ctypes
import logging
import os

log = logging.getLogger("sapo.energia")

THROTTLING = 4
SPEED = 1
TIMER = 4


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
