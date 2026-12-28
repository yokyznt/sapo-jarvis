import asyncio
import json
import logging
import socket
import time
from typing import Any

import httpx

from .pc import norm
from .spotify import pick

log = logging.getLogger("sapo.yokisfy")
PORT = 45131
FRESH = 5.0


def ask(port: int = PORT, wait: float = 0.7) -> dict | None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(wait)
        try:
            s.sendto(b"YOKISFY?", ("127.0.0.1", port))
            raw, origin = s.recvfrom(4096)
            found = json.loads(raw)
        except (OSError, ValueError):
            return None
    if origin[0] != "127.0.0.1" or not isinstance(found, dict) or found.get("app") != "yokisfy":
        return None
    return found if found.get("port") and found.get("password") else None


def label(track: dict) -> str:
    title, artist = str(track.get("title") or "").strip(), str(track.get("artist") or "").strip()
    return f"{title} de {artist}" if title and artist else title or artist


def choose(tracks: list[dict], query: str) -> dict | None:
    words = set(norm(query).split())

    def score(t: dict) -> int:
        return len(words & set(norm(f"{t.get('title', '')} {t.get('artist', '')}").split()))

    return max(tracks, key=score) if tracks else None


class Yokisfy:
    def __init__(self, port: int = PORT, client: Any = None):
        self.port = port
        self.client = client
        self.found: dict | None = None
        self.seen = 0.0

    async def alive(self) -> bool:
        if self.found is None or time.monotonic() - self.seen > FRESH:
            self.found = await asyncio.to_thread(ask, self.port)
            self.seen = time.monotonic()
        return self.found is not None

    async def call(self, action: str, body: dict | None = None, timeout: float = 5) -> dict:
        if not await self.alive():
            return {}
        if self.client is None:
            self.client = httpx.AsyncClient(trust_env=False)
        url = f"http://127.0.0.1:{self.found['port']}/yk/{action}"
        try:
            r = await self.client.post(url, params={"p": self.found["password"]}, json=body or {}, timeout=timeout)
            r.raise_for_status()
            out = r.json()
        except (httpx.HTTPError, ValueError) as e:
            self.found = None
            log.info("Yokisfy no contestó: %s", type(e).__name__)
            return {}
        return out if isinstance(out, dict) else {}

    async def now(self) -> dict:
        return (await self.call("now")).get("player") or {}

    async def cmd(self, c: str, **arg: Any) -> bool:
        return bool((await self.call("cmd", {"c": c, **arg})).get("ok"))

    async def wait(self, sleep=asyncio.sleep, tries: int = 40) -> bool:
        for _ in range(tries):
            self.found = None
            if await self.alive():
                return True
            await sleep(0.5)
        return False

    async def mine(self, query: str) -> dict | None:
        s = await self.call("state", timeout=10)
        lists = [{"name": "Tus me gusta", "tracks": s.get("liked")}, *(s.get("playlists") or [])]
        return pick(query, [x for x in lists if x.get("tracks")])

    async def play(self, query: str, sleep=asyncio.sleep) -> tuple[bool, str]:
        own = await self.mine(query)
        if own is not None:
            return await self.start(own["tracks"], f"tu lista {own['name']}", sleep)
        found = (await self.call("party_search", {"q": query}, timeout=25)).get("tracks") or []
        track = choose(found, query)
        if track is None:
            return False, f"no encontré «{query}»"
        return await self.start([track], label(track), sleep)

    async def start(self, tracks: list[dict], name: str, sleep=asyncio.sleep) -> tuple[bool, str]:
        if not await self.cmd("tracks", tracks=tracks, start=0):
            return False, "no me hizo caso"
        for _ in range(30):
            s = await self.now()
            if (s.get("track") or {}).get("id") == tracks[0].get("id") and s.get("playing") and not s.get("loading"):
                return True, name
            await sleep(0.5)
        return False, f"encontré {name}, pero no empezó a sonar"

    async def control(self, action: str) -> bool:
        s = await self.now()
        if not s.get("track"):
            return False
        c = {"play_pause": "toggle", "next": "next", "previous": "prev", "stop": "pause", "resume": "play"}.get(action)
        return bool(c) and await self.cmd(c)
