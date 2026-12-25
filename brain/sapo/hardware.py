import logging
import shutil
import subprocess
from dataclasses import dataclass

from .config import Settings

log = logging.getLogger("sapo.hardware")

CARDS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


@dataclass(frozen=True)
class Profile:
    name: str
    model: str
    num_gpu: int | None
    game_model: str
    game_num_gpu: int | None
    unload_on_game: bool


def registry_mb() -> int:
    try:
        import winreg

        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CARDS)
    except (ImportError, OSError):
        return 0
    best = 0
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                with winreg.OpenKey(root, winreg.EnumKey(root, i)) as card:
                    if winreg.QueryValueEx(card, "ProviderName")[0] == "NVIDIA":
                        best = max(best, int(winreg.QueryValueEx(card, "HardwareInformation.qwMemorySize")[0]) >> 20)
            except (OSError, TypeError, ValueError):
                continue
    return best


def vram_mb() -> int:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0
    try:
        out = subprocess.run(
            [exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("nvidia-smi no contesta, leo la memoria de video del registro: %r", e)
        return registry_mb()
    values = [int(line.strip()) for line in out.splitlines() if line.strip().isdigit()]
    return max(values, default=0) or registry_mb()


def pick_profile(settings: Settings, vram: int | None = None) -> Profile:
    mb = vram_mb() if vram is None else vram
    if mb >= settings.min_vram_mb:
        return Profile("gpu", settings.big_model, None, settings.small_model, 0, True)
    return Profile("cpu", settings.small_model, 0, settings.small_model, 0, False)
