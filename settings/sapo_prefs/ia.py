import base64
import binascii
import hashlib
import json

from . import secrets, store

PREFIX = "sapo-ia:"
PROVIDERS = ("claude", "codex")
MAX_ACCOUNTS = 12

COMMANDS = {
    "claude": (
        "powershell -NoProfile -Command \"$a=(Get-Content \\\"$env:USERPROFILE\\.claude\\.credentials.json\\\" -Raw|ConvertFrom-Json).claudeAiOauth;"
        "$o=@{provider='claude';name=$env:COMPUTERNAME;token=$a.accessToken}|ConvertTo-Json -Compress;"
        "'sapo-ia:'+[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($o))\""
    ),
    "codex": (
        "powershell -NoProfile -Command \"$a=Get-Content \\\"$env:USERPROFILE\\.codex\\auth.json\\\" -Raw|ConvertFrom-Json;"
        "$o=@{provider='codex';name=$env:COMPUTERNAME;token=$a.tokens.access_token;account_id=$a.tokens.account_id}|ConvertTo-Json -Compress;"
        "'sapo-ia:'+[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($o))\""
    ),
}


def command(provider: str) -> str:
    if provider not in COMMANDS:
        raise ValueError("proveedor inválido")
    return COMMANDS[provider]


def account_id(provider: str, name: str) -> str:
    return hashlib.sha1(f"{provider}\0{name}".encode("utf-8")).hexdigest()[:10]


def parse(code: str) -> dict:
    code = (code or "").strip()
    if not code.startswith(PREFIX):
        raise ValueError("El código debe empezar con sapo-ia:")
    try:
        data = json.loads(base64.b64decode(code[len(PREFIX):], validate=True).decode("utf-8-sig"))
    except (binascii.Error, ValueError):
        raise ValueError("El código está incompleto o dañado.") from None
    if not isinstance(data, dict):
        raise ValueError("El código está incompleto o dañado.")
    provider, name, token = data.get("provider"), data.get("name"), data.get("token")
    if provider not in PROVIDERS:
        raise ValueError("Proveedor no soportado.")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 40:
        raise ValueError("Nombre de cuenta inválido.")
    if not isinstance(token, str) or not 20 <= len(token) <= 8000 or any(c.isspace() for c in token):
        raise ValueError("Token inválido.")
    entry = {"provider": provider, "name": name.strip(), "token": token}
    extra = data.get("account_id")
    if provider == "codex" and isinstance(extra, str) and 0 < len(extra) <= 100 and not any(c.isspace() for c in extra):
        entry["account_id"] = extra
    entry["id"] = account_id(provider, entry["name"])
    return entry


def add(code: str) -> dict:
    entry = parse(code)
    accounts = [a for a in secrets.load_ia() if isinstance(a, dict) and a.get("id") != entry["id"]]
    if len(accounts) >= MAX_ACCOUNTS:
        raise ValueError("Ya hay demasiadas cuentas.")
    accounts.append(entry)
    secrets.save_ia(accounts)
    return {"id": entry["id"], "provider": entry["provider"], "name": entry["name"]}


def remove(ident: str) -> None:
    accounts = secrets.load_ia()
    kept = [a for a in accounts if isinstance(a, dict) and a.get("id") != ident]
    if len(kept) != len(accounts):
        secrets.save_ia(kept)


def state() -> dict:
    remote = [{"id": a["id"], "provider": a.get("provider"), "name": a.get("name")} for a in secrets.load_ia() if isinstance(a, dict) and "id" in a]
    usage = store.read_json(store.home() / "ia.json").get("accounts")
    return {"remote": remote, "usage": usage if isinstance(usage, list) else []}
