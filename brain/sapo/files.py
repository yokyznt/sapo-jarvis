import re
from pathlib import Path

from .pc import norm

SECRET_EXT = {".pem", ".key", ".pfx", ".p12", ".kdbx", ".kdb", ".keychain", ".ppk", ".gpg", ".pgp", ".asc", ".jks", ".keystore", ".ovpn", ".rdp", ".cer", ".crt", ".der", ".sqlite", ".db"}
SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store", "keys", "llaves", "secrets", "credentials", "microsoft\\credentials", "protect"}
SECRET_PREFIXES = ("password", "passwd", "contrasena", "credential", "credencial", "secret", "apikey", "keystore", "wallet", "htpasswd", "pgpass", "netrc")
SECRET_WORDS = (
    "token", "tokens", "seed", "otp", "2fa", "private", "privada", "privado", "recovery", "recuperacion", "id rsa", "id ed25519",
    "id ecdsa", "id dsa", "login data", "web data", "local state", "cookies", "api key", "claves", "llaves",
)
PRIVATE_KEY = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|-----BEGIN OPENSSH PRIVATE KEY-----|-----BEGIN PGP PRIVATE KEY BLOCK-----")


def sensitive(path: Path, blacklist: tuple[str, ...] | list[str] = ()) -> bool:
    name = path.name.lower()
    if name.startswith(".env") or name in ("secrets.json", "credentials.json", "credentials", "known_hosts", "authorized_keys", ".npmrc", ".pypirc", ".netrc", ".git-credentials"):
        return True
    if path.suffix.lower() in SECRET_EXT:
        return True
    parts = [p.lower() for p in path.parts[:-1]]
    if any(p in SECRET_DIRS for p in parts):
        return True
    words = " " + norm(str(path)) + " "
    if any(f" {w}" in words for w in SECRET_PREFIXES) or any(f" {w} " in words for w in SECRET_WORDS):
        return True
    for word in blacklist:
        w = norm(word)
        if w and w in words:
            return True
    return False


def looks_text(head: bytes) -> bool:
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
        return True
    except UnicodeDecodeError as e:
        return e.start >= len(head) - 4


def decode_text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            if enc == "utf-16" and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("cp1252", "replace")
