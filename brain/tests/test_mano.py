import asyncio
import io
import json
from unittest.mock import MagicMock

import pytest
from sapo.mano import Hand, MotorError, Refused, Stop, combo, parse_plan
from sapo.ordenes import al_mando, llama_cursor, route, sigue_cursor, suelta_cursor, te_toca
from sapo.protocol import ProtocolError, decode
from sapo.tools import Toolbox


def picture(shade=0):
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (200, 100), (shade, shade, shade)).save(buf, "PNG")
    return buf.getvalue()


def window(i, pid, app, title):
    return {"window_id": i, "pid": pid, "app_name": app, "title": title, "bounds": {"x": 100, "y": -500, "width": 400, "height": 200}}


def element(n, role, label, **kw):
    return {"element_token": f"s1:{n}", "role": role, "label": label, "screenshot_frame": {"x": 10, "y": 10 + n * 20, "w": 40, "h": 10}, **kw}


class FakeMotor:
    def __init__(self, windows, elements=(), refuse=None, tree=""):
        self.windows, self.elements, self.refuse, self.tree = windows, list(elements), refuse or {}, tree
        self.calls, self.alive, self.shade = [], False, 0

    async def start(self):
        self.alive = True

    async def close(self):
        self.alive = False

    async def call(self, name, /, **a):
        self.calls.append((name, a))
        if name == "list_windows":
            return {"windows": self.windows, "images": []}
        if name == "get_window_state":
            self.shade = (self.shade + 40) % 250
            tree = {"tree_markdown": self.tree} if a.get("tree_format") in ("markdown", "both") else {}
            return {"images": [picture(self.shade)], "screenshot_width": 200, "screenshot_height": 100, "snapshot_id": "s1", "elements": self.elements, **tree}
        error = self.refuse.get((name, a.get("delivery_mode", "")))
        if error:
            raise error
        if name == "launch_app" and a.get("name"):
            self.windows.append(window(77, 700, a["name"] + ".exe", a["name"]))
            return {"pid": 700, "images": []}
        return {"images": []}

    def done(self, name):
        return [a for n, a in self.calls if n == name]


def hand(motor, plans, checks=(True,), **kw):
    plans, checks = list(plans), list(checks)
    prompts = []

    async def drive(image, prompt, schema, hard):
        if "nota" in schema["properties"]:
            prompts.append(prompt)
            return json.dumps(plans.pop(0) if len(plans) > 1 else plans[0])
        return json.dumps({"cumplido": checks.pop(0) if len(checks) > 1 else checks[0], "por_que": "se ve"})

    async def nap(seconds):
        await asyncio.sleep(0)

    kw.setdefault("front", lambda: 0)
    made = Hand(motor, drive, sleep=nap, panic=lambda: False, **kw)
    made.prompts = prompts
    return made


def go(*steps, state="sigue", note="ahí voy"):
    return {"nota": note, "estado": state, "pasos": list(steps)}


DONE = go(state="listo", note="ya quedó")
NOTES = window(5, 50, "notepad.exe", "Notas")


async def test_the_hand_clicks_and_writes_by_element_without_the_real_mouse():
    motor = FakeMotor([NOTES], [element(0, "Edit", "Nombre"), element(1, "Button", "Saludar")])
    h = hand(motor, [go({"accion": "escribir", "n": 0, "texto": "ñandú"}, {"accion": "click", "n": 1}), DONE])
    ok, note = await h.run("saluda", "notepad")
    assert ok and note == "se ve"
    assert motor.done("type_text") == [{"pid": 50, "window_id": 5, "element_token": "s1:0", "text": "ñandú"}]
    assert motor.done("click")[0]["element_token"] == "s1:1"
    assert not any("delivery_mode" in a for _, a in motor.calls)
    assert motor.done("end_session") and not h.busy


async def test_the_cursor_comes_out_of_the_frog_and_goes_back():
    motor, sent = FakeMotor([NOTES], [element(0, "Button", "Ok")]), []
    h = hand(motor, [go({"accion": "click", "n": 0}), DONE])

    async def signal(msg):
        sent.append(msg)
        if msg["on"] and "x" not in msg:
            h.at(300, -40)

    h.signal = signal
    assert (await h.run("dale ok"))[0]
    assert motor.done("move_cursor") == [{"x": 300, "y": -40}] * 2
    assert sent[0] == {"type": "hand", "on": True} and sent[-1] == {"type": "hand", "on": False}
    assert sent[1] == {"type": "hand", "on": True, "x": 160, "y": -470}


async def test_buying_or_deleting_needs_permission():
    motor = FakeMotor([NOTES], [element(0, "Button", "Comprar ahora")])
    asked = []

    async def no(question):
        asked.append(question)
        return False

    ok, note = await hand(motor, [go({"accion": "click", "n": 0})]).run("cómpralo", "", no)
    assert not ok and "permiso" in note and "Comprar ahora" in asked[0] and not motor.done("click")
    ok, _ = await hand(motor, [go({"accion": "click", "x": 5, "y": 5, "delicado": True})]).run("bórralo")
    assert not ok and not motor.done("click")


async def test_it_never_types_a_password():
    motor = FakeMotor([NOTES], [element(0, "Edit", "Clave", is_password=True, value="secreta")])
    h = hand(motor, [go({"accion": "escribir", "n": 0, "texto": "1234"})])
    ok, note = await h.run("entra a mi cuenta")
    assert not ok and "contraseña" in note and not motor.done("type_text")
    assert "secreta" not in h.prompts[0]


async def test_while_gaming_it_leaves_the_game_and_the_focus_alone():
    busy = Refused("no se puede por detrás", "background_unavailable", "refused")
    motor = FakeMotor([window(9, 90, "RobloxPlayerBeta.exe", "Roblox"), NOTES], [element(0, "Button", "Ok")], {("click", ""): busy})
    h = hand(motor, [go({"accion": "click", "n": 0}), go(state="no_puedo", note="no me deja")], front=lambda: 9)
    ok, _ = await h.run("dale ok", "", None, True)
    assert not ok and "Roblox" not in h.prompts[0]
    assert {a["pid"] for a in motor.done("get_window_state")} == {50}
    assert not any(a.get("delivery_mode") == "foreground" for _, a in motor.calls)
    assert "mientras juegas" in h.prompts[1]
    await hand(motor, [go({"accion": "click", "n": 0}), DONE]).run("dale ok")
    assert any(a.get("delivery_mode") == "foreground" for _, a in motor.calls)


async def test_stopping_drops_everything():
    motor = FakeMotor([NOTES])
    h = hand(motor, [DONE])
    started = asyncio.Event()

    async def drive(image, prompt, schema, hard):
        started.set()
        await asyncio.sleep(60)

    h.drive = drive
    task = asyncio.create_task(h.run("algo largo"))
    await started.wait()
    assert h.busy and h.stop()
    assert await task == (False, "me detuve")
    assert not h.busy and not h.stop() and motor.done("end_session")


async def test_f8_lets_go():
    motor, down = FakeMotor([NOTES]), []
    h = hand(motor, [DONE])
    h.panic = lambda: bool(down)

    async def drive(image, prompt, schema, hard):
        down.append(1)
        await asyncio.sleep(60)

    h.drive = drive
    assert await h.run("algo largo") == (False, "me detuve")


async def test_it_opens_what_is_missing_and_asks_before_a_console():
    motor = FakeMotor([NOTES])
    h = hand(motor, [DONE])
    assert (await h.run("suma", "Calculadora"))[0]
    assert motor.done("launch_app") == [{"name": "Calculadora"}] and h.win.id == 77
    h = hand(FakeMotor([NOTES]), [go({"accion": "abrir", "texto": "PowerShell"})])
    ok, note = await h.run("abre la consola")
    assert not ok and "permiso" in note and not h.motor.done("launch_app")


async def test_it_does_not_claim_what_it_cannot_see():
    h = hand(FakeMotor([NOTES]), [DONE], checks=[False])
    ok, note = await h.run("algo")
    assert not ok and "no logré" in note


async def test_no_windows_or_no_answer_is_told_as_is():
    ok, note = await hand(FakeMotor([]), [DONE]).run("algo")
    assert not ok and "ninguna ventana" in note
    h = hand(FakeMotor([NOTES]), [DONE])

    async def mute(image, prompt, schema, hard):
        return ""

    h.drive = mute
    ok, note = await h.run("algo")
    assert not ok and "no me contestó" in note


def test_plans_and_keys_are_cleaned():
    plan = parse_plan('x {"nota": "a", "estado": "raro", "pasos": [{"accion": "hackear"}, {"accion": "click", "n": 1}, 3]}')
    assert plan.state == "sigue" and plan.steps == [{"accion": "click", "n": 1}]
    assert parse_plan("nada") is None and parse_plan("[1]") is None
    assert combo("Control+L") == ["ctrl", "l"] and combo("intro") == ["return"]
    assert issubclass(Stop, Exception)


@pytest.mark.parametrize(
    "said,goal",
    [
        ("Sapo, controla la compu y búscame un video de gatos en YouTube", "búscame un video de gatos en YouTube"),
        ("toma el control de la compu, abre Paint y dibuja un sapo", "abre Paint y dibuja un sapo"),
        ("abre la configuración de Windows y pon modo oscuro con tu cursor", "abre la configuración de Windows y pon modo oscuro"),
        ("usa la compu para apagar el bluetooth", "apagar el bluetooth"),
    ],
)
def test_the_whole_order_reaches_the_hand(said, goal):
    plan = route(said)
    assert plan["herramienta"] == "pantalla.tarea" and plan["args"]["tarea"] == goal


@pytest.mark.parametrize("said", ["agarra la compra de ayer", "abre la calculadora", "saca tu cursor"])
def test_other_orders_stay_where_they_were(said):
    assert route(said)["herramienta"] != "pantalla.tarea"


def test_the_frog_says_where_it_is():
    assert decode('{"type": "hand", "x": 3, "y": -4.5}') == {"type": "hand", "x": 3.0, "y": -4.5}
    for bad in ('{"type": "hand"}', '{"type": "hand", "x": true, "y": 1}', '{"type": "hand", "x": 1e9, "y": 1}'):
        with pytest.raises(ProtocolError):
            decode(bad)


async def test_the_quick_eye_goes_first_and_the_big_one_when_it_gets_hard(monkeypatch):
    from sapo import llm
    from sapo.gemini import GeminiError

    asked = []

    class Eyes:
        def has_key(self):
            return True

        async def generate(self, model, messages, **kw):
            asked.append(model)
            if model == llm.AGENT_MODELS[0]:
                await asyncio.sleep(5)
            if model == llm.AGENT_MODELS[1]:
                raise GeminiError("caído")
            return {"content": model}

    monkeypatch.setattr(llm, "DRIVE_SECONDS", 0.01)
    router = llm.Router(MagicMock(), MagicMock(), gemini=Eyes())
    router.game = True
    assert await router.drive(b"x", "p", {}) == llm.GAME_MODEL and asked == [llm.GAME_MODEL]
    asked.clear()
    assert await router.drive(b"x", "p", {}, True) == llm.GAME_MODEL and asked == [*llm.AGENT_MODELS, llm.GAME_MODEL]
    asked.clear()
    assert await router.drive(b"x", "p", {}, True) == llm.GAME_MODEL and asked == [llm.GAME_MODEL]


class OneHand:
    busy = True
    halted = spoken = False

    def __init__(self, out):
        self.out, self.runs, self.stopped = out, [], 0

    async def run(self, *a):
        self.runs.append(a)
        if isinstance(self.out, Exception):
            raise self.out
        return self.out

    def stop(self):
        self.stopped += 1


async def test_control_pc_uses_the_hand_even_while_gaming():
    box = Toolbox(MagicMock())
    box.hand = OneHand((True, "ya quedó"))
    r = await box.run("control_pc", {"goal": "abre eso"}, game=True)
    assert r.ok and box.hand.runs == [("abre eso", "", None, True)]
    box.hand = OneHand(MotorError("no arrancó el motor del cursor"))
    r = await box.run("control_pc", {"goal": "abre eso"})
    assert not r.ok and "no arrancó" in r.text


async def test_saying_stop_reaches_the_hand(make_brain):
    box = Toolbox(MagicMock())
    box.hand = OneHand((True, ""))
    brain = make_brain(None, tools=box)
    await brain.on_chat("para")
    assert box.hand.stopped == 1


@pytest.mark.parametrize(
    ("said", "goal"),
    [
        ("Sapo, controla la compu y búscame un video de gatos", "búscame un video de gatos"),
        ("toma el control de la compu y pon modo oscuro", "pon modo oscuro"),
        ("dibuja un sapo en paint con tu cursor", "dibuja un sapo en paint"),
        ("saca tu cursor", ""),
        ("ten control de tus emociones", ""),
        ("cómo controlo la compu desde el cel", ""),
    ],
)
def test_taking_over_keeps_only_the_task(said, goal):
    assert al_mando(said) == goal


@pytest.mark.parametrize("text", [
    "dale clic en guardar", "sapo dale clic al botón azul", "haz doble clic en la carpeta", "presiona enter", "oprime el botón de enviar", "llena este formulario con mi nombre",
    "baja la página", "marca la casilla de términos", "arrastra el archivo a la carpeta de fotos", "escribe hola en el buscador", "cierra el anuncio", "abre el primer resultado",
    "quiero que me llenes este formulario", "¿me puedes dar clic en guardar", "abre youtube y dale clic al primer video", "usa tu cursor para abrir la calculadora",
])
def test_direct_orders_go_to_the_cursor(text):
    assert al_mando(text)


@pytest.mark.parametrize("text", [
    "pon música", "baja el brillo", "cómo le doy clic derecho en una mac", "qué pasa si presiono enter", "ya le di clic y no jala", "no sé cómo llenar el formulario", "dale play",
    "toca una canción", "pon la primera canción", "contesta la llamada", "completa la frase: el que madruga", "márcale a mi mamá", "se me borró la página", "abre spotify y pon música",
])
def test_everyday_talk_does_not_wake_the_cursor(text):
    assert not al_mando(text) and not llama_cursor(text) and not sigue_cursor(text) and not te_toca(text)


def test_short_words_for_the_cursor():
    assert all(llama_cursor(t) for t in ("usa tu cursor", "Sapo, activa el cursor.", "modo cursor"))
    assert all(sigue_cursor(t) for t in ("sigue", "Continúa.", "termínalo", "sigue con eso")) and not sigue_cursor("sigue la canción") and not sigue_cursor("hazlo")
    assert all(te_toca(t) for t in ("hazlo tú", "mejor hazlo por mí"))
    assert suelta_cursor("olvídalo", False) and suelta_cursor("no", True) and not suelta_cursor("no", False)


ASKS = {**go(state="pregunta", note="hay dos"), "respuesta": "¿Cuál Luis, García o Pérez?"}
NAMED = {**DONE, "respuesta": "Ya le escribí a Luis García."}


def handy(make_brain, plans, **kw):
    motor = FakeMotor([NOTES], [element(0, "Button", "Luis")])
    box = Toolbox(MagicMock())
    box.hand = hand(motor, plans, **kw)
    return make_brain(None, tools=box, router=True), box.hand


def said(outbox):
    return [m for m in outbox if m["type"] == "say"]


async def test_the_answer_goes_on_with_the_task(make_brain, outbox):
    brain, h = handy(make_brain, [ASKS, NAMED])
    await brain.on_chat("con tu cursor escríbele a luis")
    assert said(outbox)[-1]["text"] == "¿Cuál Luis, García o Pérez?" and said(outbox)[-1]["listen"] is True
    await brain.on_chat("García")
    assert "escríbele a luis" in h.prompts[-1] and "García" in h.prompts[-1] and "¿Cuál Luis" in h.prompts[-1]
    assert said(outbox)[-1]["text"] == "Ya le escribí a Luis García." and "listen" not in said(outbox)[-1]
    assert h.waiting() is None


async def test_another_order_or_a_chat_is_not_an_answer(make_brain):
    brain, h = handy(make_brain, [ASKS])
    await brain.on_chat("con tu cursor escríbele a luis")
    assert [brain.steers(t) for t in ("pon música", "¿qué hora es?", "cómo estás", "el primero", "olvídalo")] == ["", "", "", "contesta", "suelta"]


async def test_a_late_phrase_is_not_an_answer(make_brain):
    now = [0.0]
    brain, h = handy(make_brain, [ASKS], clock=lambda: now[0])
    await brain.on_chat("con tu cursor escríbele a luis")
    now[0] = 80.0
    assert brain.steers("el primero") == "contesta"
    now[0] = 100.0
    assert brain.steers("el primero") == ""


async def test_calling_the_cursor_asks_and_then_works(make_brain, outbox):
    brain, h = handy(make_brain, [DONE])
    await brain.handle(decode('{"type": "cursor"}'))
    assert said(outbox)[-1]["text"] == "¿Qué hago con mi cursor?" and said(outbox)[-1]["listen"] is True
    await brain.on_chat("ordena mis notas por fecha")
    assert "ordena mis notas por fecha" in h.prompts[-1] and h.waiting() is None


async def test_calling_it_and_regretting_it(make_brain, outbox):
    brain, h = handy(make_brain, [DONE])
    await brain.on_chat("usa tu cursor")
    assert h.waiting() is not None
    await brain.on_chat("no")
    assert h.waiting() is None and not h.prompts and "guardo mi cursor" in said(outbox)[-1]["text"]


async def test_calling_it_while_it_works_stops_it_and_it_can_go_on(make_brain, outbox):
    brain, h = handy(make_brain, [{**go({"accion": "click", "n": 0}), "apunta": "folio 77"}, DONE])
    seen, inner = asyncio.Event(), h.drive

    async def slow(*a):
        if not seen.is_set():
            seen.set()
            await asyncio.sleep(30)
        return await inner(*a)

    h.drive = slow
    task = asyncio.create_task(brain.on_chat("con tu cursor ordena mis notas"))
    await asyncio.wait_for(seen.wait(), 5)
    await brain.handle({"type": "cursor"})
    await asyncio.wait_for(task, 5)
    assert not h.busy and "sigue" in said(outbox)[-1]["text"] and h.unfinished().goal == "ordena mis notas"
    await brain.on_chat("sigue")
    assert "ordena mis notas" in h.prompts[-1] and h.unfinished() is None


async def test_do_it_yourself_takes_the_last_request(make_brain):
    brain, h = handy(make_brain, [DONE])
    brain.memory.add_message("user", "cómo pongo la compu en modo oscuro")
    await brain.on_chat("hazlo tú")
    assert "modo oscuro" in h.prompts[-1]


async def test_the_cursor_waits_for_the_quota_and_gives_up_when_the_day_is_over():
    from sapo import llm
    from sapo.gemini import GeminiError

    naps, state = [], {"wait": 21.0, "until": 1}

    class Eyes:
        def has_key(self):
            return True

        async def generate(self, model, messages, **kw):
            if len(naps) < state["until"]:
                raise GeminiError("sin cupo", wait=state["wait"])
            return {"content": model}

    async def nap(seconds):
        naps.append(seconds)

    router = llm.Router(MagicMock(), MagicMock(), gemini=Eyes())
    router.game, router.pause = True, nap
    assert await router.drive(b"x", "p", {}) == llm.GAME_MODEL and naps == [21.5]
    naps.clear()
    state["until"] = 9
    assert await router.drive(b"x", "p", {}) == "" and naps == [21.5, 21.5]
    naps.clear()
    router.retry_at, state["wait"] = 0.0, 0.0
    assert await router.drive(b"x", "p", {}) == "" and not naps


def test_the_quota_tells_how_long_to_wait():
    from sapo.gemini import QUOTA_WAIT, quota_wait

    minute = '{"details": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}, {"retryDelay": "34.2s"}]}'
    assert quota_wait(minute) == 34.2 and quota_wait("") == QUOTA_WAIT
    assert quota_wait(minute.replace("PerMinute", "PerDay")) == 0.0


async def test_the_window_you_were_using_comes_back():
    front, back = [9], []
    motor = FakeMotor([NOTES], [element(0, "Button", "Ok")], refuse={("click", ""): Refused("no se deja", "background_unavailable", "refused")})
    inner = motor.call

    async def call(name, /, **a):
        if a.get("delivery_mode") == "foreground":
            front[0] = 5
        return await inner(name, **a)

    motor.call = call

    def give(window):
        back.append(window)
        front[0] = window

    h = hand(motor, [go({"accion": "click", "n": 0}), DONE], front=lambda: front[0], back=give)
    ok, _ = await h.run("dale ok", "notepad")
    assert ok and back == [9] and front == [9]


TREE = """- Window "Planes"
  - Pane "Planes"
    - [0] Document "Planes" [value="http://x/" actions=[text]]
      - Text "Plan Pro"
      - [1] Text "Incluye 120 GB" [actions=[text]]
      - Text "Plan "Joven"" [id=joven]
      - [2] Text [actions=[text]]
      - [3] Text "Incluye 60 GB" [actions=[text]]
        - DataItem "Mes"
        - DataItem "Total"
        - DataItem "Ver"
      - [4] Hyperlink "Ver" [actions=[invoke]]
      - Text "Ver"
      - Image "Mapa"
"""


async def test_titles_and_tables_without_a_number_are_read_in_order():
    items = [element(0, "Document", "Planes"), element(1, "Text", "Incluye 120 GB"), element(2, "Text", ""), element(3, "Text", "Incluye 60 GB"), element(4, "Hyperlink", "Ver")]
    motor = FakeMotor([NOTES], items, tree=TREE)
    h = hand(motor, [go({"accion": "click", "n": 4}), DONE])
    assert (await h.run("dime el plan", "notepad"))[0]
    rows = h.prompts[0].split("toca", 1)[1]
    found = [rows.index(t) for t in ("[0] Document", "- Plan Pro", "[1] Text", '- Plan "Joven"', "[3] Text", "- Mes | Total\n", "[4] Hyperlink", "- Mapa")]
    assert found == sorted(found)
    assert "- Ver" not in rows and "Pane" not in rows
    assert motor.done("click")[0]["element_token"] == "s1:4"


async def test_a_window_with_only_loose_text_is_still_read():
    h = hand(FakeMotor([NOTES], tree='- Text "Folio 81"\n' + '- DataItem "x"\n' * 5000), [DONE])
    assert (await h.run("dime el folio", "notepad"))[0]
    assert "- Folio 81\n" in h.prompts[0] and "(ninguno" not in h.prompts[0]
    assert len(h.prompts[0]) < 9000
