import ctypes
import uuid

ENUMERATOR = "bcde0395-e52f-467c-8e3d-c4579291692e"
IENUMERATOR = "a95664d2-9614-4f35-a746-de8db63617e6"


def raw(guid: str):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(guid).bytes_le)


def call(it: ctypes.c_void_p, slot: int, *args) -> None:
    table = ctypes.cast(ctypes.cast(it, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    kinds = [ctypes.c_int if isinstance(a, int) else ctypes.c_void_p for a in args]
    ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *kinds)(table[slot])(it, *args)


def main() -> str:
    ole = ctypes.OleDLL("ole32")
    ole.CoInitialize(None)
    enum, dev, name = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_wchar_p()
    ole.CoCreateInstance(raw(ENUMERATOR), None, 23, raw(IENUMERATOR), ctypes.byref(enum))
    call(enum, 4, 0, 1, ctypes.c_void_p(ctypes.addressof(dev)))
    call(dev, 5, ctypes.c_void_p(ctypes.addressof(name)))
    return name.value or ""


if __name__ == "__main__":
    print(main())
