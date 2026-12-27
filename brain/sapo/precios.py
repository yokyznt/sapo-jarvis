from __future__ import annotations

import asyncio
import html
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from itertools import pairwise
from random import choice
from statistics import median
from typing import Any

import httpx

from .facts import plain

log = logging.getLogger("sapo.precios")

WAIT = 6.0
GRACE = 0.6
FRESH = 600.0
KEEP = 60
EACH = 2
NEAR = (0.4, 2.5)
DEAR = ("Sí está caro ahí, compa.", "Ahí te sale más caro, compa.", "No lo compres ahí, está caro.")
FAIR = ("Está a buen precio, compa.", "Ahí está barato, compa.", "Buen precio ese.")
VERSIONS = frozenset(["pro", "plus", "max", "ultra", "mini", "lite", "air", "fe", "se", "slim", "x", "oled", "digital", "lightspeed", "wireless", "deluxe", "elite", "neo", "edge", "fold", "flip"])
BUNDLE = re.compile(r"\+|\b(?:bundle|paquete|edicion|combo|incluye|con regalo|pack|juego de|dual pack|\d+ piezas)\b")
SIZE = re.compile(r"\b\d+ ?(?:gb|tb)\b")
UNITS = frozenset("gb tb hz mm ml kg g w l mah pulgadas".split())
EXTRAS = frozenset(
    "funda fundas estuche case cover carcasa mica protector almohadilla almohadillas cojin cojines repuesto repuestos refaccion soporte base cable cargador correa control skin calcomania compatible compatibles adaptador bateria kit reemplazo".split()
)
USED = re.compile(r"\b(?:reacondicionad[oa]s?|renovad[oa]s?|usad[oa]s?|refurbished|renewed|seminuev[oa]s?|open box)\b")
LOOSE = frozenset("de del la el los las con para por y en un una negro negra blanco blanca azul rojo gris plata color nuevo nueva original mexico".split())
Get = Callable[..., Awaitable[Any]]
LATE: set[asyncio.Task] = set()


@dataclass(frozen=True)
class Offer:
    store: str
    title: str
    price: float
    used: bool = False
    match: float = 1.0


def clean(raw: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def amount(raw: Any) -> float:
    try:
        return float(re.sub(r"[^\d.]", "", str(raw)) or 0)
    except ValueError:
        return 0.0


def amazon(page: str) -> list[tuple[str, float]]:
    out = []
    for block in page.split('data-component-type="s-search-result"')[1:]:
        name = re.search(r"(?s)<h2[^>]*>(.*?)</h2>", block)
        cost = re.search(r'class="a-price"[^>]*><span class="a-offscreen">([^<]*)<', block)
        if name and cost:
            out.append((clean(name[1]), amount(cost[1])))
    return out


def walmart(page: str) -> list[tuple[str, float]]:
    data = re.search(r'(?s)<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page)
    if data is None:
        return []
    stacks = json.loads(data[1])["props"]["pageProps"]["initialData"]["searchResult"]["itemStacks"]
    items = [i for s in stacks for i in s.get("items") or [] if i.get("name")]
    return [(clean(i["name"]), amount(i.get("price"))) for i in items if (i.get("availabilityStatusV2") or {}).get("value", "IN_STOCK") == "IN_STOCK"]


def liverpool(page: str) -> list[tuple[str, float]]:
    found = re.findall(r'"title":"([^"]+)","priceInfo":\{"salePrice":([\d.]+),"listPrice":\{[^}]*\}(?:,"promoPrice":\{"price":([\d.]+))?', page.replace('\\"', '"'))
    return [(clean(name), amount(promo or sale)) for name, sale, promo in found]


STORES: dict[str, tuple[str, str, Callable[[str], list[tuple[str, float]]]]] = {
    "Amazon": ("https://www.amazon.com.mx/s", "k", amazon),
    "Walmart": ("https://www.walmart.com.mx/search", "q", walmart),
    "Liverpool": ("https://www.liverpool.com.mx/tienda", "s", liverpool),
}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", re.sub(r"(?<=\w)-(?=\w)", "", plain(text)))


def exact(token: str, have: list[str]) -> bool:
    if len(token) > 3 and not token.isdigit():
        return token in "".join(have)
    return token in have or any(h.startswith(token) and h[len(token):] in UNITS for h in have)


def same(product: str, title: str) -> float:
    want, have = [w for w in words(product) if w not in LOOSE and w not in UNITS], words(title)
    if not want or (EXTRAS & set(have[:4])) - set(want):
        return 0.0
    if any(c.isdigit() for w in want for c in w) and not all(exact(w, have) for w in want if any(c.isdigit() for c in w)):
        return 0.0
    first = min((have.index(w) for w in want if w in have), default=0)
    if {"para", "for", "compatible"} & set(have[:first]):
        return 0.0
    part = sum(w in have or w.rstrip("s") in have or exact(w, have) for w in want) / len(want)
    return part if part >= 0.6 else 0.0


async def store(get: Get, name: str, product: str) -> list[Offer]:
    url, key, read = STORES[name]
    try:
        page = await asyncio.wait_for(get(url, {key: product}, "text"), WAIT)
        rows = await asyncio.to_thread(read, page)
    except (httpx.HTTPError, httpx.InvalidURL, OSError, KeyError, TypeError, ValueError) as e:
        log.info("%s no dio precios: %s", name, type(e).__name__)
        return []
    return [Offer(name, title, cost, USED.search(plain(title)) is not None, part) for title, cost in rows if cost > 0 and (part := same(product, title))]


class Memo:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.kept: dict[tuple[str, str], tuple[float, list[Offer]]] = {}

    async def store(self, get: Get, name: str, product: str) -> list[Offer]:
        key = name, " ".join(words(product))
        at, rows = self.kept.get(key, (0.0, []))
        if rows and self.clock() - at < FRESH:
            return rows
        rows = await store(get, name, product)
        if rows:
            self.kept.pop(key, None)
            self.kept[key] = self.clock(), rows
            while len(self.kept) > KEEP:
                self.kept.pop(next(iter(self.kept)))
        return rows


def settled(product: str, seen: float, rows: list[Offer]) -> bool:
    return seen > 0 and any(not o.used and seen * NEAR[0] <= o.price < seen * 0.97 and sure(product, o.title) for o in rows)


async def ask_all(ask: Callable[[str], Awaitable[list[Offer]]], product: str, seen: float) -> list[Offer]:
    tasks = {n: asyncio.ensure_future(ask(n)) for n in STORES}
    left = set(tasks.values())
    try:
        while left:
            rows = [o for t in tasks.values() if t.done() for o in t.result()]
            enough = settled(product, seen, rows)
            done, left = await asyncio.wait(left, timeout=GRACE if enough else None, return_when=asyncio.FIRST_COMPLETED)
            if not done:
                break
    except asyncio.CancelledError:
        for t in left:
            t.cancel()
        raise
    for t in left:
        LATE.add(t)
        t.add_done_callback(LATE.discard)
    return [o for t in tasks.values() if t.done() for o in t.result()]


async def offers(get: Get, product: str, seen: float = 0.0, memo: Memo | None = None) -> list[Offer]:
    ask = (lambda n: memo.store(get, n, product)) if memo else (lambda n: store(get, n, product))
    found = await ask_all(ask, product, seen)
    if not found:
        return []
    low, high = (seen * NEAR[0], seen * NEAR[1]) if seen > 0 else (0.35 * median(o.price for o in found), float("inf"))
    out = []
    for name in STORES:
        out += sorted((o for o in found if o.store == name and low <= o.price <= high), key=lambda o: (o.used, -round(o.match, 1), o.price))[:EACH]
    return sorted(out, key=lambda o: (o.used, o.price))


def gap(price: float, seen: float) -> str:
    if seen <= 0:
        return ""
    return " (igual)" if abs(price - seen) < 1 else f" (${abs(price - seen):,.2f} {'menos' if price < seen else 'más'})"


def listing(found: list[Offer], seen: float = 0.0) -> str:
    return "\n".join(f"{o.store}: ${o.price:,.2f}{gap(o.price, seen)}{' (reacondicionado o usado)' if o.used else ''}, {o.title[:140]}" for o in found)


def sure(product: str, title: str) -> bool:
    want, have = words(product), words(title)
    if same(product, title) < 1 or BUNDLE.search(plain(title)) or (VERSIONS & set(have)) - set(want):
        return False
    if SIZE.search(plain(title)) and not SIZE.search(plain(product)):
        return False
    pairs = set(pairwise(have))
    for before, token in pairwise(["", *want]):
        if token in UNITS or not any(c.isdigit() for c in token):
            continue
        if token not in have and not any(h.startswith(token) and h[len(token) :] in UNITS for h in have):
            return False
        if len(token) < 3 and token.isdigit() and before in have and (before, token) not in pairs:
            return False
    return True


def pesos(amount: float) -> str:
    return f"{round(amount):,} pesos"


def verdict(product: str, seen: float, store: str, found: list[Offer]) -> str:
    here = plain(store).replace(" ", "")
    others = [o for o in found if not o.used and plain(o.store) not in here]
    if seen <= 0 or not others:
        return ""
    best = min(others, key=lambda o: o.price)
    ties = [o for o in others if o.price == best.price and sure(product, o.title)]
    if not ties:
        return ""
    where = " y en ".join(dict.fromkeys(o.store for o in ties))
    save = round(seen) - round(best.price)
    if abs(save) <= seen * 0.03:
        return f"Está en su precio: en {where} cuesta casi lo mismo, {pesos(best.price)}."
    if save > 0:
        return f"{choice(DEAR)} En {where} está en {pesos(best.price)}, te ahorras {pesos(save)}."
    return f"{choice(FAIR)} Lo más barato que encontré en otra tienda es en {where}, {pesos(best.price)}: {pesos(-save)} más."
