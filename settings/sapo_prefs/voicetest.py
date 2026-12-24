import os
import threading
import time

from . import cable, secrets, store

TEXT = "Hola, soy el sapo. Así suena mi voz."
START, LONGEST = 25.0, 40.0


class VoiceTest:
    def __init__(self, key=None, reach=None):
        self._key = key or (lambda: secrets.load_key() or os.environ.get("GEMINI_API_KEY"))
        self._reach = reach or (lambda: cable.reach())
        self._lock = threading.Lock()
        self._state = {"state": "idle", "message": ""}
        self._thread = None
        self._stop = threading.Event()

    def state(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _set(self, state: str, message: str = "") -> None:
        with self._lock:
            self._state = {"state": state, "message": message}

    def start(self) -> dict:
        cfg = store.effective()["voice"]
        if not cfg["enabled"]:
            return {"ok": False, "error": "Enciende su voz para oírla."}
        if cfg["engine"] == "gemini" and not self._key():
            return {"ok": False, "error": "Primero pega tu key de Gemini en Cerebro."}
        with self._lock:
            if self._state["state"] in ("busy", "playing"):
                return {"ok": False, "error": "Ya estoy probando la voz."}
            before = self._state
            self._state = {"state": "busy", "message": "Preparando…"}
        self._stop.clear()
        line = self._reach()
        if line is None:
            with self._lock:
                self._state = before
            return {"ok": False, "error": "Abre el sapo para oír su voz."}
        self._thread = threading.Thread(target=self._ask, args=(line,), daemon=True)
        self._thread.start()
        return {"ok": True}

    def stop(self) -> dict:
        self._stop.set()
        return {"ok": True}

    def _ask(self, line) -> None:
        try:
            line.send({"type": "try_voice", "text": TEXT})
            began, talking = time.monotonic(), False
            while line.open and time.monotonic() - began < (LONGEST if talking else START):
                if self._stop.is_set():
                    line.send({"type": "hush"})
                    break
                msg = line.read(0.2)
                if not msg or msg.get("type") != "speaking":
                    continue
                if msg.get("on"):
                    talking = True
                    self._set("playing", "Sonando…")
                elif talking:
                    break
            if talking or self._stop.is_set():
                self._set("done", "Listo.")
            else:
                self._set("error", "El sapo no pudo hablar. Espera un momento y prueba otra vez.")
        except OSError:
            self._set("error", "Perdí la conexión con el sapo.")
        finally:
            line.close()

    def wait(self, timeout: float = 5) -> None:
        if self._thread is not None:
            self._thread.join(timeout)
