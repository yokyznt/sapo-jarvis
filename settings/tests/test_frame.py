from sapo_prefs import app, chrome
from sapo_prefs.api import Api


class FakeWindow:
    def __init__(self):
        self.calls = []
        self.native = None

    def minimize(self):
        self.calls.append("minimize")

    def maximize(self):
        self.calls.append("maximize")

    def restore(self):
        self.calls.append("restore")

    def destroy(self):
        self.calls.append("destroy")


def test_api_without_frame_is_harmless():
    api = Api()
    api.win_minimize()
    api.win_close()
    assert api.win_toggle() is False
    assert api.win_grab("move") is False
    assert api.win_maximized() is False


def test_api_drives_window():
    window = FakeWindow()
    frame = chrome.Frame(window)
    api = Api()
    api._bind(frame)
    api.win_minimize()
    assert api.win_toggle() is True
    api.win_close()
    assert window.calls == ["minimize", "maximize", "destroy"]


def test_grab_rejects_unknown_edges():
    frame = chrome.Frame(FakeWindow())
    frame.hwnd = 1
    assert frame.grab("nope") is False


def test_frame_is_not_exposed_to_js():
    api = Api()
    api._bind(chrome.Frame(FakeWindow()))
    public = [n for n in dir(api) if not n.startswith("_")]
    assert "frame" not in public and "bind" not in public
    assert {"win_minimize", "win_toggle", "win_close", "win_grab", "win_maximized"} <= set(public)


def test_ui_has_own_titlebar():
    html = app.page()
    for needle in ('id="titlebar"', 'id="tb-min"', 'id="tb-max"', 'id="tb-close"', "#d71921", 'data-edge="br"', "win_grab", "win_toggle"):
        assert needle in html


def test_window_is_frameless():
    src = (app.Path(app.__file__)).read_text("utf-8")
    assert "frameless=True" in src and "easy_drag=False" in src
