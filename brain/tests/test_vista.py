import asyncio
import io
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from PIL import Image
from sapo.brain import pieces
from sapo.mano import MotorError, Win
from sapo.precios import Offer
from sapo.tools import SEEN, Toolbox
from sapo.vista import Look, Vista, VistaError, buying, due, light, read_rows, wants

from tests.conftest import FakeLLM

NOW = datetime(2026, 12, 26, 9, 0)
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"


def png(color=(255, 255, 255), size=(400, 300)):
    img = Image.new("RGB", size, color)
    img.paste((20, 20, 20), (0, 0, 60, 40))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def element(n, role, label, y=10, **more):
    return {"element_token": f"s:{n}", "role": role, "label": label, "screenshot_frame": {"x": 100, "y": y, "w": 80, "h": 20}, "frame": {"x": 500, "y": 400 + y, "w": 80, "h": 20}, **more}


class Motor:
    alive = True

    def __init__(self):
        self.calls = []
        self.image = png()
        self.tree = '- [1] Document "Examen"\n  - Text "¿Cuánto es 2+2?"\n  - [2] Button "Enviar"'
        self.elements = [element(1, "Document", "Examen"), element(2, "Button", "Enviar", 60)]
        self.fail = False

    async def start(self):
        pass

    async def call(self, tool, **args):
        self.calls.append((tool, args))
        if self.fail:
            raise MotorError("no")
        return {"images": [self.image], "tree_markdown": self.tree, "elements": self.elements, "screenshot_width": 400, "screenshot_height": 300}


class Hand:
    busy = False

    def __init__(self):
        self.motor = Motor()
        self.wins = [Win(1, 10, "chrome.exe", "Examen", 0, 0, 800, 600), Win(2, 11, "code.exe", "main.py", 0, -900, 800, 600)]
        self.jobs = []

    async def windows(self, shown=True, session=""):
        return self.wins

    def linger(self):
        pass

    async def run(self, goal, job=None):
        self.jobs.append(goal)
        return await job()


@pytest.fixture
def eyes():
    hand = Hand()
    asked = []
    answers = []

    async def reason(images, prompt, schema, **more):
        asked.append(SimpleNamespace(images=images, prompt=prompt, schema=schema, **more))
        base = {"ve": "2+2", "piensa": "4", "seguro": True, "busca": "", "respuesta": "Es **4**."}
        got = answers.pop(0) if answers else {}
        return None if got is None else {**base, **got}

    async def nap(_):
        pass

    clock = SimpleNamespace(t=0.0)
    v = Vista(hand, reason, lambda: ["whatsapp"], front=lambda: 1, monitor=lambda w: int(w.top < 0), grab=lambda w: png(), clock=lambda: clock.t, now=lambda: NOW, sleep=nap)
    return SimpleNamespace(v=v, hand=hand, motor=hand.motor, asked=asked, answers=answers, clock=clock)


@pytest.mark.parametrize(
    ("text", "mode"),
    [
        ("¿cuál es la respuesta correcta?", "ver"),
        ("oye sapo qué significa este error", "ver"),
        ("explícame esto", "ver"),
        ("traduce esto al español", "ver"),
        ("qué ves en mi pantalla", "ver"),
        ("cuál de estas laptops me conviene", "ver"),
        ("juego con blancas, qué muevo aquí", "ver"),
        ("estoy atorado con lo del tren, échame la mano con lo que tengo abierto", "ver"),
        ("copia el texto de la imagen", "copiar"),
        ("anota esto", "nota"),
        ("recuérdame esta entrega", "recordar"),
        ("dónde le doy clic para guardar", "senalar"),
        ("avísame cuando termine la descarga", "vigilar"),
        ("ya no vigiles", "dejar"),
    ],
)
def test_knows_when_it_is_about_the_screen(text, mode):
    look = wants(text)
    assert look is not None and look.mode == mode


@pytest.mark.parametrize(
    "text",
    ["abre spotify", "qué hora es", "graba la pantalla", "bloquea la pantalla", "copia esto", "cierra esta ventana", "qué restaurantes hay aquí cerca", "pon esta canción", "qué opinas de esto que te dije", "avísame en 10 minutos", "recuérdame sacar la basura", "por qué", "ya no me avises de hermes", "me caí ayer, qué es eso", "escribe hola en lo que tengo abierto", "se me rompió la pantalla del celular qué hago"],
)
def test_leaves_other_orders_alone(text):
    assert wants(text) is None


def test_short_follow_up_only_while_fresh():
    assert wants("¿y la 3?") is None
    assert wants("¿y la 3?", fresh=True).mode == "ver"


async def test_answers_with_image_text_and_reasoning(eyes):
    out, _ = await eyes.v.solve(Look("ver", "cuál es la respuesta"))
    assert out["respuesta"] == "Es 4."
    ask = eyes.asked[0]
    assert ask.images[0][:2] == b"\xff\xd8" and "¿Cuánto es 2+2?" in ask.prompt and "[2] Button «Enviar»" in ask.prompt
    order = list(ask.schema["properties"])
    assert order.index("ve") < order.index("piensa") < order.index("respuesta")
    assert len(eyes.asked) == 1 and not ask.hard


async def test_remembers_the_last_look_for_a_while(eyes):
    await eyes.v.solve(Look("ver", "cuál es la respuesta"))
    await eyes.v.solve(Look("ver", "por qué"))
    assert "contestaste: «Es 4.»" in eyes.asked[1].prompt
    eyes.clock.t = 999
    assert not eyes.v.fresh


@pytest.mark.parametrize(
    ("text", "easy"),
    [
        ("qué hay en mi pantalla", True),
        ("qué está en mi pantalla", True),
        ("qué ves en mi pantalla", True),
        ("resume esta página", True),
        ("de qué trata este video", True),
        ("traduce este correo", True),
        ("copia el texto de la imagen", True),
        ("cuál es la respuesta", False),
        ("qué significa este error", False),
        ("qué respuesta es la de esta pantalla", False),
        ("explícame esto", False),
        ("qué muevo aquí", False),
    ],
)
def test_describing_needs_less_thinking(text, easy):
    look = wants(text)
    assert look is not None and light(look) is easy


async def test_doubt_gets_a_second_look_with_the_big_model(eyes):
    eyes.answers += [{"seguro": False}, {"respuesta": "Es 5."}]
    out, _ = await eyes.v.solve(Look("ver", "esto"))
    assert out["respuesta"] == "Es 5." and eyes.asked[1].hard


async def test_searches_when_the_screen_is_not_enough(eyes):
    async def search(q):
        return f"dato de {q}"

    eyes.v.search = search
    eyes.answers.append({"busca": "precio aero"})
    await eyes.v.solve(Look("ver", "está barata esta laptop"))
    assert "dato de precio aero" in eyes.asked[1].prompt


async def test_compares_the_price_with_other_stores(eyes):
    asked, titles = [], ["Mouse G502 X"]

    async def prices(product, seen):
        asked.append((product, seen))
        return [Offer("Walmart", titles[-1], 900)]

    eyes.v.prices = prices
    eyes.answers += [{"producto": "Logitech G502", "precio": 1099, "tienda": "Tecno"}, {"respuesta": "Está caro."}]
    out, _ = await eyes.v.solve(Look("ver", "está caro esto"))
    assert asked == [("Logitech G502", 1099.0)] and out["respuesta"] == "Está caro."
    assert len(eyes.asked) == 2 and "Walmart: $900.00" in eyes.asked[1].prompt and eyes.asked[1].images == []
    titles.append("Mouse Logitech G502")
    eyes.answers += [{"producto": "Logitech G502", "precio": 1099, "tienda": "Tecno"}]
    out, _ = await eyes.v.solve(Look("ver", "está caro esto"))
    assert "Walmart está en 900 pesos" in out["respuesta"] and len(eyes.asked) == 3
    asked.pop()
    eyes.answers += [{"producto": ""}, {"respuesta": "No veo un producto."}]
    out, _ = await eyes.v.solve(Look("ver", "está caro esto"))
    assert len(asked) == 1 and out["respuesta"] == "No veo un producto."
    await eyes.v.solve(Look("ver", "qué dice aquí"))
    assert len(asked) == 1 and len(eyes.asked) == 6


async def test_never_judges_a_price_it_could_not_compare(eyes):
    rows = []

    async def prices(product, seen):
        return rows

    eyes.v.prices = prices
    goods = {"producto": "Logitech G502", "precio": 1099, "tienda": "Tecno"}
    eyes.answers += [None]
    out, _ = await eyes.v.solve(Look("ver", "está caro esto"))
    assert "No pude comparar" in out["respuesta"] and len(eyes.asked) == 1
    eyes.answers += [goods]
    out, _ = await eyes.v.solve(Look("ver", "está caro esto"))
    assert "No encontré Logitech G502" in out["respuesta"] and len(eyes.asked) == 2
    rows.append(Offer("Walmart", "Mouse G502 X", 900))
    eyes.answers += [goods, None]
    out, _ = await eyes.v.solve(Look("ver", "está caro esto"))
    assert "No estoy seguro" in out["respuesta"] and "Walmart hay uno parecido en 900 pesos" in out["respuesta"]


@pytest.mark.parametrize("text", ["cuál de estas laptops me conviene comprar", "cuánto cuesta esto", "cuál es la más barata de esta página", "qué dice aquí"])
def test_what_is_already_on_screen_needs_no_stores(text):
    assert not buying(Look("ver", text))


@pytest.mark.parametrize("text", ["está caro esto", "es buen precio", "compara este precio con otras tiendas", "busca esto más barato", "lo encuentras más barato en otro lado", "dónde lo venden más barato", "sapo, está barato?"])
def test_price_questions_look_at_the_screen(text):
    look = wants(text)
    assert look is not None and look.mode == "ver" and buying(look)


@pytest.mark.parametrize("text", ["cuánto cuesta el iphone 16", "busca tenis baratos", "compara el iphone 16 con el s25", "es caro vivir en querétaro"])
def test_other_price_questions_do_not(text):
    assert wants(text) is None


async def test_secrets_never_leave(eyes):
    eyes.motor.tree = f'- [1] Text "Token: {TOKEN}"\n- [2] Edit "Clave"'
    eyes.motor.elements = [element(1, "Text", f"Token: {TOKEN}", 100), element(2, "Edit", "Clave", 200, value="secreto123", is_password=True)]
    await eyes.v.solve(Look("ver", "qué dice aquí"))
    ask = eyes.asked[0]
    assert TOKEN not in ask.prompt and "secreto123" not in ask.prompt
    img = Image.open(io.BytesIO(ask.images[0]))
    assert max(img.getpixel((140, 110))) < 30 and max(img.getpixel((140, 210))) < 30 and min(img.getpixel((300, 110))) > 220


async def test_private_windows_are_not_looked_at(eyes):
    eyes.hand.wins[0] = Win(1, 10, "WhatsApp.exe", "WhatsApp", 0, 0, 800, 600)
    with pytest.raises(VistaError, match="privada"):
        await eyes.v.solve(Look("ver", "qué dice aquí"))
    assert eyes.motor.calls == [] and eyes.asked == []


async def test_other_monitor_only_when_named(eyes):
    assert [w.id for w in await eyes.v.choose("qué dice aquí")] == [1]
    assert [w.id for w in await eyes.v.choose("qué dice la otra pantalla")] == [2]
    assert [w.id for w in await eyes.v.choose("compara las dos pantallas")] == [1, 2]
    for ahead in (1, 2):
        eyes.v.front = lambda ahead=ahead: ahead
        assert [w.id for w in await eyes.v.choose("qué dice la pantalla de arriba")] == [2]
        assert [w.id for w in await eyes.v.choose("qué dice el monitor de abajo")] == [1]
    eyes.v.front = lambda: 1
    assert [w.id for w in await eyes.v.choose("qué error hay en code")] == [2]


async def test_motor_down_uses_the_visible_window_only(eyes):
    eyes.motor.fail = True
    out, _ = await eyes.v.solve(Look("ver", "qué dice aquí"))
    assert out["respuesta"] == "Es 4."
    with pytest.raises(VistaError, match="al frente"):
        await eyes.v.solve(Look("ver", "qué dice la otra pantalla"))


async def test_no_model_is_an_honest_error(eyes):
    eyes.answers.append(None)
    with pytest.raises(VistaError, match="no me alcanzó"):
        await eyes.v.solve(Look("ver", "esto"))


async def test_points_without_clicking(eyes):
    out, shots = await eyes.v.solve(Look("senalar", "dónde le pico"))
    assert await eyes.v.point({**out, "n": 2}, shots[0])
    await eyes.v.pointing
    assert eyes.motor.calls[-1] == ("move_cursor", {"x": 540.0, "y": 470.0})
    assert not await eyes.v.point({"n": -1, "x": -1, "y": -1}, shots[0])


async def test_watch_tells_once_and_skips_still_images(eyes):
    told = []

    async def notice(text):
        told.append(text)

    eyes.v.notice = notice
    base = {"ve": "40%", "paso": False, "fallo": False, "aviso": ""}
    eyes.answers += [base, {**base, "paso": True, "aviso": "Ya bajó."}]
    naps = []

    async def nap(_):
        naps.append(1)
        if len(naps) == 3:
            eyes.motor.tree += '\n- Text "Listo"'

    eyes.v.sleep = nap
    assert "vigilando" in await eyes.v.watch("avísame cuando baje")
    await eyes.v.guard
    assert told == ["Ya bajó."] and len(eyes.asked) == 2 and len(naps) == 3


async def test_watch_stops_when_asked_or_closed(eyes):
    told = []

    async def notice(text):
        told.append(text)

    eyes.v.notice = notice
    eyes.answers.append({"paso": False, "fallo": False})
    await eyes.v.watch("avísame cuando baje")
    assert eyes.v.watching and eyes.v.stop()
    eyes.answers.append({"paso": False, "fallo": False})
    await eyes.v.watch("avísame cuando baje")
    eyes.hand.wins = []
    await eyes.v.guard
    assert told == ["Se cerró la ventana que me pediste vigilar."]


def test_long_pages_keep_what_is_on_screen():
    tree = "\n".join(f'- [{i}] Text "renglón número {i} del artículo"' for i in range(1, 900))
    items = {i: {"screenshot_frame": {"x": 0, "y": (i - 500) * 20, "w": 50, "h": 18}} for i in range(1, 900)}
    rows = read_rows(tree, items, 400, 300, limit=3000)
    assert "número 505 " in rows and "número 1 " not in rows and len(rows) < 3300


@pytest.mark.parametrize(("raw", "fine"), [("2027-01-12T10:00", True), ("2026-12-26T08:00", False), ("2029-01-01T10:00", False), ("mañana", False), ("", False)])
def test_reminder_dates(raw, fine):
    assert (due(raw, NOW) is not None) is fine


def toolbox(eyes):
    copied, added = [], []
    pc = SimpleNamespace(set_clipboard=copied.append, folder=lambda name: Path("D:/nada"))
    box = Toolbox(pc)
    box.now = lambda: NOW
    box.reminders = SimpleNamespace(add=lambda what, when: added.append((what, when)))
    box.vista = eyes.v
    return box, copied, added


async def test_tool_copies_reminds_and_answers(eyes):
    box, copied, added = toolbox(eyes)
    r = await box.run("screen", {"question": "cuál es la respuesta"})
    assert r.ok and r.text == SEEN + "Es 4."
    eyes.answers.append({"texto": "a) 25\nb) 30", "respuesta": "Copiado."})
    await box.run("screen", {"question": "copia el texto", "mode": "copiar"})
    assert copied == ["a) 25\nb) 30"]
    eyes.answers.append({"que": "Entrega de física", "cuando": "2027-01-12T10:00"})
    r = await box.run("screen", {"question": "recuérdame esto", "mode": "recordar"})
    assert added == [("Entrega de física", datetime(2027, 1, 12, 10, 0))] and "12 de enero" in r.text
    eyes.answers.append({"que": "algo", "cuando": ""})
    assert not (await box.run("screen", {"question": "recuérdame esto", "mode": "recordar"})).ok
    assert len(added) == 1


async def test_brain_answers_about_the_screen(eyes, make_brain, outbox):
    box, _, _ = toolbox(eyes)
    brain = make_brain(FakeLLM(), tools=box, router=True)
    eyes.answers.append({"respuesta": "Es la B. " + "Porque la cuenta sale así de clara. " * 12})
    await brain.on_chat("cuál es la respuesta de esta pregunta")
    said = [m for m in outbox if m["type"] in ("say", "say_part")]
    assert len(eyes.asked) == 1 and said[0]["text"].startswith("Es la B.") and all(len(m["text"]) <= 280 for m in said)


def test_pieces_keep_every_word():
    text = "Uno dos. " * 60 + "x" * 700
    parts = pieces(text, 280)
    assert max(map(len, parts)) <= 280 and "".join(parts).replace(" ", "") == text.replace(" ", "")


async def test_reasoning_goes_in_the_request():
    from sapo.gemini import Gemini

    seen = []

    def handler(req):
        seen.append(json.loads(req.content)["generationConfig"])
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    gem = Gemini(lambda: "k", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    await gem.generate("m", [{"role": "user", "content": "x"}], thinking="high")
    await gem.generate("m", [{"role": "user", "content": "x"}])
    assert seen[0]["thinkingConfig"] == {"thinkingLevel": "high"} and seen[1]["thinkingConfig"] == {"thinkingBudget": 0}


async def test_a_stuck_model_does_not_hold_the_answer(monkeypatch):
    from sapo import llm

    asked, dropped = [], []

    class Eyes:
        def has_key(self):
            return True

        async def generate(self, model, messages, **more):
            asked.append((model, more["thinking"]))
            if len(asked) == 1:
                try:
                    await asyncio.sleep(30)
                except asyncio.CancelledError:
                    dropped.append(model)
                    raise
            return {"content": '{"respuesta": "listo"}'}

    monkeypatch.setattr(llm, "QUICK_GAP", 0.01)
    router = llm.Router(MagicMock(), MagicMock(), gemini=Eyes())
    assert await router.reason([b"x"], "p", {}, level="low") == {"respuesta": "listo"}
    first, second = asked[0][0], asked[1][0]
    assert first != second and dropped == [first] and asked[1][1] == "low"
    await router.reason([b"x"], "p", {}, level="low")
    assert asked[2][0] != first and len(asked) == 3


async def test_a_busy_model_gets_another_try(monkeypatch):
    from sapo import llm
    from sapo.gemini import GeminiError

    asked = []

    class Eyes:
        def has_key(self):
            return True

        async def generate(self, model, messages, **more):
            asked.append(model)
            if asked.count(model) == 1:
                raise GeminiError("gemini caído (503)")
            return {"content": '{"respuesta": "listo"}'}

    monkeypatch.setattr(llm, "BUSY_REST", 0)
    router = llm.Router(MagicMock(), MagicMock(), gemini=Eyes())
    assert await router.reason([b"x"], "p", {}, local=False) == {"respuesta": "listo"}
    assert len(asked) == len(set(asked)) + 1


@pytest.mark.parametrize("text", ["q hay en mi pantalla", "q dice aqui", "xq me sale este error", "tmb q dice aqui", "q estoy viendo", "dóónde está más barato esto", "Reume esta página", "explcame este error", "cual es la respuesta corecta"])
def test_understands_chat_spelling_and_misheard_words(text):
    look = wants(text)
    assert look is not None and look.question == text


@pytest.mark.parametrize("text", ["explícale esto a mi mamá", "haz un resumen de la segunda guerra", "dnd venden tacos", "q onda", "xq el cielo es azul", "k haces", "busca una página de tenis"])
def test_chat_spelling_does_not_open_the_eyes(text):
    assert wants(text) is None
