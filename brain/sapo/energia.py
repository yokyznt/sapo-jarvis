import ctypes
import logging
import os

log = logging.getLogger("sapo.energia")

THROTTLING = 4
SPEED = 1
TIMER = 4


class PowerState(ctypes.Structure):
    _fields_ = [("version", ctypes.c_ulong), ("control", ctypes.c_ulong), ("state", ctypes.c_ulong)]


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
