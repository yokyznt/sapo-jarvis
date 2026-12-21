import asyncio
import json
import logging
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import home_dir
from .vault import KeyStore, load_json, save_json

log = logging.getLogger(__name__)

CLAUDE_URL = "https://api.anthropic.com/api/oauth/usage"
CODEX_URL = "https://chatgpt.com/backend-api/wham/usage"
INTERVAL = 300
TIMEOUT = 15


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_json(url: str, headers: dict) -> dict:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        data = json.loads(r.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("respuesta inesperada")
    return data


def percent(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return round(max(0.0, min(100.0, float(v))), 1)


def iso_from_epoch(v) -> str | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        return None
    return datetime.fromtimestamp(v, timezone.utc).replace(microsecond=0).isoformat()


def blank(name: str, provider: str) -> dict:
    return {"name": name, "provider": provider, "five_hour": None, "seven_day": None, "resets_at": None, "seven_day_resets_at": None, "updated": now_iso()}


def fetch_claude(token: str, getter=get_json) -> dict:
    data = getter(CLAUDE_URL, {"Authorization": f"Bearer {token}", "anthropic-beta": "oauth-2025-04-20", "Accept": "application/json", "User-Agent": "sapo-jarvis"})
    five = data.get("five_hour") if isinstance(data.get("five_hour"), dict) else {}
    seven = data.get("seven_day") if isinstance(data.get("seven_day"), dict) else {}
    return {
        "five_hour": percent(five.get("utilization")),
        "seven_day": percent(seven.get("utilization")),
        "resets_at": five.get("resets_at") if isinstance(five.get("resets_at"), str) else None,
        "seven_day_resets_at": seven.get("resets_at") if isinstance(seven.get("resets_at"), str) else None,
    }


def window_reset(w: dict) -> str | None:
    at = iso_from_epoch(w.get("reset_at"))
    if at:
        return at
    after = w.get("reset_after_seconds")
    if isinstance(after, (int, float)) and not isinstance(after, bool) and after >= 0:
        return iso_from_epoch(datetime.now(timezone.utc).timestamp() + after)
    return None


def fetch_codex(token: str, account_id: str | None = None, getter=get_json) -> dict:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json", "User-Agent": "sapo-jarvis"}
    if account_id:
        headers["ChatGPT-Account-Id"] = account_id
    data = getter(CODEX_URL, headers)
    limits = data.get("rate_limit") if isinstance(data.get("rate_limit"), dict) else data
    primary = limits.get("primary_window") if isinstance(limits.get("primary_window"), dict) else {}
    secondary = limits.get("secondary_window") if isinstance(limits.get("secondary_window"), dict) else {}
    return {
        "five_hour": percent(primary.get("used_percent")),
        "seven_day": percent(secondary.get("used_percent")),
        "resets_at": window_reset(primary),
        "seven_day_resets_at": window_reset(secondary),
    }


def local_claude(home: Path | None = None) -> dict | None:
    data = load_json((home or Path.home()) / ".claude" / ".credentials.json")
    oauth = data.get("claudeAiOauth")
    token = oauth.get("accessToken") if isinstance(oauth, dict) else None
    return {"name": "Claude (esta PC)", "provider": "claude", "token": token} if isinstance(token, str) and token else None


def local_codex(home: Path | None = None) -> dict | None:
    data = load_json((home or Path.home()) / ".codex" / "auth.json")
    tokens = data.get("tokens")
    token = tokens.get("access_token") if isinstance(tokens, dict) else None
    if not isinstance(token, str) or not token:
        return None
    account = tokens.get("account_id")
    return {"name": "Codex (esta PC)", "provider": "codex", "token": token, "account_id": account if isinstance(account, str) else None}


def remote_accounts(store: KeyStore) -> list[dict]:
    raw = store.get()
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except ValueError:
        return []
    return [a for a in items if isinstance(a, dict) and a.get("provider") in ("claude", "codex") and isinstance(a.get("token"), str)] if isinstance(items, list) else []


def query(account: dict, getter=get_json) -> dict:
    out = blank(account.get("name") or account["provider"], account["provider"])
    try:
        if account["provider"] == "claude":
            out.update(fetch_claude(account["token"], getter))
        else:
            out.update(fetch_codex(account["token"], account.get("account_id"), getter))
    except Exception as e:
        log.info("no pude leer el uso de %s (%s)", out["name"], type(e).__name__)
    return out


def enabled() -> bool:
    brain = load_json(home_dir() / "config.json").get("brain")
    return not (isinstance(brain, dict) and brain.get("ia_usage") is False)


def shown(provider: str) -> bool:
    pc = load_json(home_dir() / "config.json").get("pc")
    return not (isinstance(pc, dict) and pc.get(f"notch_{provider}") is False)


def collect(store: KeyStore, getter=get_json, home: Path | None = None) -> list[dict]:
    accounts = [a for a in (local_claude(home), local_codex(home)) if a] + remote_accounts(store)
    accounts = [a for a in accounts if shown(a["provider"])]
    return [query(a, getter) for a in accounts]


def refresh(store: KeyStore | None = None, getter=get_json, home: Path | None = None) -> list[dict]:
    store = store or KeyStore(name="ia_accounts", env="SAPO_IA_ACCOUNTS")
    accounts = collect(store, getter, home)
    save_json(home_dir() / "ia.json", {"accounts": accounts})
    return accounts


async def watch(interval: float = INTERVAL) -> None:
    store = KeyStore(name="ia_accounts", env="SAPO_IA_ACCOUNTS")
    while True:
        if enabled():
            try:
                await asyncio.to_thread(refresh, store)
            except Exception as e:
                log.warning("uso de IA: %r", e)
        before = shown("claude"), shown("codex")
        for _ in range(max(1, int(interval / 5))):
            await asyncio.sleep(min(5, interval))
            if (shown("claude"), shown("codex")) != before:
                break
