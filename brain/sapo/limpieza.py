import logging
import shutil
from pathlib import Path

from .config import home_dir

log = logging.getLogger("sapo.limpieza")


def trash(path: Path) -> None:
    from send2trash import send2trash

    send2trash(str(path))


def clean_old(home: Path | None = None, discard=trash) -> None:
    home = home or home_dir()
    heard = home / "recuerdos"
    if heard.is_dir():
        try:
            discard(heard)
        except Exception as e:
            log.warning("no pude mandar los recuerdos viejos a la papelera: %s", type(e).__name__)
    shutil.rmtree(home / "cache" / "tts", ignore_errors=True)
    try:
        (home / "notch" / "lugar.json").unlink(missing_ok=True)
    except OSError as e:
        log.warning("no pude borrar la ubicación vieja: %s", type(e).__name__)
