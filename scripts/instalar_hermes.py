import os
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "hermes" / "sapo-puente" / "plugin.js"


def hermes_home() -> Path | None:
    env = os.environ.get("HERMES_HOME")
    options = [Path(env)] if env else []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        options.append(Path(local) / "hermes")
    options.append(Path.home() / ".hermes")
    for p in options:
        if (p / "config.yaml").is_file():
            return p
    return None


def main() -> int:
    home = hermes_home()
    if home is None:
        print("No encontré Hermes en esta PC.")
        return 1
    dest = home / "desktop-plugins" / "sapo-puente"
    if "--quitar" in sys.argv:
        shutil.rmtree(dest, ignore_errors=True)
        print(f"Quitado de {dest}")
        return 0
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC, dest / "plugin.js")
    print(f"Puente del sapo instalado en {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
