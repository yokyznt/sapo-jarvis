import re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from .config import home_dir
from .vault import load_sealed, save_sealed

ROBOT = "🤖"
CHAT_MIN = 15
ENOUGH = 30
PAIR_GAP = 7200
TURN_GAP = 300
BURST_GAP = 90
LONG = 400
ROWS = 6000
EMOJI = re.compile("[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2764]")
LINK = re.compile(r"https?://|www\.", re.I)
CODE = re.compile(r"\b(?:codigo|clave|contrasena|password|pass|pin|nip|otp|token|verificacion|cvv)\b|\b\d{4,8}\b")
FORWARD = re.compile(r"^(?:reenviado|forwarded|-{3,})", re.I)
LAUGHS = (
    ("jaja", re.compile(r"\b(?:ja){2,}j*\b|\bjaj\b")),
    ("jsjs", re.compile(r"\bj[sk]j[sk]\w*")),
    ("xd", re.compile(r"\bxd+\b")),
    ("jeje", re.compile(r"\b(?:je){2,}\b")),
    ("lol", re.compile(r"\blol\b")),
)
ABBREVS = ("q", "xq", "pq", "tmb", "tb", "d", "x", "ntp", "k", "bn", "msj", "porfa", "xfa", "dnd", "ps", "nmms", "alv", "grax", "bno", "hrs", "tqm", "aki", "ntc", "tons", "sta", "toy", "nd", "kien", "xk")
FILLERS = ("wey", "guey", "we", "neta", "osea", "pues", "pos", "bueno", "sale", "chido", "oye", "nel", "simon", "vdd", "equis", "bro", "carnal", "alch", "ahorita", "pa", "va", "ya", "nmms", "orale", "chale", "bien")
GREETINGS = ("que onda", "hola", "buenas", "buenos dias", "buen dia", "buenas tardes", "buenas noches", "quiubo", "que pex", "que tal", "hey", "holi", "wenas", "que paso")
NUMBERS = ("avgWords", "lowercaseRate", "endsWithPunct", "emojiRate", "accentRate", "openerRate", "burstRate")
LISTS = ("topEmojis", "fillers", "abbrevs", "greetings")


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9ñ]+", plain(text))


def learnable(text: Any) -> bool:
    t = str(text or "").strip()
    if not t or t.startswith(ROBOT) or t.startswith("[") or len(t) > LONG or FORWARD.match(t):
        return False
    if LINK.search(t) and len(LINK.sub("", t).split()) <= 2:
        return False
    return not CODE.search(plain(t))


def top(counter: Counter, n: int, least: int = 1) -> list[str]:
    return [k for k, c in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])) if c >= least][:n]


def profile(texts: list[str], burst: float = 0.0) -> dict[str, Any]:
    msgs = [t.strip() for t in texts if learnable(t)]
    n = len(msgs)
    if not n:
        return {"samples": 0}
    lettered = [m for m in msgs if any(c.isalpha() for c in m)]
    firsts = [next(c for c in m if c.isalpha()) for m in lettered]
    emojis, laughs, fillers, abbrevs, greetings = Counter(), Counter(), Counter(), Counter(), Counter()
    accented = wordy = opened = asked = 0
    for m in msgs:
        found = EMOJI.findall(m)
        emojis.update(found)
        low = plain(m)
        for label, rx in LAUGHS:
            if rx.search(low):
                laughs[label] += 1
                break
        ws = set(words(m))
        fillers.update(w for w in FILLERS if w in ws)
        abbrevs.update(w for w in ABBREVS if w in ws)
        head = " ".join(words(m)[:3])
        hit = next((g for g in GREETINGS if head == g or head.startswith(g + " ")), None)
        if hit:
            greetings[hit] += 1
        if len(ws) >= 3:
            wordy += 1
            accented += bool(re.search(r"[áéíóú]", m.lower()))
        if m.rstrip().endswith(("?", "!")):
            asked += 1
            opened += m.lstrip().startswith(("¿", "¡"))
    least = max(2, int(n * 0.03))
    return {
        "samples": n,
        "avgWords": round(sum(len(m.split()) for m in msgs) / n, 2),
        "lowercaseRate": round(sum(c.islower() for c in firsts) / len(firsts), 3) if firsts else 0.0,
        "endsWithPunct": round(sum(m.rstrip()[-1] in ".!?…" for m in msgs) / n, 3),
        "emojiRate": round(sum(bool(EMOJI.search(m)) for m in msgs) / n, 3),
        "topEmojis": top(emojis, 5),
        "laugh": top(laughs, 1)[0] if laughs else "",
        "fillers": top(fillers, 5, least),
        "abbrevs": top(abbrevs, 6, least),
        "abbrevRate": round(sum(bool(set(words(m)) & set(ABBREVS)) for m in msgs) / n, 3),
        "accentRate": round(accented / wordy, 3) if wordy else 0.0,
        "openerRate": round(opened / asked, 3) if asked else 0.0,
        "greetings": top(greetings, 3),
        "burstRate": round(burst, 3),
    }


def tidy(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"samples": 0}
    try:
        n = max(0, int(raw.get("samples") or 0))
    except (TypeError, ValueError):
        n = 0
    out: dict[str, Any] = {"samples": n}
    for k in (*NUMBERS, "abbrevRate"):
        v = raw.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
            out[k] = float(v)
    for k in LISTS:
        v = raw.get(k)
        if isinstance(v, list):
            out[k] = [str(x)[:12] for x in v if isinstance(x, str) and x.strip()][:6]
    laugh = raw.get("laugh")
    out["laugh"] = str(laugh)[:12] if isinstance(laugh, str) else ""
    return out


def merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    a, b = tidy(a), tidy(b)
    na, nb = a["samples"], b["samples"]
    if not nb:
        return a
    if not na:
        return b
    big, small = (a, b) if na >= nb else (b, a)
    out: dict[str, Any] = {"samples": na + nb}
    for k in (*NUMBERS, "abbrevRate"):
        if k in a and k in b:
            out[k] = round((a[k] * na + b[k] * nb) / (na + nb), 3)
        elif k in big or k in small:
            out[k] = big.get(k, small.get(k))
    for k in LISTS:
        out[k] = list(dict.fromkeys([*big.get(k, []), *small.get(k, [])]))[:5]
    out["laugh"] = big.get("laugh") or small.get("laugh") or ""
    return out


def often(rate: float) -> str:
    return "casi siempre" if rate >= 0.8 else "seguido" if rate >= 0.5 else "a veces" if rate >= 0.2 else "casi nunca"


def describe(p: dict[str, Any]) -> str:
    p = tidy(p)
    n = p["samples"]
    if not n:
        return ""
    parts = []
    if "avgWords" in p:
        avg = p["avgWords"]
        size = "muy cortos" if avg < 4 else "cortos" if avg < 9 else "medianos" if avg < 18 else "largos"
        parts.append(f"mensajes {size}, unas {round(avg)} palabras en promedio")
    if "lowercaseRate" in p:
        parts.append(f"{often(p['lowercaseRate'])} empieza en minúscula")
    if "endsWithPunct" in p:
        parts.append(f"{often(p['endsWithPunct'])} cierra con punto final o signo")
    if "emojiRate" in p:
        emo = f" ({' '.join(p['topEmojis'])})" if p.get("topEmojis") and p["emojiRate"] >= 0.05 else ""
        parts.append(f"usa emoji {often(p['emojiRate'])}{emo}")
    if p.get("laugh"):
        parts.append(f"se ríe con «{p['laugh']}»")
    if p.get("fillers"):
        parts.append("muletillas: " + ", ".join(p["fillers"]))
    if p.get("abbrevs"):
        parts.append("abrevia: " + ", ".join(p["abbrevs"]))
    if "accentRate" in p:
        parts.append("escribe con acentos" if p["accentRate"] >= 0.5 else "casi no usa acentos" if p["accentRate"] < 0.2 else "a veces pone acentos")
    if "openerRate" in p:
        parts.append("abre con ¿ y ¡" if p["openerRate"] >= 0.5 else "no abre con ¿ ni ¡")
    if p.get("greetings"):
        parts.append("saluda con " + ", ".join(f"«{g}»" for g in p["greetings"]))
    if p.get("burstRate", 0) >= 0.3:
        parts.append("suele partir su respuesta en varios mensajes seguidos")
    return f"Estilo ({n} mensajes): " + "; ".join(parts) + "."


def overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


class Estilo:
    def __init__(self, store: Callable[[], Any], path: Path | None = None, phone: Any = None, clock: Callable[[], float] = time.time):
        self.store = store
        self.where = path
        self.phone = phone
        self.clock = clock
        self.key: tuple | None = None
        self.general: dict[str, Any] = {"samples": 0}
        self.chats: dict[str, dict[str, Any]] = {}
        self.partial: dict[str, dict[str, Any]] = {}
        self.pairs: list[tuple[str, str, str]] = []
        self.kept = 0

    def path(self) -> Path:
        return self.where or home_dir() / "estilo.json"

    def settings(self) -> dict[str, Any]:
        return load_sealed(self.path())

    def learning(self) -> bool:
        return self.settings().get("aprender") is not False

    def rows(self, since: float) -> list[tuple[str, int, int, str]]:
        store = self.store()
        if store is None:
            return []
        rows = store.db.execute("SELECT chat, mine, ts, text FROM msgs WHERE ts>? ORDER BY ts DESC, rowid DESC LIMIT ?", (int(since), ROWS)).fetchall()
        return sorted(rows, key=lambda r: (r[0], r[2]))

    def refresh(self) -> None:
        data = self.settings()
        store = self.store()
        since = data.get("desde") if isinstance(data.get("desde"), (int, float)) else 0
        on = data.get("aprender") is not False
        count = store.db.execute("SELECT COUNT(*), MAX(rowid) FROM msgs").fetchone() if store is not None else None
        key = (count, since, on, id(store))
        if key == self.key:
            return
        self.key = key
        self.general, self.chats, self.partial, self.pairs = {"samples": 0}, {}, {}, []
        if not on or store is None:
            return
        turns: list[tuple[str, bool, int, list[str]]] = []
        for chat, mine, ts, text in self.rows(since):
            last = turns[-1] if turns else None
            if last and last[0] == chat and last[1] == bool(mine) and ts - last[2] <= (BURST_GAP if mine else TURN_GAP):
                turns[-1] = (chat, bool(mine), ts, [*last[3], text])
            else:
                turns.append((chat, bool(mine), ts, [text]))
        texts: dict[str, list[str]] = {}
        mine_turns = bursts = 0
        for i, (chat, mine, ts, items) in enumerate(turns):
            if not mine:
                continue
            good = [t for t in items if learnable(t)]
            if not good:
                continue
            texts.setdefault(chat, []).extend(good)
            mine_turns += 1
            bursts += len(good) > 1
            prev = turns[i - 1] if i else None
            if prev and prev[0] == chat and not prev[1] and ts - prev[2] <= PAIR_GAP:
                said = " ".join(t for t in prev[3] if t and not t.startswith("["))
                if said and len(said) <= LONG * 2:
                    self.pairs.append((chat, said, "\n".join(good)))
        burst = bursts / mine_turns if mine_turns else 0.0
        self.general = profile([t for ts in texts.values() for t in ts], burst)
        for chat, ts in texts.items():
            p = profile(ts, burst)
            (self.chats if p["samples"] >= CHAT_MIN else self.partial)[chat] = p
        self.keep(data)

    def keep(self, data: dict[str, Any]) -> None:
        n = self.general["samples"]
        saved = tidy(data.get("perfil"))
        if not n or n <= saved["samples"] or n == self.kept:
            return
        self.kept = n
        try:
            save_sealed(self.path(), {**self.settings(), "perfil": self.general, "describe": describe(self.general), "n": n})
        except OSError:
            pass

    def own(self) -> dict[str, Any]:
        self.refresh()
        saved = tidy(self.settings().get("perfil"))
        return self.general if self.general["samples"] >= saved["samples"] else saved

    def phone_profile(self) -> dict[str, Any]:
        get = getattr(self.phone, "profile", None)
        try:
            return tidy(get()) if callable(get) else {"samples": 0}
        except Exception:
            return {"samples": 0}

    def merged(self) -> dict[str, Any]:
        return merge(self.own(), self.phone_profile())

    def samples(self) -> int:
        return self.own()["samples"]

    def describe(self, chat: str = "") -> str:
        base = self.merged()
        if chat:
            if chat in self.chats:
                return describe(self.chats[chat])
            if chat in self.partial:
                return describe(merge(self.partial[chat], base))
        return describe(base)

    def voice(self) -> str:
        if self.samples() < ENOUGH:
            get = getattr(self.phone, "describe", None)
            return get() if callable(get) else ""
        return describe(self.merged())

    def examples(self, chat: str, text: str, k: int = 8) -> list[tuple[str, str]]:
        self.refresh()
        want = set(words(text))
        scored = []
        for i, (c, said, reply) in enumerate(self.pairs):
            score = overlap(want, set(words(said))) + (0.3 if c == chat else 0.0)
            if score > 0:
                scored.append((score, i, said, reply))
        scored.sort(key=lambda s: (-s[0], -s[1]))
        return [(said, reply) for _, _, said, reply in scored[:k]]

    def erase(self) -> None:
        save_sealed(self.path(), {"aprender": self.learning(), "desde": self.clock()})
        self.key, self.kept = None, 0
        self.general, self.chats, self.partial, self.pairs = {"samples": 0}, {}, {}, []

    def turn(self, on: bool) -> None:
        save_sealed(self.path(), {**self.settings(), "aprender": bool(on)})
        self.key = None
        self.refresh()
