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
    r"te odio|no sirves(?: para nada)?|callate (?:el hocico|la boca)|das asco|das pena|que asco (?:me )?das|nadie te quiere|"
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
THREAT = re.compile(r"\bte (?:voy a|vamos a) (?:borrar|desinstalar|apagar|eliminar|cambiar|matar|reemplazar)\b|\bya no te (?:quiero|necesito|soporto|aguanto)\b")
BLUE = re.compile(
    r"\b(?:estoy|me siento|ando|sigo) (?:\w+ ){0,2}?(?:triste|deprimid[oa]|mal|fatal|desanimad[oa]|agobiad[oa]|destrozad[oa])\b|"
    r"\bme siento (?:muy |tan |bien )?sol[oa]\b|"
    r"\b(?:se murio|murio|fallecio) mi\b|\bmi \w+ (?:se murio|murio|fallecio)\b|\b(?:me corto|me termino|me dejo) mi (?:novi[oa]|pareja|espos[oa])\b|"
    r"\b(?:termine|cortamos|corte) con mi (?:novi[oa]|pareja|espos[oa])\b|\breprobe\b|\bme corrieron\b|\btengo ganas de llorar\b|\bestoy llorando\b|\btuve un (?:mal|pesimo) dia\b"
)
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
        return "insult"
    if THREAT.search(t):
        return "threat"
    if SORRY.search(t):
        return "sorry"
    if BLUE.search(t):
        return "blue"
    if LOVE.search(t):
        return "love"
    if FUNNY.search(t):
        return "funny"
    return ""


@dataclass(frozen=True)
class Feeling:
    key: str = ""
    mood: str = "sarcastic"
    times: int = 0


class Temper:
    def __init__(self, clock: Callable[[], float] = time.monotonic, lasts: float = 300.0, turns: int = 3) -> None:
        self.clock = clock
        self.lasts = lasts
        self.turns = turns
        self.insults = 0
        self.left = 0
        self.until = 0.0

    def mad(self) -> bool:
        if self.left <= 0 or self.clock() >= self.until:
            self.insults = 0
            self.left = 0
        return self.left > 0

    def feel(self, text: str, tender: bool = False) -> Feeling:
        heard = hears(text)
        mad = self.mad()
        if heard == "insult":
            self.insults += 1
            self.left = self.turns
            self.until = self.clock() + self.lasts
            if tender:
                return Feeling("hurt", "sad", self.insults)
            return Feeling("insult" if self.insults == 1 else "insult_again", "angry", self.insults)
        if heard == "sorry":
            self.insults = self.left = 0
            return Feeling("sorry", "happy") if mad else Feeling()
        if heard == "threat":
            return Feeling("threat", "scared")
        if heard == "blue":
            return Feeling("blue", "sad")
        if heard == "love":
            self.insults = self.left = 0
            return Feeling("love", "happy")
        if mad:
            self.left -= 1
            return Feeling("grudge", "annoyed", self.insults)
        if heard == "funny":
            return Feeling("funny", "laugh")
        return Feeling()
