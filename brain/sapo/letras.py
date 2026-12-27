from __future__ import annotations

import asyncio
import logging
import re
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from .facts import plain

log = logging.getLogger("sapo.letras")

SITE = "https://lrclib.net/api/"
AGENT = "sapo-jarvis (https://github.com/yokyznt/sapo-jarvis)"
BROWSERS = frozenset(["Chrome", "Edge", "Firefox", "Brave", "Opera", "YouTube"])
WAIT = 12.0
KEEP = 20
MOST = 400
OFF = 3.0
STAMP = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")
EXTRA = re.compile(
    r"\s*[(\[][^)\]]*\b(?:official|oficial|video|lyrics?|letra|audio|remaster\w*|visualizer|hd|4k|feat|ft|with|con)\b[^)\]]*[)\]]|\s+-\s+(?:\d{4}\s+)?(?:remaster\w*|single version|radio edit)\b.*$",
    re.I,
)
Get = Callable[[str, dict[str, Any]], Awaitable[Any]]


def tidy(title: str) -> str:
    return EXTRA.sub("", title).strip() or title.strip()


def parse(raw: str) -> list[list[Any]]:
    out = []
    for row in raw.splitlines():
        stamps = STAMP.findall(row)
        text = " ".join(STAMP.sub("", row).split())[:160]
        out += [[round(int(m) * 60 + float(s), 2), text] for m, s in stamps]
    return sorted(out, key=lambda r: r[0])[:MOST]


def lead(artist: str) -> str:
    return re.split(r"\s*(?:,|;|&|\bfeat\b|\bft\b)\.?\s*", artist, maxsplit=1, flags=re.I)[0].strip()


def fits(row: Any, title: str, artist: str, length: float) -> bool:
    if not isinstance(row, dict) or not row.get("syncedLyrics"):
        return False
    if abs(float(row.get("duration") or 0) - length) > OFF:
        return False
    name, who = plain(tidy(str(row.get("trackName") or ""))), plain(str(row.get("artistName") or ""))
    return (plain(title) in name or name in plain(title)) and bool(name) and plain(lead(artist)) in who


async def web(path: str, params: dict[str, Any]) -> Any:
    async with httpx.AsyncClient(timeout=WAIT, headers={"User-Agent": AGENT}) as http:
        r = await http.get(SITE + path, params=params)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()


def searchable(song: dict[str, Any] | None) -> bool:
    return bool(song and song.get("title") and song.get("artist") and song.get("len", 0) > 30 and song.get("app") not in BROWSERS)


class Letras:
    def __init__(self, get: Get = web) -> None:
        self.get = get
        self.kept: OrderedDict[tuple[str, str, int], list[list[Any]]] = OrderedDict()

    async def find(self, song: dict[str, Any]) -> list[list[Any]]:
        title, artist, length = tidy(song["title"]), song["artist"], float(song["len"])
        key = plain(title), plain(artist), round(length)
        if key in self.kept:
            self.kept.move_to_end(key)
            return self.kept[key]
        hit = await self.get("get", {"track_name": title, "artist_name": artist, "duration": round(length)})
        rows = [hit] if fits(hit, title, artist, length) else await self.get("search", {"track_name": title, "artist_name": lead(artist)}) or []
        best = min((r for r in rows if fits(r, title, artist, length)), key=lambda r: abs(float(r["duration"]) - length), default=None)
        lines = parse(best["syncedLyrics"]) if best else []
        self.kept[key] = lines
        while len(self.kept) > KEEP:
            self.kept.popitem(last=False)
        return lines


def tag(song: dict[str, Any]) -> str:
    return f"{song['title']}|{song['artist']}"


async def pack(source: Letras, song: dict[str, Any]) -> dict[str, Any]:
    lines = await asyncio.wait_for(source.find(song), WAIT * 2)
    return {"song": tag(song), "lines": lines}
