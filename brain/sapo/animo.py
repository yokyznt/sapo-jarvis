import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from .personality import fold

INSULT = (
    r"pendej[oa]s?|idiota|estupid[oa]|imbecil|inutil|tont[oa]|mens[oa]|babos[oa]|tarad[oa]|brut[oa]|burr[oa]|nac[oa]|"
    r"put[oa]|culer[oa]|ojete|mamon|pelotud[oa]|bolud[oa]|gilipollas|cabron|asqueros[oa]|patetic[oa]|"
    r"fe[oa]|gord[oa]|apestos[oa]|ridicul[oa]|malparid[oa]|hijueputa|gonorrea|conchetumare|culiao"
)
THING = r"basura|porqueria|mierda|asco|estorbo|animal|fracaso|inservible"
STRONG = re.compile(
    r"\b(?:chinga(?:s|te)? (?:a )?tu madre|chingate|vete a la (?:verga|chingada|mierda|goma)|me cagas|me caes (?:muy )?(?:mal|gordo)|"
    r"te odio|no sirves(?: para nada)?|callate (?:el hocico|la boca)|das asco|das pena|que asco (?:me )?das|"
    r"(?:pinche|maldito|estupido|puto|pendejo|jodido) (?:sapo|rana|bicho|animal|bot))\b"
)
AIMED = re.compile(
    rf"\b(?:eres|sos|te ves|pareces)\b(?:\s+\S+){{0,3}}?\s+(?:{INSULT}|{THING})\b|"
    rf"\bestas\b(?:\s+(?:muy|bien|re|todo|toda|bastante|mas))*\s+(?:{INSULT})\b|"
    rf"\b(?:sapo|sapito)\s+(?:(?:muy|tan|bien|mas|todo|de)\s+)?(?:{INSULT}|mierda)\b|\b(?:{INSULT})\s+(?:sapo|sapito|rana)\b"
)
ALONE = re.compile(rf"^(?:(?:ay|ya|que|pinche|maldito|muy|bien|un|una|oye|sapo|wey|pues|grandisimo|callate)\s+)*(?:{INSULT})(?:\s+(?:sapo|wey|este|de mierda))*$")
ABOUT = re.compile(r"\b(?:que significa|como se dice|que es|que quiere decir|traduce|define|sinonimo|soy|me siento|me dijo|me dijeron|le dije|no eres|no estas|no es)\b")
SORRY = re.compile(r"\b(?:perdon|perdona|perdoname|disculpa|disculpame|lo siento|sorry|me pase|no te enojes|era broma|es broma|hagamos las paces|contentate)\b")
LOVE = re.compile(r"\b(?:te quiero|te amo|te adoro|eres el mejor|eres lo maximo|eres genial|eres increible|que lindo eres|estas bien lindo|que bonito eres|me caes bien|buen sapo|gracias sapo|gracias sapito)\b")
THREAT = re.compile(r"\bte (?:voy a|vamos a) (?:borrar|desinstalar|apagar|eliminar|cambiar|matar|reemplazar)\b")
DUMPED = re.compile(r"\b(?:ya no te (?:quiero|necesito|soporto|aguanto)|nadie te quiere|no te quiero|no me importas|te voy a (?:dejar|abandonar)|prefiero a (?:alexa|siri|cortana|chatgpt|otro))\b")
FOOD = r"(?:comida|comer|galletas?|moscas?|fresas?|manzanas?|sushi|botana|premio|snack|croquetas?|bocadillo|postre|cena|desayuno|lonche)"
FEED = re.compile(
    rf"^(?:(?:oye|ey|hey|va|ya|bueno|mira|perdon|sapo|sapito)\s+)*(?:(?:toma|ten|come(?:te)?|te (?:doy|traje|traigo|regalo|compre|invito)|aqui (?:tienes|esta)|quieres)\b(?:\s+(?:tu|una?|unas|algo|de|esta|la|el|otra|mas|poco|poquita|rica|sapo|sapito))*\s+{FOOD}|come algo|a comer|ya come)"
    r"(?:\s+(?:sapo|sapito|para ti|porfa|anda|ya|pues))*$"
)
BLUE = re.compile(
    r"\b(?:estoy|me siento|ando|sigo) (?:\w+ ){0,2}?(?:triste|deprimid[oa]|mal|fatal|desanimad[oa]|agobiad[oa]|destrozad[oa])\b|"
    r"\bme siento (?:muy |tan |bien )?sol[oa]\b|"
    r"\b(?:se murio|murio|fallecio) mi\b|\bmi \w+ (?:se murio|murio|fallecio)\b|\b(?:me corto|me termino|me dejo) mi (?:novi[oa]|pareja|espos[oa])\b|"
    r"\b(?:termine|cortamos|corte) con mi (?:novi[oa]|pareja|espos[oa])\b|\breprobe\b|\bme corrieron\b|\btengo ganas de llorar\b|\bestoy llorando\b|\btuve un (?:mal|pesimo) dia\b"
)
TEASE = re.compile(r"\b(?:a?(?:ja){2,}j?a*|(?:js){2,}j?|xd+|es broma|cotorreo)\b")
HAHA = r"(?:a?(?:ja){2,}j?a*|(?:je){2,}j?e*|(?:ji){2,}j?i*|a?(?:ha){2,}h?|(?:js){2,}j?|ja(?:[\s,]+ja)+)"
LAUGH = re.compile(rf"[¡\s]*\b{HAHA}\b[\s,.!…]*", re.I)
GAG = re.compile(rf"[\s,;]*¡?\b(?:{HAHA}|x+d+)\b[\s,.!…]*", re.I)
SERIOUS = ("insult", "insult_again", "hurt", "grudge", "mope", "dumped", "threat", "blue")
FUNNY = re.compile(r"\b(?:a?(?:ja){3,}j?a*|xd+|me muero de risa|que risa)\b")


def flat(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", fold(text)).split())


def insulted(text: str) -> bool:
    t = flat(text)
    if ABOUT.search(t):
        return False
    return bool(STRONG.search(t) or AIMED.search(t) or ALONE.match(t))


def hears(text: str) -> str:
    t = flat(text)
    if insulted(text):
        return "funny" if TEASE.search(t) else "insult"
    if THREAT.search(t):
        return "threat"
    if DUMPED.search(t):
        return "dumped"
    if SORRY.search(t):
        return "sorry"
    if BLUE.search(t):
        return "blue"
    if LOVE.search(t):
        return "love"
    if FUNNY.search(t):
        return "funny"
    return ""


def feeds(text: str) -> bool:
    return bool(FEED.match(flat(text)))


def unlaugh(text: str) -> str:
    def swap(m: re.Match[str]) -> str:
        before, after = text[: m.start()].rstrip(), text[m.end() :].strip()
        if not before:
            return ""
        if re.search(r"[.!…]", m.group(0)):
            return " " if before[-1] in ".!?…" else ". "
        return ", " if after and "," in m.group(0) else " "

    if not GAG.search(text):
        return text
    out = " ".join(GAG.sub(swap, text).split())
    out = re.sub(r"\s+([,.!?…;:])", r"\1", out)
    out = re.sub(r"[,;](?=[.!?…])|(?<=[.!?…])[,;]", "", out)
    out = re.sub(r"^[\s,.;:!?…]+", "", out)
    if not re.search(r"\w", out):
        return ""
    return out[:1].upper() + out[1:] if text.lstrip("¡¿ ")[:1].isupper() else out


def calm(text: str, keep: bool = False) -> tuple[str, bool]:
    found = LAUGH.search(text) if keep else None
    if found is None:
        return unlaugh(text), False
    laugh = re.sub(r"\w{7,}", lambda m: m.group(0)[:6], found.group(0).strip())
    bits = (unlaugh(text[: found.start()]), laugh, unlaugh(text[found.end() :]))
    return " ".join(b for b in bits if b), True


TIC = re.compile(r",\s*(?:carnal|compa|bro)\b(?=\s*(?:[,.;:!?…]|$))", re.IGNORECASE)
TAG = re.compile(r",\s*ya(?=\s*(?:[.;!?…]|$))", re.IGNORECASE)
WEY = re.compile(r"(?:\b(?P<noun>este?|ese|est[ao]s|es[ao]s|un|unos|el|los|al|del|otro|otros|cada|ning[uú]n|alg[uú]n|cu[aá]l|muy|bien|tan|m[aá]s|qu[eé]|seas|eres|soy|es|pinche|pobre)\s+)?\b(?:w[eé]y|g[üu]ey)(?:e?s)?\b", re.IGNORECASE)


def unwey(text: str) -> str:
    if not WEY.search(text):
        return text
    out = WEY.sub(lambda m: m.group(0) if m.group("noun") else "\0", text)
    if "\0" not in out:
        return text
    out = re.sub(r"(?:\s*,)?\s*\0(?=\s*[,.;:!?…]|\s*$)", "", out)
    out = re.sub(r"\0\s*", "", out)
    out = re.sub(r"^([\s¡¿]*)[,.;:…]+\s*", r"\1", " ".join(out.split()))
    out = re.sub(r"([.!?…])\s*[,;:]\s*", r"\1 ", out)
    out = re.sub(r"([¡¿])\s*[,;:]\s*", r"\1", out)
    out = re.sub(r"[¡¿]\s*[!?]+", "", out).strip()
    if not re.search(r"\w", out):
        return ""
    if text.lstrip("¡¿ ")[:1].isupper():
        i = next(i for i, c in enumerate(out) if c.isalnum())
        out = out[:i] + out[i].upper() + out[i + 1 :]
    return re.sub(r"([.!?…]\s+[¡¿]*)([a-záéíóúñ])", lambda m: m.group(1) + m.group(2).upper(), out)


class Giggle:
    def __init__(self, gap: int = 6, close: int = 2, tics: int = 4) -> None:
        self.tics = tics
        self.quiet = tics
        self.gap = gap
        self.close = close
        self.since = gap
        self.open = False
        self.done = False

    def start(self, heard: str = "") -> None:
        self.since += 1
        self.quiet += 1
        self.done = False
        self.open = heard not in SERIOUS and self.since > (self.close if heard == "funny" else self.gap)

    def shut(self) -> None:
        self.open = False

    def mood(self, mood: str) -> str:
        if mood != "laugh":
            return mood
        if not self.open:
            return "happy"
        self.since = 0
        return mood

    def text(self, text: str) -> str:
        out, laughed = calm(re.sub(r"^\s*[-–—_*#]{2,}\s*", "", text), self.open and not self.done)
        if laughed:
            self.done = True
            self.since = 0
        return TIC.sub(self.tic, TAG.sub("", unwey(out)))

    def tic(self, m: re.Match[str]) -> str:
        if self.quiet <= self.tics:
            return ""
        self.quiet = 0
        return m.group(0)


@dataclass(frozen=True)
class Feeling:
    key: str = ""
    mood: str = "sarcastic"
    times: int = 0


MAD = 1200.0
GLOOM = 600.0
SCARED = 120.0
LOVED = 120.0


class Temper:
    def __init__(self, clock: Callable[[], float] = time.monotonic, lasts: float = MAD) -> None:
        self.clock = clock
        self.lasts = lasts
        self.name = ""
        self.until = 0.0
        self.sore = False
        self.insults = 0

    def clear(self) -> None:
        self.name = ""
        self.until = 0.0
        self.sore = False
        self.insults = 0

    def hold(self, name: str, seconds: float, sore: bool = False) -> None:
        self.name = name
        self.until = self.clock() + seconds
        self.sore = sore

    def humor(self) -> tuple[str, float]:
        left = self.until - self.clock()
        if self.name and left <= 0:
            self.clear()
        return self.name, max(0.0, left) if self.name else 0.0

    def fed(self) -> str:
        name, _ = self.humor()
        self.clear()
        return name

    def feel(self, text: str, tender: bool = False) -> Feeling:
        heard = hears(text)
        name, _ = self.humor()
        if heard == "insult":
            self.insults += 1
            if tender:
                self.hold("sad", GLOOM, True)
                return Feeling("hurt", "sad", self.insults)
            self.hold("angry", self.lasts, True)
            return Feeling("insult" if self.insults == 1 else "insult_again", "angry", self.insults)
        if heard == "sorry":
            sore = self.sore
            if sore:
                self.clear()
            return Feeling("sorry", "happy") if sore else Feeling()
        if heard == "threat":
            if name != "angry":
                self.hold("scared", SCARED)
            return Feeling("threat", "scared")
        if heard == "dumped":
            self.hold("sad", GLOOM, True)
            return Feeling("dumped", "sad")
        if heard == "blue":
            self.hold("sad", GLOOM)
            return Feeling("blue", "sad")
        if heard == "love":
            self.clear()
            self.hold("love", LOVED)
            return Feeling("love", "happy")
        if name == "angry":
            return Feeling("grudge", "annoyed", self.insults)
        if name == "sad" and self.sore:
            return Feeling("mope", "sad", self.insults)
        if heard == "funny":
            return Feeling("funny", "happy")
        return Feeling()
