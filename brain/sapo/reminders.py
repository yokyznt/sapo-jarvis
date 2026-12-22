import uuid
from datetime import datetime, timedelta
from pathlib import Path

from .config import home_dir
from .vault import load_sealed, save_sealed

REPEATS = ("no", "diario", "semanal")
MAX_ITEMS = 100
MAX_TEXT = 120
LATE = timedelta(hours=12)


def parse_due(v) -> datetime | None:
    try:
        due = datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return due.astimezone().replace(tzinfo=None) if due.tzinfo else due


class Reminders:
    def __init__(self, path: Path | None = None, now=datetime.now):
        self.path = path or home_dir() / "recordatorios.json"
        self.now = now

    def items(self) -> list[dict]:
        raw = load_sealed(self.path).get("items")
        out = []
        for it in raw if isinstance(raw, list) else []:
            if not isinstance(it, dict) or not isinstance(it.get("text"), str) or parse_due(it.get("due")) is None:
                continue
            repeat = it.get("repeat")
            out.append({"id": str(it.get("id") or ""), "text": it["text"][:MAX_TEXT], "due": it["due"], "repeat": repeat if repeat in REPEATS else "no"})
        return sorted(out, key=lambda i: parse_due(i["due"]))

    def save(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        save_sealed(self.path, {"items": items})

    def add(self, text: str, due: datetime, repeat: str = "no") -> dict:
        item = {"id": uuid.uuid4().hex[:12], "text": " ".join(text.split())[:MAX_TEXT], "due": due.replace(microsecond=0).isoformat(), "repeat": repeat if repeat in REPEATS else "no"}
        self.save((self.items() + [item])[-MAX_ITEMS:])
        return item

    def remove(self, rid: str) -> bool:
        items = self.items()
        keep = [i for i in items if i["id"] != rid]
        if len(keep) == len(items):
            return False
        self.save(keep)
        return True

    def take_due(self) -> list[dict]:
        now = self.now()
        items = self.items()
        fired, keep = [], []
        for it in items:
            due = parse_due(it["due"])
            if due > now:
                keep.append(it)
                continue
            if now - due <= LATE:
                fired.append(it)
            if it["repeat"] == "no":
                continue
            step = timedelta(days=7 if it["repeat"] == "semanal" else 1)
            while due <= now:
                due += step
            keep.append({**it, "due": due.isoformat()})
        if len(keep) != len(items) or keep != items:
            self.save(keep)
        return fired
