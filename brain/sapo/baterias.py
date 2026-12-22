import ctypes
import sys
import uuid
from ctypes import wintypes

LOW = 20
PADS = {0: 5, 1: 20, 2: 60, 3: 100}
ENUMS = ("BTHENUM", "BTHLE", "BTHLEDEVICE", "HID")
LEVEL = ("104EA319-6EE2-4701-BD47-8DDBF425BBE5", 2)
ONLINE = ("83DA6326-97A6-4088-9453-A1923F573B29", 15)
FRIENDLY = ("a45c254e-df1c-4efd-8020-67d146a850e0", 14)
NAME = ("b725f130-47ef-101a-a5f1-02608c9eebac", 10)
PRESENT = 0x101


class Key(ctypes.Structure):
    _fields_ = [("fmt", ctypes.c_ubyte * 16), ("pid", wintypes.DWORD)]


class PadBattery(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_ubyte), ("level", ctypes.c_ubyte)]


def prop(cm, node, key: tuple[str, int]) -> bytes | None:
    k = Key((ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(key[0]).bytes_le), key[1])
    kind, size, raw = wintypes.ULONG(), wintypes.ULONG(1024), (ctypes.c_ubyte * 1024)()
    if cm.CM_Get_DevNode_PropertyW(node, ctypes.byref(k), ctypes.byref(kind), raw, ctypes.byref(size), 0):
        return None
    return bytes(raw[: size.value])


def bluetooth() -> list[dict]:
    cm = ctypes.WinDLL("cfgmgr32")
    out = []
    for family in ENUMS:
        size = wintypes.ULONG()
        if cm.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), family, PRESENT) or not size.value:
            continue
        raw = ctypes.create_unicode_buffer(size.value)
        if cm.CM_Get_Device_ID_ListW(family, raw, size, PRESENT):
            continue
        for path in filter(None, raw[: size.value].split("\0")):
            node = wintypes.DWORD()
            if cm.CM_Locate_DevNodeW(ctypes.byref(node), path, 0):
                continue
            level = prop(cm, node, LEVEL)
            if not level or level[0] > 100 or prop(cm, node, ONLINE) == b"\x00":
                continue
            name = prop(cm, node, NAME) or prop(cm, node, FRIENDLY) or b""
            out.append({"name": name.decode("utf-16le", "ignore").strip("\0 ") or "Bluetooth", "level": level[0], "kind": "bluetooth"})
    return out


def pads() -> list[dict]:
    try:
        xinput = ctypes.WinDLL("xinput1_4")
    except OSError:
        return []
    out = []
    for i in range(4):
        info = PadBattery()
        if xinput.XInputGetBatteryInformation(i, 0, ctypes.byref(info)) == 0 and info.kind in (2, 3) and info.level in PADS:
            out.append({"name": f"Control {i + 1}", "level": PADS[info.level], "kind": "control"})
    return out


def merge(items: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for i in items:
        if i["name"] not in best or i["level"] < best[i["name"]]["level"]:
            best[i["name"]] = i
    return sorted(best.values(), key=lambda i: (i["level"], i["name"]))[:4]


def read_batteries() -> list[dict]:
    return merge(bluetooth() + pads()) if sys.platform == "win32" else []


def low(item: dict) -> bool:
    return item["level"] <= LOW
