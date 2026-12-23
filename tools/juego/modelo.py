import math
from pathlib import Path

import numpy as np
import torch
from torch import nn

SPAN = 10
CURVE = 400.0 / math.sinh(SPAN * 0.45)
CENTERS = np.array([math.copysign(CURVE * math.sinh(abs(i) * 0.45), i) if i else 0.0 for i in range(-SPAN, SPAN + 1)], np.float32)
EDGES = (CENTERS[1:] + CENTERS[:-1]) / 2


def bins(pixels: np.ndarray) -> np.ndarray:
    return np.digitize(pixels, EDGES)


class Block(nn.Module):
    def __init__(self, a: int, b: int):
        super().__init__()
        self.down = nn.Conv2d(a, b, 3, 2, 1)
        self.one, self.two = nn.Conv2d(b, b, 3, 1, 1), nn.Conv2d(b, b, 3, 1, 1)
        self.norm = nn.GroupNorm(8, b)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.down(x)
        return x + self.two(torch.relu(self.one(torch.relu(self.norm(x)))))


class Net(nn.Module):
    def __init__(self, keys: int, size: int = 512):
        super().__init__()
        self.eyes = nn.Sequential(nn.Conv2d(3, 48, 8, 4, 2), nn.ReLU(), *(Block(a, b) for a, b in ((48, 96), (96, 128), (128, 128))), nn.ReLU(), nn.Flatten())
        self.join = nn.Sequential(nn.Dropout(0.3), nn.Linear(128 * 5 * 8, size), nn.LayerNorm(size), nn.ReLU(), nn.Dropout(0.3))
        self.memory = nn.GRU(size, size, batch_first=True)
        self.keys = nn.Linear(size, keys)
        self.mouse = nn.Linear(size, 2 * len(CENTERS))

    def forward(self, x: torch.Tensor, h: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        b, t = x.shape[:2]
        z = self.join(self.eyes(x.flatten(0, 1) / 127.5 - 1)).view(b, t, -1)
        z, h = self.memory(z, h)
        return self.keys(z), self.mouse(z).view(b, t, 2, len(CENTERS)), h


def export(net: Net, path: Path) -> None:
    net = net.float().cpu().eval()
    args = torch.zeros(1, 1, 3, 144, 256), torch.zeros(1, 1, net.memory.hidden_size)
    torch.onnx.export(net, args, str(path), input_names=["x", "h"], output_names=["keys", "mouse", "h2"], dynamo=False, opset_version=17)
