import asyncio
import io

import pytest
from PIL import Image

from sapo import roblox
from sapo.desktop import Shot
from sapo.roblox import LEFT, RIGHT, W, Player
from sapo.tools import Toolbox

from tests.conftest import FakeLLM
from tests.test_tools import FakePC, windowed


def picture(n):
    buf = io.BytesIO()
    Image.new("RGB", (64, 40), (n * 40 % 256, 0, 0)).save(buf, "JPEG")
    return buf.getvalue()


class World:
    def __init__(self, steps, moves=True, safe=True):
        self.t, self.n = 0.0, 0
        self.steps, self.moves, self.safe = list(steps), moves, safe
        self.label = ""
        self.keys, self.log, self.clicks, self.notices = set(), [], [], []
        self.touch, self.front, self.open, self.user = {}, 7, True, set()
        self.player = Player(self.glance, self.notice, lambda h: None, hands=self, sleep=self.sleep, clock=lambda: self.t)

    async def sleep(self, s):
        self.t += s
        await asyncio.sleep(0)

    async def glance(self, image, prompt, schema):
        if schema is roblox.CHECK:
            return {"compra": not self.safe, "textos": self.label}
        if not self.steps:
            self.open = False
            return {"accion": "esperar", "x": 1, "y": 1, "compra": False, "veo": ""}
        return self.steps.pop(0)

    async def notice(self, title, text, aloud):
        self.notices.append((title, text))

    def alive(self, hwnd):
        return self.open

    def foreground(self):
        return self.front

    def rest(self):
        pass

    def pressed(self):
        return self.user

    def touched(self):
        for at in sorted(self.touch):
            if self.t >= at:
                return self.touch.pop(at)
        return ""

    def key(self, vk, down):
        (self.keys.add if down else self.keys.discard)(vk)
        self.log.append((round(self.t, 1), vk, down))

    def release(self):
        for vk in list(self.keys):
            self.key(vk, False)

    def click(self, x, y, hold):
        self.clicks.append((x, y, hold))

    def shot(self, hwnd):
        self.n += self.moves
        return Shot(picture(self.n), 100, 50, 1000, 500)

    async def play(self, minutes=15):
        self.player.start(7, "juega", minutes)
        await asyncio.wait_for(self.player.task, 10)
        assert not self.keys
        return self.notices[-1][1]


def step(action, x=500, y=500, **kw):
    return {"accion": action, "x": x, "y": y, "veo": "algo", "compra": False, **kw}


async def test_turns_to_the_target_and_walks():
    w = World([step("avanzar", x=900)])
    assert await w.play() == "Se cerró Roblox."
    assert [vk for _, vk, down in w.log if down] == [RIGHT, W]


async def test_touch_releases_and_resumes_after_quiet():
    w = World([step("avanzar", y=300), step("avanzar", y=300)])
    w.touch = {0.9: "mano"}
    await w.play()
    assert [n[0] for n in w.notices][:3] == ["Estoy jugando", "En pausa", "Sigo jugando"]
    assert w.log[1][0] <= 1.1 and w.log[2][0] >= 4.9


async def test_held_key_keeps_it_paused_until_it_gives_up():
    w = World([step("avanzar")])
    w.touch, w.user = {0.5: "mano"}, {W}
    assert "Tomaste el control" in await w.play()
    assert w.log == []


async def test_other_window_stops_the_keys():
    w = World([step("avanzar")])
    w.front = 9
    assert "Tomaste el control" in await w.play()
    assert w.log == []


async def test_f8_and_time_limit_end_it():
    w = World([step("avanzar")] * 3)
    w.touch = {0.9: "fin"}
    assert "tú tienes" in await w.play()
    assert await World([step("esperar")] * 99).play(minutes=1) == "Se acabó el tiempo de juego."


async def test_never_clicks_a_purchase():
    for w in (World([step("clic")], safe=False), World([step("usar")], safe=False), World([step("cerrar_menu")], safe=False), World([step("clic", compra=True)]), World([step("clic", veo="cuesta 50 Robux")])):
        await w.play()
        assert w.clicks == []
    w = World([step("clic")])
    w.label = "SEGWAY R$ 150"
    await w.play()
    assert w.clicks == []
    w = World([step("clic", x=250, y=500)])
    await w.play()
    assert w.clicks == [(350, 300, 0.08)]


async def test_gives_up_without_the_cloud():
    w = World([None] * 4)
    assert "cupo" in await w.play()


async def test_shakes_loose_when_stuck():
    w = World([step("avanzar")] * 3, moves=False)
    await w.play()
    assert LEFT in [vk for _, vk, down in w.log if down]


async def test_stop_releases_at_once():
    w = World([step("avanzar", y=0)] * 50)
    w.player.start(7, "juega", 15)
    while W not in w.keys:
        await asyncio.sleep(0)
    assert w.player.stop() and not w.keys
    await w.player.task
    assert not w.player.playing and not w.player.stop()


@pytest.mark.parametrize("text,goal", [("juega Roblox", True), ("Sapo, ponte a jugar un obby en Roblox 20 minutos", True), ("abre Roblox", False), ("¿a qué jugamos en Roblox?", False), ("vamos a jugar roblox", False)])
def test_understands_the_order(text, goal):
    assert bool(roblox.wants(text)) is goal


def test_minutes_and_stop_words():
    assert roblox.wants("juega roblox 20 min")["minutes"] == 20
    assert all(map(roblox.stops, ("para", "deja de jugar", "suelta el control", "sapo, ya no juegues")))
    assert not roblox.stops("ve por la moneda")


class Idle:
    playing = False

    def __init__(self):
        self.started = []

    def start(self, *a):
        self.started.append(a)
        self.playing = True

    def stop(self):
        self.playing = False
        return True


async def test_tool_asks_once_and_needs_roblox_open(tmp_path):
    pc = FakePC(tmp_path)
    box, player, asked = Toolbox(pc), Idle(), []
    box.attach_roblox(player, tmp_path)

    async def no(q):
        asked.append(q)
        return False

    async def yes(q):
        asked.append(q)
        return True

    assert not (await box.run("play_roblox", {}, ask=yes)).ok and not asked
    windowed(pc, ("Roblox", "RobloxPlayerBeta.exe"))
    assert not (await box.run("play_roblox", {}, ask=no)).ok and not player.started
    assert (await box.run("play_roblox", {"goal": "obby", "minutes": 500}, game=True, ask=yes)).ok
    assert player.started == [(1, "obby", 60)]
    player.playing = False
    await box.run("play_roblox", {}, ask=no)
    assert len(asked) == 2 and len(player.started) == 2


async def test_voice_order_starts_and_stops(make_brain, tmp_path):
    pc = windowed(FakePC(tmp_path), ("Roblox", "RobloxPlayerBeta.exe"))
    (tmp_path / "roblox.json").write_text("{}", "utf-8")
    box, player = Toolbox(pc), Idle()
    box.attach_roblox(player, tmp_path)
    brain = make_brain(FakeLLM(), tools=box)
    await brain.on_chat("juega Roblox")
    assert player.playing
    await brain.on_chat("para")
    assert not player.playing
