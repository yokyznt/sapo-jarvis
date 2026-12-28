import re

from .ambient import fold

CALL = r"(?:oye|ey|hey|ya|sapo|sapito|jarvis|wey|we|guey|porfa|por favor|porfavor|please|un rato|un momento|ahorita|tantito|un poco|poquito|mejor|bueno|ok|no|y|pues|carnal|bro|gracias|plis|un ratito|cabron|pendejo|pinche sapo|no manches|no mames|ya no quiero nada|amigo|a la verga|alv|vv)"
SHUT = (
    r"(?:callate|calladito|callado|callese|calla|quedate (?:callad[oa]|en silencio)|callate (?:el hocico|la boca|la trompa)|cierra (?:la boca|el hocico|el pico|la trompa)"
    r"|(?:guarda|haz|hazme) silencio|guardes silencio|silencio|estate (?:callado|en silencio)|(?:deja|para) de (?:hablar|platicar|decir cosas)|(?:no|ya no) (?:hables|digas nada|me hables|platiques)(?: mas)?|no hables mas"
    r"|(?:deja|para) de (?:oir|escuchar)(?:me)?|(?:no|ya no) (?:me )?(?:escuches|oigas)(?: mas)?|(?:deja|para) de estar (?:hablando|oyendo|escuchando)(?:me)?|que (?:te calles|se calle)|(?:te (?:puedes|podrias) callar|(?:puedes|podrias) callarte)|sh+|chi+ton|shush)"
)
WISH = r"(?:(?:quiero|necesito|te pido) que (?:te calles|guardes silencio|no hables|dejes de (?:hablar|escuchar)(?:me)?|estes callado))"
ORDER = re.compile(rf"(?:{CALL} )*(?:{SHUT}|{WISH})(?: (?:{CALL}|{SHUT}))*")
SHOUT = re.compile(r"\b(?:callate|guarda silencio|haz silencio|cierra (?:la boca|el hocico)|deja de hablar|ya no hables|para de hablar)\b")
BACK = re.compile(rf"(?:{CALL} )*(?:puedes hablar|habla(?:me)?(?: otra vez| de nuevo)?|vuelve a hablar(?:me)?|te puedes destapar|despierta)(?: {CALL})*")


def flat(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", fold(text)).split())


def calla(text: str) -> bool:
    return ORDER.fullmatch(flat(text)) is not None


def shouted(text: str, said: str = "") -> bool:
    return SHOUT.search(flat(text)) is not None and SHOUT.search(flat(said)) is None


def closes(text: str, said: str = "") -> bool:
    if calla(text):
        return True
    found = SHOUT.search(flat(text)) if shouted(text, said) else None
    return found is not None and calla(flat(text)[found.start() :])


def speaks(text: str) -> bool:
    return BACK.fullmatch(flat(text)) is not None
