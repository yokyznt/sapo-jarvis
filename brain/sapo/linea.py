import asyncio
import html
import logging
import re
import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

from .facts import DAYS, plain

log = logging.getLogger("sapo.linea")

Get = Callable[..., Awaitable[Any]]

WEB = "https://www.bing.com/search"
NEWS = "https://www.bing.com/news/search"
TOP = "https://news.google.com/rss"
WIKI = "https://es.wikipedia.org/w/api.php"
BANK = "https://api.frankfurter.dev/v1/latest"
RATES = "https://open.er-api.com/v6/latest/"
COINS = "https://api.coingecko.com/api/v3/simple/price"

LEAD = r"(?:(?:oye|sapo|sapito|y|pero|a ver|wey|bueno|entonces|porfa|por favor|me|nos|puedes|podrias|quiero que|necesito que|ocupo que|quisiera que|ayudame a|dime|sabes)\s+)*"
NET = r"(?:en (?:linea|internet|la web|la red|google)|por internet|online)"
LOOK = re.compile(rf"^{LEAD}(?:investig\w+|averigu\w+|consult(?:a|ame|ar|es)|checa(?:me)? {NET}|(?:busc\w+|busqu\w+) {NET})\s+(.+)$")
TAIL = re.compile(rf"^{LEAD}(?:busc\w+|busqu\w+|checa(?:me)?) (.+?) {NET}$")
LATER = re.compile(rf"^{LEAD}(.+?) (?:y |me lo )?(?:(?:buscal|investigal|averigual|checal|consultal)[oa]|googlealo)(?: (?:{NET}|porfa|por favor))*$")
QUESTION = r"(?:a )?(?:cuant[oa]s?|quien(?:es)?|cual(?:es)?|cuando|donde|como (?:quedo|quedaron|va)|que (?:hora|dia|fecha|paso)|a que hora|si)"
FIND = re.compile(rf"^{LEAD}(?:busca(?:me)?|checa(?:me)?|buscar|busques) ({QUESTION}\b.+)$")
AGAIN = re.compile(rf"^{LEAD}(?:(?:si|va|dale|ok|okay|orale|simon|claro|pues)\s+)*(?:buscal[oa]|investigal[oa]|averigual[oa]|checal[oa]|consultal[oa]|googlealo)(?: (?:{NET}|porfa|por favor|wey))*$")
YES = re.compile(r"^(?:si|va|dale|ok|okay|orale|simon|claro|andale|sale|arre)(?: (?:si|va|dale|porfa|por favor|wey|sapo))*$")
OFFER = re.compile(r"\b(?:investig\w+|lo busco|buscarlo|busque|averigu\w+)\b")
MINE = re.compile(r"\b(?:mi|mis|tu|tus|yo|nuestr[oa]s?|hermes|claude|codex|pena|eso|esto|ese|esa|aqui)\b")
ROLES = r"(?:presidente|presidenta|gobernador|gobernadora|alcalde|alcaldesa|papa|rey|reina|campeon|campeona|lider|goleador|dueno|duena|ceo|director tecnico|entrenador|tecnico)"
LIVE = re.compile(
    rf"^{LEAD}(?:"
    r"(?:en |a )?cuanto (?:cuesta|cuestan|vale|valen|esta|estan|sale|salen) (?:hoy |ahorita )?(?:el|la|los|las|un|una|unos|unas)\b"
    r"|(?:que|cual es el|el|dame el) precio (?:tiene|del?|de la)\b"
    r"|quien(?:es)? (?:gano|ganaron|va ganando|juega|juegan)\b"
    r"|como (?:quedo|quedaron) (?:el|la|los|las) \w+"
    r"|(?:cuando|a que hora|contra quien) (?:juega|juegan|sale|salen|se estrena|estrenan)\b"
    rf"|quien es (?:el|la) (?:actual |nuev[oa] )?{ROLES}\b"
    r"|(?:que|cuales son las|dame las|hay|cuentame las) (?:ultimas )?noticias\b"
    r"|(?:cual(?:es)? (?:es|son|fue|fueron)|quien(?:es)? (?:es|son|fue|fueron)|que (?:pelicula|cancion|equipo|juego|serie|pais|artista|celular)) .*\b(?:(?:de|en) este (?:ano|mes)|de esta semana|actualmente|mas recientes?|mas nuev[oa]s?|en 20[2-9]\d|del? 20[2-9]\d)\b"
    r")"
)
PAGE = re.compile(r"\b(?:volumen|brillo|bateria|pantalla|temporizador|abr\w+|pagina|chrome|brave|edge|firefox|opera|navegador|youtube|spotify|descargas|documentos|escritorio|archivo|carpeta)\b")
NEWSY = re.compile(r"\bnoticias\b")
TIMELESS = re.compile(r"^(?:que (?:es|son|significa)|cuanto (?:miden?|pesan?)|cuantos (?:habitantes|anos)|quien(?:es)? (?:invento|creo|fue|pinto|escribio|descubrio)|donde (?:queda|esta))\b")
EMPTY = frozenset(
    "a al cual cuales cuando cuanta cuantas cuanto cuantos de del donde el en es esta estan este estos esta hay hoy la las lo los me o para por que quien quienes se si son su sus tiene tienen un una unos unas y ya ahorita ahora actualmente sobre hora sale cuesta cuestan vale valen gano".split()
)
SWAPS = (
    (re.compile(r"^(?:a |en )?cuanto (?:cuestan?|valen?|esta|estan|salen?) (?:hoy |ahorita )?"), "precio mexico"),
    (re.compile(r"^(?:que |cual es el |el )?precio (?:tienen? |del? |de la )?"), "precio mexico"),
    (re.compile(r"^cuant[oa]s (?:habitantes|personas|gente) (?:tiene|hay en|viven en) "), "poblacion"),
    (re.compile(r"^cuant[oa] (?:gente|poblacion) (?:tiene|hay en|vive en) "), "poblacion"),
    (re.compile(r"^cuanto miden? "), "altura metros"),
    (re.compile(r"^cuantos anos tiene "), "edad nacimiento"),
    (re.compile(r"^quien(?:es)? (?:invento|inventaron|creo) "), "inventor historia"),
    (re.compile(r"^quien(?:es)? (?:gano|ganaron) "), "ganador"),
    (re.compile(r"^como (?:quedo|quedaron) "), "resultado partido"),
    (re.compile(r"^(?:cuando|a que hora|contra quien) (?:juega|juegan) "), "proximo partido"),
    (re.compile(r"^cuando (?:sale|salen|se estrena|estrenan) "), "fecha de estreno"),
    (re.compile(r"^(?:quien(?:es)?|cual(?:es)?|que|donde|como|cuando) (?:es|son|esta|estan|fue) "), ""),
    (re.compile(r"^(?:cuant[oa]s?|cual|que|como|cuando|donde|si) "), ""),
)
NOISE = ("rae.es", "wordreference", "diccionario", "definicion", "significado", "smugmug", "conjuga", "linguee", "spanish")
UNSAFE = re.compile(r"^(?:[\d.:\[\]a-f]+|localhost|.*\.(?:local|internal|lan))$")

MONEY = {
    "USD": ("dólar", "dólares", r"dolar(?:es)?(?: (?:americanos?|estadounidenses?|de estados unidos))?"),
    "CAD": ("dólar canadiense", "dólares canadienses", r"dolar(?:es)? (?:canadienses?|de canada)"),
    "AUD": ("dólar australiano", "dólares australianos", r"dolar(?:es)? (?:australianos?|de australia)"),
    "EUR": ("euro", "euros", r"euros?"),
    "GBP": ("libra esterlina", "libras esterlinas", r"libras? (?:esterlinas?|inglesas?|britanicas?)"),
    "JPY": ("yen", "yenes", r"yen(?:es)?(?: japones(?:es)?)?"),
    "CNY": ("yuan", "yuanes", r"yuan(?:es)?(?: chinos?)?"),
    "KRW": ("won", "wones", r"won(?:es|s)?(?: coreanos?)?"),
    "CHF": ("franco suizo", "francos suizos", r"francos? suizos?"),
    "BRL": ("real brasileño", "reales brasileños", r"real(?:es)? (?:brasilen[oa]s?|de brasil)"),
    "COP": ("peso colombiano", "pesos colombianos", r"pesos? (?:colombianos?|de colombia)"),
    "ARS": ("peso argentino", "pesos argentinos", r"pesos? (?:argentinos?|de argentina)"),
    "CLP": ("peso chileno", "pesos chilenos", r"pesos? (?:chilenos?|de chile)"),
    "PEN": ("sol peruano", "soles peruanos", r"sol(?:es)? (?:peruanos?|de peru)"),
    "GTQ": ("quetzal", "quetzales", r"quetzal(?:es)?"),
    "BTC": ("bitcoin", "bitcoins", r"bitcoins?|btc"),
    "ETH": ("ethereum", "ethereums", r"ethereums?|ether|eth"),
    "MXN": ("peso", "pesos", r"pesos?(?: (?:mexicanos?|mx|de mexico))?|varos?|mxn"),
}
COIN = {"BTC": "bitcoin", "ETH": "ethereum"}
CENTS = frozenset({"MXN", "USD", "CAD", "AUD"})
BANKED = frozenset({"USD", "CAD", "AUD", "EUR", "GBP", "JPY", "CNY", "KRW", "CHF", "BRL", "MXN"})
SMALL = {w: i for i, w in enumerate("cero un dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte".split())}
SMALL |= {"uno": 1, "una": 1, "medio": 0.5}
SMALL |= {f"veinti{w}": 20 + i for i, w in enumerate("un dos tres cuatro cinco seis siete ocho nueve".split(), 1)}
SMALL |= {w: 30 + 10 * i for i, w in enumerate("treinta cuarenta cincuenta sesenta setenta ochenta noventa".split())}
SMALL |= {"cien": 100, "ciento": 100, "quinientos": 500, "setecientos": 700, "novecientos": 900}
SMALL |= {f"{w}cientos": 100 * i for w, i in (("dos", 2), ("tres", 3), ("cuatro", 4), ("seis", 6), ("ocho", 8))}
WORD = "|".join(sorted((*SMALL, "mil", "millon", "millones"), key=len, reverse=True))
AMOUNT = rf"(?:\d[\d,]*(?:\.\d+)?|{WORD})(?:\s+(?:y\s+)?(?:\d[\d,]*(?:\.\d+)?|{WORD}))*"
CODES = "|".join(f"(?P<{c}>{MONEY[c][2]})" for c in sorted(MONEY, key=lambda c: c in ("USD", "MXN")))
CASH = re.compile(rf"(?:\b(?P<amount>{AMOUNT})\s+(?:de\s+)?)?\$?\b(?:{CODES})\b")
FILLER = frozenset(
    "a al ahora ahorita actual actualmente anda asi averigua averiguame buscar busca buscame cambio como convertir convierte convierteme cotiza cotizacion cual cuando cuanta cuanto cuantos con contra dame de del dia dime el en"
    " equivale equivalen es esta estan frente google hoy internet investiga investigame investigues investigar la linea los me moneda nacional oye pasa pasame por porfa favor precio puedes que quiero respecto sapo sapito saber se serian seria sale son"
    " consulta consultame checa checame tipo valor vale valen valdria cuesta cuestan y wey web necesito podrias un el".split()
)
ASKED = re.compile(r"\b(?:cuant[oa]s?|a como|tipo de cambio|precio|cotiza\w*|valor|conviert\w*|convertir|pasa(?:me)?|equivalen?|investig\w+|averigu\w+|consulta\w*|busca\w*|checa\w*)\b")


def flat(text: str) -> str:
    text = re.sub(r"[¿?¡!;:\"'()]|[.,](?!\d)", " ", plain(text))
    return " ".join(text.split())


def quantity(raw: str) -> float:
    total = part = 0.0
    for w in raw.replace(",", "").split():
        if w == "y":
            continue
        if w == "mil":
            total, part = total + (part or 1) * 1000, 0.0
        elif w.startswith("millon"):
            total, part = (total + part or 1) * 1_000_000, 0.0
        else:
            part += SMALL[w] if w in SMALL else float(w)
    return total + part


def exchange(text: str) -> tuple[float, str, str] | None:
    s = flat(text)
    if not ASKED.search(s):
        return None
    found = []
    for m in CASH.finditer(s):
        code = next(c for c in MONEY if m.group(c))
        found.append((code, quantity(m.group("amount")) if m.group("amount") else None))
    left = [w for w in CASH.sub(" ", s).split() if w not in FILLER]
    if left or not found or len(found) > 2 or all(c == "MXN" for c, _ in found):
        return None
    if len(found) == 1:
        found.append(("MXN", None))
    (a, n), (b, k) = found
    if n is None and (k is not None or a == "MXN" or re.search(r"\bcuant[oa]s\b", s)):
        a, n, b = b, k, a
    return (n or 1.0, a, b) if a != b else None


def digits(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f}"
    if value >= 1:
        return f"{value:.2f}".removesuffix(".00")
    return f"{value:.4f}".rstrip("0")


def money(n: float, code: str) -> str:
    one, many = MONEY[code][:2]
    if n == 1:
        return f"{'una' if code == 'GBP' else 'un'} {one}"
    whole, cents = divmod(round(n * 100), 100)
    if code in CENTS and cents and 1 <= n < 1000:
        return f"{whole} {one if whole == 1 else many} con {cents} {'centavo' if cents == 1 else 'centavos'}"
    return f"{digits(n)} {many}"


async def rate(get: Get, a: str, b: str) -> tuple[float, date | None]:
    if a in COIN or b in COIN:
        coin, other = (a, b) if a in COIN else (b, a)
        if other in COIN:
            found = await get(COINS, {"ids": f"{COIN[a]},{COIN[b]}", "vs_currencies": "usd"})
            return found[COIN[a]]["usd"] / found[COIN[b]]["usd"], None
        price = (await get(COINS, {"ids": COIN[coin], "vs_currencies": other.lower()}))[COIN[coin]][other.lower()]
        return (float(price) if coin == a else 1 / float(price)), None
    if a in BANKED and b in BANKED:
        try:
            found = await get(BANK, {"base": a, "symbols": b})
            return float(found["rates"][b]), date.fromisoformat(found["date"])
        except (httpx.HTTPError, OSError, KeyError, TypeError, ValueError) as e:
            log.info("cambio de respaldo: %s", type(e).__name__)
    return float((await get(RATES + a, {}))["rates"][b]), None


async def convert(get: Get, n: float, a: str, b: str, today: date) -> str:
    value, day = await rate(get, a, b)
    said = money(n, a)
    out = f"{said[:1].upper()}{said[1:]} {'son' if n != 1 else 'está en'} {money(value * n, b)}"
    if day is not None and 1 < (today - day).days < 8:
        out += f", según el cierre del {DAYS[day.weekday()]}"
    return out + "."


def wants(text: str) -> str:
    s = flat(text)
    if exchange(text):
        return s
    m = LOOK.match(s) or TAIL.match(s) or FIND.match(s) or (LATER.match(s) if re.match(rf"^{LEAD}{QUESTION}\b", s) else None)
    if m:
        return "" if PAGE.search(m.group(1)) else re.sub(rf"^{NET} | {NET}$", "", m.group(1)).strip()
    if LIVE.match(s) and not MINE.search(s) and not PAGE.search(s):
        return re.sub(rf"^{LEAD}", "", s)
    return ""


def repeats(text: str, offered: str) -> bool:
    s = flat(text)
    return bool(AGAIN.match(s) or YES.match(s) and OFFER.search(flat(offered)))


def keys(query: str) -> str:
    s, more = flat(query), ""
    for pattern, extra in SWAPS:
        out = pattern.sub("", s, count=1)
        if out != s:
            s, more = out, extra
            break
    s = re.sub(r"^(?:(?:el|la|los|las|un|una|del|de) )+|\b(?:hoy|ahorita|actualmente|actual)\b ?", "", s).strip() or s
    return f"{s} {more}".strip()


def tidy(raw: str) -> str:
    raw = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(raw)))
    return re.sub(r"\s+", " ", raw).strip()


def day_of(raw: str) -> date | None:
    try:
        return parsedate_to_datetime(raw).date()
    except (TypeError, ValueError):
        return None


def entries(xml: str, news: bool) -> list[dict[str, Any]]:
    out = []
    for item in re.findall(r"(?s)<item>(.*?)</item>", xml or ""):
        got = {k: tidy((re.search(rf"(?s)<{k}>(.*?)</{k}>", item) or ["", ""])[1]) for k in ("title", "description", "link", "pubDate")}
        link = parse_qs(urlsplit(got["link"]).query).get("url", [got["link"]])[0] if "apiclick" in got["link"] else got["link"]
        out.append({"title": got["title"], "text": got["description"], "link": link, "day": day_of(got["pubDate"]) if news else None})
    return out


def terms(query: str) -> set[str]:
    return {w for w in flat(query).split() if w not in EMPTY and (len(w) > 2 or w.isdigit())}


def score(item: dict[str, Any], want: set[str], today: date) -> float:
    words = set(re.findall(r"\w+", plain(f"{item['title']} {item['text']} {item.get('more', '')}")))
    hit = sum(1.0 for w in want if w in words or w.rstrip("s") in words)
    if any(n in plain(f"{item['link']} {item['title']}") for n in NOISE):
        return 0.0
    if hit and item["day"] is not None:
        hit += max(0.0, 0.6 - (today - item["day"]).days / 200)
    return hit


def pick(blocks: list[str], want: set[str], room: int = 320) -> str:
    best, top = "", 0.0
    for b in blocks[:400]:
        if not 25 < len(b) < 900:
            continue
        words = set(re.findall(r"\w+", plain(b)))
        value = sum(1.0 for w in want if w in words) + (0.8 if re.search(r"\d", b) else 0) + (0.7 if "$" in b else 0)
        if value > top:
            best, top = b, value
    return best[:room] if top >= 1.8 else ""


def passage(page: str, want: set[str]) -> str:
    page = re.sub(r"(?s)<(script|style|svg|nav|header|footer|form|aside)\b.*?</\1>", " ", page[:400_000])
    return pick([tidy(b) for b in re.findall(r"(?s)<(?:p|li|td|h1|h2|h3)\b[^>]*>(.*?)</(?:p|li|td|h1|h2|h3)>", page)], want)


def safe(link: str) -> bool:
    try:
        u = urlsplit(link)
    except ValueError:
        return False
    return u.scheme == "https" and "." in (u.hostname or "") and not UNSAFE.match(u.hostname or "")


async def soft(job: Awaitable[Any], wait: float, empty: Any) -> Any:
    try:
        return await asyncio.wait_for(job, wait)
    except (httpx.HTTPError, httpx.InvalidURL, OSError, KeyError, TypeError, ValueError) as e:
        log.info("una fuente no contestó: %s", type(e).__name__)
        return empty


async def nothing() -> list[dict[str, Any]]:
    return []


async def feed(get: Get, url: str, params: dict[str, Any], news: bool) -> list[dict[str, Any]]:
    return entries(await get(url, params, "text"), news)


async def wiki(get: Get, query: str, want: set[str]) -> list[dict[str, Any]]:
    found = await get(WIKI, {"action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 2, "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 2, "format": "json"})
    out = []
    for p in sorted((found.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 9)):
        body = tidy(p.get("extract") or "").replace("\u200b", "")
        if body:
            more = pick(re.split(r"(?<=[.;])\s+", body[260:]), want)
            out.append({"title": f"Wikipedia, {p['title']}", "text": body[:260], "link": "", "day": None, "more": more})
    return out


def line(item: dict[str, Any]) -> str:
    day = f" ({item['day'].isoformat()})" if item["day"] else ""
    body = " ".join(x for x in (item["text"][:260], item.get("more", "")) if x)
    return f"{item['title'][:110]}{day}: {body}" if body else f"{item['title'][:110]}{day}"


def gist(found: str) -> str:
    first = re.sub(r" \(\d{4}-\d\d-\d\d\)", "", found.split(" | ")[0])
    first = re.sub(r"\s*(?:\.\.\.|…)", ".", first.replace("Wikipedia, ", ""))
    return f"Encontré esto: {first[:230].rsplit(' ', 1)[0] if len(first) > 230 else first}"


async def headlines(get: Get) -> str:
    found = await feed(get, TOP, {"hl": "es-419", "gl": "MX", "ceid": "MX:es-419"}, True)
    return "; ".join(i["title"].rsplit(" - ", 1)[0] for i in found[:4])


class Online:
    def __init__(self, get: Get, now: Callable[[], datetime] = datetime.now, clock: Callable[[], float] = time.monotonic, keep: float = 600.0) -> None:
        self.get = get
        self.now = now
        self.clock = clock
        self.keep = keep
        self.kept: dict[str, tuple[float, str, bool]] = {}

    async def ask(self, query: str) -> tuple[str, bool]:
        key = flat(query)
        old = self.kept.get(key)
        if old is not None and self.clock() - old[0] < self.keep:
            return old[1], old[2]
        swap = exchange(query if ASKED.search(key) else f"cuanto es {query}")
        if swap is not None:
            out, exact = await convert(self.get, *swap, self.now().date()), True
        else:
            out, exact = await self.search(query), False
        if out:
            self.kept = {k: v for k, v in self.kept.items() if self.clock() - v[0] < self.keep}
            self.kept[key] = (self.clock(), out, exact)
        return out, exact

    async def search(self, query: str) -> str:
        short, today = keys(query), self.now().date()
        want = terms(short)
        if NEWSY.search(flat(query)) and not terms(query) - {"noticias", "ultimas", "mexico", "dia", "cuales", "dame"}:
            return await soft(headlines(self.get), 5, "")
        rss, fresh = {"format": "rss", "mkt": "es-MX"}, not TIMELESS.match(flat(query))
        parts = await asyncio.gather(
            soft(feed(self.get, WEB, {"q": query, **rss}, False), 2.5, []),
            soft(feed(self.get, WEB, {"q": short, **rss}, False), 2.5, []),
            soft(feed(self.get, NEWS, {"q": query, **rss}, True), 2.5, []) if fresh else nothing(),
            soft(wiki(self.get, short, want), 2, []),
        )
        seen: set[str] = set()
        ranked = []
        for item in (i for p in parts for i in p):
            value = score(item, want, today)
            if value >= min(2.0, len(want)) and item["title"] not in seen:
                seen.add(item["title"])
                ranked.append((value, item))
        if not ranked:
            ranked = [(0.0, i) for i in parts[3][:1]]
        ranked.sort(key=lambda x: -x[0])
        best = [i for _, i in ranked[:5]]
        pages = [i for i in best if safe(i["link"])][:3]
        read = await asyncio.gather(*(soft(self.get(i["link"], {}, "text"), 1.2, "") for i in pages))
        for item, page in zip(pages, read, strict=True):
            more = await asyncio.to_thread(passage, page, want) if page else ""
            if more and more[:60] not in item["text"]:
                item["more"] = more
        return " | ".join(line(i) for i in best)
