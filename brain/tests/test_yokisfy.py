import json
import socket
import threading

import httpx
import pytest
from sapo.despacho import despachar
from sapo.intents import music
from sapo.tools import Toolbox
from sapo.yokisfy import Yokisfy, ask

from .test_despacho import nombres
from .test_tools import FakePC, FakeSpotify, instant

TEMA = {"id": "yt:1", "title": "Blinding Lights", "artist": "The Weeknd", "source": "youtube"}
OTRO = {"id": "yt:2", "title": "Top 10 luces", "artist": "Canal"}


@pytest.fixture
def pc(tmp_path):
    return FakePC(tmp_path)


class Puente(Yokisfy):
    def __init__(self, abierta=True, suena=False, temas=(OTRO, TEMA)):
        super().__init__(client=httpx.AsyncClient(transport=httpx.MockTransport(self.responde)))
        self.abierta, self.temas, self.hechos = abierta, list(temas), []
        self.lista = True
        self.track = TEMA if suena else None
        self.playing = suena

    async def alive(self):
        self.found = {"port": 45130, "password": "clave"} if self.abierta else None
        return self.abierta

    async def wait(self, sleep=None, tries=40):
        self.abierta = True
        return True

    def responde(self, r):
        assert r.url.host == "127.0.0.1" and r.url.params["p"] == "clave"
        body = json.loads(r.content)
        accion = r.url.path.rsplit("/", 1)[-1]
        if accion == "party_search":
            return httpx.Response(200, json={"tracks": self.temas})
        if accion == "state":
            return httpx.Response(200, json={"liked": [OTRO], "playlists": [{"name": "Gym", "tracks": [TEMA, OTRO]}] if self.lista else []})
        if accion == "now":
            return httpx.Response(200, json={"player": {"track": self.track, "playing": self.playing, "loading": False}})
        self.hechos.append(body["c"])
        if body["c"] == "tracks":
            self.track, self.playing = body["tracks"][0], True
        return httpx.Response(200, json={"ok": True})


@pytest.mark.parametrize("frase", ["pon blinding lights en yokisfy", "ponme blinding lights en Yokisfai", "reproduce blinding lights en yoquisfy", "pon blinding lights en yokis fi"])
def test_entiende_yokisfy(frase):
    assert nombres(despachar(frase))[0] == ("play_music", {"query": "blinding lights", "where": "yokisfy"})
    assert music(frase) == {"query": "blinding lights", "where": "yokisfy"}


def test_abre_y_pon():
    assert nombres(despachar("abre yokisfy y pon gym"))[-1] == ("play_music", {"query": "gym", "where": "yokisfy"})


async def test_pone_la_que_mejor_coincide(pc):
    y, sp = Puente(), FakeSpotify()
    r = await Toolbox(pc, spotify=sp, yokisfy=y, sleep=instant).run("play_music", {"query": "blinding lights"}, game=True)
    assert r.ok and r.text == "ok: ya suena en Yokisfy: Blinding Lights de The Weeknd"
    assert y.track == TEMA and not sp.played


async def test_respeta_spotify_y_no_estorba_cerrada(pc):
    y, sp = Puente(), FakeSpotify()
    assert (await Toolbox(pc, spotify=sp, yokisfy=y).run("play_music", {"query": "gym", "where": "spotify"})).ok
    assert (await Toolbox(pc, spotify=sp, yokisfy=Puente(abierta=False)).run("play_music", {"query": "gym"})).ok
    assert sp.played == ["gym", "gym"] and not y.hechos


async def test_la_abre_si_la_pide_pero_no_jugando(pc):
    abiertas = []
    pc.open_app = lambda name: abiertas.append(name) or name
    y = Puente(abierta=False)
    r = await Toolbox(pc, yokisfy=y, sleep=instant).run("play_music", {"query": "gym", "where": "yokisfy"}, game=True)
    assert not r.ok and not abiertas
    assert (await Toolbox(pc, yokisfy=y, sleep=instant).run("play_music", {"query": "gym", "where": "yokisfy"})).ok
    assert abiertas == ["Yokisfy"]


async def test_controles_van_a_la_que_suena(pc):
    sp, y = FakeSpotify(), Puente(suena=True)
    box = Toolbox(pc, spotify=sp, yokisfy=y)
    for a in ("next", "previous", "stop", "resume", "play_pause"):
        assert (await box.run("media", {"action": a}, game=True)).ok
    assert y.hechos == ["next", "prev", "pause", "play", "toggle"] and not sp.pressed
    y.playing = False
    assert (await box.run("media", {"action": "next"})).ok and sp.pressed


async def test_primero_tus_listas(pc):
    sp, y = FakeSpotify(), Puente()
    sp.items = [{"name": "gym", "uri": "spotify:playlist:1"}]
    box = Toolbox(pc, spotify=sp, yokisfy=y, sleep=instant)
    assert "tu lista Gym" in (await box.run("play_music", {"query": "gym"})).text and not sp.played
    assert "Tus me gusta" in (await box.run("play_music", {"query": "mis me gusta", "where": "yokisfy"})).text and y.track == OTRO
    y.lista = False
    assert (await box.run("play_music", {"query": "gym"})).ok and sp.played == ["gym"]


async def test_sin_resultados_lo_dice(pc):
    r = await Toolbox(pc, yokisfy=Puente(temas=()), sleep=instant).run("play_music", {"query": "rola rara"})
    assert not r.ok and "rola rara" in r.text


@pytest.mark.parametrize("dato, vale", [({"app": "yokisfy", "port": 1, "password": "x"}, True), ({"app": "otra", "port": 1, "password": "x"}, False), ({"app": "yokisfy"}, False)])
def test_pregunta_por_la_app(dato, vale):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(3)

    def responde():
        _, de = s.recvfrom(64)
        s.sendto(json.dumps(dato).encode(), de)

    t = threading.Thread(target=responde)
    t.start()
    assert bool(ask(s.getsockname()[1])) is vale
    t.join()
    s.close()
