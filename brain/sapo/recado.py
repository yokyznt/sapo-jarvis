import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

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
    r"(?:(?:\by |, )?\b(?:diles?|ponles?|escribeles?|ponga|digales?)(?: que)?|\bque (?:(?:solo|nomas|solamente|nada mas) )?(?:diga|digan|dice|les diga|le diga)(?: que)?|\bdiciendo(?:les?|lo)?(?: que)?|\bcon el texto|\b(?:avisando(?:les?)?)(?: que)?|\bque(?! (?:onda|tal|pedo|rollo|hay)\b))(?= |$)|:(?= |$)|(?:\by |, )?\b(?=(?:salud|felicit|invit|agradec|pregunt|despid|desped|recuerd|disculp|pid)(?:al[eoa]s?|el[eoa]s?|ando\w*|iendo\w*|ete|ate)\b)"
)
GROUP = re.compile(r"^(?:(?:a|al|en|para|todos|todas|los|las|el|la|gente|un|una|uno|mi|mis|de|del|este|ese|chat) )*grupos?(?= |$)")
JOIN = re.compile(r"^(?:(?:de|del|,|:|con|en) )+")
HELLO = re.compile(r"(?:y |, )?(?:un |unos |muchos )?(?:saludos?|saluda(?:los|les)?|saludando(?:los|les|lo|la)?)(?: .{0,30})?")
HI = r"(?:h?ola|h?olis?|h?oli|hey|buenos dias|buenas tardes|buenas noches|buen dia|feliz .+|felicidades|gracias|que onda|que tal|que pedo|que rollo)"
FRESH = re.compile(rf"{HI}(?: .+)?")
LATE = re.compile(r" (?P<x>(?:un|una|unos|unas) (?:h?ola|h?olis?|buen|hey|feliz|que onda|salud|abrazo|beso|felicit|disculpa|agradec|pesame).*|(?:h?ola|h?olis?|buenos dias|buenas tardes|buenas noches|buen dia|felicidades|saludos)(?: .+)?)$")
BARE = re.compile(rf"^(?:(?:solo|nomas|solamente|unicamente|nada mas) (?=\S+$|{HI}$))?(?:(?:un|una|unos|unas|el) (?={HI}))?")
TOPIC = r"(?:saludos?|saludit\w+|abrazos?|besos?|felicitacion(?:es)?|disculpas?|agradecimiento|despedida|pesame|invitacion|bienvenida|cumpleanos|animos?|(?:mensaje |recado |texto |algo )?(?:bonito|chistoso|gracioso|amable|romantico|lindo|tierno|formal|creativo))"
BRIEF = re.compile(rf"(?:(?:un|una|unos|unas|muchos|muchas|mis|algo|mensaje|recado|de) )*{TOPIC}(?: .*)?")
ASKED = re.compile(rf"(?:un|una|unos|unas|algo) (?:(?:mensaje|recado|texto) )?(?:de )?{TOPIC}(?: .*)?|(?:salud|felicit|invit|agradec|pregunt|despid|desped|recuerd|disculp|pid)(?:al[eoa]s?|el[eoa]s?|ando\w*|iendo\w*|ete|ate)(?: .*)?")
MACHINE = re.compile(r"\b(?:hermes|claude|chatgpt|gemini|alexa|correo|bloc|nota|notas|word|excel|navegador|google|youtube|spotify)\b")
THAT = re.compile(r"(?:|(?:lo|la|los|las|esto|eso|este|ese|esta|esa)(?: .*)?)")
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
    write: str = field(default="", compare=False)

    @property
    def lacks(self) -> str:
        return "to" if not self.to else "" if self.text or self.write else "text"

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


def worded(f: Frase, group: bool, loose: bool = False) -> dict[str, str]:
    if HELLO.fullmatch(f.s):
        return {"text": "¡Hola a todos!" if group else "¡Hola!", "write": f.orig()}
    if ASKED.fullmatch(f.s) or loose and BRIEF.fullmatch(f.s):
        return {"text": "", "write": tidy(f.orig())}
    m = BARE.match(f.s)
    return {"text": tidy(f.orig(m.end()) if m else f.orig()), "write": ""}


def stock(brief: str, group: bool, pick: Callable[[list[str]], str] = random.choice) -> str:
    s = split(brief).s
    if "cumple" in s:
        return "¡Feliz cumpleaños! Que te la pases increíble."
    if re.search(r"\bsalud", s):
        many = ["¡Hola a todos! ¿Cómo están?", "¡Hola! Paso a saludarlos, espero que estén muy bien.", "¡Qué onda a todos! ¿Cómo va todo?"]
        one = ["¡Hola! ¿Cómo estás?", "¡Hola! Paso a saludarte, espero que estés muy bien.", "¡Qué onda! ¿Cómo va todo?"]
        return pick(many if group else one)
    if re.search(r"\babrazo", s):
        return "¡Les mando un abrazo a todos!" if group else "¡Te mando un abrazo!"
    if re.search(r"\bfelicit", s):
        return "¡Muchas felicidades!"
    if re.search(r"\bagradec", s):
        return "¡Muchas gracias!"
    if re.search(r"\bdisculp", s):
        return "Oigan, una disculpa." if group else "Oye, una disculpa."
    return ""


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
        return None if MEDIA.search(rest.s) and not net else Letter(net or "whatsapp", named(dest)[0], group=True, **worded(rest, True))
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
    if MEDIA.search(head.s) or re.match(r"(?:me |que |cual|quien|cuant)", head.s) and says is None:
        return None
    if late and said is not None:
        said, head = said.sub(0, len(said.s[: late.start()].split())), Frase(head.n + said.n[len(said.s[: late.start()].split()) :], head.o + said.o[len(said.s[: late.start()].split()) :])
    comma = re.search(r" ,(?= )", head.s)
    if said is None and comma:
        head, said = cut(head, comma)
    start = next((i for i, w in enumerate(head.n) if w in ("a", "al", "para", "en") and (i == 0 or not re.fullmatch(r".*\b(?:hola|buenos|buenas) ?", " ".join(head.n[:i])) or "grupo" in head.n[i : i + 4] or "grupo" not in head.n[i:])), None)
    pre, dest = (head, Frase([], [])) if start is None else (head.sub(0, start), head.sub(start))
    last = LATE.search(dest.s) if dest.n and said is None and not v.startswith("pon") else None
    if last and re.search(r"\w+ \w", dest.s[: last.start()]):
        dest, said = cut(dest, last)
        said = Frase(last.group("x").split(), f.o[-len(last.group("x").split()) :])
    if dest.n:
        mid = re.search(rf" (?:un |una )?{NOUN}{'$' if said is not None else '(?= |$)'}", dest.s)
        dest = dest.sub(0, len(dest.s[: mid.start()].split())) if mid else dest
    to, grouped = named(dest)
    loose = False
    if said is None or not said.n:
        hi = re.match(rf"(?:un |una |el )?(?:{NOUN} )?(?:de |con |para )?(?P<x>.*)$", pre.s)
        x = pre.sub(pre.idx(hi.start("x"))) if hi and hi.group("x") else Frase([], [])
        if BRIEF.fullmatch(pre.s):
            said, loose = pre, True
        elif FRESH.fullmatch(x.s):
            said = x
        elif v.startswith("salud") and (noun or ch or via or group or late or v == "saludame"):
            said, loose = Frase(["saludos"], ["saludos"]), True
        elif not noun and not THAT.fullmatch(pre.s) and (group or ch or via):
            said = pre
    if not (noun or ch or via or group or late) and (said is None or not to or says is not None or dest.n[0] == "en" or MACHINE.search(plain(to))):
        return None
    words = worded(said, grouped, loose) if said is not None else {"text": "", "write": ""}
    if not net and words["text"] and not words["write"]:
        tail = TAIL.search(" " + plain(words["text"]))
        if tail:
            net, words["text"] = NETS[tail.group("net")], " ".join(words["text"].split()[: -2 if "el " not in tail.group() else -3])
    return Letter(net or "whatsapp", to[:LONG], group=grouped, **words)


def fill(letter: Letter, text: str) -> Letter | None:
    f = split(text)
    if not f.n or DROP.fullmatch(f.s):
        return None
    if letter.lacks == "text":
        m = ANSWER.match(f.s)
        rest = f.sub(len(f.s[: m.end()].split())) if m else f
        return replace(letter, **worded(rest if rest.n else f, letter.group))
    head, said = cut(f, SAYS.search(f.s) if not CALLED.search(f.s) else None)
    if not head.n:
        head, said = f, None
    to, grouped = named(head)
    to = re.sub(r"^(?:(?:el|la|los|las) )?(?:de|que) ", "", to, flags=re.IGNORECASE) or bare(head.orig())
    words = worded(said, letter.group or grouped) if said is not None and not (letter.text or letter.write) else {}
    return replace(letter, to=to[:LONG], group=letter.group or grouped, **words)


def unglue(letter: Letter, names: list[str]) -> Letter:
    if letter.text or letter.write or not letter.group or not letter.to:
        return letter
    f = split(letter.to)
    for name in sorted(names, key=len, reverse=True):
        known = split(name).n
        for skip in (0, 1):
            if known and f.n[skip : skip + len(known)] == known and len(f.n) > skip + len(known) and (not skip or f.n[0] in ("el", "la", "los", "las")):
                return replace(letter, to=name, **worded(f.sub(skip + len(known)), True))
    return letter
