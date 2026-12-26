import dataclasses
import json
from datetime import datetime, time

import numpy as np
import pytest

from sapo.config import LiveConfig, VoiceConfig
from sapo.listen import in_quiet, listen_state, norm_quiet, parse_quiet, valid_ptt
from sapo.voice.client import Listener, chat, heard, listening
from sapo.voice.engine import WakeMatcher
from sapo.voice.gate import Gate
from tests.conftest import FakeLLM


class Conf:
    def __init__(self, **voice):
        self.voice = VoiceConfig(**voice)
        self.polls = 0

    def poll(self):
        self.polls += 1
        return False

    def set(self, **voice):
        self.voice = dataclasses.replace(self.voice, **voice)


class Vad:
    def __init__(self):
        self.next = []
        self.held = []
        self.fed = 0

    def feed(self, samples):
        self.fed += 1
        out, self.next = self.next, []
        return out

    def flush(self):
        out, self.held = self.held, []
        return out

    def speaking(self):
        return False

    def reset(self):
        pass


class Stt:
    def __init__(self, *texts):
        self.texts = list(texts)

    def transcribe(self, samples):
        return self.texts.pop(0)


def audio():
    return np.zeros(10)


@pytest.mark.parametrize(
    "hour,minute,quiet",
    [(6, 59, True), (7, 0, False), (22, 59, False), (23, 0, True), (0, 0, True), (12, 0, False)],
)
def test_quiet_hours_cross_midnight(hour, minute, quiet):
    assert in_quiet("23:00-07:00", time(hour, minute)) is quiet


def test_quiet_hours_same_day_and_invalid():
    assert in_quiet("13:00-15:30", time(13, 0)) and in_quiet("13:00-15:30", time(15, 29))
    assert not in_quiet("13:00-15:30", time(15, 30)) and not in_quiet("13:00-15:30", time(12, 59))
    for bad in ("", "23:00", "07:00-07:00", "25:00-07:00", "a-b", None, 7):
        assert parse_quiet(bad) is None and not in_quiet(bad, time(3, 0))
    assert norm_quiet("23:00 - 7:30") == "23:00-07:30" and norm_quiet("23:00-07:30") == "23:00-07:30"


@pytest.mark.parametrize("hour,minute,mode", [(6, 59, "apagado"), (7, 0, "siempre"), (22, 59, "siempre"), (23, 0, "apagado")])
def test_listen_state_quiet_overrides_mode(hour, minute, mode):
    conf = Conf(listen="siempre", quiet_hours="23:00-07:00")
    assert listen_state(conf, datetime(2026, 12, 19, hour, minute)) == mode


def test_listen_state_modes_and_unknown():
    now = datetime(2026, 12, 19, 12, 0)
    for m in ("siempre", "palabra", "apagado", "ptt"):
        assert listen_state(Conf(listen=m), now) == m
    assert listen_state(Conf(listen="ptt", quiet_hours="11:00-13:00"), now) == "apagado"
    conf = Conf()
    conf.voice = dataclasses.replace(conf.voice, listen="raro")
    assert listen_state(conf, now) == "siempre"


def test_voice_config_parses_new_keys():
    v = VoiceConfig.parse({"listen": "PTT", "quiet_hours": "23:00-07:00", "ptt_key": "f10"})
    assert (v.listen, v.quiet_hours, v.ptt_key) == ("ptt", "23:00-07:00", "f10")
    d = VoiceConfig.parse({"listen": "x", "quiet_hours": "07:00-07:00", "ptt_key": "ctrl+shift+space"})
    assert (d.listen, d.quiet_hours, d.ptt_key) == ("siempre", "", "F9")
    assert valid_ptt("Ctrl + Shift + Space") == "F9" and valid_ptt("space") == "F9" and valid_ptt("Alt derecho") == "Alt derecho"


def test_live_config_applies_in_hot(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"voice": {"listen": "palabra"}}), encoding="utf-8")
    conf = LiveConfig(path)
    assert conf.voice.listen == "palabra"
    path.write_text(json.dumps({"voice": {"listen": "ptt", "quiet_hours": "01:00-02:00", "ptt_key": "F8"}, "pad": 1}), encoding="utf-8")
    assert conf.poll() and (conf.voice.listen, conf.voice.ptt_key, conf.voice.quiet_hours) == ("ptt", "F8", "01:00-02:00")


def make(conf, *texts, down=lambda: False, hour=12):
    vad = Vad()
    lis = Listener(vad, Stt(*texts), WakeMatcher())
    now = [datetime(2026, 12, 19, hour, 0)]
    gate = Gate(conf, lis, lambda: down(), now=lambda: now[0], clock=lambda: 0.0, every=0.0)
    return vad, lis, gate, now


def test_gate_siempre_sends_heard_and_commands():
    vad, lis, gate, _ = make(Conf(listen="siempre"), "qué buen día hace hoy", "oye sapo qué hora es")
    vad.next = [audio()]
    assert gate.step(audio()) == [heard("qué buen día hace hoy")]
    vad.next = [audio()]
    assert gate.step(audio()) == [listening(True), listening(False), chat("qué hora es")]


def test_gate_palabra_drops_heard_but_keeps_commands():
    vad, lis, gate, _ = make(Conf(listen="palabra"), "qué buen día hace hoy", "oye sapo qué hora es")
    vad.next = [audio()]
    assert gate.step(audio()) == []
    vad.next = [audio()]
    assert gate.step(audio()) == [listening(True), listening(False), chat("qué hora es")]


def test_gate_apagado_discards_audio_and_disarms():
    conf = Conf(listen="siempre")
    vad, lis, gate, _ = make(conf, "oye sapo", "oye sapo qué hora es")
    vad.next = [audio()]
    assert gate.step(audio()) == [listening(True)] and lis.armed
    conf.set(listen="apagado")
    vad.next = [audio()]
    fed = vad.fed
    assert gate.step(audio()) == [listening(False, True)] and not lis.armed
    assert vad.fed == fed
    assert gate.step(audio()) == [] and vad.fed == fed


def test_gate_hot_switch_between_modes():
    conf = Conf(listen="siempre")
    vad, lis, gate, _ = make(conf, "hola a todos los que me oyen", "otra cosa que digo en voz alta", "ya volví a hablar fuerte")
    vad.next = [audio()]
    assert gate.step(audio()) == [heard("hola a todos los que me oyen")]
    conf.set(listen="palabra")
    vad.next = [audio()]
    assert gate.step(audio()) == [] and not vad.next
    conf.set(listen="apagado")
    vad.next = [audio()]
    assert gate.step(audio()) == [] and len(vad.next) == 1
    conf.set(listen="siempre")
    assert gate.step(audio()) == [heard("ya volví a hablar fuerte")]


def test_gate_quiet_hours_flip_with_clock():
    conf = Conf(listen="siempre", quiet_hours="23:00-07:00")
    vad, lis, gate, now = make(conf, "buenos días a todos aquí", "oye sapo qué hora es", hour=22)
    vad.next = [audio()]
    assert gate.step(audio()) == [heard("buenos días a todos aquí")]
    now[0] = datetime(2026, 12, 19, 23, 0)
    vad.next = [audio()]
    assert gate.step(audio()) == [] and len(vad.next) == 1
    now[0] = datetime(2026, 12, 20, 7, 0)
    assert gate.step(audio()) == [listening(True), listening(False), chat("qué hora es")]


def test_gate_polls_config_for_hot_reload():
    conf = Conf()
    t = [0.0]
    gate = Gate(conf, Listener(Vad(), Stt(), WakeMatcher()), clock=lambda: t[0], every=1.0)
    gate.step(None)
    gate.step(None)
    t[0] = 1.5
    gate.step(None)
    assert conf.polls == 2


def test_gate_ptt_press_hold_release_is_direct_command():
    held = [False]
    conf = Conf(listen="ptt")
    vad, lis, gate, _ = make(conf, "pon música tranquila", "dame la hora", down=lambda: held[0])
    vad.next = [audio()]
    fed = vad.fed
    assert gate.step(audio()) == [] and vad.fed == fed
    vad.next = []
    held[0] = True
    assert gate.step(audio()) == [listening(True)]
    vad.next = [audio()]
    assert gate.step(audio()) == [chat("pon música tranquila")]
    vad.held = [audio()]
    held[0] = False
    assert gate.step(audio()) == [chat("dame la hora"), listening(False)]
    assert not lis.direct and not gate.held
    vad.next = [audio()]
    fed = vad.fed
    assert gate.step(audio()) == [] and vad.fed == fed


def test_gate_ptt_command_not_split_on_dangling_word():
    held = [True]
    vad, lis, gate, _ = make(Conf(listen="ptt"), "abre", down=lambda: held[0])
    gate.step(audio())
    vad.next = [audio()]
    assert gate.step(audio()) == [chat("abre")]


def test_gate_leaving_ptt_while_held_releases():
    conf = Conf(listen="ptt")
    vad, lis, gate, _ = make(conf, down=lambda: True)
    assert gate.step(audio()) == [listening(True)]
    conf.set(listen="apagado")
    assert gate.step(audio()) == [listening(False)] and not lis.direct


def test_gate_ptt_in_quiet_hours_stays_silent():
    conf = Conf(listen="ptt", quiet_hours="23:00-07:00")
    vad, lis, gate, _ = make(conf, down=lambda: True, hour=23)
    assert gate.step(audio()) == [] and not lis.direct


def fixed(monkeypatch, hour):
    import sapo.brain as mod

    class Fixed(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 19, hour, 0)

    monkeypatch.setattr(mod, "datetime", Fixed)


@pytest.mark.parametrize("mode,hour", [("palabra", 12), ("apagado", 12), ("ptt", 12), ("siempre", 3)])
async def test_brain_ignores_heard_unless_siempre_and_in_schedule(make_brain, memory, monkeypatch, mode, hour):
    brain = make_brain(FakeLLM())
    brain.config.voice = VoiceConfig(listen=mode, quiet_hours="23:00-07:00")
    fixed(monkeypatch, hour)
    await brain.on_heard("esto es una plática normal de la casa")
    assert memory.heard_count() == 0


async def test_brain_hears_in_siempre_outside_quiet(make_brain, memory, monkeypatch):
    brain = make_brain(FakeLLM())
    brain.config.voice = VoiceConfig(listen="siempre", quiet_hours="23:00-07:00")
    fixed(monkeypatch, 12)
    await brain.on_heard("esto es una plática normal de la casa")
    assert memory.heard_count() == 1
