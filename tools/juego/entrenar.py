import argparse
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import torch
from comun import HOME, NAMES, STEP
from modelo import CENTERS, Net, bins, export
from PIL import Image
from torch.nn import functional as F

SEQ = 32
JUMP = 0.25
RARE = 0.002


class Data:
    def __init__(self, folders: list[Path]):
        self.takes: list[tuple[np.ndarray, np.ndarray]] = []
        self.train: list[tuple[int, int]] = []
        self.test: list[tuple[int, int]] = []
        for folder in folders:
            steps = np.fromfile(folder / "pasos.bin", STEP)
            blob = np.fromfile(folder / "cuadros.bin", np.uint8)
            steps = steps[steps["at"] + steps["size"] <= len(blob)]
            cuts = np.flatnonzero(np.diff(steps["t"]) > JUMP) + 1
            n = len(self.takes)
            self.takes.append((steps, blob))
            for part in np.split(np.arange(len(steps)), cuts):
                if len(part) <= SEQ:
                    continue
                last = part[-1] - SEQ
                starts = range(part[0], last + 1)
                keep = int(len(starts) * 0.9)
                self.train += [(n, i) for i in starts[: max(1, keep - SEQ)]]
                self.test += [(n, i) for i in starts[keep::SEQ]]
        held = np.concatenate([s["keys"] for s, _ in self.takes]) if self.takes else np.zeros(0, np.uint64)
        self.minutes = len(held) / 900
        self.names = [k for i, k in enumerate(NAMES) if len(held) and ((held >> np.uint64(i)) & np.uint64(1)).mean() > RARE]
        self.shift = np.array([NAMES.index(k) for k in self.names], np.uint64)
        self.pool = ThreadPoolExecutor(8)

    def image(self, at: tuple[int, int]) -> np.ndarray:
        steps, blob = self.takes[at[0]]
        s = steps[at[1]]
        return np.asarray(Image.open(io.BytesIO(blob[int(s["at"]) : int(s["at"]) + int(s["size"])].tobytes())).convert("RGB"))

    def batch(self, picks: list[tuple[int, int]]) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        images = np.stack(list(self.pool.map(self.image, [(n, i + k) for n, i in picks for k in range(SEQ)])))
        after = np.stack([self.takes[n][0][i + 1 : i + SEQ + 1] for n, i in picks])
        keys = ((after["keys"][..., None] >> self.shift) & np.uint64(1)).astype(np.float32)
        mouse = np.stack([bins(after["dx"]), bins(after["dy"])], -1).astype(np.int64)
        x = torch.from_numpy(images).view(len(picks), SEQ, *images.shape[1:]).permute(0, 1, 4, 2, 3)
        return x, torch.from_numpy(keys), torch.from_numpy(mouse)


def loss_of(net: Net, x: torch.Tensor, keys: torch.Tensor, mouse: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    k, m, _ = net(x, torch.zeros(1, len(x), net.memory.hidden_size, device=x.device))
    return F.binary_cross_entropy_with_logits(k, keys) * keys.shape[-1] + F.cross_entropy(m.flatten(0, 2), mouse.flatten()), k, m


def check(net: Net, data: Data, size: int) -> dict[str, Any]:
    net.eval()
    k_all, y_all, m_all, d_all, loss = [], [], [], [], []
    centers = torch.tensor(CENTERS, device="cuda")
    with torch.no_grad(), torch.autocast("cuda", torch.bfloat16):
        for i in range(0, min(len(data.test), 40 * size), size):
            x, keys, mouse = (v.cuda() for v in data.batch(data.test[i : i + size]))
            one, k, m = loss_of(net, x.float(), keys, mouse)
            loss.append(one.item())
            k_all.append((k > 0).flatten(0, 1).cpu())
            y_all.append((keys > 0.5).flatten(0, 1).cpu())
            m_all.append((m.float().softmax(-1) @ centers).flatten(0, 1).cpu())
            d_all.append(centers[mouse].flatten(0, 1).cpu())
    net.train()
    k, y, m, d = (torch.cat(v) for v in (k_all, y_all, m_all, d_all))
    score = {n: round((2 * (k[:, i] & y[:, i]).sum() / (k[:, i].sum() + y[:, i].sum()).clamp(min=1)).item(), 2) for i, n in enumerate(data.names)}
    sure = [round(float(np.corrcoef(m[:, i], d[:, i])[0, 1]), 2) if d[:, i].std() > 0 and m[:, i].std() > 0 else None for i in (0, 1)]
    return {"error": round(sum(loss) / len(loss), 3), "teclas": score, "mouse": sure}


def train(game: str, minutes: float, home: Path = HOME, size: int = 12) -> dict[str, Any]:
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    data = Data(sorted(p for p in (home / "partidas" / game).iterdir() if (p / "pasos.bin").exists()))
    if len(data.train) < 500 or not data.names or not data.test:
        raise SystemExit(json.dumps({"estado": "faltan partidas", "minutos": round(data.minutes, 1)}))
    net = Net(len(data.names)).cuda()
    opt = torch.optim.AdamW(net.parameters(), 3e-4, weight_decay=0.01)
    print(json.dumps({"estado": "entrenando", "minutos_grabados": round(data.minutes, 1), "teclas": data.names}), flush=True)
    ahead = ThreadPoolExecutor(2)
    pick = lambda: data.batch([data.train[i] for i in rng.integers(len(data.train), size=size)])
    queue = [ahead.submit(pick) for _ in range(3)]
    begin = shown = time.monotonic()
    best, result, n = 9e9, {}, 0
    out = home / "modelos"
    out.mkdir(parents=True, exist_ok=True)
    while (done := (time.monotonic() - begin) / 60 / minutes) < 1:
        x, keys, mouse = (v.cuda(non_blocking=True) for v in queue.pop(0).result())
        queue.append(ahead.submit(pick))
        x = x.float()
        x = (x - 127.5) * (0.8 + 0.4 * torch.rand(len(x), 1, 1, 1, 1, device="cuda")) + 127.5 + 30 * (torch.rand(len(x), 1, 3, 1, 1, device="cuda") - 0.5)
        for g in opt.param_groups:
            g["lr"] = 3e-4 * min(1.0, n / 200) * max(0.05, 1 - done)
        with torch.autocast("cuda", torch.bfloat16):
            loss, _, _ = loss_of(net, x, keys, mouse)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        n += 1
        if time.monotonic() - shown > 60 or n == 100:
            shown = time.monotonic()
            now = check(net, data, size)
            print(json.dumps({"paso": n, "avance": round(done, 2), "aprende": round(loss.item(), 3), **now}), flush=True)
            if now["error"] < best:
                best, result = now["error"], now
                torch.save(net.state_dict(), out / f"{game}.pt")
    if (last := check(net, data, size))["error"] < best:
        result = last
        torch.save(net.state_dict(), out / f"{game}.pt")
    net.load_state_dict(torch.load(out / f"{game}.pt"))
    export(net, out / f"{game}.onnx")
    info = {"juego": game, "teclas": data.names, "minutos_grabados": round(data.minutes, 1), "pasos": n, **{k: v for k, v in result.items() if k != "teclas"}, "aciertos": result.get("teclas")}
    (out / f"{game}.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"estado": "listo", **info, "vram_mb": torch.cuda.max_memory_allocated() // 2**20}), flush=True)
    return info


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("juego")
    a.add_argument("--minutos", type=float, default=30)
    a.add_argument("--carpeta", type=Path, default=HOME)
    o = a.parse_args()
    sys.exit(0 if train(o.juego, o.minutos, o.carpeta) else 1)
