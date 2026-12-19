import logging
from pathlib import Path

import numpy as np

log = logging.getLogger("sapo.voice")

RATE = 16000
STEP = 1280
CONTEXT = 480
MEL_WINDOW = 76
MEL_HOP = 8
MEL_MAX = 970
FEATURES = 16
FEATURES_MAX = 120
WARMUP = 5
HERE = Path(__file__).resolve().parent
MODELS = HERE / "modelos"
ROOT = HERE.parents[2]


def locate(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


class Kws:
    def __init__(
        self,
        model: str | Path,
        threshold: float = 0.9,
        refractory: float = 1.5,
        models: Path | None = None,
    ) -> None:
        import onnxruntime as ort

        folder = models or MODELS
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.log_severity_level = 3

        def session(p: Path):
            return ort.InferenceSession(str(p), sess_options=options, providers=["CPUExecutionProvider"])

        path = locate(model)
        if not path.is_file():
            raise FileNotFoundError(str(path))
        self.mel = session(folder / "melspectrogram.onnx")
        self.emb = session(folder / "embedding_model.onnx")
        self.head = session(path)
        self.mel_in = self.mel.get_inputs()[0].name
        self.emb_in = self.emb.get_inputs()[0].name
        self.head_in = self.head.get_inputs()[0].name
        self.threshold = threshold
        self.refractory = int(refractory * RATE)
        self.rng_seed = 0
        self.reset()

    def embed(self, spec: np.ndarray) -> np.ndarray:
        windows = [spec[i : i + MEL_WINDOW] for i in range(0, spec.shape[0] - MEL_WINDOW + 1, MEL_HOP)]
        batch = np.asarray(windows, np.float32)[..., None]
        return np.asarray(self.emb.run(None, {self.emb_in: batch})[0], np.float32).reshape(len(windows), -1)

    def melspec(self, pcm: np.ndarray) -> np.ndarray:
        out = self.mel.run(None, {self.mel_in: pcm.astype(np.float32)[None]})[0]
        return np.squeeze(out) / 10 + 2

    def reset(self) -> None:
        rng = np.random.default_rng(self.rng_seed)
        self.raw = np.zeros(0, np.int16)
        self.pending = np.zeros(0, np.int16)
        self.specs = np.ones((MEL_WINDOW, 32), np.float32)
        noise = rng.integers(-1000, 1000, RATE * 4).astype(np.int16)
        self.feats = self.embed(self.melspec(noise))
        self.steps = 0
        self.clock = 0
        self.quiet_until = 0
        self.score = 0.0

    def step(self, chunk: np.ndarray) -> float:
        self.raw = np.concatenate((self.raw, chunk))[-(STEP + CONTEXT) :]
        spec = self.melspec(self.raw[-(STEP + CONTEXT) :])
        self.specs = np.vstack((self.specs, spec))[-MEL_MAX:]
        emb = self.embed(self.specs[-MEL_WINDOW:])
        self.feats = np.vstack((self.feats, emb))[-FEATURES_MAX:]
        self.steps += 1
        if self.steps <= WARMUP:
            return 0.0
        x = self.feats[-FEATURES:][None].astype(np.float32)
        return float(np.asarray(self.head.run(None, {self.head_in: x})[0]).reshape(-1)[0])

    def scores(self, samples: np.ndarray) -> list[float]:
        x = np.asarray(samples)
        if x.dtype != np.int16:
            x = (np.clip(x, -1.0, 1.0) * 32767).astype(np.int16)
        self.pending = np.concatenate((self.pending, x.reshape(-1)))
        out = []
        while len(self.pending) >= STEP:
            chunk, self.pending = self.pending[:STEP], self.pending[STEP:]
            out.append(self.step(chunk))
            self.clock += STEP
        return out

    def feed(self, samples: np.ndarray) -> bool:
        fired = False
        values = self.scores(samples)
        base = self.clock - len(values) * STEP
        for i, s in enumerate(values):
            now = base + (i + 1) * STEP
            self.score = s
            if s >= self.threshold and now >= self.quiet_until:
                self.quiet_until = now + self.refractory
                fired = True
        return fired
