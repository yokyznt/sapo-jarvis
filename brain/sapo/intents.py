import re

from .pc import norm

YOKISFY = r"yo(?:k|qu|c)i?s? ?f(?:y|i|ai|ay)"
PLAY = re.compile(r"\b(pon|ponme|ponle|pone|pones|pongas|reproduce|reproduceme|reproducir|toca|tocame|quiero escuchar|escuchar|play)\b")
STRONG = re.compile(r"\b(reproduce|reproduceme|reproducir|tocame|quiero escuchar|play)\b")
MUSICAL = re.compile(r"\b(cancion|canciones|rola|rolas|musica|tema|album|disco|playlist|lista|spotify|youtube|" + YOKISFY + r"|de|del|me gusta|favoritas|mix)\b")
NOT_MUSIC = re.compile(r"\b(temporizador|alarma|recordatorio|timer|volumen|siguiente|anterior|pausa|pausala|sigue|continua|video de|captura|nota|clima)\b")
NOISE = [
    r"\b(oye sapo|oye|sapo|sapito|porfa|por favor|bueno|eh|este|ahorita|ahora|rapido)\b",
    r"\babre (spotify|youtube|" + YOKISFY + r")( y)?\b",
    r"\b(en|desde|por|con) (el )?(spotify|youtube|" + YOKISFY + r")\b",
    r"\b(spotify|youtube|" + YOKISFY + r")\b",
    r"\b(pon|ponme|ponle|pone|pones|pongas|reproduce|reproduceme|reproducir|toca|tocame|quiero escuchar|escuchar|play|quiero|puedes|podrias)\b",
    r"\b(una|la|el|alguna|algo|unas|un|otra|las|los|mi)? ?(cancion|canciones|rola|rolas|musica|tema|temas)( de| del)?\b",
    r"\balgo (de|del)\b",
    r"\b(mi|mis|la|el|una|un|tu|tus)? ?(playlist|lista de reproduccion|lista|album|disco)( de| del| que se llama| llamada)?\b",
]


def platform(text: str) -> str:
    s = norm(text)
    if re.search(r"\b" + YOKISFY + r"\b", s):
        return "yokisfy"
    if "youtube" in s:
        return "youtube"
    if "spotify" in s:
        return "spotify"
    return ""


def music(text: str) -> dict | None:
    s = norm(text)
    if not PLAY.search(s) or NOT_MUSIC.search(s) or not (MUSICAL.search(s) or STRONG.search(s)):
        return None
    q = s
    for pattern in NOISE:
        q = re.sub(pattern, " ", q)
    q = re.sub(r"^\s*(y|de|del|a)\s+", " ", " ".join(q.split()))
    q = re.sub(r"\s+(y|de|del|en|a)\s*$", " ", q)
    q = " ".join(q.split())
    if len(q) < 2:
        return None
    return {"query": q, "where": platform(text)}


CONTROLS = (
    ("next", re.compile(r"\b(siguiente|la que sigue|otra cancion|otra rola|cambiale|salta(la)?|skip)\b")),
    ("previous", re.compile(r"\b(anterior|la de antes|regresa la (cancion|rola))\b")),
    ("stop", re.compile(r"\b(pausa(la)?|pausar|pausale|para la (musica|cancion|rola)|deten(la)?|quita la (musica|cancion|rola)|apaga la (musica|cancion|rola)|silencio)\b")),
    ("resume", re.compile(r"\b(sigue|continua|reanuda|quitale la pausa|quita la pausa|dale play|ponle play|play)\b")),
)
SHORT = re.compile(r"\b(musica|cancion|rola|spotify|" + YOKISFY + r"|pausa|siguiente|anterior|play)\b")


def control(text: str) -> str | None:
    s = norm(text)
    if len(s.split()) > 8 or music(text) is not None:
        return None
    for action, pattern in CONTROLS:
        if pattern.search(s) and (SHORT.search(s) or len(s.split()) <= 3):
            return action
    return None


ASKS_LIBRARY = re.compile(r"\b(que|cuales|cuantas|cuantos|dime|lista|ensename|tengo)\b.*\b(playlists?|listas|biblioteca|albumes|discos|artistas|guardad[oa]s?)\b")


def library_question(text: str) -> bool:
    s = norm(text)
    return bool(ASKS_LIBRARY.search(s)) and music(text) is None and not re.match(r"^(pon|ponme|reproduce|toca|abre)\b", s)
