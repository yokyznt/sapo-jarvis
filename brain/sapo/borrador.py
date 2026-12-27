import re
from typing import Any

from .facts import plain
from .recado import ANSWER, ASKED, DROP, HELLO, HI, after, split, tidy, worded

MAX_TEXT = 2000
ASK, SEND, CANCEL, WRITE = "ask", "send", "cancel", "write"
STRONG = {"si", "sip", "simon", "dale", "va", "ok", "okay", "hazlo", "claro", "adelante", "confirmo", "yes", "orale", "sale", "arre", "perfecto", "asi", "correcto", "exacto", "manda", "mandalo", "mandaselo", "mandaselos", "envia", "envialo", "enviaselo", "enviaselos"}
SOFT = {"por", "favor", "porfa", "ya", "esta", "bien", "el", "la", "los", "las", "lo", "a", "al", "mensaje", "sapo", "sapito", "todo", "gracias", "de", "una", "vez", "eso", "es", "mero", "tal", "cual", "queda", "quedo", "dejalo", "wey", "we", "bro", "que", "ahora", "grupo", "mi", "mis", "pues", "me", "gusta", "esa", "ese", "solo", "nomas", ","}
START = re.compile(r"^(?:(?:no|nel|nop|si|sip|ok|va|mejor|pero|espera|esperate|aguanta|mm|ah|oye|sapo|sapito|porfa|por favor|y|bueno|solo|nomas|asi no|quiero que|puedes|,) )+")
WHOLE = r"(?:lo|la|eso|todo|el (?:mensaje|texto)|el mensaje completo|todo el (?:mensaje|texto))"
SWAP = re.compile(r"^(?:cambi(?:a|ale|alo|ales|ar|arle|arlo)|reemplaz(?:a|alo|ar)|sustituy(?:e|elo)|corrig(?:e|elo|ele)|modific(?:a|ale|alo|ar|arlo)|edit(?:a|alo|ar|arlo))(?= |$)")
INSTEAD = re.compile(r"^(?:pon(?:le|les)? )?en (?:vez|lugar) de ")
ADD = re.compile(r"^(?:(?:agreg|anad|sum|aument)(?:a|ale|ales|alo|e|ele|eles|ar|arle)|(?:tambien )(?:di|dile|diles|pon|ponle|ponles)|(?:ponle|ponles|dile|diles|pon) (?:tambien|al final|al principio|al inicio))(?= |$)")
GLUE = re.compile(r"^(?:(?:que|tambien|al final|al principio|al inicio|,|:) )+")
FRONT = re.compile(r"\bal (?:principio|inicio)\b")
CUT = re.compile(r"^(?:quit(?:a|ale|ales|ar|arle)|borr(?:a|ale|ar|arle)|elimin(?:a|ale|ar))(?: |$)")
SAY = re.compile(r"^(?:dile|diles|ponle|ponles|pon|di|escribe|escribele|escribeles|que diga|que digan|que le digas|que les digas|mandale|mandales)(?= |$)(?: (?:que|mejor|asi|:|,)(?= |$))*")
AIM = re.compile(r"^(?:(?:lo de|la parte de|la parte que dice|donde dice|lo que dice|eso de|la palabra|que|el|la|los|las) )")
VAGUE = re.compile(r"(?:un |una |unos |unas |mas |algun )*(?:emojis?|caritas?|corazon(?:es|cito)?|signos?|acentos?|puntos?|comas?|algo(?: mas)?|cosas?)(?: .*)?")
FIX = re.compile(r"(?:asi no|no asi|no me gusta|esta mal|quiero (?:cambiar|modificar|editar|corregir)(?:lo|le)?.*|dejame (?:cambiar|modificar|editar|corregir)(?:lo|le)?.*|esper(?:a|ate)|aguanta|otra cosa|algo mas)")
NUMBERS = {w: str(i) for i, w in enumerate("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte".split())} | {"una": "1", "treinta": "30", "cuarenta": "40", "cincuenta": "50"}
KEEP = re.compile(r"(?:si|asi|asi esta bien|asi dejalo|dejalo asi|como estaba|dejalo como estaba)")

CUE = r"(?:solo|nomas|solamente|unicamente|simplemente|nada mas|no mas)"
TELL = r"(?:(?:le |les )?(?:diga|digas|digan|ponga|pongas|pon|ponles?|di|diles?|escribe|escribeles?|mande|mandes|manda|mandales?))"
HEAD = r"^(?:(?:no|nel|nop|oye|sapo|sapito|wey|we|mejor|pero|bueno|ey|ok|,|asi no|por favor|porfa) )*"
TOLD = r"(?:(?:yo )?(?:te )?(?:dije|pedi|decia)|quise decir|quiero|quisiera)"
EXACT = re.compile(rf"{HEAD}(?:(?:{TOLD} )?(?:que )?(?:{CUE} )+(?:{TOLD} )?(?:que )?(?P<a>{TELL} )?(?:que )?|(?:{TOLD}|era) (?:que )?(?P<b>{TELL} )?(?:que )?(?:{CUE} )?|(?P<c>(?:que )?{TELL}) (?:que )?(?={CUE} (?:\S+|{HI}) $){CUE} |(?:{TELL} )?(?=(?:h?ola|h?olis?|h?oli|buenos dias|buenas tardes|buenas noches)(?: a todos| amigos| chicos| chicas| gente)? $))")
THE = re.compile(rf"^(?:la palabra |la frase |(?:el|un|una) (?=\S+$|{HI}$))")
SAME = re.compile(r"(?:eso|esto|asi|ese|esa|eso es todo|eso nomas|lo que dice)")
STYLE = re.compile(r"(?:hazlo|ponlo|dejalo|dilo|que (?:sea|suene|quede|este)|redactalo|escribelo|reescribelo|cambialo)(?: (?:un poco|un poquito|poquito|algo))? (?:mas|menos|muy|tu|bien|mejor|como|bonito|formal|informal|chistoso|gracioso|corto|largo|diferente|distinto|de otr[ao] (?:forma|modo|manera)|otra vez|con (?:mas|menos))\b.*|(?:un poco |un poquito )?(?:mas|menos) (?:cort|larg|formal|informal|amable|bonit|chistos|gracios|seri|carinos|romantic|natural|directo)\w*|(?:pon |dame |haz )?(?:otro|otra (?:version|opcion))|(?:redactalo|reescribelo|rehazlo)(?: tu)?|(?:redacta|inventa|escribe)(?:te|le|les)? (?:algo|tu|un|una)\b.*")


class Note(str):
    def __new__(cls, question: str, to: str, net: str, body: str, limit: int = MAX_TEXT) -> "Note":
        note = super().__new__(cls, question.format(body))
        note.shape, note.to, note.net, note.body, note.limit = question, to, net, body, limit
        note.held = note.open = note.wrote = False
        return note

    @property
    def asks(self) -> str:
        return self.shape.format(self.body)

    def put(self, text: str) -> bool:
        text = clean(text)
        if not text or len(text) > self.limit:
            return False
        self.body = text
        return True

    def card(self, seconds: float) -> dict[str, Any]:
        return {"to": self.to, "net": self.net, "text": self.body, "open": self.open, "secs": seconds, "max": self.limit}


def note(question: str, to: str, net: str, body: str, limit: int = MAX_TEXT) -> Note:
    return Note(question.replace("{", "{{").replace("}", "}}").replace("{{}}", "{}"), to, net, body, limit)


def clean(text: Any) -> str:
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", " ")
    text = "".join(c for c in text if c == "\n" or c.isprintable() or c in "\u200d\ufe0f")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n"))).strip()


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def words(text: str) -> list[tuple[str, int, int]]:
    out = []
    for m in re.finditer(r"\S+", text):
        core = re.sub(r"[^\w+@]", "", plain(m.group()))
        if core:
            out.append((NUMBERS.get(core, core), m.start(), m.end()))
    return out


def find(text: str, part: str) -> tuple[int, int] | None:
    have, want = words(text), [w for w, _, _ in words(part)]
    if not want:
        return None
    for i in range(len(have) - len(want) + 1):
        if [w for w, _, _ in have[i : i + len(want)]] == want:
            a, b = have[i][1], have[i + len(want) - 1][2]
            piece = text[a:b]
            a += len(piece) - len(piece.lstrip("¿¡(«\"'"))
            return a, a + len(text[a:b].rstrip(".,;:!?)»\"'"))
    return None


def aimed(text: str, part: str) -> tuple[int, int] | None:
    while part:
        spot = find(text, part)
        if spot:
            return spot
        m = AIM.match(split(part).s + " ")
        if not m:
            return None
        part = after(split(part), m).orig()
    return None


def swap(text: str, a: str, b: str) -> str | None:
    spot = aimed(text, a)
    b = tidy(b)
    if spot is None or not b:
        return None
    if text[spot[0] : spot[1]].split()[-1].isdigit():
        b = " ".join(NUMBERS.get(plain(w), w) for w in b.split())
    b = capital(b) if text[spot[0] : spot[0] + 1].isupper() and spot[0] == 0 else b
    return text[: spot[0]] + b + text[spot[1] :]


def drop(text: str, part: str) -> str | None:
    spot = aimed(text, part)
    if spot is None:
        return None
    left, right = text[: spot[0]].rstrip(" ,;"), text[spot[1] :].lstrip(" ,;")
    joined = re.sub(r" +([.,!?])", r"\1", f"{left} {right}".strip())
    return capital(joined) if re.search(r"\w", joined) else None


def add(text: str, extra: str, front: bool) -> str:
    extra = tidy(extra)
    if front:
        return f"{capital(extra)}, {text[:1].lower() + text[1:]}"
    if text.rstrip()[-1:] in ".!?…" or not text.rstrip()[-1:].isalnum():
        return f"{text.rstrip()} {capital(extra)}"
    return f"{text.rstrip()}, {extra}"


def agrees(tokens: list[str], names: str) -> bool:
    known = {w for w, _, _ in words(names)}
    return bool(tokens) and tokens[0] in STRONG and all(w in STRONG or w in SOFT or w in known for w in tokens)


def only(said: str) -> tuple[Any, bool] | None:
    f = split(said)
    m = EXACT.match(f.s + " ")
    if not f.n or m is None or m.end() > len(f.s):
        return None
    rest = after(f, m)
    article = THE.match(rest.s)
    rest = after(rest, article) if article else rest
    return (rest, bool(m.group("a") or m.group("b") or m.group("c"))) if rest.n else None


def exact(rest: Any, note: Note) -> tuple[str, str]:
    if SAME.fullmatch(rest.s):
        return ASK, note.body
    if DROP.fullmatch(rest.s):
        return CANCEL, ""
    if FIX.fullmatch(rest.s) or rest.n[0] in ("a", "al", "para"):
        return ASK, ""
    return asked(rest) or (ASK, capital(tidy(rest.orig())))


def asked(f: Any) -> tuple[str, str] | None:
    return (WRITE, tidy(f.orig())) if ASKED.fullmatch(f.s) or HELLO.fullmatch(f.s) or STYLE.fullmatch(f.s) else None


def amend(said: str, note: Note) -> tuple[str, str] | None:
    f = split(said)
    if not f.n:
        return None
    if note.open and KEEP.fullmatch(f.s):
        return ASK, note.body
    if DROP.fullmatch(f.s) or f.s in ("borralo", "quitalo", "nel", "nop", "claro que no", "no lo mandes", "no mandes nada", "ya no lo mandes"):
        return CANCEL, ""
    if not note.open and agrees(f.n, note.to):
        return SEND, ""
    if FIX.fullmatch(f.s):
        return ASK, ""
    lead = START.match(f.s + " ")
    g = after(f, lead) if lead and lead.end() <= len(f.s) else f
    if STYLE.fullmatch(f.s) or STYLE.fullmatch(g.s):
        return WRITE, tidy(f.orig())
    if not any(p.match(g.s) for p in (SWAP, INSTEAD, ADD, CUT)):
        spot = only(said)
        if spot is not None:
            return exact(spot[0], note)
    bare = lead is None and g.n and g.n[0] in ("pon", "di", "escribe") and (len(g.n) < 2 or g.n[1] not in ("que", ":", "mejor", "tambien", "al", "en"))
    done = change(g, note.body) if g.n and not bare else None
    if done is not None:
        return (asked(split(done)) or (ASK, capital(done))) if done else (ASK, "")
    if note.open:
        m = ANSWER.match(f.s)
        rest = f.sub(len(f.s[: m.end()].split())) if m else f
        rest = rest if rest.n else f
        return asked(rest) or (ASK, capital(worded(rest, False)["text"]))
    if f.n[0] in STRONG or lead and {"pero", "mejor", "espera", "esperate", "aguanta"} & set(lead.group().split()):
        return ASK, ""
    return None


def change(f: Any, text: str) -> str | None:
    if FIX.fullmatch(f.s):
        return ""
    m = INSTEAD.match(f.s)
    if m:
        rest = after(f, m)
        for i, w in enumerate(rest.n):
            if w in ("pon", "ponle", "di", "dile", "diles", "que", ","):
                out = swap(text, rest.sub(0, i).orig(), tail(rest.sub(i)))
                if out:
                    return out
        return ""
    m = SWAP.match(f.s)
    if m:
        rest = f.sub(len(m.group().split()))
        for joint in ("por", "x", "a", "con"):
            for i, w in enumerate(rest.n):
                if w != joint or i + 1 >= len(rest.n):
                    continue
                if i == 0 or re.fullmatch(WHOLE, rest.sub(0, i).s):
                    return tidy(tail(rest.sub(i + 1)))
                out = swap(text, rest.sub(0, i).orig(), rest.sub(i + 1).orig())
                if out:
                    return out
        said = re.search(rf"^(?:{WHOLE} )?(?:y )?(?::|que diga|y que diga|y pon|y dile|y diles)(?: que)? ", rest.s + " ")
        if said and said.end() <= len(rest.s):
            return tidy(after(rest, said).orig())
        return ""
    m = ADD.match(f.s)
    if m:
        front = bool(FRONT.search(f.s))
        rest = f.sub(len(m.group().split()))
        more = GLUE.match(rest.s + " ")
        rest = rest.sub(len(more.group().split())) if more else rest
        return "" if not rest.n or VAGUE.fullmatch(rest.s) else add(text, rest.orig(), front)
    m = CUT.match(f.s)
    if m:
        return drop(text, f.sub(len(m.group().split())).orig()) or ""
    if SAY.match(f.s):
        rest = tail(f)
        said = split(rest).s
        return "" if not rest or VAGUE.fullmatch(said) or re.match(r"(?:a|al) .+? que ", said) else tidy(rest)
    return None


def tail(f: Any) -> str:
    m = SAY.match(f.s)
    rest = f.sub(len(m.group().split())) if m else f
    if not m and rest.n[:1] in (["que"], [","]):
        rest = rest.sub(1)
    return rest.orig()
