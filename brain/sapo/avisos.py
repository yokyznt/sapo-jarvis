import re

from .config import AvisosConfig

CHATS = ("discord", "whatsapp", "telegram", "messenger", "instagram", "signal", "slack", "teams", "skype", "outlook", "gmail", "thunderbird", "correo", "mail", "mensajes", "messages", "enlace móvil", "phone link")
CODE = re.compile(r"c[oó]digo|code|otp|verific|contraseñ|password|\bpin\b|token", re.I)
LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
MAX_READ = 3
LONG_READ = 240
FACES = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+")
SENT = {"foto": "una foto", "video": "un video", "audio": "un audio", "documento": "un documento", "sticker": "un sticker", "contacto": "un contacto", "ubicación": "su ubicación", "encuesta": "una encuesta"}
MEDIA = re.compile(rf"\[({'|'.join(SENT)})\] ?(.*)", re.S)


def is_chat(app: str) -> bool:
    low = app.lower()
    return any(c in low for c in CHATS)


def person(title: str) -> str:
    return " ".join(re.sub(r"\s*\([^)]*\)\s*$", "", title).split())[:50]


def secret(item: dict) -> bool:
    text = f"{item['title']} {item['text']}"
    return bool(CODE.search(text) and re.search(r"\d[\d\s-]{2,}\d", text))


def names(items: list[dict]) -> list[str]:
    return list(dict.fromkeys(n for n in (person(i["title"]) for i in items) if n))


def spoken(text: str) -> str:
    text = " ".join(FACES.sub(" ", LINK.sub("un enlace", text)).split())
    return text if len(text) <= LONG_READ else text[:LONG_READ].rsplit(" ", 1)[0] + "…"


def line(name: str, text: str) -> str:
    media = MEDIA.fullmatch(text)
    if media is None:
        return f"{name} dice: {spoken(text)}"
    note = spoken(media.group(2)) if media.group(1) not in ("documento", "sticker") else ""
    return f"{name} mandó {SENT[media.group(1)]}" + (f" y dice: {note}" if note else "")


def join(parts: list[str]) -> str:
    if len(parts) > 3:
        parts = [*parts[:2], f"{len(parts) - 2} más"]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " y " + parts[-1]


def who(items: list[dict]) -> str:
    people, apps = names(items), list(dict.fromkeys(i["app"] for i in items))
    where = f" por {apps[0]}" if len(apps) == 1 else ""
    if len(items) == 1:
        return f"Te escribió {people[0]}{where}." if people else f"Tienes un mensaje nuevo{where}."
    if len(people) == 1:
        return f"{people[0]} te mandó {len(items)} mensajes{where}."
    return f"Tienes {len(items)} mensajes nuevos{where}" + (f", de {join(people)}." if people else ".")


def read(items: list[dict]) -> str:
    items = sorted(items, key=lambda i: i["at"])
    if len(items) > MAX_READ or any(secret(i) or not (spoken(i["text"]) or MEDIA.fullmatch(i["text"])) for i in items):
        return who(items)
    out, last = [], ""
    for i in items:
        name = person(i["title"])
        out.append(spoken(i["text"]) if name and name == last and not MEDIA.fullmatch(i["text"]) else line(name or i["app"], i["text"]))
        last = name
    return ". ".join(t.rstrip(".") for t in out) + "."


def message_line(items: list[dict], level: str) -> str:
    return read(items) if level == "leer" else who(items) if level == "quien" else ""


def other_line(item: dict, private: bool) -> str:
    return f"Aviso de {item['app']}." if private or secret(item) or not item["title"] else f"{item['app']}: {item['title'].rstrip('.')}."


def ia_line(app: str, title: str) -> str:
    return f"{person(app)}: {title[:1].lower()}{title[1:]}."


def lowered(level: str, playing: str) -> str:
    if level == "no" or playing == "no":
        return "no"
    return "notch" if playing == "notch" else level


def sample(source: str, conf: AvisosConfig) -> tuple[dict, str, str]:
    level = getattr(conf, source)
    if source == "mensajes":
        item = {"app": "Discord", "title": "Ana", "text": "¿jugamos al rato?", "at": ""}
        return {"kind": "message", **item}, level, message_line([item], level)
    kind, app, title, text, line = {
        "hermes": ("hermes", "Hermes", "Terminó tu tarea", "así se ve cuando acaba", "Hermes terminó tu tarea."),
        "permiso": ("ask", "Hermes", "Te está esperando", "necesita que le contestes", "Hermes necesita que le contestes."),
        "ia": ("ia", "Claude", f"Llevas {conf.ia_limite}% del límite de 5 horas", "guarda lo importante", f"Claude: llevas {conf.ia_limite}% del límite de 5 horas."),
        "recordatorios": ("reminder", "Recordatorio", "Sacar la basura", "", "Recordatorio: sacar la basura."),
        "bateria": ("battery", "Audífonos", "Batería al 15%", "ponlo a cargar", "Audífonos: batería al 15%."),
        "otras": ("notice", "Steam", "Terminó tu descarga", "", "Steam: Terminó tu descarga."),
    }[source]
    return {"kind": kind, "app": app, "title": title, "text": text}, level, line
