import os
import threading

from . import gemini, secrets, store, system

TEXT = "Hola, soy el sapo. Así suena mi voz."


def play_wav(data: bytes) -> None:
    import winsound

    winsound.PlaySound(data, winsound.SND_MEMORY)


class VoiceTest:
    def __init__(self, synth=None, play=None, key=None):
        self._synth = synth or gemini.synth_wav
        self._play = play or play_wav
        self._key = key or (lambda: secrets.load_key() or os.environ.get("GEMINI_API_KEY"))
        self._lock = threading.Lock()
        self._state = {"state": "idle", "message": ""}
        self._thread = None

    def state(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _set(self, state: str, message: str = "") -> None:
        with self._lock:
            self._state = {"state": state, "message": message}

    def start(self, voice: str | None = None) -> dict:
        cfg = store.effective()["voice"]
        voice = cfg["voice"] if voice is None else voice
        if cfg["engine"] != "gemini":
            return {"ok": False, "error": "La voz local no se prueba desde aquí. Cambia el motor a Gemini."}
        if voice not in system.GEMINI_VOICES:
            return {"ok": False, "error": "Esa voz no existe en Gemini."}
        key = self._key()
        if not key:
            return {"ok": False, "error": "Primero pega tu key de Gemini en Cerebro."}
        with self._lock:
            if self._state["state"] == "busy":
                return {"ok": False, "error": "Ya estoy probando una voz."}
            self._state = {"state": "busy", "message": "Generando…"}
        self._thread = threading.Thread(target=self._run, args=(key, voice), daemon=True)
        self._thread.start()
        return {"ok": True, "voice": voice}

    def _run(self, key: str, voice: str) -> None:
        try:
            wav = self._synth(key, voice, TEXT)
            self._set("playing", "Sonando…")
            self._play(wav)
        except gemini.VoiceError as e:
            self._set("error", str(e).replace(key, "•••"))
            return
        except Exception:
            self._set("error", "No pude reproducir la prueba.")
            return
        self._set("done", "Listo.")

    def wait(self, timeout: float = 5) -> None:
        if self._thread is not None:
            self._thread.join(timeout)
