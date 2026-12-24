import os
import struct
import time

import numpy as np
import pytest
from comun import BITS, KEYS, STEP, TALL, WIDE, Inputs, camera, place, shrink
from grabar import Recorder, Take


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


def tap(i, vk, scan=0, extended=False):
    i.key(vk, scan, extended, True)
    i.key(vk, scan, extended, False)


def test_a_quick_tap_between_frames_is_kept(clock):
    i = Inputs(lambda: True, clock)
    i.key(KEYS["W"], 0, False, True)
    tap(i, KEYS["SPACE"])
    assert i.take()[0] == BITS[KEYS["W"]] | BITS[KEYS["SPACE"]]
    assert i.take()[0] == BITS[KEYS["W"]]


def test_nothing_is_noted_outside_roblox(clock):
    front = [True]
    i = Inputs(lambda: front[0], clock)
    i.key(KEYS["W"], 0, False, True)
    front[0] = False
    tap(i, KEYS["A"])
    i.mouse(0, 1, 0, 50, 5)
    i.take()
    assert i.take() == (0, 0, 0, 0)


@pytest.mark.parametrize("how", ["slash", "shift7", "letters"])
def test_chat_is_never_recorded(clock, how):
    i = Inputs(lambda: True, clock)
    if how == "slash":
        tap(i, 0xBD, 0x35)
    elif how == "shift7":
        i.key(KEYS["SHIFT"], 0, False, True)
        tap(i, KEYS["7"])
    else:
        tap(i, ord("H"))
        tap(i, ord("O"))
    assert i.typing and i.wipe
    tap(i, KEYS["A"])
    assert i.take()[0] == 0
    tap(i, 0x0D)
    tap(i, KEYS["W"])
    assert not i.typing and i.take()[0] == BITS[KEYS["W"]]


def test_running_and_switching_weapons_is_not_chat(clock):
    i = Inputs(lambda: True, clock)
    i.key(KEYS["W"], 0, False, True)
    i.key(KEYS["SHIFT"], 0, False, True)
    clock.t += 1
    tap(i, KEYS["7"])
    tap(i, ord("H"))
    tap(i, ord("M"))
    assert not i.typing and i.take()[0] == BITS[KEYS["W"]] | BITS[KEYS["SHIFT"]] | BITS[KEYS["7"]]


def test_walking_again_ends_the_chat_pause(clock):
    i = Inputs(lambda: True, clock)
    tap(i, 0xBD, 0x35)
    i.key(KEYS["W"], 0, False, True)
    clock.t += 0.2
    assert i.take()[0] == 0 and i.typing
    clock.t += 0.3
    assert i.take()[0] == BITS[KEYS["W"]] and not i.typing


def test_one_odd_letter_is_a_game_key_not_chat(clock):
    i = Inputs(lambda: True, clock)
    tap(i, ord("M"))
    clock.t += 3
    tap(i, ord("M"))
    assert not i.typing


def test_only_real_devices_count(clock):
    i = Inputs(lambda: True, clock)
    for device in (0, 7):
        i.raw(struct.pack("<IIQQHHHhIiiI", 0, 0, device, 0, 0, 0, 0, 0, 0, 12, -3, 0) + b"\0" * 8)
        i.raw(struct.pack("<IIQQHHHHII", 1, 0, device, 0, 0x11, 0, 0, KEYS["W"], 0, 0) + b"\0" * 8)
        assert i.take() == ((BITS[KEYS["W"]], 12, -3, 0) if device else (0, 0, 0, 0))


class Still:
    def crop(self, hwnd):
        return 0, 0, 640, 360

    def cursor(self, hwnd):
        return 0.5, 0.25

    def alive(self, hwnd):
        return True


def test_writing_in_chat_drops_what_was_just_recorded(tmp_path, clock):
    i = Inputs(lambda: True, clock)
    r, take = Recorder(Still(), 1, i, tmp_path), Take(tmp_path, "9")
    r.frame(np.zeros((360, 640, 4), np.uint8))
    for n in range(60):
        r.step(take, n / 15)
        take.flush()
    tap(i, 0xBD, 0x35)
    assert not r.step(take, 4.0)
    kept = take.close()
    steps = np.fromfile(take.folder / "pasos.bin", STEP)
    assert 0 < kept == len(steps) <= 30 and steps["t"].max() < 2.0
    assert (take.folder / "cuadros.bin").stat().st_size == steps["size"].sum()


def test_a_slow_disk_does_not_skip_steps(tmp_path, monkeypatch):
    i = Inputs(lambda: True)
    r = Recorder(Still(), 1, i, tmp_path)
    r.frame(np.zeros((360, 640, 4), np.uint8))
    monkeypatch.setattr(Recorder, "capture", lambda self: type("C", (), {"stop": lambda self: None})())
    write = Take.write

    def slow(self, *a):
        if self.count == 1:
            time.sleep(1.2)
        write(self, *a)

    monkeypatch.setattr(Take, "write", slow)
    r.run(lambda: "9", 4.0)
    steps = np.fromfile(next(tmp_path.glob("partidas/9/*/pasos.bin")), STEP)
    assert np.diff(steps["t"]).max() < 0.5 and len(steps) > 45


def test_only_a_still_cursor_turns_the_camera():
    steps = np.zeros(4, STEP)
    steps["dx"], steps["dy"] = 50, 20
    steps["x"], steps["y"] = [0.5, 0.5, 0.6, 0.6], 0.5
    kept = camera(steps)
    assert list(kept["dx"]) == [50, 50, 0, 50] and list(kept["dy"]) == [20, 20, 0, 20] and steps["dx"].min() == 50


def test_an_empty_take_leaves_nothing(tmp_path):
    take = Take(tmp_path, "9")
    assert take.close() == 0 and not take.folder.exists()


def test_shrink_keeps_the_client_area_and_color():
    frame = np.zeros((1111, 1930, 4), np.uint8)
    frame[31:, 5:, 2] = 200
    small = shrink(frame, (5, 31, 1920, 1080))
    assert small.shape == (TALL, WIDE, 3) and small[..., 0].min() == 200 and small[..., 2].max() == 0


def test_place_reads_the_last_game(tmp_path):
    assert place(tmp_path) == "0"
    (tmp_path / "0.1_Player_x.log").write_text("Joining game 'a' place 11 at 1\nJoining game 'b' place 22 at 1\n")
    assert place(tmp_path) == "22"
    later = tmp_path / "0.2_Player_y.log"
    later.write_text("sin partida")
    os.utime(later, (2e9, 2e9))
    assert place(tmp_path) == "22"
