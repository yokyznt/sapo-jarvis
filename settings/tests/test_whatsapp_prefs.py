import base64
import json
import time

import pytest

from sapo_prefs import secrets, store, whatsapp


def test_state_and_orders(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    assert whatsapp.state() == {"status": "off", "error": "", "linked": False, "qr": ""}
    whatsapp.order("link")
    assert store.read_json(whatsapp.folder() / "orden.json")["op"] == "link"
    with pytest.raises(ValueError):
        whatsapp.order("borra todo")
    qr = base64.b64encode(secrets.protect(b"<svg/>")).decode("ascii")
    path = whatsapp.folder() / "estado.json"
    path.write_text(json.dumps({"status": "qr", "qr": qr, "at": time.time()}), "utf-8")
    assert whatsapp.state()["qr"].startswith("data:image/svg+xml;base64,")
    path.write_text(json.dumps({"status": "qr", "qr": qr, "at": 1}), "utf-8")
    assert whatsapp.state()["status"] == "off" and whatsapp.state()["qr"] == ""
