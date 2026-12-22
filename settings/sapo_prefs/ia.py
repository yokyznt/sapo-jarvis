import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import secrets, store

PREFIX = "sapo-ia:"
PROVIDERS = ("claude", "codex")
MAX_ACCOUNTS = 12

SOURCES = {
    "claude": (".claude\\.credentials.json", "claudeAiOauth.accessToken", "expires=(Get-Content {file} -Raw|ConvertFrom-Json).claudeAiOauth.expiresAt;", "Claude Code"),
    "codex": (".codex\\auth.json", "tokens.access_token", "account_id=(Get-Content {file} -Raw|ConvertFrom-Json).tokens.account_id;", "Codex"),
}


def build(provider: str) -> str:
    path, token, extra, title = SOURCES[provider]
    file = f"(Join-Path ([Environment]::GetFolderPath('UserProfile')) '{path}')"
    return (
        f"powershell -NoProfile -Command \"if(Test-Path {file}){{"
        f"'{PREFIX}'+[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((@{{provider='{provider}';name=[Environment]::MachineName;"
        f"{extra.format(file=file)}token=(Get-Content {file} -Raw|ConvertFrom-Json).{token}}}|ConvertTo-Json -Compress)))|Set-Clipboard;"
        f"'Listo: el codigo ya esta copiado. Pegalo en Preferencias del Sapo.'}}else{{'Esta compu no tiene sesion de {title}.'}}\""
    )


COMMANDS = {p: build(p) for p in PROVIDERS}


def expiry(token: str) -> float:
    try:
        body = token.split(".")[1]
        return float(json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["exp"])
    except (IndexError, KeyError, TypeError, ValueError):
        return 0.0


def command(provider: str) -> str:
    if provider not in COMMANDS:
        raise ValueError("proveedor inválido")
    return COMMANDS[provider]


def account_id(provider: str, name: str) -> str:
    return hashlib.sha1(f"{provider}\0{name}".encode("utf-8")).hexdigest()[:10]


def parse(code: str) -> dict:
    code = "".join((code or "").split()).strip("'\"")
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
    if not token:
        raise ValueError("Esa compu no tiene la sesión iniciada.")
    if not isinstance(token, str) or not 20 <= len(token) <= 8000 or any(c.isspace() for c in token):
        raise ValueError("Token inválido.")
    entry = {"provider": provider, "name": name.strip(), "token": token}
    extra = data.get("account_id")
    if provider == "codex" and isinstance(extra, str) and 0 < len(extra) <= 100 and not any(c.isspace() for c in extra):
        entry["account_id"] = extra
    stamp = data.get("expires")
    until = stamp / 1000 if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) else expiry(token)
    if until and until <= time.time():
        raise ValueError("Esa sesión ya caducó. Abre la app en la otra compu y copia otro código.")
    if until:
        entry["expires"] = until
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


def profiles() -> list[dict]:
    items = store.read_json(store.home() / "cuentas.json").get("claude")
    return [a for a in items if isinstance(a, dict) and re.fullmatch(r"[0-9a-f]{10}", str(a.get("id"))) and isinstance(a.get("name"), str)] if isinstance(items, list) else []


def save_profiles(items: list[dict]) -> None:
    path = store.home() / "cuentas.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"claude": items}, ensure_ascii=False, indent=2), "utf-8")
    os.replace(tmp, path)


def claude_cli() -> str | None:
    tail = Path("node_modules") / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
    for path in (Path(os.environ.get("APPDATA", "")) / "npm" / tail, Path.home() / ".local" / "bin" / "claude.exe"):
        if path.is_file():
            return str(path)
    return shutil.which("claude")


def owner(path: Path) -> str:
    who = store.read_json(path).get("oauthAccount")
    return str(who.get("accountUuid") or "") if isinstance(who, dict) else ""


def signed(folder: Path) -> bool:
    auth = store.read_json(folder / ".credentials.json").get("claudeAiOauth")
    return isinstance(auth, dict) and bool(auth.get("accessToken"))


class Login:
    LIMIT = 600

    def __init__(self, spawn=subprocess.Popen, cli=claude_cli):
        self.spawn, self.cli = spawn, cli
        self.lock = threading.Lock()
        self.proc = None
        self.step, self.url, self.error, self.name, self.ident = "", "", "", "", ""

    @property
    def folder(self) -> Path:
        return store.home() / "cuentas" / self.ident

    def view(self) -> dict:
        return {"step": self.step, "url": self.url, "error": self.error, "name": self.name}

    def start(self, name: str) -> None:
        name = " ".join((name or "").split())
        if not name or len(name) > 24:
            raise ValueError("Ponle un nombre de hasta 24 letras.")
        taken = {a["name"].lower() for a in profiles()} | {str(a.get("name")).lower() for a in secrets.load_ia() if isinstance(a, dict)}
        if name.lower() in taken:
            raise ValueError("Ya hay una cuenta con ese nombre.")
        if len(profiles()) >= MAX_ACCOUNTS:
            raise ValueError("Ya hay demasiadas cuentas.")
        cli = self.cli()
        if not cli:
            raise ValueError("Falta Claude Code en esta PC.")
        with self.lock:
            if self.proc:
                raise ValueError("Ya hay un inicio de sesión abierto.")
            self.ident, self.name = uuid.uuid4().hex[:10], name
            self.step, self.url, self.error = "espera", "", ""
            self.folder.mkdir(parents=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
            env["CLAUDE_CONFIG_DIR"] = str(self.folder)
            try:
                self.proc = self.spawn([cli, "auth", "login", "--claudeai"], env=env, cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                self.step = ""
                self.clean()
                raise ValueError("No pude abrir Claude Code.") from None
            proc = self.proc
        threading.Thread(target=self.follow, args=(proc,), daemon=True).start()
        timer = threading.Timer(self.LIMIT, self.stop, (proc,))
        timer.daemon = True
        timer.start()

    def follow(self, proc) -> None:
        text = ""
        while chunk := proc.stdout.read1(4096):
            text = (text + chunk.decode("utf-8", "replace"))[-20000:]
            found = re.search(r"https://\S+(?=\s)", text)
            if found:
                self.url = found[0]
        proc.wait()
        with self.lock:
            if self.proc is not proc:
                return
            self.proc = None
            self.finish()

    def finish(self) -> None:
        if not signed(self.folder):
            self.step, self.error = "error", "No se completó el inicio de sesión."
        else:
            me = owner(self.folder / ".claude.json")
            others = {"Claude (esta PC)": owner(Path.home() / ".claude.json")}
            others.update({a["name"]: owner(store.home() / "cuentas" / a["id"] / ".claude.json") for a in profiles()})
            same = next((n for n, o in others.items() if me and o == me), None)
            if same:
                self.step, self.error = "error", f"Es la misma cuenta que «{same}». Cambia de cuenta en claude.ai e inténtalo otra vez."
        if self.step == "error":
            self.clean()
            return
        save_profiles([*profiles(), {"id": self.ident, "name": self.name}])
        self.step = "lista"

    def code(self, text: str) -> None:
        text = (text or "").strip()
        proc = self.proc
        if not proc:
            raise ValueError("No hay un inicio de sesión abierto.")
        if not text or len(text) > 2000 or any(c.isspace() for c in text):
            raise ValueError("Código inválido.")
        try:
            proc.stdin.write((text + "\n").encode("utf-8"))
            proc.stdin.flush()
        except OSError:
            raise ValueError("El inicio de sesión ya se cerró.") from None

    def stop(self, only=None) -> None:
        with self.lock:
            proc = self.proc
            if not proc or only is not None and proc is not only:
                return
            self.proc = None
            self.step = "" if only is None else "error"
            self.error = "" if only is None else "Se acabó el tiempo."
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            pass
        self.clean()

    def clean(self) -> None:
        wipe(self.ident)


def wipe(ident: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{10}", ident or ""):
        return
    folder = store.home() / "cuentas" / ident
    for _ in range(5):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.2)


def remove(ident: str) -> None:
    mine = profiles()
    if any(a["id"] == ident for a in mine):
        save_profiles([a for a in mine if a["id"] != ident])
        wipe(ident)
        return
    accounts = secrets.load_ia()
    kept = [a for a in accounts if isinstance(a, dict) and a.get("id") != ident]
    if len(kept) != len(accounts):
        secrets.save_ia(kept)


def state() -> dict:
    remote = [{"id": a["id"], "provider": a.get("provider"), "name": a.get("name"), "expired": 0 < (a.get("expires") or 0) <= time.time()} for a in secrets.load_ia() if isinstance(a, dict) and "id" in a]
    remote = [{"id": a["id"], "provider": "claude", "name": a["name"], "local": True} for a in profiles()] + remote
    usage = store.read_json(store.home() / "ia.json").get("accounts")
    return {"remote": remote, "usage": usage if isinstance(usage, list) else []}
