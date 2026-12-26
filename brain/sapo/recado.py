import re
from dataclasses import dataclass, replace

from .facts import plain
from .ordenes import Frase

NETS = {"whatsapp": "whatsapp", "whats": "whatsapp", "wats": "whatsapp", "watsap": "whatsapp", "wasap": "whatsapp", "wasa": "whatsapp", "guasap": "whatsapp", "guats": "whatsapp", "wa": "whatsapp", "discord": "discord", "telegram": "telegram", "instagram": "instagram", "insta": "instagram", "messenger": "messenger", "facebook": "messenger", "twitter": "x"}
NET = "(?:" + "|".join(NETS) + ")"
NOUN = r"(?:mensajes?|mensajitos?|msjs?|msgs?|mjs|recados?|dms?|saludos?)"
LEAD = re.compile(
    rf"(?:(?:oye|hey|ey|sapo|sapito|porfa|porfavor|por favor|wey|we|bro|compa|a ver|ahora|ahorita|bueno|ok|va|entonces|y|pues|,|me ayudas a|ayudame a|necesito que|necesito|quiero que|quiero|quisiera que|quisiera|puedes|podrias|me puedes|me podrias|hazme el favor de|tienes que|(?:abre|entra a|ve a|usa) (?:el |mi )?{NET}(?: ,)? y|le|les|me) )+"
)
VERB = re.compile(
    r"(?P<v>mand(?:a|ar|es|ale|ales|ame|arle|arles)|envi(?:a|ar|es|ale|ales|arle|arles)|escrib(?:e|ir|as|ele|eles|irle|irles)|dile|diles|digas|decirle|decirles|avis(?:a|ar|es|ale|ales|arle|arles)|textea(?:r|le|les)?|salud(?:a|ar|es|ame|alos|ales)"
    r"|respond(?:e|er|as|ele|eles)|contest(?:a|ar|es|ale|ales)|pon(?:|le|les|er|gas|erle|erles))(?= |$)"
)
VIA = re.compile(rf"^(?:por|en|desde|via) (?:el |mi )?(?P<net>{NET})(?: ,)? ")
INSIDE = re.compile(r"^en (?:el|mi|un) (?:grupo|chat) (?P<to>.+?)(?: ,)? (?P<v>pon(?:les?)?|escribe(?:les)?|manda(?:les?)?|diles?|di)(?: un mensaje)?(?= |$)")
CHANNEL = re.compile(rf"(?:^|\b(?P<prep>por|en|de|del|desde|via|al) (?:el |mi )?|\b(?:un|una) )(?P<net>{NET})(?= |$)")
TAIL = re.compile(rf" (?:por|via) (?:el )?(?P<net>{NET})$")
WHICH = re.compile(r"\bque (?:yo )?(?:tengo|tenemos|hay|hice|hicimos|cree|creamos|uso|esta)(?: (?:ahi|guardado|en))?(?= |$)")
CALLED = re.compile(r"(?:\bque )?\b(?:se llama|llamad[oa]|con (?:el )?nombre(?: de)?|de nombre)(?= )")
SAYS = re.compile(
    r"(?:(?:\by |, )?\b(?:diles?|ponles?|escribeles?|ponga|digales?)(?: que)?|\bque (?:diga|digan|dice|les diga|le diga)(?: que)?|\bdiciendo(?:les?|lo)?(?: que)?|\bcon el texto|\b(?:avisando(?:les?)?)(?: que)?|\bque)(?= |$)|:(?= |$)|(?:\by |, )?\b(?=salud(?:alos|ales|ando))"
)
GROUP = re.compile(r"^(?:(?:a|al|en|para|todos|todas|los|las|el|la|gente|un|una|uno|mi|mis|de|del|este|ese|chat) )*grupos?(?= |$)")
JOIN = re.compile(r"^(?:(?:de|del|,|:|con|en) )+")
HELLO = re.compile(r"(?:y |, )?(?:un |unos |muchos )?(?:saludos?|saluda(?:los|les)?|saludando(?:los|les|lo|la)?)(?: .{0,30})?")
FRESH = re.compile(r"(?:hola|holi|buenos dias|buenas tardes|buenas noches|buen dia|feliz .+|felicidades|gracias|que onda)(?: .+)?")
NOBODY = re.compile(r"(?:|un|una|alguien|un (?:amigo|contacto|compa)|una (?:persona|amiga)|todos|ellos?|ellas?|un tal)")
MEDIA = re.compile(r"\b(?:fotos?|imagen|imagenes|captura|video|videos|audio|archivo|documento|pdf|ubicacion|stickers?|link|enlace|correo|gmail|hermes|claude|mensajes? de voz|nota de voz)\b")
DROP = re.compile(r"(?:no|nada|nel|ninguno|cancela(?:lo|la)?|olvidalo|dejalo|ya no|mejor no|asi dejalo|no nada|no mandes nada|ya no mandes nada)")
ANSWER = re.compile(r"^(?:(?:pues|mm|eh|ah|,|solo|nomas) )*(?:(?:diles?|ponles?|escribeles?|di|pon|que diga|que)(?: que)?(?: |$))?")
LONG = 60


@dataclass(frozen=True)
class Letter:
    net: str = "whatsapp"
    to: str = ""
    text: str = ""
    group: bool = False

    @property
    def lacks(self) -> str:
        return "to" if not self.to else "" if self.text else "text"

    @property
    def who(self) -> str:
        return f"grupo {self.to}" if self.group and self.to else self.to

    def call(self) -> tuple[str, dict[str, str]]:
        if self.net == "whatsapp":
            return "whatsapp_send", {"to": self.who, "text": self.text}
        return "message_send", {"network": self.net, "to": self.to, "text": self.text}


def split(text: str) -> Frase:
    raw = re.sub(r"\s*(?<!\d)([:,])(?=\s|$)", r" \1 ", " ".join(text.split())).split()
    pairs = [(w if w in (":", ",") else re.sub(r"[^\w+@]", "", plain(w)), w) for w in raw]
    pairs = [("que" if n in ("q", "k") else n, o) for n, o in pairs if n]
    while pairs and pairs[-1][0] in (",", ":", "porfa", "porfavor"):
        pairs.pop()
    return Frase([n for n, _ in pairs], [o for _, o in pairs])


def tidy(text: str) -> str:
    return re.sub(r"\s+([:,])", r"\1", text).strip(" ,:«»\"“”'").strip()


def bare(text: str) -> str:
    return tidy(text).strip(".¿?¡!").strip()


def body(f: Frase, group: bool) -> str:
    if HELLO.fullmatch(f.s):
        return "¡Hola a todos!" if group else "¡Hola!"
    return tidy(f.orig())


def after(f: Frase, m: re.Match) -> Frase:
    return f.sub(f.idx(m.end()))


def named(f: Frase) -> tuple[str, bool]:
    called = CALLED.search(f.s)
    m = GROUP.match(f.s)
    if called:
        return bare(after(f, called).orig()), m is not None
    if m:
        f = after(f, m)
        lead = JOIN.match(f.s + " ")
        name = bare(f.orig(min(lead.end(), len(f.s)) if lead else 0))
        return ("" if NOBODY.fullmatch(plain(name)) else name), True
    f = f.sub(1) if f.n and f.n[0] in ("a", "al", "para", "en") else f
    return ("" if NOBODY.fullmatch(f.s) else bare(f.orig())), False


def cut(f: Frase, m: re.Match | None) -> tuple[Frase, Frase | None]:
    if m is None:
        return f, None
    return f.sub(0, len(f.s[: m.start()].split())), f.sub(len(f.s[: m.end()].split()))


def wants(text: str) -> Letter | None:
    f = split(text)
    lead = LEAD.match(f.s + " ")
    f = after(f, lead) if lead and lead.end() <= len(f.s) else f
    net = ""
    via = VIA.match(f.s)
    if via:
        net, f = NETS[via.group("net")], after(f, via)
        lead = LEAD.match(f.s)
        f = after(f, lead) if lead else f
    inside = INSIDE.match(f.s)
    if inside:
        rest = after(f, inside)
        if rest.n and rest.n[0] == "que":
            rest = rest.sub(1)
        dest = Frase(["grupo", *f.n[f.idx(inside.start("to")) : f.idx(inside.end("to"))]], ["grupo", *f.o[f.idx(inside.start("to")) : f.idx(inside.end("to"))]])
        ch = CHANNEL.search(dest.s)
        if ch:
            net, dest = NETS[ch.group("net")], dest.sin(*ch.span())
        return None if MEDIA.search(rest.s) and not net else Letter(net or "whatsapp", named(dest)[0], body(rest, True), True)
    verb = VERB.match(f.s)
    if verb is None:
        return None
    v, f = verb.group("v"), after(f, verb)
    which = WHICH.search(f.s)
    if which and re.search(r"\b(?:grupo|chat|contacto|amigo|amiga)\b", f.s[: which.start()]):
        keep = re.search(r" en$", which.group()) and re.match(rf" (?:el |mi )?{NET}\b", f.s[which.end() :])
        f = f.sin(which.start(), which.end() - (3 if keep else 0))
    called = CALLED.search(f.s)
    says = next((m for m in SAYS.finditer(f.s) if not called or m.start() >= called.end()), None)
    head, said = cut(f, says)
    ch = CHANNEL.search(head.s)
    if ch:
        net = net or NETS[ch.group("net")]
        head = head.sin(*ch.span())
    noun = re.search(rf"\b{NOUN}\b", head.s)
    group = re.search(r"\bgrupos?\b", head.s)
    late = re.search(r"\b(?:a|al|para) (?:(?:el|mi|un|los|las|de|del|todos) )*grupos?\b", said.s) if said is not None and not group and not re.search(r"\b(?:a|al|para)\b", head.s) else None
    if v.startswith("pon") and not re.match(rf"(?:un |una )?{NOUN}\b|en (?:el|mi|un) grupo\b", head.s):
        return None
    if not (noun or ch or via or group or late) or MEDIA.search(head.s):
        return None
    if late and said is not None:
        said, head = said.sub(0, len(said.s[: late.start()].split())), Frase(head.n + said.n[len(said.s[: late.start()].split()) :], head.o + said.o[len(said.s[: late.start()].split()) :])
    comma = re.search(r" ,(?= )", head.s)
    if said is None and comma:
        head, said = cut(head, comma)
    start = next((i for i, w in enumerate(head.n) if w in ("a", "al", "para", "en") and (i == 0 or not re.fullmatch(r".*\b(?:hola|buenos|buenas) ?", " ".join(head.n[:i])) or "grupo" in head.n[i : i + 4] or "grupo" not in head.n[i:])), None)
    pre, dest = (head, Frase([], [])) if start is None else (head.sub(0, start), head.sub(start))
    if dest.n and said is None:
        mid = re.search(rf" (?:un |una )?{NOUN}(?= |$)", dest.s)
        if mid:
            dest = dest.sub(0, len(dest.s[: mid.start()].split()))
    elif dest.n:
        mid = re.search(rf" (?:un |una )?{NOUN}$", dest.s)
        dest = dest.sub(0, len(dest.s[: mid.start()].split())) if mid else dest
    to, grouped = named(dest)
    if said is None or not said.n:
        hi = re.match(rf"(?:un |una |el )?(?:{NOUN} )?(?:de |con |para )?(?P<x>.*)$", pre.s)
        x = pre.sub(pre.idx(hi.start("x"))) if hi and hi.group("x") else Frase([], [])
        if FRESH.fullmatch(x.s):
            said = x
        elif v.startswith("salud") or re.search(r"\bsaludos?\b", pre.s):
            said = Frase(["saludos"], ["saludos"])
    out = body(said, grouped) if said is not None else ""
    if not net and out:
        tail = TAIL.search(" " + plain(out))
        if tail:
            net, out = NETS[tail.group("net")], " ".join(out.split()[: -2 if "el " not in tail.group() else -3])
    return Letter(net or "whatsapp", to[:LONG], out, grouped)


def fill(letter: Letter, text: str) -> Letter | None:
    f = split(text)
    if not f.n or DROP.fullmatch(f.s):
        return None
    if letter.lacks == "text":
        m = ANSWER.match(f.s)
        rest = f.sub(len(f.s[: m.end()].split())) if m else f
        return replace(letter, text=body(rest if rest.n else f, letter.group))
    head, said = cut(f, SAYS.search(f.s) if not CALLED.search(f.s) else None)
    if not head.n:
        head, said = f, None
    to, grouped = named(head)
    to = re.sub(r"^(?:(?:el|la|los|las) )?(?:de|que) ", "", to, flags=re.IGNORECASE) or bare(head.orig())
    return replace(letter, to=to[:LONG], group=letter.group or grouped, text=letter.text or (body(said, letter.group or grouped) if said is not None else ""))


def unglue(letter: Letter, names: list[str]) -> Letter:
    if letter.text or not letter.group or not letter.to:
        return letter
    f = split(letter.to)
    for name in sorted(names, key=len, reverse=True):
        known = split(name).n
        for skip in (0, 1):
            if known and f.n[skip : skip + len(known)] == known and len(f.n) > skip + len(known) and (not skip or f.n[0] in ("el", "la", "los", "las")):
                return replace(letter, to=name, text=body(f.sub(skip + len(known)), True))
    return letter
