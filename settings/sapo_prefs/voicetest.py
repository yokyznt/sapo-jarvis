import os
import re
import threading
import time

from . import cable, gemini, secrets, store, system

TEXT = "Hola, soy el sapo. Así suena mi voz."
TAGS = {"happy": "[cheerful]", "laugh": "[laughing]", "angry": "[furious, shouting]", "sad": "[sad, crying]", "scared": "[scared, trembling]", "sleepy": "[sleepy, yawning]"}
LAUGH = re.compile(r"\b(?:ja|je|ji|ha){2,}j?\b", re.I)
START, LONGEST = 25.0, 40.0


def play_wav(data: bytes) -> None:
    import winsound

    winsound.PlaySound(data, winsound.SND_MEMORY)


class VoiceTest:
    def __init__(self, synth=None, play=None, key=None, reach=None):
        self._synth = synth or gemini.synth_wav
        self._play = play or play_wav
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

    def start(self, voice: str | None = None, text: str | None = None, mood: str | None = None) -> dict:
        cfg = store.effective()["voice"]
        voice = cfg["voice"] if voice is None else voice
        text = " ".join(text.split())[:160] if isinstance(text, str) and text.strip() else TEXT
        mood = mood if mood in TAGS else ""
        local = cfg["engine"] != "gemini"
        if voice not in (system.LOCAL_VOICES if local else system.GEMINI_VOICES):
            return {"ok": False, "error": "Esa voz no existe en este motor."}
        key = self._key()
        if not local and not key:
            return {"ok": False, "error": "Primero pega tu key de Gemini en Cerebro."}
        with self._lock:
            if self._state["state"] in ("busy", "playing"):
                return {"ok": False, "error": "Ya estoy probando una voz."}
            before = self._state
            self._state = {"state": "busy", "message": "Preparando…"}
        self._stop.clear()
        line = self._reach() if cfg["enabled"] else None
        if line is None and local:
            with self._lock:
                self._state = before
            return {"ok": False, "error": "Abre el sapo con la voz encendida para oír la voz local."}
        job = (self._ask, (line, text, mood)) if line else (self._run, (key, voice, text, mood))
        self._thread = threading.Thread(target=job[0], args=job[1], daemon=True)
        self._thread.start()
        return {"ok": True, "voice": voice}

    def stop(self) -> dict:
        self._stop.set()
        return {"ok": True}

    def _ask(self, line, text: str, mood: str) -> None:
        try:
            line.send({"type": "try_voice", "text": text, "mood": mood or "sarcastic"})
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

    def _run(self, key: str, voice: str, text: str, mood: str) -> None:
        try:
            said = LAUGH.sub("[laughs]", text) if mood else text
            wav = self._synth(key, voice, f"{TAGS[mood]} {said}" if mood else said)
            if self._stop.is_set():
                self._set("done", "Listo.")
                return
            self._set("playing", "Sonando sin tono ni velocidad: el sapo está cerrado.")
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
