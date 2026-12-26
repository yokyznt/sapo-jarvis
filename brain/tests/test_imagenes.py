import io
from unittest.mock import MagicMock

import httpx
import numpy as np
import pytest
from PIL import Image

from sapo import imagenes
from sapo.imagenes import Found, Pictures, order, trusted, wants
from sapo.tools import Toolbox

from tests.test_stream import StreamLLM


@pytest.mark.parametrize("text,want", [
    ("Sapo, búscame imágenes de ajolotes", "ajolotes"),
    ("enséñame una foto de la Torre Latinoamericana en internet", "la Torre Latinoamericana"),
    ("Oye sapo, ¿me puedes mostrar unas fotos de un gato naranja dormido, porfa?", "gato naranja dormido"),
    ("busca en internet imágenes de Lionel Messi", "Lionel Messi"),
    ("quiero ver fotos del Nissan Tsuru", "Nissan Tsuru"),
    ("pásame 5 imágenes sobre piñatas", "piñatas"),
    ("imágenes de pizza", "pizza"),
    ("muéstrame una imagen en internet de Saturno", "Saturno"),
])
def test_asking_for_pictures(text, want):
    assert wants(text) == (want, False)


@pytest.mark.parametrize("text", [
    "enséñame más imágenes", "muéstrame otras fotos porfa", "más imágenes",
])
def test_asking_for_more(text):
    assert wants(text) == ("", True)


@pytest.mark.parametrize("text", [
    "abre mi carpeta de fotos", "enséñame las fotos de mi cumpleaños", "pon una imagen de fondo", "crea una imagen de un dragón", "mándale una foto a Juan",
    "busca fotos de mis perros", "toma una foto de la pantalla", "qué opinas de las imágenes de IA", "cuéntame más", "busca el precio del dólar", "enséñame otras cosas",
])
def test_other_things_are_not_pictures(text):
    assert wants(text) is None


def test_unrelated_and_untrusted_pictures_are_left_out():
    good = Found("Nissan Tsuru tuneado rojo", "https://ts1.mm.bing.net/a", "https://autos.mx/1")
    half = Found("Nissan Tsuru 1994", "https://ts1.mm.bing.net/b", "https://autos.mx/2")
    rows = [Found("Camera angles", "https://ts1.mm.bing.net/c", "https://x.com/3"), half, good, good, Found("Nissan Tsuru", "https://malo.example/a.jpg", "https://autos.mx/4"), Found("Nissan Tsuru", "https://ts1.mm.bing.net/d", "javascript:alert(1)")]
    assert order("nissan tsuru tuneado", [rows]) == [good, half]
    assert not trusted("http://ts1.mm.bing.net/a") and not trusted("https://bing.net.malo.com/a") and not trusted("https://127.0.0.1/a")


def jpg(seed, size=(300, 260)):
    rng = np.random.default_rng(seed)
    out = io.BytesIO()
    Image.fromarray(rng.integers(0, 255, (8, 8, 3), dtype=np.uint8)).resize(size, Image.Resampling.NEAREST).save(out, "JPEG")
    return out.getvalue()


ROWS = 14


async def get(url, params, kind="json"):
    if url == imagenes.OPEN:
        return {"results": [{"title": f"Ajolote {i}", "thumbnail": f"https://api.openverse.org/v1/images/{i}/thumb/", "foreign_landing_url": f"https://flickr.com/{i}"} for i in range(ROWS)]}
    raise httpx.ConnectError("sin red")


async def fetch(link):
    n = int(link.split("/")[-3])
    if n == 1:
        raise httpx.ReadTimeout("lenta")
    if n == 2:
        return b"<html>no soy imagen</html>"
    return jpg(0 if n == 3 else n)


async def test_pictures_are_checked_deduplicated_and_continue(tmp_path):
    pics = Pictures(get, tmp_path, fetch)
    first = await pics.show("ajolote")
    links = [i["link"].rsplit("/", 1)[1] for i in first["items"]]
    assert len(links) == 8 and not {"1", "2", "3"} & set(links)
    with Image.open(first["items"][0]["file"]) as im:
        assert im.size == imagenes.SIZE and im.format == "JPEG"
    second = await pics.show("", more=True)
    again = [i["link"].rsplit("/", 1)[1] for i in second["items"]]
    assert second["query"] == "ajolote" and again and not set(again) & set(links)
    assert len(list(tmp_path.glob("*.jpg"))) == len(again)
    assert await pics.show("", more=True) is None


async def test_the_frog_shows_them_and_says_so(tmp_path, make_brain, outbox):
    sent = []

    async def show(msg):
        sent.append(msg)

    box = Toolbox(MagicMock(), fetch=get)
    box.show = show
    box.pictures = Pictures(get, tmp_path, fetch)
    brain = make_brain(StreamLLM([]), router=True, tools=box)
    assert brain.route("búscame imágenes de ajolote") == "tools"
    await brain.on_chat("búscame imágenes de ajolote")
    assert sent[0]["type"] == "notch_images" and len(sent[0]["items"]) == 8
    assert "Mira, encontré estas imágenes de ajolote." in " ".join(m.get("text", "") for m in outbox if m["type"] in ("say", "say_part"))
    assert not (await Toolbox(MagicMock(), fetch=get).run("show_images", {"query": "ajolote"})).ok


async def test_a_rare_thing_falls_back_to_the_general_one_and_says_it(tmp_path):
    async def general(url, params, kind="json"):
        if params.get("q") != "ajolote":
            raise httpx.ConnectError("nada")
        return await get(url, params, kind)

    sent = []

    async def show(msg):
        sent.append(msg)

    box = Toolbox(MagicMock(), fetch=general)
    box.show = show
    box.pictures = Pictures(general, tmp_path, fetch)
    r = await box.run("show_images", {"query": "ajolote con sombrero"})
    assert r.ok and "De ajolote con sombrero no hallé, pero mira, estas son de ajolote." in r.text and sent[0]["query"] == "ajolote"


async def test_a_busy_search_is_asked_again(monkeypatch):
    async def quick(seconds):
        pass

    monkeypatch.setattr(imagenes.asyncio, "sleep", quick)
    answers = [{"error": {"code": "cirrussearch-too-busy-error"}}, {"query": {"pages": {"1": {"index": 1, "title": "Archivo:Pizza.jpg", "imageinfo": [{"thumburl": "https://upload.wikimedia.org/p.jpg", "descriptionurl": "https://commons.wikimedia.org/p", "mime": "image/jpeg"}]}}}}]

    async def busy(url, params, kind="json"):
        return answers.pop(0)

    assert [f.title for f in await imagenes.commons(busy, "pizza")] == ["Pizza"]


def test_one_event_does_not_fill_the_whole_board():
    rows = [Found(f"Ajolotes liberados en el lago de Xochimilco {i}", f"https://upload.wikimedia.org/{i}", f"https://a.mx/{i}") for i in range(9)] + [Found("Ajolote blanco", "https://upload.wikimedia.org/z", "https://a.mx/z")]
    assert [f.title for f in order("ajolote", [rows])][:3].count("Ajolote blanco") == 1


async def test_nothing_found_is_said_plainly(tmp_path):
    async def nothing(url, params, kind="json"):
        raise httpx.ConnectError("sin red")

    box = Toolbox(MagicMock(), fetch=nothing)
    box.show = MagicMock()
    box.pictures = Pictures(nothing, tmp_path, fetch)
    r = await box.run("show_images", {"query": "asdfgh"})
    assert not r.ok and "no encontré imágenes de asdfgh" in r.text and not box.show.called
