import difflib
import logging
import os
import re
import sys
import threading
import time
import unicodedata
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sherpa_onnx

from . import models, parecido
from .g2p import phonemize

log = logging.getLogger("sapo.voice")

RATE = 16000
WINDOW = 512
WAKE = "oye sapo"
PREROLL = RATE * 3 // 10


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text).split())


SOUNDS = (
    ("ch", "x"),
    ("qu", "k"),
    ("g(?=[ei])", "j"),
    ("gu(?=[ei])", "g"),
    ("c(?=[ei])", "s"),
    ("ll|y", "i"),
    ("z", "s"),
    ("v", "b"),
    ("c", "k"),
    ("h", ""),
    (r"(.)\1+", r"\1"),
)
MENTIONS = frozenset("el un al del ese este aquel mi tu su nuestro otro cada ningun algun mismo pobre de a con para por sin como que".split())
ATTENTION = frozenset("oye oiga oyeme ey hey eh ei ay ah a ver bueno mira ok okay oh y pues este hoy".split())
OYE = frozenset("oye oyye oie oy o oh ho hoy".split())
GLUED = OYE | {"e", "es", "a", "ey", "hey"}


def sound(word: str) -> str:
    for old, new in SOUNDS:
        word = re.sub(old, new, word)
    return word


def little(phrase: str) -> str:
    return "" if phrase[-1:] not in ("o", "a") or phrase[-3:] in ("ito", "ita") else f"{phrase[:-1]}it{phrase[-1]}"


def hails(text: str) -> bool:
    return bool(re.match(r".{0,2}o[ie]", "".join(sound(w) for w in normalize(text).split()[:2])))


def one_off(a: str, b: str) -> bool:
    short = min(len(a), len(b))
    head = 0
    while head < short and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < short - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    return max(len(a), len(b)) - head - tail <= 1


def unglue(words: list[str], phrase: list[str]) -> list[str]:
    name, out = phrase[-1], list(words)
    for i, word in enumerate(words):
        if word.endswith(name) and word[: -len(name)] in GLUED and all(w in ATTENTION or w in OYE for w in words[:i]):
            out[i] = name if len(phrase) == 1 or i else f"{phrase[0]}{name}" if word[: -len(name)] in OYE else name
            break
    if len(phrase) == 2 and phrase[0] == "oye" and len(out) > 1 and out[0] in OYE and out[1] == name:
        out[0] = "oye"
    return out


@dataclass
class Wake:
    found: bool
    rest: str = ""
    score: float = 0.0
    kind: str = ""
    before: str = ""
    last: bool = False


class WakeMatcher:
    def __init__(self, phrase: str = WAKE, sense: int = 0) -> None:
        self.sense = sense
        options = [normalize(p) for p in re.split(r"[,;/|]| o ", phrase) if normalize(p)] or [normalize(WAKE)]
        options += [p for p in map(little, options) if p and p not in options]
        self.others = [WakeMatcher(p) for p in options[1:]]
        self.source = phrase
        self.phrase = options[0]
        self.joined = self.phrase.replace(" ", "")
        self.size = len(self.phrase.split())
        self.sounds = "".join(sound(w) for w in self.phrase.split())
        self.name = sound(self.phrase.split()[-1])

    def score(self, window: str) -> float:
        spaced = difflib.SequenceMatcher(None, window, self.phrase).ratio()
        joined = difflib.SequenceMatcher(None, window.replace(" ", ""), self.joined).ratio()
        return max(spaced, joined)

    def close(self, text: str) -> float:
        words = normalize(text).split()
        sizes = {max(1, self.size - 1), self.size, self.size + 1}
        mine = [self.score(" ".join(words[i : i + n])) for n in sizes for i in range(len(words) - n + 1)]
        return max([0.0, *mine, *(m.close(text) for m in self.others)])

    def near(self, text: str) -> bool:
        names = [m.name for m in (self, *self.others)]
        return any(one_off(sound(w), name) for w in normalize(text).split() for name in names)

    def match(self, text: str) -> Wake:
        hits = [m.match_one(text) for m in (self, *self.others)]
        best = max(hits, key=lambda h: (h.found, bool(h.kind)))
        if best.found or best.kind == "mencion":
            return best
        return self.resemble(text) or best

    def resemble(self, text: str) -> Wake | None:
        if self.sense <= 0 or all(m.name != "sapo" for m in (self, *self.others)):
            return None
        raw = re.sub(r"[.,;:!?¡¿]", " ", text).split()
        words = [normalize(w) for w in raw]
        cost, start, end, _ = parecido.closest(words, [sound(w) for w in words], "sapo")
        if cost > parecido.limit(self.sense):
            return None
        return Wake(False, " ".join(raw[end:]), 0.0, "parece", " ".join(raw[:start]), end == len(raw))

    def denied(self, text: str) -> bool:
        words = normalize(text).split()
        sounds = [sound(w) for w in words]
        return parecido.denies(words, sounds)

    def someone(self, text: str) -> bool:
        words = normalize(text).split()
        return self.name not in parecido.PEOPLE and parecido.denies(words, [sound(w) for w in words], parecido.PEOPLE)

    def level(self, window: list[str]) -> int:
        heard = "".join(sound(w) for w in window)
        if heard == self.sounds:
            return 2 if self.size > 1 or len(window) == 1 else 1
        if len(self.sounds) < 4 or not one_off(heard, self.sounds):
            return 0
        return 2 if self.size > 1 and sound(window[-1]) == self.name else 1

    def match_one(self, text: str) -> Wake:
        raw = re.sub(r"[.,;:!?¡¿]", " ", text).split()
        words = unglue([normalize(w) for w in raw], self.phrase.split())
        hits: list[tuple[int, int, int, bool]] = []
        for start in range(len(words)):
            for end in {start + self.size - 1, start + self.size, start + self.size + 1}:
                window = words[start:end]
                if end <= start or end > len(words) or not all(window):
                    continue
                level = self.level(window)
                if level:
                    hits.append((level, start, end, self.size == 1 and start > 0 and words[start - 1] in MENTIONS))
        calls = [h for h in hits if h[0] == 2 and not h[3]]
        if not calls:
            spoken = [h for h in hits if h[0] == 2] or [h for h in hits if not h[3]]
            if not spoken:
                return Wake(False)
            level, start, end, _ = spoken[0]
            return Wake(False, " ".join(raw[end:]), 0.0, "mencion" if level == 2 else "quiza", " ".join(raw[:start]), end == len(raw))
        _, start, end, _ = calls[0]
        stop = len(raw)
        for _, begin, finish, _ in calls[1:]:
            if begin == end:
                end = finish
            elif finish == stop:
                stop = begin
        lead = start
        while lead and words[lead - 1] in ATTENTION:
            lead -= 1
        return Wake(True, " ".join(raw[end:stop]), 1.0, "", " ".join(raw[:lead]), end == len(raw))


def threads() -> int:
    return int(os.environ.get("SAPO_VOICE_THREADS", min(4, os.cpu_count() or 2)))


END_SILENCE = 0.45
LONG_SPEECH = 1.2
GAP = 0.15
TAIL = RATE // 10
FRAME = RATE // 50
MAX_UTTERANCE = RATE * 15
KEEP = RATE * 30
ONSET = WINDOW * 2 + RATE // 5
QUIET = 0.15
CALM = 0.32
LEVELS = 47
LOST = 1.2


def falling(speech: np.ndarray, tail: float = 0.25, ratio: float = 0.5) -> bool:
    frames = len(speech) // FRAME
    if frames < 4:
        return False
    rms = np.sqrt(np.mean(speech[: frames * FRAME].reshape(frames, FRAME) ** 2, axis=1))
    last = max(2, int(tail * RATE) // FRAME)
    if frames <= last:
        return False
    peak = float(np.percentile(rms[:-last], 80))
    end = rms[-last:]
    return peak > 0 and float(end.mean()) < ratio * peak and float(end[-2:].mean()) <= float(end[:2].mean())


@dataclass
class Turn:
    start: int
    end: int
    voiced: int
    falling: bool


class Boost:
    def __init__(self, top: float = 10.0, goal: float = 0.3, fade: float = 0.995) -> None:
        self.top, self.goal, self.fade = top, goal, fade
        self.peak = 0.0

    def __call__(self, window: np.ndarray) -> np.ndarray:
        self.peak = max(float(np.abs(window).max()), self.peak * self.fade)
        gain = min(self.top, max(1.0, self.goal / max(self.peak, 1e-6)))
        return window if gain == 1.0 else (window * gain).astype(np.float32)


class Vad:
    store: np.ndarray | None = None
    hint: tuple[int, float] | None = None

    def __init__(self, root: Path | None = None, silence: float = 0.8, quick: float = END_SILENCE, long: float = LONG_SPEECH) -> None:
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(models.ensure("vad", root) / "silero_vad.onnx")
        config.silero_vad.threshold = 0.5
        config.silero_vad.min_silence_duration = GAP
        config.silero_vad.min_speech_duration = 0.2
        config.silero_vad.max_speech_duration = 15
        config.sample_rate = RATE
        config.num_threads = 1
        self.vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=30)
        self.boost = Boost()
        self.silence = silence
        self.quick = min(quick, silence)
        self.long = long
        self.clear()

    def clear(self) -> None:
        self.pending = np.zeros(0, dtype=np.float32)
        if self.store is None:
            self.store = np.zeros(KEEP * 2, dtype=np.float32)
        self.size = 0
        self.offset = 0
        self.pos = 0
        self.turn: Turn | None = None
        self.ended = 0
        self.floor = 0
        self.begin: int | None = None
        self.closed: tuple[int, int] | None = None
        self.hint: tuple[int, float] | None = None
        self.levels: deque[float] = deque(maxlen=LEVELS)
        self.loud = 0

    @property
    def history(self) -> np.ndarray:
        return self.store[: self.size]

    def audio(self, start: int, end: int) -> np.ndarray:
        return self.history[max(0, start - self.offset) : max(0, end - self.offset)].copy()

    def before(self) -> np.ndarray | None:
        if self.closed is None:
            return None
        start, end = self.closed
        first = max(self.floor, self.offset, start - int(LOST * RATE))
        lead, voice = (a[: a.size // FRAME * FRAME].reshape(-1, FRAME) for a in (self.audio(first, start), self.audio(start, end)))
        if not lead.size or not voice.size:
            return None
        loud = np.sqrt((lead**2).mean(1)) > 0.25 * np.sqrt((voice**2).mean(1)).max()
        return self.audio(first, end) if loud.sum() >= 5 else None

    def take(self) -> None:
        seg = self.vad.front
        begin, size = seg.start, len(seg.samples)
        self.vad.pop()
        if self.turn is None and self.loud <= self.ended:
            self.begin = None
            return
        if self.turn is None:
            start = begin - PREROLL if self.begin is None else self.begin
            self.turn = Turn(max(start, self.offset, self.ended), begin + size, size, False)
        else:
            self.turn.end = begin + size
            self.turn.voiced += size
        self.turn.falling = falling(self.audio(begin, begin + size))

    def remember(self, window: np.ndarray) -> None:
        n = len(window)
        if self.size + n > len(self.store):
            extra = self.size - KEEP
            self.store[:KEEP] = self.store[extra : self.size].copy()
            self.size = KEEP
            self.offset += extra
        self.store[self.size : self.size + n] = window
        self.size += n
        self.pos += n
        level = float(np.sqrt(np.dot(window, window) / n))
        self.levels.append(level)
        if level >= QUIET * self.peak():
            self.loud = self.pos

    def peak(self) -> float:
        return sorted(self.levels)[int(len(self.levels) * 0.9)] if self.levels else 0.0

    def notice(self) -> None:
        if self.turn is None and self.begin is None and self.vad.is_speech_detected():
            self.begin = max(self.pos - ONSET - PREROLL, self.offset, self.ended)

    def ongoing(self) -> tuple[int, np.ndarray] | None:
        if self.begin is None or not self.vad.is_speech_detected():
            return None
        return self.begin, self.audio(self.begin, self.pos)

    def lull(self) -> tuple[int, int] | None:
        if self.begin is None or self.loud <= self.begin or self.peak() < 0.004 or self.pos - self.loud < WINDOW * 2:
            return None
        return self.begin, self.pos

    def cut(self) -> list[np.ndarray]:
        if self.begin is None or self.loud <= self.begin:
            return []
        end = self.pos if self.turn is None else max(self.turn.end, self.loud)
        return [self.finish(Turn(self.begin if self.turn is None else self.turn.start, min(end, self.pos), 0, True))]

    def suggest(self, end: int, seconds: float) -> None:
        self.hint = (end, seconds)

    def hold(self) -> float:
        turn = self.turn
        if turn is not None and self.hint is not None and self.hint[0] == turn.end and self.pos - self.loud >= CALM * RATE:
            return self.hint[1]
        if turn is not None and turn.voiced >= self.long * RATE and turn.falling:
            return self.quick
        return self.silence

    def finish(self, turn: Turn) -> np.ndarray:
        self.turn = None
        self.begin = None
        self.hint = None
        self.closed = (turn.start, turn.end)
        end = min(turn.end + TAIL, self.pos)
        self.floor, self.ended = self.ended, end
        return self.audio(turn.start, end)

    def due(self) -> Turn | None:
        turn = self.turn
        if turn is None or self.vad.is_speech_detected():
            return None
        if self.pos - turn.end >= self.hold() * RATE or turn.end - turn.start >= MAX_UTTERANCE:
            return turn
        return None

    def feed(self, samples: np.ndarray) -> list[np.ndarray]:
        self.pending = np.concatenate([self.pending, samples.astype(np.float32)])
        out = []
        while len(self.pending) >= WINDOW:
            window = self.pending[:WINDOW]
            self.remember(window)
            self.vad.accept_waveform(self.boost(window))
            self.pending = self.pending[WINDOW:]
            self.notice()
            while not self.vad.empty():
                self.take()
            turn = self.due()
            if turn is not None:
                out.append(self.finish(turn))
        return out

    def partial(self) -> tuple[int, np.ndarray] | None:
        turn = self.turn
        if turn is None:
            return None
        return turn.start, self.audio(turn.start, self.pos)

    def candidate(self) -> tuple[tuple[int, int], np.ndarray] | None:
        turn = self.turn
        if turn is None or self.vad.is_speech_detected() or self.pos < turn.end + TAIL:
            return None
        return (turn.start, turn.end), self.audio(turn.start, turn.end + TAIL)

    def flush(self) -> list[np.ndarray]:
        self.vad.flush()
        while not self.vad.empty():
            self.take()
        return [self.finish(self.turn)] if self.turn is not None else []

    def speaking(self) -> bool:
        return self.turn is not None or self.vad.is_speech_detected()

    def reset(self) -> None:
        self.vad.reset()
        self.clear()


class Stt:
    def __init__(self, root: Path | None = None) -> None:
        path = models.ensure("stt", root)
        self.rec = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(path / "model.int8.onnx"), tokens=str(path / "tokens.txt"), num_threads=1
        )

    def transcribe(self, samples: np.ndarray, rate: int = RATE) -> str:
        if samples.size < rate // 10:
            return ""
        stream = self.rec.create_stream()
        stream.accept_waveform(rate, samples.astype(np.float32))
        self.rec.decode_stream(stream)
        return stream.result.text.strip()


class Sleeper:
    waking: threading.Thread | None = None

    def warm(self) -> None:
        if not self.cold or (self.waking is not None and self.waking.is_alive()):
            return
        self.waking = threading.Thread(target=self.awake, name="despertar", daemon=True)
        self.waking.start()


class PreciseStt(Sleeper):
    def __init__(self, root: Path | None = None, download: bool = True) -> None:
        self.prepare(root)
        if download:
            threading.Thread(target=self.load, name="stt-preciso", daemon=True).start()
        else:
            self.load(False)

    def prepare(self, root: Path | None) -> None:
        self.root = root
        self.rec = None
        self.failed = ""
        self.lock = threading.Lock()
        self.asleep = False
        self.used = time.monotonic()

    @property
    def ready(self) -> bool:
        return self.rec is not None or self.asleep

    def load(self, download: bool = True) -> None:
        try:
            path = models.model_path("stt_precise", self.root)
            if not (path / models.MODELS["stt_precise"].marker).exists():
                if not download:
                    return
                path = models.ensure("stt_precise", self.root)
            if download:
                self.asleep = True
            else:
                self.rec = self.open(path)
        except Exception as e:
            self.failed = repr(e)

    def open(self, path: Path):
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(path / "encoder.int8.onnx"),
            decoder=str(path / "decoder.int8.onnx"),
            joiner=str(path / "joiner.int8.onnx"),
            tokens=str(path / "tokens.txt"),
            num_threads=threads(),
            model_type="nemo_transducer",
        )

    @property
    def cold(self) -> bool:
        return self.asleep

    def rouse(self) -> None:
        if not self.asleep:
            return
        start = time.perf_counter()
        try:
            self.rec = self.open(models.model_path("stt_precise", self.root))
            log.info("oído preciso despierto en %.0f ms", (time.perf_counter() - start) * 1000)
        except Exception as e:
            self.failed = repr(e)
        self.asleep = False

    def awake(self) -> None:
        with self.lock:
            self.used = time.monotonic()
            self.rouse()

    def nap(self, after: float) -> bool:
        if self.rec is None or time.monotonic() - self.used < after:
            return False
        with self.lock:
            self.rec, self.asleep = None, True
        return True

    def transcribe(self, samples: np.ndarray, rate: int = RATE) -> str:
        with self.lock:
            self.used = time.monotonic()
            self.rouse()
            if self.rec is None:
                return ""
            stream = self.rec.create_stream()
            stream.accept_waveform(rate, samples.astype(np.float32))
            self.rec.decode_stream(stream)
            self.used = time.monotonic()
            return stream.result.text.strip()

    def confirm(self, samples: np.ndarray) -> str:
        return self.transcribe(samples)


WHISPER = "large-v3-turbo"
VOCAB = "Sapo, Spotify, Discord, WhatsApp, YouTube, Chrome, Claude, Gemini, Godot, Steam, OBS."
JUNK = re.compile(r"amara|subt[ií]tul|gracias por ver|suscr[ií]b|thank you|all right|[^\x00-\u024f¿¡]", re.I)


def cuda_dlls() -> None:
    for d in (Path(sys.prefix) / "Lib" / "site-packages" / "nvidia").glob("*/bin"):
        os.add_dll_directory(str(d))
        os.environ["PATH"] = f"{d}{os.pathsep}{os.environ.get('PATH', '')}"


class WhisperStt(PreciseStt):
    backup: PreciseStt | None = None

    @property
    def ready(self) -> bool:
        return self.rec is not None or (self.backup is not None and self.backup.ready)

    @property
    def name(self) -> str:
        return "whisper" if self.rec is not None else "parakeet"

    @property
    def cold(self) -> bool:
        return self.backup is not None and self.backup.cold

    def warm(self) -> None:
        if self.backup is not None:
            self.backup.warm()

    def nap(self, after: float) -> bool:
        return self.backup is not None and self.backup.nap(after)

    def load(self, download: bool = True) -> None:
        try:
            cuda_dlls()
            import ctranslate2
            from faster_whisper import WhisperModel

            if ctranslate2.get_cuda_device_count() < 1:
                raise RuntimeError("sin GPU NVIDIA")
            root = (self.root or models.models_dir()) / "whisper"
            model = WhisperModel(WHISPER, device="cuda", compute_type="int8_float16", download_root=str(root), local_files_only=not download)
            list(model.transcribe(np.zeros(RATE // 2, dtype=np.float32), language="es", beam_size=1, without_timestamps=True)[0])
            self.rec = model
        except Exception as e:
            self.failed = repr(e)
            self.backup = PreciseStt.__new__(PreciseStt)
            self.backup.prepare(self.root)
            self.backup.load(download)

    def transcribe(self, samples: np.ndarray, rate: int = RATE) -> str:
        if self.rec is None:
            return self.backup.transcribe(samples, rate) if self.backup is not None else ""
        return clean_whisper(self.listen(samples))

    def confirm(self, samples: np.ndarray) -> str:
        if self.rec is None:
            return self.transcribe(samples)
        text = self.listen(samples)
        return text if normalize(text) == normalize(VOCAB).split()[0] else clean_whisper(text)

    def listen(self, samples: np.ndarray) -> str:
        with self.lock:
            segments, _ = self.rec.transcribe(
                samples.astype(np.float32),
                language="es",
                beam_size=1,
                vad_filter=False,
                condition_on_previous_text=False,
                initial_prompt=VOCAB,
                without_timestamps=True,
            )
            parts = [s.text.strip() for s in segments if s.no_speech_prob < 0.6 and s.avg_logprob > -0.6]
        return " ".join(p for p in parts if p)


def clean_whisper(text: str) -> str:
    words = normalize(text).split()
    if not words or JUNK.search(text) or set(words) <= set(normalize(VOCAB).split()):
        return ""
    return text


VOICES = {"ef_dora": 28, "em_alex": 29, "em_santa": 53}


class Tts(Sleeper):
    def __init__(self, root: Path | None = None, voice: str = "ef_dora", pitch: float = 2.5, speed: float = 1.08) -> None:
        self.root = root
        self._tts = None
        self._lock = threading.Lock()
        self.busy = 0
        self.used = time.monotonic()
        self.sid = VOICES.get(voice, 28)
        self.pitch = pitch
        self.speed = speed

    @property
    def tts(self):
        with self._lock:
            if self._tts is None:
                path = models.ensure("tts", self.root)
                kokoro = sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=str(path / "model.onnx"), voices=str(path / "voices.bin"), tokens=str(path / "tokens.txt")
                )
                config = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(kokoro=kokoro, num_threads=threads()))
                self._tts = sherpa_onnx.OfflineTts(config)
            return self._tts

    @property
    def rate(self) -> int:
        return self.tts.sample_rate

    @property
    def cold(self) -> bool:
        return self._tts is None

    def awake(self) -> None:
        self.load()

    def load(self) -> None:
        self.used = time.monotonic()
        self.tts.sample_rate

    def nap(self, after: float) -> bool:
        with self._lock:
            if self._tts is None or self.busy or time.monotonic() - self.used < after:
                return False
            self._tts = None
        return True

    def sentences(self, text: str) -> list[list[str]]:
        return phonemize(text)

    def render(self, tokens: list[str]) -> np.ndarray:
        factor = 2 ** (self.pitch / 12)
        config = sherpa_onnx.GenerationConfig()
        config.sid = self.sid
        config.speed = self.speed / factor
        config.tokens = [tokens]
        audio = self.tts.generate("", config)
        return shift(np.asarray(audio.samples, dtype=np.float32), factor)

    def stream(self, text: str) -> Iterator[np.ndarray]:
        for tokens in self.sentences(text):
            yield self.render(tokens)

    def synth(self, text: str) -> tuple[np.ndarray, int]:
        with self._lock:
            self.busy += 1
        try:
            parts = list(self.stream(text))
            samples = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
            return samples, self.rate
        finally:
            with self._lock:
                self.busy -= 1
                self.used = time.monotonic()


def shift(samples: np.ndarray, factor: float) -> np.ndarray:
    if factor == 1.0 or len(samples) == 0:
        return samples
    positions = np.arange(0, len(samples) - 1, factor)
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)


def resample(samples: np.ndarray, src: int, dst: int = RATE) -> np.ndarray:
    if src == dst:
        return samples.astype(np.float32)
    positions = np.arange(0, len(samples) - 1, src / dst)
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)
