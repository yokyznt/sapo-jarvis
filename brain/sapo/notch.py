import asyncio
import hashlib
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from .energia import commit, leaker, shortage
from .apuntes import NoteError
from .ausencia import Ausencia, span
from .brillo import BrilloError
from .avisos import ia_line, is_chat, message_line, other_line
from .baterias import low, read_batteries
from .config import DEFAULT_BLACKLIST, AvisosConfig, home_dir
from .ia_usage import crossings, enabled
from .lectura import load as load_reading
from .lectura import wanted
from .letras import Letras, pack, searchable, tag
from .mezclador import MixerError
from .portapapeles import ClipError, Order
from .reminders import Reminders
from .vault import load_json, save_json

log = logging.getLogger(__name__)

MAX_NOTICES = 20
MAIL_WAIT = 1.2
WEATHER_EVERY = 1200
WEATHER_RETRY = 120


CONFIGS: dict[Path, tuple[tuple[int, int], dict]] = {}


def pc_config(home: Path | None = None) -> dict:
    path = (home or home_dir()) / "config.json"
    try:
        seen = path.stat()
    except OSError:
        return {}
    mark = (seen.st_mtime_ns, seen.st_size)
    kept = CONFIGS.get(path)
    if kept is None or kept[0] != mark:
        pc = load_json(path).get("pc")
        kept = (mark, pc if isinstance(pc, dict) else {})
        if kept[1]:
            CONFIGS[path] = kept
    return kept[1]


BLOCKS = {"musica": ("reproductor",), "portapapeles": ("lista_copiados",), "volumen": ("apps_audio",), "clima": ("clima_horas",), "letra": ("letra",), "dia": ("dia",), "notas": ("lista_notas",), "brillo": ("b_brillo",), "micro": ("t_micro",)}


def uses(pc: dict, widget: str, pages: tuple[str, ...] = ()) -> bool:
    if str(pc.get("notch", "principal")).lower() in ("apagado", "off", "no"):
        return False
    layout = pc.get("notch_layout")
    if not isinstance(layout, dict) or pc.get("notch_mini") == widget:
        return True
    shown = pc.get("notch_paginas")
    if not isinstance(shown, list):
        return True
    names = {widget, *BLOCKS.get(widget, ())}
    inside = pc.get("notch_contenido")
    inside = inside if isinstance(inside, dict) else {}
    for page in shown:
        items = inside.get(page) if isinstance(page, str) else None
        if names.intersection(map(str, items)) if isinstance(items, list) else page in pages:
            return True
    return any(names.intersection(map(str, z)) for z in layout.values() if isinstance(z, list))


def sings(pc: dict) -> bool:
    return pc.get("notch_letra", True) is not False and str(pc.get("notch", "principal")).lower() not in ("apagado", "off", "no")


def sky_icon(code: Any, day: bool = True) -> str:
    if code in (0, 1):
        return "sun" if day else "moon"
    if code == 2:
        return "cloud-sun" if day else "cloud"
    if code in (45, 48):
        return "cloud-fog"
    if code in (71, 73, 75, 77, 85, 86):
        return "cloud-snow"
    if code in (95, 96, 99):
        return "cloud-lightning"
    if isinstance(code, int) and 51 <= code <= 82:
        return "cloud-rain"
    return "cloud"


def shape_weather(data: dict, place: str, sky: Callable[[Any], str]) -> dict:
    cur, day, hour = data["current"], data["daily"], data["hourly"]
    start = next((i for i, t in enumerate(hour["time"]) if t[:13] > cur["time"][:13]), 0)
    hours = [
        {"at": hour["time"][i][11:16], "temp": round(hour["temperature_2m"][i]), "rain": hour["precipitation_probability"][i] or 0, "icon": sky_icon(hour["weather_code"][i], bool(hour["is_day"][i]))}
        for i in range(start, min(start + 5, len(hour["time"])))
    ]
    return {
        "place": place,
        "temp": round(cur["temperature_2m"]),
        "feels": round(cur["apparent_temperature"]),
        "humidity": cur["relative_humidity_2m"],
        "wind": round(cur["wind_speed_10m"]),
        "sky": sky(cur["weather_code"]),
        "icon": sky_icon(cur["weather_code"], bool(cur["is_day"])),
        "max": round(day["temperature_2m_max"][0]),
        "min": round(day["temperature_2m_min"][0]),
        "rain": day["precipitation_probability_max"][0] or 0,
        "hours": hours,
    }


LAST_SPOT: dict = {}


async def locate(get) -> tuple[float, float, str]:
    last: Exception = ValueError("sin ubicación")
    for url in ("https://ipapi.co/json/", "https://ipwho.is/"):
        try:
            here = await get(url, {})
            spot = {"lat": float(here["latitude"]), "lon": float(here["longitude"]), "city": str(here.get("city") or "")}
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
            last = e
            continue
        LAST_SPOT.update(spot)
        return spot["lat"], spot["lon"], spot["city"]
    if LAST_SPOT:
        return LAST_SPOT["lat"], LAST_SPOT["lon"], LAST_SPOT["city"]
    raise last


async def fetch_weather(city: str = "") -> dict:
    from .tools import sky

    async with httpx.AsyncClient(timeout=12) as http:
        async def get(url: str, params: dict) -> dict:
            r = await http.get(url, params=params)
            r.raise_for_status()
            return r.json()

        if city:
            found = (await get("https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1, "language": "es"})).get("results")
            if not found:
                raise ValueError("ciudad desconocida")
            lat, lon, place = found[0]["latitude"], found[0]["longitude"], found[0]["name"]
        else:
            lat, lon, place = await locate(get)
        data = await get("https://api.open-meteo.com/v1/forecast", {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,is_day",
            "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "forecast_days": 2,
            "timezone": "auto",
        })
    return shape_weather(data, place, sky)


class Media:
    def __init__(self, folder: Path):
        self.folder = folder
        self.manager = None
        self.key = ""
        self.cover = ""

    async def session(self):
        if self.manager is None:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as Manager,
            )

            self.manager = await Manager.request_async()
        return self.manager.get_current_session()

    async def thumbnail(self, ref) -> str:
        from winrt.windows.storage.streams import Buffer, InputStreamOptions

        stream = await ref.open_read_async()
        size = min(int(stream.size), 4_000_000)
        if size <= 0:
            return ""
        buf = Buffer(size)
        await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
        data = bytes(memoryview(buf))[: buf.length]
        if not data:
            return ""
        path = self.folder / f"portada-{hashlib.sha1(data).hexdigest()[:12]}.img"
        if not path.exists():
            self.folder.mkdir(parents=True, exist_ok=True)
            for old in self.folder.glob("portada-*.img"):
                old.unlink(missing_ok=True)
            path.write_bytes(data)
        return str(path)

    async def read(self) -> dict | None:
        s = await self.session()
        if s is None:
            self.key = ""
            return None
        props = await s.try_get_media_properties_async()
        if not props or not props.title:
            return None
        key = f"{props.title}|{props.artist}"
        if key != self.key or not self.cover:
            self.key = key
            self.cover = ""
            if props.thumbnail is not None:
                try:
                    self.cover = await asyncio.wait_for(self.thumbnail(props.thumbnail), 4)
                except Exception as e:
                    log.info("sin portada: %r", e)
        info = s.get_playback_info()
        line = s.get_timeline_properties()
        playing = int(info.playback_status) == 4
        pos, end = line.position.total_seconds(), line.end_time.total_seconds()
        if playing and end > 0:
            age = (datetime.now(timezone.utc) - line.last_updated_time).total_seconds()
            if 0 < age < 86400:
                pos = min(end, pos + age)
        return {"title": props.title[:160], "artist": (props.artist or "")[:120], "playing": playing, "pos": round(pos, 1), "len": round(end, 1), "cover": self.cover, "app": app_name(s.source_app_user_model_id)}

    async def do(self, action: str, value: float = 0) -> None:
        s = await self.session()
        if s is None:
            return
        if action == "play":
            await s.try_toggle_play_pause_async()
        elif action == "next":
            await s.try_skip_next_async()
        elif action == "prev":
            await s.try_skip_previous_async()
        elif action == "seek":
            await s.try_change_playback_position_async(int(max(0.0, value) * 10_000_000))


def app_name(raw: str) -> str:
    low = (raw or "").lower()
    for key, name in (("spotify", "Spotify"), ("msedgewebview2", "Aplicación web"), ("msedge", "Edge"), ("chrome", "Chrome"), ("firefox", "Firefox"), ("brave", "Brave"), ("opera", "Opera"), ("vlc", "VLC"), ("zune", "Reproductor"), ("youtube", "YouTube")):
        if key in low:
            return name
    return (raw or "").split("!")[0].split("_")[0].split("\\")[-1].removesuffix(".exe").split(".")[-1][:24]


class Notices:
    def __init__(self) -> None:
        self.listener = None
        self.blocked = False
        self.known: dict[int, tuple[Any, dict]] = {}

    async def open(self) -> bool:
        if self.blocked:
            return False
        if self.listener is None:
            from winrt.windows.ui.notifications.management import (
                UserNotificationListener,
            )

            listener = UserNotificationListener.current
            if int(await asyncio.wait_for(listener.request_access_async(), 30)) != 1:
                self.blocked = True
                return False
            self.listener = listener
        return True

    async def read(self) -> list[dict]:
        if not await self.open():
            return []
        from winrt.windows.ui.notifications import NotificationKinds

        out, known = [], {}
        for n in await self.listener.get_notifications_async(NotificationKinds.TOAST):
            try:
                stamp = n.creation_time
                kept = self.known.get(n.id)
                if kept is not None and kept[0] == stamp:
                    known[n.id] = kept
                    out.append(kept[1])
                    continue
                binding = n.notification.visual.get_binding("ToastGeneric")
                texts = [t.text.strip() for t in binding.get_text_elements() if t.text and t.text.strip()] if binding else []
                app = n.app_info.display_info.display_name if n.app_info else ""
                out.append({"id": int(n.id), "app": (app or "Windows")[:40], "title": (texts[0] if texts else "")[:120], "text": " ".join(texts[1:])[:200], "at": stamp.astimezone().replace(tzinfo=None, microsecond=0).isoformat()})
                known[n.id] = (stamp, out[-1])
            except Exception as e:
                log.debug("aviso ilegible: %r", e)
        self.known = known
        out.sort(key=lambda i: i["at"], reverse=True)
        return out[:MAX_NOTICES]

    async def drop(self, nid: int | None) -> None:
        if not await self.open():
            return
        if nid is None:
            self.listener.clear_notifications()
        else:
            self.listener.remove_notification(nid)


def changed_music(old: dict | None, new: dict | None, elapsed: float) -> bool:
    if not old or not new:
        return old != new
    if any(old[k] != new[k] for k in ("title", "artist", "playing", "len", "cover", "app")):
        return True
    expect = old["pos"] + (elapsed if old["playing"] else 0)
    return abs(new["pos"] - expect) > 2.5


class NotchFeed:
    def __init__(self, send: Callable[[dict], Awaitable[None]], reminders: Reminders | None = None, home: Path | None = None, notify: Callable[[], Any] | None = None, media=None, notices=None, weather=None, clips=None, mixer=None, batteries=read_batteries, lyrics=None, away=None, day=None):
        self.home = home or home_dir()
        self.send = send
        self.reminders = reminders or Reminders(self.home / "recordatorios.json")
        self.notify = notify or (lambda: None)
        self.media = media or Media(self.home / "notch")
        self.notices = notices or Notices()
        self.weather = weather or fetch_weather
        self.clips = clips
        self.mixer = mixer
        self.batteries = batteries
        self.lyrics = lyrics or Letras()
        self.away = away or Ausencia()
        self.day = day
        self.apuntes: Any = None
        self.mic: Any = None
        self.brightness: Any = None
        self.commit = commit
        self.leaker = leaker
        self.short = False
        self.tired: set[str] = set()
        self.state: dict[str, Any] = {"music": None, "notices": [], "weather": None, "reminders": [], "clips": [], "audio": None, "batteries": [], "lyrics": None, "day": None, "notes": [], "mic": None, "bright": None}
        self.music_at = 0.0
        self.seen: set[int] | None = None
        self.poke = asyncio.Event()
        self.city = ""
        self.speak: Callable[..., Awaitable[None]] | None = None
        self.open_chat: Callable[[str], Awaitable[None]] | None = None
        self.bridged: Callable[[], bool] = lambda: False
        self.own: list[str] = []
        self.whatsapp: Callable[[], bool] = lambda: False
        self.mailbag: list[dict] = []
        self.sorting: asyncio.Task | None = None

    def rules(self) -> AvisosConfig:
        return AvisosConfig.parse(load_json(self.home / "config.json").get("avisos"))

    async def announce(self, alert: dict, level: str, line: str = "", mood: str = "happy", keep: bool = False) -> None:
        if self.speak is not None:
            await self.speak(alert, level, line, mood, keep=keep)
        elif level != "no":
            await self.send({"type": "notch_alert", "id": 0, **alert})

    def note_apps(self, items: list[dict]) -> None:
        path = self.home / "avisos_apps.json"
        known = load_json(path).get("apps")
        known = [a for a in known if isinstance(a, str)] if isinstance(known, list) else []
        new = [a for a in dict.fromkeys(i["app"] for i in items) if a not in known]
        if new:
            save_json(path, {"apps": (known + new)[-40:]})

    def mail(self, items: list[dict]) -> None:
        mode = pc_config(self.home).get("notch_avisos", "todo")
        if mode == "no":
            return
        self.note_apps(items)
        self.mailbag += [{**i, "title": "", "text": ""} for i in items] if mode == "app" else items
        if self.sorting is None or self.sorting.done():
            self.sorting = asyncio.create_task(self.sort_mail())

    async def sort_mail(self) -> None:
        while self.mailbag:
            await asyncio.sleep(MAIL_WAIT)
            items, self.mailbag = self.mailbag, []
            try:
                await self.tell(items, True)
            except Exception as e:
                log.warning("no pude avisar de un mensaje: %s", type(e).__name__)

    async def tell_chats(self, chats: list[dict], level: str) -> None:
        reading = load_reading(self.home) if level in ("leer", "quien") else None
        aloud = [i for i in chats if reading is not None and wanted(i, reading)]
        first = (aloud or chats)[0]
        alert = {"kind": "message", **{k: v for k, v in first.items() if k not in ("group", "chat")}}
        await self.announce(alert, level if aloud or level == "no" else "notch", message_line(aloud, level) if aloud else "")

    async def tell(self, fresh: list[dict], direct: bool = False) -> None:
        conf = self.rules()
        if not direct and self.whatsapp():
            fresh = [i for i in fresh if "whatsapp" not in i["app"].lower()]
        fresh = [i for i in fresh if i["app"].lower() not in conf.silencio and not (i["app"].lower() == "hermes" and self.bridged()) and not any(t in (i["title"], i["text"]) for t in self.own)]
        chats = [i for i in fresh if is_chat(i["app"])]
        for i in chats if conf.mensajes != "no" else ():
            self.away.note("message", i["app"], i["title"])
        for i in fresh if conf.otras != "no" else ():
            if not is_chat(i["app"]):
                self.away.note("notice", i["app"])
        if chats and conf.mensajes != "no":
            await self.tell_chats(chats, conf.mensajes)
            return
        others = [i for i in fresh if not is_chat(i["app"])]
        if others:
            private = any(b in f"{others[0]['app']} {others[0]['title']}".lower() for b in DEFAULT_BLACKLIST)
            await self.announce({"kind": "notice", **others[0]}, conf.otras, other_line(others[0], private))

    def full(self) -> dict:
        return {"type": "notch", **self.state}

    async def put(self, key: str, value: Any) -> None:
        if self.state[key] == value:
            return
        self.state[key] = value
        await self.send({"type": "notch", key: value})

    async def step_music(self) -> None:
        clock = asyncio.get_running_loop().time()
        conf = pc_config(self.home)
        now = await self.media.read() if uses(conf, "musica", ("musica", "inicio")) or sings(conf) else None
        old = self.state["music"]
        if changed_music(old, now, clock - self.music_at):
            self.state["music"] = now
            self.music_at = clock
            await self.send({"type": "notch", "music": now})

    async def step_lyrics(self) -> None:
        song = self.state["music"]
        conf = pc_config(self.home)
        if not searchable(song) or not (uses(conf, "letra", ("musica",)) or sings(conf)):
            await self.put("lyrics", None)
            return
        if (self.state["lyrics"] or {}).get("song") == tag(song):
            return
        await self.put("lyrics", None)
        found = await pack(self.lyrics, song)
        if self.state["music"] and tag(self.state["music"]) == found["song"]:
            await self.put("lyrics", found)

    async def step_notices(self) -> None:
        mode = pc_config(self.home).get("notch_avisos", "todo")
        if mode == "no":
            self.seen = None
            await self.put("notices", [])
            return
        items = await self.notices.read()
        if mode == "app":
            items = [{**i, "title": "", "text": ""} for i in items]
        fresh = [i for i in items if self.seen is not None and i["id"] not in self.seen]
        self.seen = {i["id"] for i in items}
        await self.put("notices", items)
        self.note_apps(items)
        if fresh:
            await self.tell(fresh)

    async def step_day(self) -> None:
        show = self.day is not None and uses(pc_config(self.home), "dia", ("tiempo",))
        await self.put("day", self.day.pack() if show else None)
        for line in self.day.due() if self.day is not None else ():
            await self.announce({"kind": "reminder", "app": "Tu día", "title": line, "text": ""}, self.rules().recordatorios, line + ".", keep=True)

    async def step_memory(self) -> None:
        now = await asyncio.to_thread(self.commit)
        if now is None:
            return
        was, self.short = self.short, shortage(*now, self.short)
        if was or not self.short:
            return
        found = await asyncio.to_thread(self.leaker)
        text = f"{found[0]} no la suelta: reinícialo o reinicia la PC" if found else "Guarda y cierra lo que no uses"
        log.warning("memoria al límite: %d de %d GB, %s", now[0] >> 30, now[1] >> 30, found)
        await self.announce({"kind": "memory", "app": "Memoria", "title": "A Windows se le acaba la memoria", "text": text}, self.rules().bateria, f"A Windows se le acaba la memoria. {text}.", keep=True)

    async def step_away(self) -> None:
        back = self.away.step()
        if back:
            await self.announce({"kind": "back", "app": f"{span(back[0])} fuera", "title": "Mientras no estabas", "text": back[1], "secs": 15}, "notch")

    async def step_reminders(self) -> None:
        for it in self.reminders.take_due():
            self.own = [*self.own, it["text"]][-5:]
            self.away.note("reminder", "Recordatorio", it["text"])
            await self.announce({"kind": "reminder", "app": "Recordatorio", "title": it["text"], "text": ""}, self.rules().recordatorios, f"Recordatorio: {it['text']}.", keep=True)
            notify = self.notify()
            if notify:
                asyncio.ensure_future(notify(it["text"]))
        await self.put("reminders", self.reminders.items())

    async def step_clips(self) -> None:
        shown = self.clips is not None and uses(pc_config(self.home), "portapapeles", ("portapapeles",))
        await self.put("clips", self.clips.recent() if shown else [])

    async def step_notes(self) -> None:
        shown = self.apuntes is not None and uses(pc_config(self.home), "notas", ("notas",))
        await self.put("notes", await asyncio.to_thread(self.apuntes.read) if shown else [])

    async def step_mic(self) -> None:
        shown = self.mic is not None and uses(pc_config(self.home), "micro", ("herramientas",))
        await self.put("mic", await asyncio.to_thread(self.mic.read) if shown else None)

    async def step_bright(self) -> None:
        shown = self.brightness is not None and uses(pc_config(self.home), "brillo", ("sistema",))
        await self.put("bright", await asyncio.to_thread(self.brightness.glance) if shown else None)

    async def step_audio(self) -> None:
        shown = self.mixer is not None and uses(pc_config(self.home), "volumen", ("volumen",))
        await self.put("audio", await asyncio.to_thread(self.mixer.read) if shown else None)

    async def step_ia(self) -> None:
        if not enabled():
            return
        accounts = load_json(self.home / "ia.json").get("accounts")
        path = self.home / "ia_avisos.json"
        before, conf = load_json(path), self.rules()
        news, after = crossings([a for a in accounts if isinstance(a, dict)] if isinstance(accounts, list) else [], before, warn=conf.ia_limite)
        if after != before:
            save_json(path, after)
        for app, title, text in news:
            await self.announce({"kind": "ia", "app": app, "title": title, "text": text}, conf.ia, ia_line(app, title), keep=True)

    async def step_batteries(self) -> None:
        items = await asyncio.to_thread(self.batteries)
        await self.put("batteries", items)
        weak = {i["name"] for i in items if low(i)}
        for i in items:
            if i["name"] in weak - self.tired:
                await self.announce({"kind": "battery", "app": i["name"], "title": f"Batería al {i['level']}%", "text": "ponlo a cargar"}, self.rules().bateria, f"{i['name']}: batería al {i['level']}%.")
        self.tired = weak | {n for n in self.tired if n not in {i["name"] for i in items}}

    async def step_weather(self) -> bool:
        pc = pc_config(self.home)
        if not uses(pc, "clima", ("agenda",)):
            return False
        self.city = str(pc.get("notch_ciudad") or "").strip()
        await self.put("weather", await self.weather(self.city))
        return True

    async def loop(self, step, every: float, name: str) -> None:
        fails = 0
        while True:
            try:
                await step()
                fails = 0
            except ImportError as e:
                log.warning("%s no disponible: %s", name, e)
                return
            except Exception as e:
                fails += 1
                if fails in (1, 20):
                    log.info("%s: %r", name, e)
            await asyncio.sleep(every * min(10, 1 + fails))

    async def loop_weather(self) -> None:
        while True:
            try:
                ok = await self.step_weather()
                wait = WEATHER_EVERY if ok else 10
            except Exception as e:
                log.info("clima: %r", e)
                wait = WEATHER_RETRY
            for _ in range(int(wait / 5)):
                try:
                    await asyncio.wait_for(self.poke.wait(), 5)
                    self.poke.clear()
                    break
                except TimeoutError:
                    if str(pc_config(self.home).get("notch_ciudad") or "").strip() != self.city:
                        break

    async def run(self) -> None:
        jobs = [self.loop(self.step_reminders, 1, "recordatorios"), self.loop_weather()]
        jobs.append(self.loop(self.step_ia, 10, "avisos de IA"))
        jobs.append(self.loop(self.step_day, 15, "tu día"))
        if self.clips is not None:
            jobs.append(self.loop(self.step_clips, 0.5, "portapapeles"))
        if self.apuntes is not None:
            jobs.append(self.loop(self.step_notes, 3, "notas"))
        if sys.platform == "win32":
            if self.mixer is not None:
                jobs.append(self.loop(self.step_audio, 2, "volumen"))
            if self.mic is not None:
                jobs.append(self.loop(self.step_mic, 3, "micrófono"))
            if self.brightness is not None:
                jobs.append(self.loop(self.step_bright, 3, "brillo"))
            jobs.append(self.loop(self.step_batteries, 60, "baterías"))
            jobs.append(self.loop(self.step_memory, 60, "memoria"))
            jobs += [self.loop(self.step_music, 1, "multimedia"), self.loop(self.step_lyrics, 1, "letra"), self.loop(self.step_notices, 2, "avisos"), self.loop(self.step_away, 3, "ausencia")]
        await asyncio.gather(*jobs)

    async def clip(self, do: str, cid: str) -> None:
        try:
            if do == "clip_copy":
                await asyncio.to_thread(self.clips.reuse, cid)
            elif do == "clip_paste":
                await asyncio.to_thread(lambda: self.clips.paste(self.clips.by_id(cid)))
            elif do == "clip_drop":
                self.clips.drop(cid)
            else:
                await asyncio.to_thread(self.clips.run, Order("clear"))
        except ClipError as e:
            await self.send({"type": "notch_alert", "kind": "clip", "id": 0, "app": "Portapapeles", "title": str(e)[:1].upper() + str(e)[1:], "text": ""})
        await self.step_clips()

    async def note(self, do: str, name: str, text: str) -> None:
        act = {"note_add": lambda: self.apuntes.add(text), "note_save": lambda: self.apuntes.save(name, text), "note_del": lambda: self.apuntes.drop(name), "note_copy": lambda: self.apuntes.copy(name), "note_open": lambda: self.apuntes.open(name)}[do]
        try:
            await asyncio.to_thread(act)
        except NoteError as e:
            await self.send({"type": "notch_alert", "kind": "note", "id": 0, "app": "Notas", "title": str(e), "text": ""})
        await self.step_notes()

    async def switch_mic(self, off: bool) -> None:
        if not await asyncio.to_thread(self.mic.mute, off):
            await self.send({"type": "notch_alert", "kind": "mic", "id": 0, "app": "Micrófono", "title": "No encontré ningún micrófono", "text": ""})
        elif off:
            await self.send({"type": "notch_alert", "kind": "mic", "id": 0, "app": "Micrófono", "title": "Micrófono apagado", "text": "yo tampoco te oigo"})
        await self.step_mic()

    async def handle(self, msg: dict) -> None:
        do = msg["do"]
        try:
            if do in ("play", "next", "prev", "seek"):
                await self.media.do(do, msg.get("value", 0))
                await asyncio.sleep(0.25)
                await self.step_music()
            elif do == "notice_drop":
                await self.notices.drop(int(msg.get("id") or 0))
                await self.step_notices()
            elif do == "notice_clear":
                await self.notices.drop(None)
                await self.step_notices()
            elif do == "reminder_add":
                minutes = min(10080.0, max(1.0, msg.get("value", 0)))
                self.reminders.add(msg.get("text") or "Recordatorio", self.reminders.now() + timedelta(minutes=minutes))
                await self.step_reminders()
            elif do == "reminder_del":
                self.reminders.remove(str(msg.get("id")))
                await self.step_reminders()
            elif do == "hermes_open":
                if self.open_chat is not None and msg.get("id"):
                    await self.open_chat(msg["id"])
            elif do == "weather":
                self.poke.set()
            elif do.startswith("clip_") and self.clips is not None:
                await self.clip(do, str(msg.get("id")))
            elif do.startswith("note_") and self.apuntes is not None:
                await self.note(do, str(msg.get("id")), str(msg.get("text") or ""))
            elif do == "mic" and self.mic is not None:
                await self.switch_mic(msg.get("value", 0) > 0)
            elif do == "bright" and self.brightness is not None:
                try:
                    await asyncio.to_thread(self.brightness.set, int(msg.get("value", 0)))
                except BrilloError:
                    self.state["bright"] = None
                    await self.send({"type": "notch_alert", "kind": "bright", "id": 0, "app": "Brillo", "title": "El monitor no contestó", "text": "vuelve a intentarlo"})
                await self.step_bright()
            elif do in ("app_volume", "app_mute", "app_output") and self.mixer is not None:
                act = {"app_volume": self.mixer.set_volume, "app_mute": self.mixer.set_mute, "app_output": self.mixer.route}[do]
                extra = {"app_volume": (int(msg.get("value", 0)),), "app_mute": (msg.get("value", 0) > 0,), "app_output": (msg.get("text", ""),)}[do]
                await asyncio.to_thread(act, str(msg.get("id")), *extra)
                await self.step_audio()
        except MixerError as e:
            await self.send({"type": "notch_alert", "kind": "audio", "id": 0, "app": "Volumen", "title": str(e)[:1].upper() + str(e)[1:], "text": ""})
            await self.step_audio()
        except Exception as e:
            log.info("acción %s del notch: %r", do, e)
