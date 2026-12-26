import asyncio
import html
import io
import json
import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageFilter, ImageOps

from .linea import safe, soft
from .sinrepetir import fold, spans

log = logging.getLogger(__name__)

BING = "https://www.bing.com/images/search"
OPEN = "https://api.openverse.org/v1/images/"
WIKI = "https://es.wikipedia.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"
HOSTS = ("bing.net", "wikimedia.org", "openverse.org")
SHOWN = 8
HEAVY = 4_000_000
SIZE = (480, 320)

ASK = r"(?:(?:oye|sapo|sapito|y|pero|a ver|bueno|entonces|porfa|por favor|me|nos|puedes|podrias|quiero que|necesito que|ahora|tambien)\s+)*"
VERB = r"(?:busca(?:r|me|nos)?|busques|googlea(?:me)?|encuentra(?:me)?|ense\u00f1a(?:r|me|nos)?|ense\u00f1es|muestra(?:me|nos)?|mostrar|muestres|pasa(?:me|nos)|pon(?:me|nos)?|saca(?:me)?|da(?:me|nos)|trae(?:me)?|manda(?:me|nos)|quiero(?: ver)?|ver|necesito|ocupo)"
NET = r"(?:en (?:linea|internet|la web|la red|google)|de internet|por internet|online)"
SOME = r"(?:(?:un|una|unas|alguna|algunas|varias|la|las|mas|otra|otras|muchas|\d+|dos|tres|cuatro|cinco|seis|siete|ocho)\s+)*"
KIND = r"(?:imagen(?:es)?|foto(?:s|grafia|grafias)?|fotitos?|imagencitas?)"
TAIL = rf"(?: (?:{NET}|porfa|por favor|porfis|sapo|sapito))*"
WANT = re.compile(rf"^{ASK}(?:{VERB}\s+)?(?:{NET}\s+)?{SOME}{KIND}(?: {NET})? (?:de|del|sobre|con|donde salga|que tenga)\s+(?P<q>.+?){TAIL}$")
MORE = re.compile(rf"^{ASK}(?:{VERB}\s+)?(?:mas|otras)(?: {KIND})?{TAIL}$")
MINE = re.compile(r"\b(?:mi|mis|tu|tus|nuestr[oa]s?|pantalla|captura|galeria|carpeta|camara|celular|whatsapp|descargas|escritorio|documentos)\b|^(?:fondo|perfil|portada)\b")
SKIP = frozenset("de del la las los el un una unos unas con para por que sobre como".split())
ROW = re.compile(r'\bm="(\{[^"]+\})"')

Get = Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class Found:
    title: str
    thumb: str
    link: str
    rank: float = 0.0


def wants(text: str) -> tuple[str, bool] | None:
    found = spans(text)
    words = [w.replace("n\u0303", "\u00f1") for w, _, _ in found]
    line = " ".join(words)
    if MORE.match(line) and re.search(KIND, line):
        return "", True
    m = WANT.match(line)
    if not m or MINE.search(m["q"]):
        return None
    first = line[: m.start("q")].count(" ")
    last = first + m["q"].count(" ")
    if first < last and words[first] in ("un", "una", "unos", "unas"):
        first += 1
    return text[found[first][1] : found[last][2]], False


def keys(text: str) -> set[str]:
    return {w[:5] for w, _, _ in spans(text) if (len(w) > 2 or w.isdigit()) and w not in SKIP}


def close(query: str, title: str, link: str) -> float:
    want = keys(query)
    have = keys(f"{title} {urlsplit(link).path}")
    return len(want & have) / len(want) if want else 1.0


async def bing(get: Get, query: str) -> list[Found]:
    page = await get(BING, {"q": query, "adlt": "strict", "safeSearch": "strict"}, kind="text")
    out = []
    for raw in ROW.findall(page if isinstance(page, str) else ""):
        try:
            row = json.loads(html.unescape(raw))
        except ValueError:
            continue
        thumb, link = str(row.get("turl") or ""), str(row.get("purl") or "")
        if "explicit" not in thumb:
            out.append(Found(re.sub(r"[\ue000\ue001]", "", str(row.get("t") or "")), thumb, link))
    return out


async def openverse(get: Get, query: str) -> list[Found]:
    data = await get(OPEN, {"q": query, "page_size": 12, "mature": "false"})
    return [Found(str(r.get("title") or ""), str(r.get("thumbnail") or ""), str(r.get("foreign_landing_url") or ""), 0.34) for r in data["results"]]


async def pages(get: Get, url: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    for wait in (0.5, 1.0, 0.0):
        data = await get(url, {"action": "query", "generator": "search", "format": "json", **params})
        if "error" not in data or not wait:
            break
        await asyncio.sleep(wait)
    return sorted(((data.get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99))


async def wiki(get: Get, query: str) -> list[Found]:
    rows = await pages(get, WIKI, {"gsrsearch": query, "gsrlimit": 6, "prop": "pageimages|info", "inprop": "url", "piprop": "thumbnail", "pithumbsize": 480, "pilimit": 6})
    return [Found(p["title"], p["thumbnail"]["source"], str(p.get("fullurl") or "")) for p in rows if p.get("thumbnail")]


async def commons(get: Get, query: str) -> list[Found]:
    rows = await pages(get, COMMONS, {"gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6, "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url|mime", "iiurlwidth": 480})
    return files(rows, 0.0)


def files(rows: list[dict[str, Any]], rank: float) -> list[Found]:
    return [Found(re.sub(r"^\w+:|\.\w+$", "", p["title"]), i["thumburl"], i["descriptionurl"], rank) for p in rows for i in p.get("imageinfo") or [] if i.get("thumburl") and i.get("mime", "image/jpeg") == "image/jpeg"]


async def article(get: Get, query: str) -> list[Found]:
    return files(await pages(get, WIKI, {"generator": "images", "titles": query, "redirects": 1, "gimlimit": 30, "prop": "imageinfo", "iiprop": "url|mime", "iiurlwidth": 480}), 0.5)


def trusted(link: str) -> bool:
    host = urlsplit(link).hostname or ""
    return safe(link) and any(host == h or host.endswith("." + h) for h in HOSTS)


def order(query: str, sources: list[list[Found]]) -> list[Found]:
    ranked: list[tuple[int, float, int, Found]] = []
    seen: set[str] = set()
    named: dict[str, int] = {}
    for source in sources:
        for place, f in enumerate(source):
            rank = max(f.rank, close(query, f.title, f.link))
            if rank > 0.33 and f.thumb not in seen and trusted(f.thumb) and safe(f.link):
                seen.add(f.thumb)
                name = " ".join(w for w, _, _ in spans(f.title) if not w.isdigit())[:24]
                named[name] = named.get(name, 0) + 1
                ranked.append((0 if named[name] <= 2 or len(name) <= len(query) + 2 else 1, 1.0 if rank >= 0.99 else 0.6 if rank >= 0.5 else 0.3, place, f))
    return [f for _, _, _, f in sorted(ranked, key=lambda r: (r[0], -r[1], r[2]))]


async def search(get: Get, query: str) -> tuple[str, list[Found]]:
    about, best, score = query, [], (False, 0)
    words = query.split()
    for size in range(len(words), max(0, len(words) - 3), -1):
        ask = " ".join(words[:size])
        if size < len(words) and (not keys(ask) or fold(words[size - 1]) in SKIP):
            continue
        rows = order(ask, await asyncio.gather(*(soft(source(get, ask), 4.0, []) for source in (bing, wiki, openverse, commons, article))))
        sure = sum(close(ask, f.title, f.link) >= 0.99 for f in rows) >= 3
        if (sure, min(len(rows), 3)) > score:
            about, best, score = ask, rows, (sure, min(len(rows), 3))
        if sure:
            break
    return about, best


def look(image: Image.Image) -> int:
    small = list(image.convert("L").resize((8, 8)).tobytes())
    middle = sum(small) / 64
    return sum(1 << i for i, v in enumerate(small) if v > middle)


def shape(data: bytes) -> tuple[Image.Image, int]:
    with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP", "GIF")) as raw:
        if raw.width * raw.height > 40_000_000 or min(raw.size) < 90:
            raise ValueError("tamaño raro")
        raw.draft("RGB", (SIZE[0] * 2, SIZE[1] * 2))
        flat = ImageOps.exif_transpose(raw).convert("RGBA")
    paper = Image.new("RGBA", flat.size, "white")
    paper.alpha_composite(flat)
    whole = paper.convert("RGB")
    image = ImageOps.fit(whole, SIZE, Image.Resampling.LANCZOS, centering=(0.5, 0.35))
    if whole.width < whole.height * 1.1:
        front = ImageOps.contain(whole, SIZE, Image.Resampling.LANCZOS)
        image = image.filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.55))
        image.paste(front, ((SIZE[0] - front.width) // 2, (SIZE[1] - front.height) // 2))
    return image, look(whole)


class Pictures:
    def __init__(self, get: Get, folder: Path, fetch: Callable[[str], Awaitable[bytes]] | None = None) -> None:
        self.get = get
        self.folder = folder
        self.fetch = fetch or self.download
        self.net: httpx.AsyncClient | None = None
        self.query = ""
        self.left: list[Found] = []

    async def download(self, link: str) -> bytes:
        if self.net is None:
            self.net = httpx.AsyncClient(timeout=5, headers={"User-Agent": "SapoJarvis/2.1 (https://github.com/yokyznt/sapo-jarvis)"})
        async with self.net.stream("GET", link) as r:
            r.raise_for_status()
            data = b""
            async for block in r.aiter_bytes():
                data += block
                if len(data) > HEAVY:
                    raise ValueError("pesa demasiado")
            return data

    async def ready(self, found: Found) -> tuple[Found, Image.Image, int] | None:
        try:
            image, sight = await asyncio.to_thread(shape, await self.fetch(found.thumb))
        except (httpx.HTTPError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
            log.info("una imagen no sirvió: %s", type(e).__name__)
            return None
        return found, image, sight

    async def show(self, query: str, more: bool = False) -> dict[str, Any] | None:
        if more and self.query:
            query = self.query
        else:
            query, self.left = await search(self.get, query)
        self.query = query
        kept: list[tuple[Found, Image.Image]] = []
        sights: list[int] = []
        while self.left and len(kept) < SHOWN:
            batch, self.left = self.left[: SHOWN - len(kept) + 2], self.left[SHOWN - len(kept) + 2 :]
            for n, got in enumerate(await asyncio.gather(*map(self.ready, batch))):
                if got is None or any((got[2] ^ s).bit_count() <= 5 for s in sights):
                    continue
                if len(kept) == SHOWN:
                    self.left = batch[n:] + self.left
                    break
                kept.append(got[:2])
                sights.append(got[2])
        if not kept:
            return None
        items = await asyncio.to_thread(self.save, kept)
        return {"type": "notch_images", "query": query[:80], "items": items}

    def save(self, kept: list[tuple[Found, Image.Image]]) -> list[dict[str, str]]:
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in self.folder.glob("*.jpg"):
            old.unlink(missing_ok=True)
        batch, items = uuid.uuid4().hex[:8], []
        for i, (found, image) in enumerate(kept):
            path = self.folder / f"{batch}_{i}.jpg"
            image.save(path, "JPEG", quality=88)
            items.append({"file": str(path), "title": " ".join(found.title.split())[:90], "link": found.link})
        return items
