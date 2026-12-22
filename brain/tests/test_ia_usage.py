import json

import pytest

from sapo import ia_usage
from sapo.vault import KeyStore, protect


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    monkeypatch.delenv("SAPO_IA_ACCOUNTS", raising=False)
    return tmp_path


def user_home(tmp_path, claude=True, codex=True):
    h = tmp_path / "user"
    if claude:
        (h / ".claude").mkdir(parents=True)
        (h / ".claude" / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": "tok-claude"}}))
    if codex:
        (h / ".codex").mkdir(parents=True)
        (h / ".codex" / "auth.json").write_text(json.dumps({"tokens": {"access_token": "tok-codex", "account_id": "acc-1"}}))
    return h


def fake(calls):
    def getter(url, headers):
        calls.append((url, headers))
        if "anthropic" in url:
            return {"five_hour": {"utilization": 37.5, "resets_at": "2026-01-01T05:00:00Z"}, "seven_day": {"utilization": 12, "resets_at": "2026-01-05T00:00:00Z"}}
        return {"rate_limit": {"primary_window": {"used_percent": 20, "reset_at": 1800000000}, "secondary_window": {"used_percent": 55.5, "reset_after_seconds": 3600}}}
    return getter


def test_claude_headers_and_values():
    calls = []
    out = ia_usage.fetch_claude("abc", fake(calls))
    url, headers = calls[0]
    assert url == "https://api.anthropic.com/api/oauth/usage"
    assert headers["Authorization"] == "Bearer abc"
    assert headers["anthropic-beta"] == "oauth-2025-04-20"
    assert out["five_hour"] == 37.5 and out["seven_day"] == 12.0
    assert out["resets_at"] == "2026-01-01T05:00:00Z"


def test_codex_headers_and_values():
    calls = []
    out = ia_usage.fetch_codex("xyz", "acc-1", fake(calls))
    url, headers = calls[0]
    assert url == "https://chatgpt.com/backend-api/wham/usage"
    assert headers["Authorization"] == "Bearer xyz" and headers["ChatGPT-Account-Id"] == "acc-1"
    assert out["five_hour"] == 20.0 and out["seven_day"] == 55.5
    assert out["resets_at"].startswith("2027-")
    assert out["seven_day_resets_at"]


def test_refresh_writes_ia_json_with_local_accounts(home, tmp_path):
    calls = []
    store = KeyStore(name="ia_accounts", path=tmp_path / "none.json")
    ia_usage.refresh(store, fake(calls), user_home(tmp_path))
    data = json.loads((home / "ia.json").read_text("utf-8"))
    assert [a["provider"] for a in data["accounts"]] == ["claude", "codex"]
    assert data["accounts"][0]["five_hour"] == 37.5
    assert {"name", "provider", "five_hour", "seven_day", "resets_at", "updated"} <= set(data["accounts"][0])


def test_failure_leaves_nulls(home, tmp_path):
    def boom(url, headers):
        raise OSError("sin red")
    store = KeyStore(name="ia_accounts", path=tmp_path / "none.json")
    accounts = ia_usage.refresh(store, boom, user_home(tmp_path))
    assert len(accounts) == 2
    assert all(a["five_hour"] is None and a["seven_day"] is None and a["resets_at"] is None for a in accounts)


def test_no_local_accounts(home, tmp_path):
    store = KeyStore(name="ia_accounts", path=tmp_path / "none.json")
    assert ia_usage.refresh(store, fake([]), user_home(tmp_path, False, False)) == []
    assert json.loads((home / "ia.json").read_text("utf-8")) == {"accounts": []}


def test_remote_accounts_from_keystore(home, tmp_path):
    path = tmp_path / "secrets.json"
    items = [{"id": "a1", "provider": "claude", "name": "Laptop", "token": "remote-tok"}, {"provider": "otro", "token": "x"}]
    path.write_text(json.dumps({"ia_accounts": protect(json.dumps(items))}))
    calls = []
    accounts = ia_usage.refresh(KeyStore(name="ia_accounts", path=path), fake(calls), user_home(tmp_path, False, False))
    assert [a["name"] for a in accounts] == ["Laptop"]
    assert calls[0][1]["Authorization"] == "Bearer remote-tok"
    assert "remote-tok" not in (home / "ia.json").read_text("utf-8")


def test_disabled_by_config(home):
    assert ia_usage.enabled()
    (home / "config.json").write_text(json.dumps({"brain": {"ia_usage": False}}))
    assert not ia_usage.enabled()


def test_urlopen_is_used(monkeypatch):
    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"five_hour": {"utilization": 5}}'
    seen = {}
    def fake_open(req, timeout=0):
        seen["h"] = dict(req.header_items())
        return R()
    monkeypatch.setattr(ia_usage.urllib.request, "urlopen", fake_open)
    assert ia_usage.fetch_claude("t")["five_hour"] == 5.0
    assert seen["h"]["Authorization"] == "Bearer t"


def test_crossings_warn_once_and_announce_reset():
    from datetime import datetime, timezone

    now = datetime(2026, 1, 1, 3, tzinfo=timezone.utc)
    acc = {"name": "Claude", "five_hour": 81.0, "seven_day": 10.0, "resets_at": "2026-01-01T05:00:00Z"}
    news, warned = ia_usage.crossings([acc], {}, now)
    assert [n[1] for n in news] == ["Llevas 81% del límite de 5 horas"]
    assert ia_usage.crossings([{**acc, "five_hour": 95.0}], warned, now) == ([], warned)
    assert ia_usage.crossings([{**acc, "five_hour": None}], warned, now) == ([], warned)
    later = datetime(2026, 1, 1, 5, 1, tzinfo=timezone.utc)
    news, warned = ia_usage.crossings([acc], warned, later)
    assert [n[1] for n in news] == ["Se reinició el límite de 5 horas"] and warned == {}
    assert ia_usage.crossings([acc], warned, later) == ([], {})
