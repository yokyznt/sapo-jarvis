import ctypes
import hashlib
import logging
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from ctypes import wintypes
from pathlib import Path
from typing import Any

from .ambient import fold

log = logging.getLogger("sapo.mezclador")

MAX_APPS = 24
SETTLE_S = 1.6
HOLD_S = 8.0
FRESH_S = 10.0
PEAK = 0.0005
USUAL = {"normal", "la normal", "predeterminada", "la predeterminada", "por defecto", "de windows", "la de windows", "la de siempre", "default", "automatica"}
SILENT = {"audiodg", "svchost"}
CARRIERS = {"msedgewebview2", "python", "pythonw"}
NICE = {"msedge": "Edge", "msedgewebview2": "WebView", "chrome": "Chrome", "firefox": "Firefox", "vlc": "VLC", "obs64": "OBS", "steamwebhelper": "Steam"}
KINDS = {
    "audifonos": ("audifono", "headphone", "headset", "auricular", "earbud", "buds", "cascos"),
    "bocinas": ("bocina", "speaker", "altavo", "parlante"),
    "tele": ("tele", "tv", "hdmi", "display", "monitor"),
}
SAME = {"audifono": "audifonos", "auriculares": "audifonos", "cascos": "audifonos", "headset": "audifonos", "bocina": "bocinas", "altavoces": "bocinas", "parlantes": "bocinas", "television": "tele", "monitor": "tele", "pantalla": "tele"}
POLICY = "Windows.Media.Internal.AudioPolicyConfig"
POLICY_IIDS = ("ab3d4648-e242-459f-b02f-541c70306324", "2a59116d-6c4f-45e0-a74f-707e3fef9258")
RENDER = "{e6327cad-dcec-4949-ae8a-991e976a79d2}"
FRIENDLY = "{A45C254E-DF1C-4EFD-8020-67D146A850E0} 14"


class MixerError(Exception):
    pass


def short(device: str) -> str:
    return hashlib.sha1(device.encode()).hexdigest()[:12]


def stem(process: str) -> str:
    base = re.sub(r"\.exe$", "", process.strip().lower())[:32]
    return "sapo" if base.startswith(("godot", "sapo-")) else base


def nice(process: str) -> str:
    base = re.sub(r"\.exe$", "", process.strip(), flags=re.I)
    if stem(process) == "sapo":
        return "Sapo"
    return NICE.get(base.lower()) or base[:1].upper() + base[1:]


def ask_windows() -> str:
    exe = Path(sys.base_prefix) / "pythonw.exe"
    try:
        done = subprocess.run([str(exe), "-I", "-S", str(Path(__file__).with_name("salida_real.py"))], capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        log.debug("sin salida de Windows: %r", e)
        return ""
    return done.stdout.strip()


def holder(proc: Any) -> str:
    name = proc.name()
    kind = stem(name)
    if kind not in CARRIERS:
        return name
    up = next((n for n in (p.name() for p in proc.parents()) if stem(n) != kind), "")
    return up if up and (kind == "msedgewebview2" or stem(up) == "sapo") else name


def labels(names: list[str]) -> list[str]:
    brief = [re.sub(r"\s*\(.*\)\s*$", "", n).strip() or n for n in names]
    return [n if brief.count(b) > 1 else b for n, b in zip(names, brief, strict=True)]


def usual(words: str) -> bool:
    return re.sub(r"^(la )?salida ", "", fold(words).strip()) in USUAL


def pick(words: str, items: list[dict]) -> dict:
    want = fold(words).strip()
    names = [(i, fold(i["name"])) for i in items]
    for test in (lambda n: n == want, lambda n: n.startswith(want), lambda n: want in n, lambda n: n in want):
        hit = next((i for i, n in names if want and n and test(n)), None)
        if hit:
            return hit
    kind = KINDS.get(SAME.get(want, want), ())
    hit = next((i for i, n in names if any(k in n for k in kind)), None)
    if hit:
        return hit
    have = ", ".join(i["name"] for i in items[:6]) or "nada"
    raise MixerError(f"no veo «{words}». Ahora hay: {have}")


class Policy:
    def __init__(self) -> None:
        self.co = ctypes.WinDLL("combase")
        self.co.WindowsCreateString.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
        self.co.WindowsDeleteString.argtypes = [ctypes.c_void_p]
        self.co.WindowsGetStringRawBuffer.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.co.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
        self.co.RoGetActivationFactory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        self.co.RoGetActivationFactory.restype = ctypes.c_long
        name = self.text(POLICY)
        self.it = ctypes.c_void_p()
        try:
            for iid in POLICY_IIDS:
                raw = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(iid).bytes_le)
                if self.co.RoGetActivationFactory(name, raw, ctypes.byref(self.it)) == 0 and self.it:
                    break
        finally:
            self.co.WindowsDeleteString(name)
        if not self.it:
            raise MixerError("esta versión de Windows no deja cambiar la salida por app")
        table = ctypes.cast(ctypes.cast(self.it, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        self.release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])
        self.setter = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)(table[25])
        self.getter = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))(table[26])

    def text(self, s: str) -> ctypes.c_void_p:
        out = ctypes.c_void_p()
        self.co.WindowsCreateString(s, len(s), ctypes.byref(out))
        return out

    def set(self, pid: int, device: str) -> bool:
        path = self.text(f"\\\\?\\SWD#MMDEVAPI#{device}#{RENDER}") if device else ctypes.c_void_p()
        try:
            return all(self.setter(self.it, pid, 0, role, path) == 0 for role in (0, 1))
        finally:
            if path:
                self.co.WindowsDeleteString(path)

    def get(self, pid: int) -> str:
        out = ctypes.c_void_p()
        if self.getter(self.it, pid, 0, 1, ctypes.byref(out)) != 0 or not out:
            return ""
        try:
            m = re.search(r"#(\{[^#]+)#", self.co.WindowsGetStringRawBuffer(out, None) or "")
            return m.group(1) if m else ""
        finally:
            self.co.WindowsDeleteString(out)

    def close(self) -> None:
        if self.it:
            self.release(self.it)
            self.it = ctypes.c_void_p()


class WinAudio:
    def __init__(self) -> None:
        self.names: dict[str, str] = {}
        self.owners: dict[tuple[int, float], str] = {}
        self.known = ""
        self.asked = 0.0

    def start(self) -> None:
        import comtypes

        comtypes.CoInitialize()

    def name(self, dev: Any, key: str) -> str:
        if key not in self.names:
            import warnings

            from pycaw.pycaw import AudioUtilities

            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.names[key] = str(AudioUtilities.CreateDevice(dev).properties.get(FRIENDLY) or "Salida")
        return self.names[key]

    def owner(self, pid: int) -> str:
        import psutil

        proc = psutil.Process(pid)
        key = (pid, proc.create_time())
        if key not in self.owners:
            self.owners[key] = holder(proc)
        return self.owners[key]

    def usual(self, seen: str, live: set[str]) -> str:
        try:
            policy = self.policy()
        except (MixerError, OSError):
            return seen
        try:
            pin = policy.get(os.getpid())
        finally:
            policy.close()
        if pin != seen:
            return seen
        now = time.monotonic()
        if self.known not in live or now - self.asked > FRESH_S:
            self.asked = now
            told = ask_windows()
            self.known = told if told in live else seen
        return self.known

    def devices(self) -> tuple[str, list[tuple[str, str, Any]]]:
        from pycaw.pycaw import AudioUtilities

        enum = AudioUtilities.GetDeviceEnumerator()
        found = enum.EnumAudioEndpoints(0, 1)
        out = []
        for i in range(found.GetCount()):
            dev = found.Item(i)
            key = dev.GetId()
            out.append((key, self.name(dev, key), dev))
        return (self.usual(enum.GetDefaultAudioEndpoint(0, 1).GetId(), {k for k, _, _ in out}) if out else ""), out

    def sessions(self, dev: Any) -> list[tuple[int, str, bool, Any]]:
        import comtypes
        import psutil
        from pycaw.pycaw import (
            IAudioMeterInformation,
            IAudioSessionControl2,
            IAudioSessionManager2,
            ISimpleAudioVolume,
        )

        found = dev.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
        out = []
        for i in range(found.GetCount()):
            ctl = found.GetSession(i).QueryInterface(IAudioSessionControl2)
            pid = ctl.GetProcessId()
            state = ctl.GetState()
            if not pid or state == 2:
                continue
            try:
                name = self.owner(pid)
            except psutil.Error:
                continue
            loud = False
            if state == 1:
                try:
                    loud = ctl.QueryInterface(IAudioMeterInformation).GetPeakValue() > PEAK
                except (OSError, comtypes.COMError):
                    loud = True
            out.append((pid, name, loud, ctl.QueryInterface(ISimpleAudioVolume)))
        return out

    def use(self, device: str) -> None:
        from pycaw.constants import ERole
        from pycaw.pycaw import AudioUtilities

        AudioUtilities.SetDefaultDevice(device, [ERole.eConsole, ERole.eMultimedia])
        self.known = ""

    def policy(self) -> Policy:
        return Policy()


class Mixer:
    def __init__(self, audio: Any = None, clock=time.monotonic) -> None:
        self.audio = audio or WinAudio()
        self.lock = threading.Lock()
        self.clock = clock
        self.loud: dict[str, float] = {}

    def scan(self) -> tuple[str, list[tuple[str, str, Any]], dict[str, dict]]:
        self.audio.start()
        default, devices = self.audio.devices()
        apps: dict[str, dict] = {}
        for key, _, dev in devices:
            for pid, process, active, vol in self.audio.sessions(dev):
                sid = stem(process)
                if sid in SILENT:
                    continue
                app = apps.setdefault(sid, {"id": sid, "name": nice(process), "active": False, "vols": [], "pids": set()})
                app["active"] = app["active"] or active
                app["vols"].append((active, key, vol))
                app["pids"].add(pid)
        self.locate(default, {k for k, _, _ in devices}, apps)
        return default, devices, apps

    def locate(self, default: str, live: set[str], apps: dict[str, dict]) -> None:
        policy = None
        try:
            policy = self.audio.policy()
        except (MixerError, OSError) as e:
            log.debug("sin rutas por app: %r", e)
        try:
            for a in apps.values():
                pins = [policy.get(pid) for pid in sorted(a["pids"])] if policy else []
                a["pin"] = next((p for p in pins if p in live), "")
                playing = {key for on, key, _ in a["vols"] if on}
                home = a["pin"] or default
                a["own"] = bool(playing) and home not in playing
                a["at"] = (default if default in playing else min(playing)) if a["own"] else home
        finally:
            if policy:
                policy.close()

    def heard(self, a: dict) -> list[Any]:
        return [v for _, key, v in sorted(a["vols"], key=lambda v: not v[0]) if key == a["at"]] or [v for _, _, v in a["vols"]]

    def read(self) -> dict | None:
        with self.lock:
            default, devices, apps = self.scan()
            now = self.clock()
            self.loud = {sid: t for sid, t in self.loud.items() if now - t < HOLD_S and sid in apps}
            self.loud.update({sid: now for sid, a in apps.items() if a["active"]})
            out = []
            for a in sorted((apps[sid] for sid in self.loud), key=lambda a: a["name"].lower())[:MAX_APPS]:
                vol = self.heard(a)[0]
                out.append({"id": a["id"], "name": a["name"], "active": a["active"], "volume": round(vol.GetMasterVolume() * 100), "muted": bool(vol.GetMute()), "output": short(a["at"]), "pinned": bool(a["pin"]), "own": a["own"]})
            brief = labels([n for _, n, _ in devices])
            return {"apps": out, "outputs": [{"id": short(k), "name": n, "label": b, "default": k == default} for (k, n, _), b in zip(devices, brief, strict=True)]}

    def app(self, apps: dict[str, dict], sid: str) -> dict:
        if sid not in apps:
            raise MixerError("esa app ya no está sonando")
        return apps[sid]

    def set_volume(self, sid: str, percent: int) -> None:
        with self.lock:
            level = max(0, min(100, int(percent)))
            for vol in self.heard(self.app(self.scan()[2], sid)):
                vol.SetMasterVolume(level / 100, None)
                if level and vol.GetMute():
                    vol.SetMute(0, None)

    def set_mute(self, sid: str, on: bool) -> None:
        with self.lock:
            for _, _, vol in self.app(self.scan()[2], sid)["vols"]:
                vol.SetMute(1 if on else 0, None)

    def device(self, devices: list, key: str) -> str:
        hit = next((k for k, _, _ in devices if short(k) == key), None)
        if hit is None:
            raise MixerError("esa salida ya no está conectada")
        return hit

    def route(self, sid: str, output: str) -> None:
        with self.lock:
            _, devices, apps = self.scan()
            device = self.device(devices, output) if output else ""
            app = self.app(apps, sid)
            policy = self.audio.policy()
            try:
                done = [policy.set(pid, device) for pid in app["pids"]]
            finally:
                policy.close()
            if not any(done):
                raise MixerError(f"Windows no me dejó cambiar la salida de {app['name']}")
            until = time.monotonic() + SETTLE_S
            while (now := self.scan()[2].get(sid)) and now["own"]:
                if time.monotonic() > until:
                    raise MixerError(f"{app['name']} no se dejó mover: ciérrala y ábrela, o cámbiala dentro de la app")
                time.sleep(0.15)

    def use(self, output: str) -> None:
        with self.lock:
            self.audio.start()
            self.audio.use(self.device(self.audio.devices()[1], output))


class Mic:
    def endpoint(self) -> Any:
        import comtypes
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        comtypes.CoInitialize()
        try:
            dev = AudioUtilities.GetMicrophone()
            return None if dev is None else dev.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
        except (OSError, comtypes.COMError):
            return None

    def read(self) -> bool | None:
        end = self.endpoint()
        return None if end is None else bool(end.GetMute())

    def mute(self, off: bool) -> bool:
        end = self.endpoint()
        if end is None:
            return False
        end.SetMute(int(off), None)
        return True


def build() -> Mixer | None:
    return Mixer() if sys.platform == "win32" else None
