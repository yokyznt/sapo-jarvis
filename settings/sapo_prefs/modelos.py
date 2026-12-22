import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

NEEDED = (
    ("silero_vad", "silero_vad.onnx"),
    ("sherpa-onnx-nemo-fast-conformer-ctc-es-1424-int8", "model.int8.onnx"),
    ("kokoro-multi-lang-v1_0", "model.onnx"),
)
FREE = 1_200_000_000
STALE = 10
ERRORS = {
    "red": "Se cortó la conexión. Inténtalo otra vez.",
    "huella": "Un archivo llegó distinto al original y se borró. Inténtalo otra vez.",
    "disco": "No pude escribir en el disco. Revisa el espacio libre.",
}


def folder() -> Path:
    env = os.environ.get("SAPO_MODELS")
    return Path(env) if env else Path(os.environ.get("APPDATA", "")) / "Sapo" / "models"


def voice_exe() -> Path | None:
    places = [Path(__file__).resolve().parents[2] / "brain" / ".venv" / "Scripts" / "sapo-voice.exe"]
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        places = [base / "core" / "sapo-voice.exe", base.parent / "core" / "sapo-voice.exe"]
    if os.environ.get("SAPO_BIN"):
        places.append(Path(os.environ["SAPO_BIN"]) / "sapo-voice.exe")
    return next((p for p in places if p.is_file()), None)


class Models:
    def __init__(self, spawn: Callable = subprocess.Popen, exe: Callable[[], Path | None] = voice_exe) -> None:
        self.spawn = spawn
        self.exe = exe
        self.proc = None

    def state(self) -> dict:
        root = folder()
        if all((root / name / marker).is_file() for name, marker in NEEDED):
            return {"ready": True, "running": False, "percent": 100, "error": ""}
        alive = self.proc is not None and self.proc.poll() is None
        try:
            now = json.loads((root / "descarga.json").read_text("utf-8"))
            error, fresh = str(now["error"]), time.time() - now["at"] < STALE
            percent = min(99, int(now["done"] * 100 // max(1, now["total"])))
        except (OSError, ValueError, KeyError, TypeError):
            error, fresh, percent = "", False, 0
        running = alive or (fresh and not error)
        failed = "" if running or not error else ERRORS.get(error, "No se pudo descargar. Inténtalo otra vez.")
        return {"ready": False, "running": running, "percent": percent if running and not error else 0, "error": failed}

    def start(self) -> dict:
        now = self.state()
        if now["ready"] or now["running"]:
            return {"ok": True, **now}
        exe = self.exe()
        if exe is None:
            return {"ok": False, **now, "error": "No encuentro el programa de voz. Reinstala Sapo."}
        root = folder()
        try:
            root.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(root).free < FREE:
                return {"ok": False, **now, "error": "Hacen falta 1.2 GB libres en el disco."}
            self.proc = self.spawn(
                [str(exe), "--descargar"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            return {"ok": False, **now, "error": "No pude iniciar la descarga."}
        return {"ok": True, "ready": False, "running": True, "percent": 0, "error": ""}
