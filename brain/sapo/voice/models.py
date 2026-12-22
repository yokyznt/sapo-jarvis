import hashlib
import json
import os
import shutil
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..config import data_dir

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    marker: str
    license: str
    size: int
    sha256: str


MODELS = {
    "vad": Model("silero_vad", f"{BASE}/asr-models/silero_vad.onnx", "silero_vad.onnx", "MIT", 643854, "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
    "stt": Model(
        "sherpa-onnx-nemo-fast-conformer-ctc-es-1424-int8",
        f"{BASE}/asr-models/sherpa-onnx-nemo-fast-conformer-ctc-es-1424-int8.tar.bz2",
        "model.int8.onnx",
        "CC-BY-4.0",
        103489263,
        "75053ea480a95eb9df7831cf085e016dbde34fb99d017a85faec964bef395b6f",
    ),
    "stt_precise": Model(
        "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
        f"{BASE}/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2",
        "joiner.int8.onnx",
        "CC-BY-4.0",
        488251891,
        "a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1",
    ),
    "tts": Model(
        "kokoro-multi-lang-v1_0",
        f"{BASE}/tts-models/kokoro-multi-lang-v1_0.tar.bz2",
        "model.onnx",
        "Apache-2.0",
        349886476,
        "60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4",
    ),
}


def models_dir() -> Path:
    env = os.environ.get("SAPO_MODELS")
    return Path(env) if env else data_dir() / "models"


def model_path(key: str, root: Path | None = None) -> Path:
    return (root or models_dir()) / MODELS[key].name


def installed(key: str, root: Path | None = None) -> bool:
    return (model_path(key, root) / MODELS[key].marker).exists()


def fetch(model: Model, target: Path, report: Callable[[int], None]) -> None:
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(model.url, timeout=30) as source, open(target, "wb") as out:
            while chunk := source.read(1 << 18):
                digest.update(chunk)
                out.write(chunk)
                report(len(chunk))
        if digest.hexdigest() != model.sha256:
            raise ValueError(f"{model.name} no coincide con su huella SHA-256")
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def ensure(key: str, root: Path | None = None, report: Callable[[int], None] = lambda n: None) -> Path:
    model = MODELS[key]
    target = model_path(key, root)
    if installed(key, root):
        return target
    root = target.parent
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / (Path(model.url).name + ".part")
    fetch(model, tmp, report)
    if model.url.endswith(".tar.bz2"):
        staging = root / (model.name + ".tmp")
        shutil.rmtree(staging, ignore_errors=True)
        try:
            with tarfile.open(tmp, "r:bz2") as tar:
                tar.extractall(staging, filter="data")
            inner = staging / model.name
            shutil.rmtree(target, ignore_errors=True)
            shutil.move(str(inner if inner.exists() else staging), target)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            tmp.unlink(missing_ok=True)
    else:
        target.mkdir(parents=True, exist_ok=True)
        tmp.replace(target / model.marker)
    return target


OPTIONAL = ("stt_precise",)
STATUS = "descarga.json"
STALE = 10


class Status:
    def __init__(self, path: Path, total: int) -> None:
        self.path = path
        self.total = total
        self.done = 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.beat, daemon=True)

    def add(self, n: int) -> None:
        self.done += n

    def write(self, error: str = "") -> None:
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps({"at": time.time(), "done": self.done, "total": self.total, "error": error}), "utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def beat(self) -> None:
        while not self.stop.is_set():
            self.write()
            self.stop.wait(1)

    def close(self, error: str = "") -> None:
        self.stop.set()
        self.thread.join()
        if error:
            self.write(error)
        else:
            self.path.unlink(missing_ok=True)


def running(path: Path) -> bool:
    try:
        state = json.loads(path.read_text("utf-8"))
        return not state["error"] and time.time() - state["at"] < STALE
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main(root: Path | None = None) -> int:
    root = root or models_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / STATUS
    if running(path):
        print("ya hay una descarga en curso")
        return 0
    pending = [key for key in MODELS if key not in OPTIONAL and not installed(key, root)]
    status = Status(path, sum(MODELS[key].size for key in pending))
    status.thread.start()
    error = "desconocido"
    try:
        for key in pending:
            print(f"{key}: {ensure(key, root, status.add)} ({MODELS[key].license})")
        error = ""
    except ValueError:
        error = "huella"
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        error = "red"
    except OSError:
        error = "disco"
    finally:
        status.close(error)
    if error:
        print(f"no se pudo descargar: {error}", file=sys.stderr)
    return 1 if error else 0
