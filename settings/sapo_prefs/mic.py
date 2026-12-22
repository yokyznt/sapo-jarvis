import math
import threading
import time

IDLE = 2.0
SKIP = ("asignador", "mapper", "controlador primario", "primary sound")


def _api():
    import sounddevice as sd

    return sd


def same(a: str, b: str) -> bool:
    if a == b:
        return True
    short, long = sorted((a, b), key=len)
    return len(short) >= 28 and long.startswith(short)


def input_devices(sd=None) -> list[dict]:
    sd = sd or _api()
    default_api = int(sd.default.hostapi)
    found = []
    for i, d in enumerate(sd.query_devices()):
        name = str(d.get("name", ""))
        low = name.strip().lower()
        if d.get("max_input_channels", 0) <= 0 or not low or any(s in low for s in SKIP):
            continue
        found.append((d.get("hostapi") != default_api, i, name, low))
    found.sort()
    kept = []
    for _, i, name, low in found:
        if any(same(low, k[2]) for k in kept):
            continue
        kept.append((i, name, low))
    kept.sort()
    return [{"index": i, "name": name} for i, name, _ in kept]


def pick(name: str, sd=None) -> int | None:
    name = (name or "").strip().lower()
    if not name:
        return None
    for d in input_devices(sd):
        if same(d["name"].strip().lower(), name):
            return d["index"]
    return None


def to_level(rms: float) -> float:
    if rms <= 0:
        return 0.0
    return round(min(1.0, max(0.0, (20 * math.log10(rms) + 60) / 60)), 3)


class Meter:
    def __init__(self, sd=None, clock=time.monotonic, idle: float = IDLE):
        self._sd = sd
        self._clock = clock
        self._idle = idle
        self._lock = threading.Lock()
        self._stream = None
        self._name = None
        self._peak = 0.0
        self._seen = 0.0
        self._watch = None

    def sd(self):
        if self._sd is None:
            self._sd = _api()
        return self._sd

    def active(self) -> bool:
        return self._stream is not None

    def _callback(self, indata, frames, time_info, status) -> None:
        try:
            values = indata.reshape(-1) if hasattr(indata, "reshape") else [x for row in indata for x in row]
            rms = (sum(float(x) ** 2 for x in values) / max(1, len(values))) ** 0.5
        except Exception:
            return
        self._peak = max(self._peak, rms)

    def _open(self, name: str) -> None:
        sd = self.sd()
        index = pick(name, sd)
        rate = 16000
        try:
            if index is not None:
                rate = int(sd.query_devices(index)["default_samplerate"])
        except Exception:
            pass
        stream = sd.InputStream(device=index, channels=1, samplerate=rate, blocksize=max(256, rate // 20), dtype="float32", callback=self._callback)
        stream.start()
        self._stream = stream
        self._name = name
        self._peak = 0.0

    def level(self, name: str = "") -> dict:
        with self._lock:
            self._seen = self._clock()
            if self._stream is not None and name != self._name:
                self._close()
            if self._stream is None:
                try:
                    self._open(name)
                except Exception:
                    self._stream = None
                    return {"ok": False, "level": 0.0, "error": "No pude abrir ese micrófono."}
                self._start_watch()
            peak, self._peak = self._peak, 0.0
        return {"ok": True, "level": to_level(peak)}

    def _close(self) -> None:
        stream, self._stream, self._name = self._stream, None, None
        if stream is None:
            return
        try:
            stream.stop()
        except Exception:
            pass
        try:
            stream.close()
        except Exception:
            pass

    def stop(self) -> None:
        with self._lock:
            self._close()

    def _start_watch(self) -> None:
        if self._watch is not None and self._watch.is_alive():
            return
        self._watch = threading.Thread(target=self._guard, daemon=True)
        self._watch.start()

    def _guard(self) -> None:
        while True:
            time.sleep(min(0.25, self._idle / 4))
            with self._lock:
                if self._stream is None:
                    return
                if self._clock() - self._seen > self._idle:
                    self._close()
                    return
