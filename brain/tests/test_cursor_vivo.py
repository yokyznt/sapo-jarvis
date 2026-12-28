import asyncio

import pytest
from sapo.mano import SWAY, Refused, click_order, frame_order
from sapo.ordenes import al_mando, route
from tests.test_mano import DONE, NOTES, FakeMotor, element, go, hand, window

HERMES = window(9, 90, "Hermes.exe", "Hermes")


class Desk:
    def __init__(self):
        self.now, self.did = {}, []

    def state(self, window):
        return self.now.get(window, "")

    def frame(self, window, do):
        self.did.append((window, do))
        self.now[window] = do


@pytest.mark.parametrize(
    "goal,order",
    [
        ("minimízame hermes", ("minimiza", "hermes")),
        ("me minimices hermes", ("minimiza", "hermes")),
        ("minimiza la ventana de Hermes con el cursor porfa", ("minimiza", "hermes")),
        ("oye q me minimices hermes", ("minimiza", "hermes")),
        ("maximiza chrome", ("maximiza", "chrome")),
        ("cierra el bloc de notas", ("cierra", "bloc de notas")),
        ("minimiza esta ventana", ("minimiza", "")),
        ("minimiza hermes y abre notas", None),
        ("minimiza todo", None),
        ("cierra esta ventana", None),
        ("busca cómo minimizar hermes", None),
    ],
)
def test_window_orders(goal, order):
    assert frame_order(goal) == order


def test_click_orders():
    assert click_order("dale clic a Guardar") == "guardar"
    assert click_order("dale click al botón de Enviar con el cursor") == "enviar"
    assert click_order("aprieta el botón guardar") == "guardar"
    assert click_order("escribe hola") == ""


@pytest.mark.parametrize(
    "said,goal",
    [
        ("minimízame hermes con el cursor", "minimízame hermes"),
        ("sapo, minimiza hermes con el mouse", "sapo, minimiza hermes"),
        ("con el cursor minimiza hermes", "minimiza hermes"),
        ("me duele la mano con el mouse", ""),
        ("no puedo jugar con el mouse", ""),
        ("qué se hace con el cursor", ""),
    ],
)
def test_the_cursor_is_called_by_either_name(said, goal):
    assert al_mando(said) == goal


def test_it_goes_to_the_hand_without_a_model():
    assert route("minimízame hermes con el cursor")["herramienta"] == "pantalla.tarea"


async def test_it_minimizes_once_without_thinking():
    motor, desk = FakeMotor([NOTES, HERMES]), Desk()
    h = hand(motor, [DONE], state=desk.state, frame=desk.frame)
    ok, note = await h.run("minimízame hermes")
    assert ok and note == "Listo, minimicé Hermes." and h.spoken
    assert desk.did == [(9, "minimiza")] and not h.prompts
    assert {"x": 385.0, "y": -484} in motor.done("move_cursor")


async def test_it_uses_the_real_button_when_there_is_one():
    desk = Desk()
    motor = FakeMotor([HERMES], [element(4, "Button", "Minimizar", frame={"x": 400, "y": -498, "w": 40, "h": 30})])
    plain_call = motor.call

    async def call(name, /, **a):
        if name == "click":
            desk.now[9] = "minimiza"
        return await plain_call(name, **a)

    motor.call = call
    ok, _ = await hand(motor, [DONE], state=desk.state, frame=desk.frame).run("minimiza hermes")
    names = [n for n, _ in motor.calls]
    assert ok and len(motor.done("click")) == 1 and not desk.did
    assert {"x": 420.0, "y": -483.0} in motor.done("move_cursor") and names.index("move_cursor") < names.index("click")


async def test_what_is_minimized_stays_that_way():
    motor, desk = FakeMotor([HERMES]), Desk()
    desk.now[9] = "minimiza"
    ok, note = await hand(motor, [DONE], state=desk.state, frame=desk.frame).run("minimiza hermes")
    assert ok and "ya estaba" in note and not desk.did and not motor.done("click")


async def test_the_model_does_not_minimize_twice():
    desk = Desk()
    motor = FakeMotor([HERMES, NOTES], [element(0, "Button", "Ocultar")])
    plain_call = motor.call

    async def call(name, /, **a):
        if name == "click":
            desk.now[9] = "minimiza"
        return await plain_call(name, **a)

    motor.call = call
    ok, _ = await hand(motor, [go({"accion": "click", "n": 0})], state=desk.state, frame=desk.frame).run("esconde esa ventana grande", "hermes")
    assert ok and len(motor.done("click")) == 1


async def test_after_minimizing_it_goes_on_with_another_window():
    desk = Desk()
    motor = FakeMotor([HERMES, NOTES], [element(0, "Button", "Ocultar")])
    plain_call = motor.call

    async def call(name, /, **a):
        if name == "click":
            desk.now[9] = "minimiza"
        return await plain_call(name, **a)

    motor.call = call
    h = hand(motor, [go({"accion": "click", "n": 0}), DONE], state=desk.state, frame=desk.frame)
    ok, _ = await h.run("minimiza hermes y dime qué dice notas", "hermes")
    assert ok and len(motor.done("click")) == 1 and h.win.id == 5 and "ya quedó minimizada" in h.prompts[-1]


async def test_a_plain_click_needs_no_model():
    motor = FakeMotor([NOTES], [element(0, "Button", "Guardar"), element(1, "Text", "Guardar")])
    h = hand(motor, [DONE])
    ok, note = await h.run("dale clic a guardar")
    names = [n for n, _ in motor.calls]
    assert ok and "Le di clic a «Guardar»" in note and not h.prompts
    assert len(motor.done("click")) == 1 and "move_cursor" in names[: names.index("click")]


async def test_two_equal_buttons_are_left_to_the_model():
    motor = FakeMotor([NOTES], [element(0, "Button", "Guardar"), element(1, "Button", "Guardar")])
    h = hand(motor, [DONE])
    await h.run("dale clic a guardar")
    assert h.prompts and not motor.done("click")


async def test_a_risky_click_still_asks():
    motor = FakeMotor([NOTES], [element(0, "Button", "Eliminar")])
    ok, note = await hand(motor, [DONE]).run("dale clic a eliminar")
    assert not ok and "permiso" in note and not motor.done("click")


async def test_it_moves_while_it_thinks(monkeypatch):
    monkeypatch.setattr("sapo.mano.BEAT", 0.01)
    motor = FakeMotor([NOTES], [element(0, "Button", "Ok")])
    h = hand(motor, [DONE])
    quick = h.drive

    async def slow(*a):
        await asyncio.sleep(0.2)
        return await quick(*a)

    h.drive = slow
    assert (await h.run("revisa mis notas"))[0]
    spots = {(m["x"], m["y"]) for m in motor.done("move_cursor")}
    assert len(spots) >= len(SWAY)


async def test_the_motor_takes_one_order_at_a_time(tmp_path, monkeypatch):
    from sapo.mano import Motor

    motor, live, peak, busy = Motor(tmp_path), 0, 0, [True]

    async def request(method, params, timeout=0):
        nonlocal live, peak
        if busy and busy.pop():
            raise Refused("A turn is in progress. No actions queued.")
        live += 1
        peak = max(peak, live)
        await asyncio.sleep(0.01)
        live -= 1
        return {}

    motor.request = request
    await asyncio.gather(*(motor.call("move_cursor", x=1, y=1) for _ in range(4)))
    assert peak == 1
