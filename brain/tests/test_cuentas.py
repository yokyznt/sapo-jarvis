import json
import time

import pytest

from sapo import ia_usage


@pytest.fixture
def casa(tmp_path, monkeypatch):
    monkeypatch.setattr(ia_usage, "home_dir", lambda: tmp_path)
    return tmp_path


def perfil(casa, ident, name, token, until):
    folder = casa / "cuentas" / ident
    folder.mkdir(parents=True)
    sign(folder, token, until)
    return {"id": ident, "name": name}


def sign(folder, token, until):
    (folder / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": token, "expiresAt": until * 1000}}), "utf-8")


def test_profiles_and_renewal(casa):
    now = time.time()
    items = [perfil(casa, "0123456789", "Escuela", "vigente", now + 3600), perfil(casa, "abcdef0123", "Trabajo", "vieja", now - 5), {"id": "../fuera", "name": "mala"}]
    (casa / "cuentas.json").write_text(json.dumps({"claude": items}), "utf-8")
    seen = []

    def renew(folder):
        seen.append(folder.name)
        sign(folder, "nueva", now + 3600)
    out = ia_usage.profile_accounts(renew)
    assert [(a["name"], a["token"]) for a in out] == [("Escuela", "vigente"), ("Trabajo", "nueva")]
    assert seen == ["abcdef0123"]


def test_no_profiles(casa):
    assert ia_usage.profile_accounts() == [] and ia_usage.profiles_stamp() == 0
    (casa / "cuentas.json").write_text("[]", "utf-8")
    assert ia_usage.profile_accounts() == []
