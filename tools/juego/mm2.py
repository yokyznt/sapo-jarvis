import json
import math
import os
import random
import sys
import threading
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from comun import BITS, FPS, HOME, TALL, WIDE, Screen, place
from grabar import Take

W, A, S, D, SPACE, LEFT, RIGHT, F8 = 0x57, 0x41, 0x53, 0x44, 0x20, 0x25, 0x27, 0x77
GAME = "142823291"
VIEW = (1280, 720)
FOCAL = 360 / math.tan(math.radians(35))
TURN = 120.0
DT = 1 / FPS
HUD = ((1090, 0, 1280, 325), (0, 260, 90, 500), (1225, 640, 1280, 720), (0, 0, 175, 45), (0, 680, 110, 720))
ROLES = {"inocente": (38, 85), "sheriff": (95, 130), "asesino": (0, 9)}


def coins(view: np.ndarray) -> list[tuple[float, float, float]]:
    small = cv2.resize(view, (640, 360), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    ring = cv2.inRange(hsv, (90, 70, 95), (106, 190, 255))
    pale = cv2.inRange(hsv, (40, 0, 170), (106, 90, 255))
    for x0, y0, x1, y1 in HUD:
        ring[y0 // 2 : y1 // 2, x0 // 2 : x1 // 2] = 0
    both = cv2.morphologyEx(ring, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, _, stats, mids = cv2.connectedComponentsWithStats(both)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if not 6 <= h <= 90 or not 0.3 <= w / h <= 1.3 or area < 0.3 * w * h:
            continue
        core = pale[y + h // 4 : y + h - h // 4, x + w // 4 : x + w - w // 4]
        if core.size and core.mean() / 255 > 0.18 and cv2.countNonZero(ring[y : y + h, x : x + w]) > 0.2 * w * h:
            out.append((float(mids[i][0]) * 2, float(mids[i][1]) * 2, float(h) * 2))
    return sorted(out, key=lambda c: -c[2])


def bag(view: np.ndarray) -> bool:
    part = cv2.cvtColor(view[668:706, 1232:1264], cv2.COLOR_BGR2HSV)
    dark = cv2.inRange(part, (0, 0, 35), (180, 45, 95))
    mark = cv2.inRange(cv2.cvtColor(view[652:679, 1220:1248], cv2.COLOR_BGR2HSV), (90, 70, 95), (112, 255, 255))
    return bool(dark.mean() / 255 > 0.4 and mark.mean() / 255 > 0.2)


def role(view: np.ndarray) -> str:
    box = view[352:388, 540:740]
    if np.median(box) > 40:
        return ""
    hsv = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)
    count = {name: int(cv2.countNonZero(cv2.inRange(hsv, (lo, 200, 150), (hi, 255, 255)))) for name, (lo, hi) in ROLES.items()}
    best = max(count, key=lambda k: count[k])
    return best if count[best] > 120 else ""


def bearing(x: float, y: float) -> tuple[float, float]:
    side, low = (x - 640) / FOCAL, (y - 360) / FOCAL
    pitch = math.radians(18.4)
    drop = max(0.12, math.sin(pitch) + low * math.cos(pitch))
    reach = 6.0 / drop
    front, across = reach * (math.cos(pitch) - low * math.sin(pitch)) - 12.0, reach * side
    return math.degrees(math.atan2(across, front)), math.hypot(front, across)


def people(boxes: np.ndarray) -> list[tuple[float, float, float]]:
    out = []
    for x0, y0, x1, y1 in boxes:
        w, h, x, y = x1 - x0, y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2
        me = abs(x - 640) < 120 and y1 > 430 and h > 100
        if not me and h > 28 and 0.25 < w / h < 1.15 and h < 640:
            out.append((float(x), float(y), float(h)))
    return sorted(out, key=lambda q: -q[2])


class Hands:
    def __init__(self) -> None:
        import ctypes

        self.user = ctypes.WinDLL("user32", use_last_error=True)
        self.user.GetAsyncKeyState.restype = ctypes.c_short
        self.down: set[int] = set()
        self.screen = Screen()

    def put(self, want: set[int]) -> None:
        for vk in self.down - want:
            self.send(vk, False)
        for vk in want - self.down:
            self.send(vk, True)

    def tap(self, vk: int) -> None:
        self.send(vk, True)
        time.sleep(0.03)
        self.send(vk, False)

    def stab(self, hwnd: int) -> None:
        import ctypes.wintypes as wt
        from ctypes import byref

        x, y, w, h = self.screen.client(hwnd)
        was = wt.POINT()
        self.user.GetCursorPos(byref(was))
        inside = x <= was.x < x + w and y <= was.y < y + h
        if not inside:
            self.user.SetCursorPos(x + w // 2, y + h // 2)
        self.user.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.03)
        self.user.mouse_event(4, 0, 0, 0, 0)
        if not inside:
            self.user.SetCursorPos(was.x, was.y)

    def send(self, vk: int, down: bool) -> None:
        self.user.keybd_event(vk, self.user.MapVirtualKeyW(vk, 0), (0 if down else 2) | (1 if vk in (LEFT, RIGHT) else 0), 0)
        if down:
            self.down.add(vk)
        else:
            self.down.discard(vk)

    def stop(self) -> bool:
        return self.user.GetAsyncKeyState(F8) < 0


class Eyes:
    def __init__(self, screen: Screen, hwnd: int):
        from windows_capture import WindowsCapture

        self.screen, self.hwnd = screen, hwnd
        self.crop = screen.crop(hwnd)
        self.view: np.ndarray | None = None
        self.closed = threading.Event()
        cap = WindowsCapture(cursor_capture=False, draw_border=False, minimum_update_interval=1000 // FPS, window_hwnd=hwnd)

        @cap.event
        def on_frame_arrived(frame: Any, control: Any) -> None:
            x, y, w, h = self.crop
            self.view = cv2.resize(frame.frame_buffer[y : y + h, x : x + w, :3], VIEW, interpolation=cv2.INTER_AREA)

        @cap.event
        def on_closed() -> None:
            self.closed.set()

        self.control = cap.start_free_threaded()


class Folk:
    MODEL = "IDEA-Research/grounding-dino-tiny"

    def __init__(self, eyes: Eyes, keep: Path):
        self.eyes, self.keep = eyes, keep
        self.wanted, self.ready, self.done = threading.Event(), threading.Event(), threading.Event()
        self.seen: list[tuple[float, float, float]] = []
        self.at = -9.0
        keep.mkdir(parents=True, exist_ok=True)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self) -> None:
        os.environ["HF_HOME"] = "D:/Dev/hf"
        import torch
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        proc = AutoProcessor.from_pretrained(self.MODEL)
        net = AutoModelForZeroShotObjectDetection.from_pretrained(self.MODEL).cuda().eval()
        self.ready.set()
        while not self.done.is_set():
            if not self.wanted.wait(0.2) or self.eyes.view is None:
                continue
            at, view = time.monotonic(), self.eyes.view
            clean = view.copy()
            for x0, y0, x1, y1 in HUD:
                clean[y0:y1, x0:x1] = 90
            x = proc(images=clean[:, :, ::-1].copy(), text="a roblox character.", return_tensors="pt").to("cuda")
            with torch.inference_mode(), torch.autocast("cuda", torch.float16):
                y = net(**x)
            got = proc.post_process_grounded_object_detection(y, x.input_ids, threshold=0.35, text_threshold=0.25, target_sizes=[clean.shape[:2]])[0]
            boxes = got["boxes"].float().cpu().numpy()
            self.seen, self.at = people(boxes), at
            name = self.keep / f"{time.time():.2f}"
            cv2.imwrite(f"{name}.jpg", clean, [cv2.IMWRITE_JPEG_QUALITY, 88])
            np.savetxt(f"{name}.txt", np.column_stack([boxes, got["scores"].float().cpu().numpy()]), fmt="%.2f")


class Mind:
    def __init__(self, dice: random.Random):
        self.dice = dice
        self.last: np.ndarray | None = None
        self.still = 0.0
        self.spin = 0.0
        self.side = 1
        self.hop = 0.0
        self.goal: tuple[float, float, float] | None = None
        self.seen = -9.0
        self.next = 0.0
        self.chase = 0.0
        self.skip = 0.0
        self.prey = -9.0
        self.known = -9.0
        self.near = False

    def hunt(self, folk: Folk, now: float) -> None:
        if folk.at == self.known:
            return
        self.known = folk.at
        self.near = False
        if not folk.seen or now < self.skip:
            return
        x, _, h = folk.seen[0]
        self.prey = now
        self.near = h > 85
        angle = math.degrees(math.atan2(x - 640, FOCAL))
        self.spin = max(-70.0, min(70.0, angle * (1.35 if h > 85 else 1.0))) if abs(angle) > 4 else 0.0

    def moved(self, view: np.ndarray) -> float:
        g = cv2.cvtColor(cv2.resize(view[60:620, 180:1080], (90, 56), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32)
        diff = 99.0 if self.last is None else float(np.abs(g - self.last)[:, [*range(34), *range(58, 90)]].mean())
        self.last = g
        return diff

    def act(self, view: np.ndarray, now: float) -> set[int]:
        diff = self.moved(view)
        keys = {W}
        if self.spin:
            step = min(abs(self.spin), TURN * DT)
            keys.add(RIGHT if self.spin > 0 else LEFT)
            self.spin -= math.copysign(step, self.spin)
            self.spin = 0.0 if abs(self.spin) < 4 else self.spin
            self.still = 0.0
            if abs(self.spin) > 50:
                keys.discard(W)
        else:
            self.still = self.still + DT if diff < 1.6 else max(0.0, self.still - DT)
        if self.still > 0.45:
            self.still = 0.0
            self.hop = now + 0.5
            if self.dice.random() < 0.25:
                self.side = -self.side
            self.spin = self.side * self.dice.uniform(50, 120)
            self.skip = now + 1.5
            self.goal = None
        if now - self.prey < 1.2:
            if now < self.hop:
                keys.add(SPACE)
            return keys
        found = coins(view) if now > self.skip else []
        if found:
            pick = min(found, key=lambda c: (abs(c[0] - self.goal[0]) + abs(c[1] - self.goal[1])) if self.goal else -c[2] + abs(c[0] - 640) * 0.05)
            if self.goal is None:
                self.chase = now
            self.goal, self.seen = pick, now
            if now - self.chase > 7:
                self.skip, self.goal, self.spin = now + 3, None, self.side * 100.0
                return keys
            angle, _ = bearing(pick[0], pick[1])
            self.spin = max(-60.0, min(60.0, angle)) if abs(angle) > 7 else 0.0
        elif now - self.seen > 0.7:
            self.goal = None
            if now > self.next and not self.spin:
                self.next = now + self.dice.uniform(1.8, 4.0)
                self.spin = self.dice.uniform(-45, 45)
                if self.dice.random() < 0.3:
                    self.hop = now + 0.3
        if now < self.hop:
            keys.add(SPACE)
        return keys


def main() -> int:
    minutes = float(sys.argv[1])
    out = Path("D:/Dev/tmp/mm2bot")
    out.mkdir(parents=True, exist_ok=True)
    hands = Hands()
    hwnd = hands.screen.roblox()
    if not hwnd or place() != GAME:
        print("no está abierto Murder Mystery 2", flush=True)
        return 1
    eyes = Eyes(hands.screen, hwnd)
    while eyes.view is None:
        time.sleep(0.05)
    mind, take, part = Mind(random.Random()), None, ""
    folk = Folk(eyes, HOME / "jugadores")
    folk.ready.wait(90)
    armed = struck = 0.0
    stabs = 0
    begin = tick = time.monotonic()
    inside = outside = 0
    started = saved = 0.0
    why = "tiempo"
    try:
        while time.monotonic() - begin < minutes * 60 or take:
            tick = max(tick + DT, time.monotonic() - 0.2)
            time.sleep(max(0.0, tick - time.monotonic()))
            now, view = time.monotonic(), eyes.view
            if hands.stop() or eyes.closed.is_set():
                why = "cerrado" if eyes.closed.is_set() else "f8"
                break
            ready = hands.screen.front() == hwnd
            if found := role(view):
                part = found
            inside, outside = (inside + 1, 0) if bag(view) else (0, outside + 1)
            if take is None and inside > 8:
                take, started = Take(HOME, GAME + "-bot"), now
                mind, armed, stabs = Mind(random.Random()), 0.0, 0
                folk.wanted.set()
                print(time.strftime("%H:%M:%S"), "ronda", part or "?", flush=True)
            if take and outside > 20:
                hands.put(set())
                folk.wanted.clear()
                take.close()
                cv2.imwrite(str(out / f"{time.strftime('%H%M%S')}_fin.jpg"), view)
                (take.folder / "ronda.json").write_text(json.dumps({"rol": part, "segundos": round(now - started, 1), "golpes": stabs}), encoding="utf-8")
                print(time.strftime("%H:%M:%S"), "fin", part or "?", round(now - started, 1), "s", stabs, "golpes", take.folder.name, flush=True)
                take, part = None, ""
            if take is None or not ready:
                hands.put(set())
                continue
            if part == "asesino":
                mind.hunt(folk, now)
                if now - started > 3 and not armed:
                    hands.tap(0x31)
                    armed = now
            keys = mind.act(view, now)
            hit = bool(armed) and mind.near and now - struck > 0.7
            if hit:
                hands.stab(hwnd)
                struck, stabs = now, stabs + 1
            hands.put(keys)
            mask = BITS.get(1, 0) if hit else 0
            for vk in keys:
                mask |= BITS[vk]
            _, jpg = cv2.imencode(".jpg", cv2.resize(view, (WIDE, TALL), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 85])
            take.add(now, jpg.tobytes(), (mask, 0, 0, 0, 0.5, 0.5))
            if now - saved > 1.0:
                saved = now
                shown = view.copy()
                for x, y, h in coins(view):
                    cv2.circle(shown, (int(x), int(y)), int(h / 2) + 4, (0, 0, 255), 3)
                for x, y, h in folk.seen:
                    cv2.rectangle(shown, (int(x - h / 3), int(y - h / 2)), (int(x + h / 3), int(y + h / 2)), (255, 0, 255), 4)
                cv2.imwrite(str(out / f"{time.strftime('%H%M%S')}.jpg"), cv2.resize(shown, (640, 360)), [cv2.IMWRITE_JPEG_QUALITY, 75])
    finally:
        hands.put(set())
        folk.done.set()
        if take:
            take.close()
        print(time.strftime("%H:%M:%S"), "salí:", why, flush=True)
        eyes.control.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
