import base64
import json
import os
import platform
from pathlib import Path


def _no_wmi(*_args):
    raise OSError("wmi")


platform._wmi_query = _no_wmi

import webview

from . import store
from .api import Api
from .chrome import Frame

UI = Path(__file__).resolve().parent / "ui"
FONT = UI / "fonts" / "figtree.ttf"


def fonts() -> str:
    try:
        data = base64.b64encode(FONT.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return f"@font-face{{font-family:'Figtree';src:url(data:font/ttf;base64,{data}) format('truetype');font-weight:300 900;font-display:block}}"


def page() -> str:
    html = (UI / "index.html").read_text("utf-8")
    css = fonts() + "\n" + (UI / "style.css").read_text("utf-8")
    js = (UI / "icons.js").read_text("utf-8") + "\n" + (UI / "app.js").read_text("utf-8")
    tab = json.dumps(os.environ.get("SAPO_PREFS_TAB", ""))
    return html.replace("{{CSS}}", css).replace("{{JS}}", f"const START_TAB = {tab};\n" + js)


def main() -> None:
    try:
        store.migrate_file()
    except OSError:
        pass
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Yokis.SapoJarvis.Preferencias")
    except (AttributeError, OSError):
        pass
    api = Api()
    extra = {}
    pos = os.environ.get("SAPO_PREFS_POS")
    if pos:
        try:
            x, y = (int(v) for v in pos.split(","))
            extra = {"x": x, "y": y, "focus": False}
        except ValueError:
            pass
    window = webview.create_window(
        "Preferencias del Sapo",
        html=page(),
        js_api=api,
        width=1000,
        height=720,
        min_size=(820, 560),
        background_color="#111113",
        frameless=True,
        easy_drag=False,
        **extra,
    )
    frame = Frame(window)
    api._frame = frame
    window.events.shown += frame.attach
    webview.start(gui="edgechromium", private_mode=True)


if __name__ == "__main__":
    main()
