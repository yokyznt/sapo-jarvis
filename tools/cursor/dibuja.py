import json
import sys
import zipfile
from pathlib import Path

GREEN = [0.498, 0.847, 0.416, 1]
DARK = [0.082, 0.067, 0.059, 1]
WHITE = [1, 1, 1, 1]
FRAMES = 1
ACTIONS = ("idle", "observe", "click", "drag", "scroll", "text", "key", "navigate", "app", "transfer", "record", "system")
ARROW = {
    "c": True,
    "i": [[0.0, 0.0], [1.8, -7.86], [0.0, 0.0], [-6.15, 5.21], [0.0, 0.0], [-4.44, 0.51], [0.0, 0.0], [5.55, 5.21]],
    "o": [[-5.89, -4.27], [0.0, 0.0], [0.08, 8.54], [0.0, 0.0], [3.25, -3.07], [0.0, 0.0], [7.95, -1.36], [0.0, 0.0]],
    "v": [[55.0, 30.0], [39.96, 36.23], [40.2, 96.98], [52.07, 102.36], [67.37, 86.65], [78.91, 81.27], [93.52, 79.14], [97.02, 66.58]],
}


def fixed(v):
    return {"a": 0, "k": v}


def group():
    return {"ty": "tr", "a": fixed([0, 0]), "p": fixed([0, 0]), "s": fixed([100, 100]), "r": fixed(0), "o": fixed(100), "sk": fixed(0), "sa": fixed(0)}


def fill(color):
    return {"ty": "fl", "c": fixed(color), "o": fixed(100), "r": 1}


def stroke(color, width):
    return {"ty": "st", "c": fixed(color), "o": fixed(100), "w": fixed(width), "lc": 2, "lj": 2, "ml": 4}


def layer(name, shapes, at=(64, 64)):
    return {
        "ty": 4, "nm": name, "ddd": 0, "bm": 0, "ao": 0, "sr": 1, "st": 0, "ip": 0, "op": FRAMES,
        "ks": {"a": fixed(list(at)), "p": fixed(list(at)), "s": fixed([100, 100]), "r": fixed(0), "o": fixed(100)},
        "shapes": [*shapes, group()],
    }


def body(width, color=None):
    shapes = [{"ty": "sh", "nm": "Flecha", "ks": fixed(ARROW)}]
    if color:
        shapes.append(fill(color))
    return [*shapes, stroke(WHITE if not color else DARK, width)]


def scene():
    layers = [layer("Cuerpo", body(4, GREEN)), layer("Contorno", body(10))]
    for i, one in enumerate(layers):
        one["ind"] = i + 1
    return {"v": "5.7.0", "nm": "Sapo", "ddd": 0, "fr": 30, "ip": 0, "op": FRAMES, "w": 128, "h": 128, "assets": [], "layers": layers}


def main(out):
    theme = {
        "schema": "cua.cursor-theme/2", "id": "io.github.yokyznt.sapo", "name": "Sapo", "version": "1.0.0", "author": "yokyznt", "license": "MIT",
        "compatibility": {"profile": "cua-driver-actions-v2", "semantics": 2},
        "canvas": {"width": 128, "height": 128, "fps": 30}, "hotspot": {"x": 55, "y": 30},
        "actions": {a: {"animation": f"action_{a}", "still_frame": 0} for a in ACTIONS},
    }
    Path(out).unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps({"version": "2", "generator": "Sapo", "animations": [{"id": f"action_{a}", "name": f"action_{a}"} for a in ACTIONS]}))
        z.writestr("cua/theme.json", json.dumps(theme))
        for a in ACTIONS:
            z.writestr(f"a/action_{a}.json", json.dumps(scene()))


if __name__ == "__main__":
    main(sys.argv[1])
