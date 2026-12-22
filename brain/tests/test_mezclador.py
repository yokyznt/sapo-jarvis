import pytest

from sapo.despacho import despachar
from sapo.mezclador import Mixer, MixerError, pick, short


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
    def __init__(self, log, ok=True):
        self.log, self.ok = log, ok

    def set(self, pid, device):
        self.log.append((pid, device))
        return self.ok

    def close(self):
        self.log.append("close")


class FakeAudio:
    def __init__(self):
        self.default = "{a}"
        self.routed = []
        self.ok = True
        self.spot, self.spot2, self.disc = Vol(0.8), Vol(0.8), Vol(0.3)

    def start(self):
        pass

    def devices(self):
        return self.default, [("{a}", "Speakers (Realtek)", 1), ("{b}", "Headset (USB)", 2)]

    def sessions(self, dev):
        if dev == 1:
            return [(10, "Spotify.exe", False, self.spot), (11, "Spotify.exe", True, self.spot2), (12, "Godot.exe", True, Vol()), (13, "Godot_v4.7.2-stable_mono_win64.exe", True, Vol())]
        return [(20, "Discord.exe", False, self.disc)]

    def use(self, device):
        self.default = device

    def policy(self):
        return FakePolicy(self.routed, self.ok)


def test_read_groups_by_app():
    got = Mixer(FakeAudio()).read()
    assert [(a["name"], a["volume"], a["active"], a["output"]) for a in got["apps"]] == [("Spotify", 80, True, short("{a}")), ("Discord", 30, False, short("{b}"))]
    assert [o["default"] for o in got["outputs"]] == [True, False]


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
