import pytest

from sapo import mezclador
from sapo.despacho import despachar
from sapo.mezclador import Mixer, MixerError, holder, labels, nice, pick, short, stem, usual
from sapo.protocol import NOTCH_ACTIONS


class Vol:
    def __init__(self, level=0.5):
        self.level, self.muted = level, 0

    def GetMasterVolume(self):
        return self.level

    def SetMasterVolume(self, v, _):
        self.level = v

    def GetMute(self):
        return self.muted

    def SetMute(self, v, _):
        self.muted = v


class FakePolicy:
    def __init__(self, log, ok=True, pins=None):
        self.log, self.ok, self.pins = log, ok, {} if pins is None else pins

    def set(self, pid, device):
        self.log.append((pid, device))
        if self.ok:
            self.pins[pid] = device
        return self.ok

    def get(self, pid):
        return self.pins.get(pid, "")

    def close(self):
        self.log.append("close")


class FakeAudio:
    def __init__(self):
        self.default = "{a}"
        self.routed = []
        self.ok = True
        self.stuck = False
        self.pins = {}
        self.spot, self.spot2, self.disc = Vol(0.8), Vol(0.8), Vol(0.3)
        self.spot3 = Vol(0.6)

    def start(self):
        pass

    def devices(self):
        return self.default, [("{a}", "Speakers (Realtek)", 1), ("{b}", "Headset (USB)", 2)]

    def sessions(self, dev):
        moved = self.pins.get(11) == "{b}" and not self.stuck
        if dev == 1:
            return [(10, "Spotify.exe", False, self.spot), (11, "Spotify.exe", not moved, self.spot2), (12, "Godot.exe", True, Vol()), (13, "Godot_v4.7.2-stable_mono_win64.exe", True, Vol())]
        return [(20, "Discord.exe", False, self.disc), *([(11, "Spotify.exe", True, self.spot3)] if moved else [])]

    def use(self, device):
        self.default = device

    def policy(self):
        return FakePolicy(self.routed, self.ok, self.pins)


def heard(audio, clock=lambda: 100.0):
    m = Mixer(audio, clock)
    m.loud["discord"] = 99.0
    return m


def test_read_groups_by_app():
    audio = FakeAudio()
    audio.pins[20] = "{b}"
    got = heard(audio).read()
    assert [(a["name"], a["volume"], a["active"], a["output"]) for a in got["apps"]] == [("Discord", 30, False, short("{b}")), ("Sapo", 50, True, short("{a}")), ("Spotify", 80, True, short("{a}"))]
    assert [o["default"] for o in got["outputs"]] == [True, False]


def test_only_apps_that_sound_now_are_listed():
    audio, t = FakeAudio(), [100.0]
    m = Mixer(audio, lambda: t[0])
    assert [a["id"] for a in m.read()["apps"]] == ["sapo", "spotify"]
    audio.sessions = lambda dev, old=audio.sessions: [(p, n, n == "Discord.exe" or on, v) for p, n, on, v in old(dev)]
    assert "discord" in [a["id"] for a in m.read()["apps"]]
    audio.sessions = lambda dev, old=FakeAudio.sessions: [(p, n, False, v) for p, n, _, v in old(audio, dev)]
    t[0] = 107.0
    assert [a["id"] for a in m.read()["apps"]] == ["discord", "sapo", "spotify"]
    t[0] = 109.0
    assert m.read()["apps"] == []


def test_the_frog_voice_is_part_of_the_frog():
    assert stem("sapo-voice.exe") == stem("Godot_v4.7.2-stable_mono_win64.exe") == "sapo"
    assert stem("sapos.exe") == "sapos"


class Proc:
    def __init__(self, name, *ups):
        self.label, self.ups = name, ups

    def name(self):
        return self.label

    def parents(self):
        return [Proc(u) for u in self.ups]


@pytest.mark.parametrize(
    "chain,shown",
    [
        (("msedgewebview2.exe", "msedgewebview2.exe", "yokisfy.exe", "explorer.exe"), "Yokisfy"),
        (("msedgewebview2.exe",), "WebView"),
        (("python.exe", "python.exe", "sapo-voice.exe", "Godot_v4.7.2-stable_mono_win64.exe"), "Sapo"),
        (("python.exe", "bash.exe", "explorer.exe"), "Python"),
        (("Discord.exe", "Discord.exe", "explorer.exe"), "Discord"),
    ],
)
def test_the_list_names_the_program_the_user_opened(chain, shown):
    assert nice(holder(Proc(*chain))) == shown


def windows(monkeypatch, pin, answers):
    audio, asked = mezclador.WinAudio(), []
    monkeypatch.setattr(audio, "policy", lambda: FakePolicy([], pins={mezclador.os.getpid(): pin}))
    monkeypatch.setattr(mezclador, "ask_windows", lambda: asked.append(1) or answers.pop(0))
    return audio, asked


def test_the_default_is_the_one_of_windows_and_not_the_one_of_the_frog(monkeypatch):
    audio, asked = windows(monkeypatch, "{b}", ["{a}", "{b}"])
    live = {"{a}", "{b}"}
    assert [audio.usual("{b}", live) for _ in range(3)] == ["{a}"] * 3 and len(asked) == 1
    audio.asked -= mezclador.FRESH_S + 1
    assert audio.usual("{b}", live) == "{b}" and len(asked) == 2


@pytest.mark.parametrize("pin,answers,asks", [("", [], 0), ("{b}", [], 0), ("{a}", [""], 1), ("{a}", ["{gone}"], 1)])
def test_without_a_better_answer_it_uses_what_it_sees(monkeypatch, pin, answers, asks):
    audio, asked = windows(monkeypatch, pin, answers)
    assert audio.usual("{a}", {"{a}", "{b}"}) == "{a}" and len(asked) == asks


def test_the_notch_only_changes_the_output_of_one_program():
    assert "app_output" in NOTCH_ACTIONS and "output" not in NOTCH_ACTIONS


def test_volume_and_mute_reach_every_session():
    audio = FakeAudio()
    m = Mixer(audio)
    m.set_mute("spotify", True)
    assert audio.spot.muted and audio.spot2.muted and not audio.disc.muted
    m.set_volume("spotify", 140)
    assert audio.spot.level == audio.spot2.level == 1.0 and not audio.spot.muted
    with pytest.raises(MixerError):
        m.set_volume("steam", 20)


def test_route_and_default_output():
    audio = FakeAudio()
    m = Mixer(audio)
    m.route("spotify", short("{b}"))
    assert sorted(x for x in audio.routed if x != "close") == [(10, "{b}"), (11, "{b}")] and audio.routed[-1] == "close"
    m.use(short("{b}"))
    assert audio.default == "{b}"
    with pytest.raises(MixerError):
        m.use("nada")
    audio.ok = False
    with pytest.raises(MixerError):
        m.route("spotify", "")


def test_quiet_app_shows_its_own_output_not_the_default():
    audio = FakeAudio()
    disc = {a["id"]: a for a in heard(audio).read()["apps"]}["discord"]
    assert (disc["output"], disc["pinned"], disc["own"]) == (short("{a}"), False, False)
    audio.pins[20] = "{b}"
    disc = {a["id"]: a for a in heard(audio).read()["apps"]}["discord"]
    assert (disc["output"], disc["pinned"]) == (short("{b}"), True)
    audio.pins[20] = "{desconectada}"
    disc = {a["id"]: a for a in heard(audio).read()["apps"]}["discord"]
    assert (disc["output"], disc["pinned"]) == (short("{a}"), False)


def test_route_moves_shows_and_comes_back():
    audio = FakeAudio()
    m = Mixer(audio)
    m.route("spotify", short("{b}"))
    spot = {a["id"]: a for a in m.read()["apps"]}["spotify"]
    assert (spot["output"], spot["volume"], spot["pinned"], spot["own"]) == (short("{b}"), 60, True, False)
    m.set_volume("spotify", 20)
    assert audio.spot3.level == 0.2 and audio.spot.level == 0.8
    m.route("spotify", "")
    spot = {a["id"]: a for a in m.read()["apps"]}["spotify"]
    assert (spot["output"], spot["pinned"]) == (short("{a}"), False)


def test_app_that_picks_its_own_output_says_so(monkeypatch):
    monkeypatch.setattr(mezclador, "SETTLE_S", 0.0)
    audio = FakeAudio()
    audio.stuck = True
    m = Mixer(audio)
    with pytest.raises(MixerError, match="no se dejó mover"):
        m.route("spotify", short("{b}"))
    spot = {a["id"]: a for a in m.read()["apps"]}["spotify"]
    assert (spot["output"], spot["own"]) == (short("{a}"), True)


def test_works_without_policy():
    audio = FakeAudio()

    def broken():
        raise MixerError("no hay")

    audio.policy = broken
    assert [a["output"] for a in heard(audio).read()["apps"]] == [short("{a}")] * 3


def test_labels_and_usual():
    assert labels(["SONY TV (NVIDIA)", "HDMI (A)", "HDMI (B)", "Salida"]) == ["SONY TV", "HDMI (A)", "HDMI (B)", "Salida"]
    assert usual("la salida normal") and usual("salida predeterminada") and usual("La de Windows") and not usual("bocinas")


def test_pick_understands_spanish_device_names():
    outs = [{"name": "Speakers (Realtek)"}, {"name": "Headset (USB)"}]
    assert pick("audífonos", outs)["name"].startswith("Headset")
    assert pick("bocinas", outs)["name"].startswith("Speakers")
    with pytest.raises(MixerError):
        pick("tele", outs)
    with pytest.raises(MixerError):
        pick("", outs)


@pytest.mark.parametrize(
    "texto,tool,args",
    [
        ("baja el volumen de spotify al 40", "app_volume", {"app": "spotify", "action": "set", "percent": 40}),
        ("súbele el volumen a discord", "app_volume", {"app": "discord", "action": "up", "percent": 10}),
        ("silencia discord", "app_volume", {"app": "discord", "action": "mute"}),
        ("quítale el mute a discord", "app_volume", {"app": "discord", "action": "unmute"}),
        ("pon el audio en los audífonos", "audio_output", {"output": "audifonos"}),
        ("manda spotify a las bocinas", "audio_output", {"output": "bocinas", "app": "spotify"}),
        ("silencia la compu", "volume", {"action": "mute"}),
        ("baja el volumen de la compu", "volume", {"action": "down", "percent": 10}),
        ("baja el volumen a 20", "volume", {"action": "set", "percent": 20}),
        ("baja el volumen a la mitad", "volume", {"action": "set", "percent": 50}),
        ("volumen al máximo", "volume", {"action": "set", "percent": 100}),
    ],
)
def test_orders(texto, tool, args):
    calls = despachar(texto)
    assert calls, texto
    fn = calls[0]["function"]
    assert (fn["name"], fn["arguments"]) == (tool, args)
