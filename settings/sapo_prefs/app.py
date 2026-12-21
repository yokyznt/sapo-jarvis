import base64
import json
import os
import platform
from pathlib import Path


def _no_wmi(*_args):
    raise OSError("wmi")


platform._wmi_query = _no_wmi

import webview

from .api import Api
from .chrome import Frame

UI = Path(__file__).resolve().parent / "ui"
FONTS = (
    ("Doto", "doto.woff2", "100 900"),
    ("Space Grotesk", "space-grotesk.woff2", "300 700"),
    ("Space Mono", "space-mono-400.woff2", "400"),
    ("Space Mono", "space-mono-700.woff2", "700"),
)


def fonts() -> str:
    out = []
    for family, name, weight in FONTS:
        try:
            data = base64.b64encode((UI / "fonts" / name).read_bytes()).decode("ascii")
        except OSError:
            continue
        out.append(f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{data}) format('woff2');font-weight:{weight};font-display:block}}")
    return "\n".join(out)


def page() -> str:
    html = (UI / "index.html").read_text("utf-8")
    css = fonts() + "\n" + (UI / "style.css").read_text("utf-8")
    js = (UI / "app.js").read_text("utf-8")
    tab = json.dumps(os.environ.get("SAPO_PREFS_TAB", ""))
    return html.replace("{{CSS}}", css).replace("{{JS}}", f"const START_TAB = {tab};\n" + js)


def main() -> None:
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
        background_color="#000000",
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
