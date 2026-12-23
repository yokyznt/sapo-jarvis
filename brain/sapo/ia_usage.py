import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .config import home_dir
from .vault import KeyStore, load_json, save_json

log = logging.getLogger(__name__)

CLAUDE_URL = "https://api.anthropic.com/api/oauth/usage"
CODEX_URL = "https://chatgpt.com/backend-api/wham/usage"
INTERVAL = 300
WARN = 80
CLEAR = 50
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


def claude_token(folder: Path) -> tuple[str | None, float]:
    oauth = load_json(folder / ".credentials.json").get("claudeAiOauth")
    if not isinstance(oauth, dict):
        return None, 0.0
    token, until = oauth.get("accessToken"), oauth.get("expiresAt")
    ok = isinstance(until, (int, float)) and not isinstance(until, bool)
    return (token if isinstance(token, str) and token else None), until / 1000 if ok else 0.0


def claude_cli() -> str | None:
    tail = Path("node_modules") / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    for path in (Path(os.environ.get("APPDATA", "")) / "npm" / tail, Path.home() / ".local" / "bin" / "claude.exe"):
        if path.is_file():
            return str(path)
    return shutil.which("claude")


def renew(folder: Path) -> None:
    cli = claude_cli()
    if not cli:
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
    env["CLAUDE_CONFIG_DIR"] = str(folder)
    try:
        subprocess.run([cli, "-p", "/usage"], env=env, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        log.info("no pude renovar una cuenta de Claude (%s)", type(e).__name__)


def profile_accounts(renewer=renew) -> list[dict]:
    items = load_json(home_dir() / "cuentas.json").get("claude")
    out = []
    for a in items if isinstance(items, list) else []:
        if not isinstance(a, dict) or not re.fullmatch(r"[0-9a-f]{10}", str(a.get("id"))) or not isinstance(a.get("name"), str):
            continue
        folder = home_dir() / "cuentas" / a["id"]
        token, until = claude_token(folder)
        if not token:
            continue
        if until and until < time.time() + 60:
            renewer(folder)
            token = claude_token(folder)[0] or token
        out.append({"name": a["name"], "provider": "claude", "token": token})
    return out


def profiles_stamp() -> int:
    try:
        return (home_dir() / "cuentas.json").stat().st_mtime_ns
    except OSError:
        return 0


def local_claude(home: Path | None = None) -> dict | None:
    token, _ = claude_token((home or Path.home()) / ".claude")
    return {"name": "Claude (esta PC)", "provider": "claude", "token": token} if token else None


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
    accounts = [a for a in (local_claude(home), *profile_accounts(), local_codex(home)) if a] + remote_accounts(store)
    accounts = [a for a in accounts if shown(a["provider"])]
    return [query(a, getter) for a in accounts]


def refresh(store: KeyStore | None = None, getter=get_json, home: Path | None = None) -> list[dict]:
    store = store or KeyStore(name="ia_accounts", env="SAPO_IA_ACCOUNTS")
    accounts = collect(store, getter, home)
    save_json(home_dir() / "ia.json", {"accounts": accounts})
    return accounts


def past(iso: str | None, now: datetime) -> bool:
    try:
        return bool(iso) and datetime.fromisoformat(str(iso).replace("Z", "+00:00")) <= now
    except (ValueError, TypeError):
        return False


def back(iso: str | None, now: datetime) -> str:
    try:
        when = datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except (ValueError, TypeError):
        return "espera a que se reinicie"
    return when.strftime("vuelve a las %H:%M" if when.date() == now.astimezone().date() else "vuelve el %d/%m a las %H:%M")


def crossings(accounts: list[dict], warned: dict, now: datetime | None = None, warn: float = WARN) -> tuple[list[tuple[str, str, str]], dict]:
    now = now or datetime.now(timezone.utc)
    warned, out = dict(warned), []
    for a in accounts:
        for field, when, label in (("five_hour", "resets_at", "de 5 horas"), ("seven_day", "seven_day_resets_at", "semanal")):
            v = a.get(field)
            if not isinstance(v, (int, float)):
                continue
            key, name = f"{a.get('name')}|{field}", str(a.get("name") or "IA")
            done, full = past(a.get(when), now), f"{key}|lleno"
            if (key in warned or full in warned) and (done or v < min(CLEAR, warn - 10)):
                warned.pop(key, None)
                warned.pop(full, None)
                out.append((name, f"Se reinició el límite {label}", "ya puedes seguir"))
            elif v >= 100 and full not in warned and not done:
                warned[key] = warned[full] = a.get(when) or ""
                out.append((name, f"Se acabó el límite {label}", back(a.get(when), now)))
            elif key not in warned and v >= warn and not done:
                warned[key] = a.get(when) or ""
                out.append((name, f"Llevas {round(v)}% del límite {label}", "guarda lo importante"))
    return out, warned


async def watch(interval: float = INTERVAL) -> None:
    store = KeyStore(name="ia_accounts", env="SAPO_IA_ACCOUNTS")
    while True:
        if enabled():
            try:
                await asyncio.to_thread(refresh, store)
            except Exception as e:
                log.warning("uso de IA: %r", e)
        before = shown("claude"), shown("codex"), profiles_stamp()
        for _ in range(max(1, int(interval / 5))):
            await asyncio.sleep(min(5, interval))
            if (shown("claude"), shown("codex"), profiles_stamp()) != before:
                break
