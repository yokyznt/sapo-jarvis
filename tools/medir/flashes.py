import argparse
import base64
import ctypes
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import monitor_principal, pantalla_completa

NW = 0x08000000
W, H = 480, 270


def analizar(ruta):
    p = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", ruta, "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NW)
    tam = W * H * 3
    total = blancos = 0
    while True:
        buf = p.stdout.read(tam)
        if len(buf) < tam:
            break
        a = np.frombuffer(buf, np.uint8).reshape(-1, 3)
        total += 1
        if (a >= 247).all(axis=1).mean() > 0.6:
            blancos += 1
    p.wait()
    return {"frames_blancos": blancos, "frames": total, "video": ruta}


def dry_run():
    ruta = os.path.join(tempfile.gettempdir(), "sapo_flashes_prueba.mp4")
    en = "+".join("eq(n\\,%d)" % n for n in (10, 25, 40, 55, 70))
    filtro = "drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='" + en + "'"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=640x360:r=30:d=3",
         "-vf", filtro, "-pix_fmt", "yuv420p", "-crf", "10", ruta],
        check=True, creationflags=NW)
    return analizar(ruta)


def obs_cfg():
    ruta = os.path.join(os.environ["APPDATA"], "obs-studio", "plugin_config", "obs-websocket", "config.json")
    with open(ruta, encoding="utf-8") as f:
        c = json.load(f)
    return c.get("server_password", ""), c.get("auth_required", False)


class Obs:
    def __init__(self, url="ws://127.0.0.1:4455"):
        from websockets.sync.client import connect
        self.ws = connect(url, open_timeout=5)
        hello = json.loads(self.ws.recv())["d"]
        ident = {"rpcVersion": 1}
        pw, req = obs_cfg()
        if "authentication" in hello:
            a = hello["authentication"]
            sec = base64.b64encode(hashlib.sha256((pw + a["salt"]).encode()).digest()).decode()
            ident["authentication"] = base64.b64encode(hashlib.sha256((sec + a["challenge"]).encode()).digest()).decode()
        self.ws.send(json.dumps({"op": 1, "d": ident}))
        r = json.loads(self.ws.recv())
        if r.get("op") != 2:
            raise RuntimeError("identificacion obs fallida")

    def pedir(self, tipo, datos=None):
        rid = str(uuid.uuid4())
        self.ws.send(json.dumps({"op": 6, "d": {"requestType": tipo, "requestId": rid, "requestData": datos or {}}}))
        while True:
            m = json.loads(self.ws.recv(timeout=30))
            if m.get("op") == 7 and m["d"].get("requestId") == rid:
                return m["d"]


def alt_tab(n):
    k = ctypes.windll.user32.keybd_event
    for _ in range(n):
        k(0x12, 0, 0, 0)
        k(0x09, 0, 0, 0)
        k(0x09, 0, 2, 0)
        k(0x12, 0, 2, 0)
        time.sleep(0.4)


def real(n):
    if pantalla_completa():
        return {"error": "juego"}
    obs = Obs()
    antes = obs.pedir("GetCurrentProgramScene")["responseData"]["currentProgramSceneName"]
    escena = preparar(obs)
    try:
        return grabar(obs, n)
    finally:
        obs.pedir("SetCurrentProgramScene", {"sceneName": antes})
        obs.pedir("RemoveScene", {"sceneName": escena})


ESCENA = "sapo-medir"


def preparar(obs):
    obs.pedir("RemoveScene", {"sceneName": ESCENA})
    obs.pedir("CreateScene", {"sceneName": ESCENA})
    obs.pedir("CreateInput", {"sceneName": ESCENA, "inputName": ESCENA + "-monitor", "inputKind": "monitor_capture", "inputSettings": {"method": 0}, "sceneItemEnabled": True})
    items = obs.pedir("GetInputPropertiesListPropertyItems", {"inputName": ESCENA + "-monitor", "propertyName": "monitor_id"}).get("responseData", {}).get("propertyItems", [])
    l, t, r, b = monitor_principal()
    marca = f"{r - l}x{b - t} @ {l},{t}"
    elegido = next((i for i in items if marca in i.get("itemName", "")), None) or next((i for i in items if "rimar" in i.get("itemName", "") or "rincipal" in i.get("itemName", "")), None)
    if elegido:
        obs.pedir("SetInputSettings", {"inputName": ESCENA + "-monitor", "inputSettings": {"monitor_id": elegido["itemValue"]}})
    obs.pedir("SetCurrentProgramScene", {"sceneName": ESCENA})
    return ESCENA


def grabar(obs, n):
    r = obs.pedir("StartRecord")
    if not r.get("requestStatus", {}).get("result"):
        return {"error": "StartRecord", "detalle": r.get("requestStatus")}
    time.sleep(1.5)
    try:
        if pantalla_completa():
            return {"error": "juego"}
        alt_tab(n)
    finally:
        time.sleep(0.5)
        s = obs.pedir("StopRecord")
    ruta = s.get("responseData", {}).get("outputPath")
    if not ruta:
        return {"error": "StopRecord", "detalle": s.get("requestStatus")}
    time.sleep(1.5)
    return analizar(ruta)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--video")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.dry_run:
        out = dry_run()
    elif a.video:
        out = analizar(a.video)
    else:
        out = real(a.n)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
