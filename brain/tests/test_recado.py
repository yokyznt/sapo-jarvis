import asyncio
from unittest.mock import MagicMock

import pytest

from sapo.recado import Letter, fill, unglue, wants
from sapo.tools import Toolbox
from sapo.whatsapp import Chats, WhatsApp

COMPAS = "1203630000001@g.us"
ESCUELA = "1203630000002@g.us"
ANA = "5210000000001@s.whatsapp.net"

ORDERS = [
    ("manda un mensaje a un grupo que tengo en whatsapp", "", ""),
    ("mandar mensaje a grupo de whatsapp", "", ""),
    ("quiero que le mandes un mensaje a un grupo de whatsapp", "", ""),
    ("manda un mensaje al grupo de la escuela en whatsapp que ya voy", "la escuela", "ya voy"),
    ("manda un mensaje a un grupo que tengo en whatsapp q se llama Los Compas q ya voy", "Los Compas", "ya voy"),
    ("oye sapo manda un mensaje al grupo Los Compas de whatsapp y diles que buenas noches", "Los Compas", "buenas noches"),
    ("puedes mandar un mensaje al grupo Los Compas", "Los Compas", ""),
    ("mandale msj al grupo Los Compas q ya voy", "Los Compas", "ya voy"),
    ("en el grupo Los Compas pon que ya voy", "Los Compas", "ya voy"),
    ("escribe en el grupo Los Compas que ya voy", "Los Compas", "ya voy"),
    ("diles a los del grupo Los Compas que mañana hay partido a las 5", "Los Compas", "mañana hay partido a las 5"),
    ("abre whatsapp y manda un mensaje al grupo Los Compas que hola", "Los Compas", "hola"),
    ("manda q ya voy al grupo Los Compas", "Los Compas", "ya voy"),
    ("manda un mensaje al grupo Los Compas: ya voy, espérenme", "Los Compas", "ya voy, espérenme"),
    ("saluda a los del grupo Los Compas en whatsapp", "Los Compas", "¡Hola a todos!"),
    ("manda un mensaje al grupo de la escuela y salúdalos", "la escuela", "¡Hola a todos!"),
]


@pytest.mark.parametrize(("said", "to", "text"), ORDERS)
def test_group_orders(said, to, text):
    assert wants(said) == Letter("whatsapp", to, text, True)


def test_a_group_inside_the_text_is_not_the_destination():
    assert wants("mandale un mensaje a Ana por whatsapp que nos vemos en el grupo de estudio") == Letter("whatsapp", "Ana", "nos vemos en el grupo de estudio")


@pytest.mark.parametrize("said", [
    "pon musica del grupo Firme", "pon al grupo Frontera", "qué mensajes hay en el grupo Los Compas", "me mandaron un mensaje en el grupo", "cómo mando un mensaje a un grupo",
    "no mandes el mensaje al grupo", "recuérdame mandar un mensaje al grupo mañana", "manda la foto al grupo Los Compas", "mándale un mensaje a hermes que siga", "manda un correo a Juan",
    "escribe hola en el bloc de notas", "abre whatsapp", "quiero que me digas qué hay en el grupo", "léeme los mensajes del grupo", "dime un mensaje bonito", "saluda",
])
def test_not_an_order(said):
    assert wants(said) is None


def test_filling_what_was_missing():
    assert fill(Letter(group=True), "al de los compas").to == "los compas"
    assert fill(Letter(group=True), "el de la escuela y diles que ya voy") == Letter("whatsapp", "la escuela", "ya voy", True)
    assert fill(Letter(to="Los Compas", group=True), "diles que ya llegué, ábranme").text == "ya llegué, ábranme"
    assert fill(Letter(group=True), "olvídalo") is None


def test_a_known_group_name_separates_the_text():
    assert unglue(wants("mandale un mensaje al grupo Los Compas hola a todos"), ["Los Compas"]) == Letter("whatsapp", "Los Compas", "hola a todos", True)
    assert unglue(Letter(to="Los Compas", group=True), ["Los Compas"]).lacks == "text"


class Quiet:
    async def chat(self, *a, **k):
        raise AssertionError("un recado no debe pasar por el modelo")

    chat_tools = stream = chat


@pytest.fixture
def post(tmp_path, make_brain, outbox):
    wa = WhatsApp(tmp_path / "whatsapp")
    wa.path.mkdir()
    (wa.path / "vinculada").touch()
    wa.store = Chats()
    wa.store.person(ANA, "Escuela Ana", True)
    wa.store.chat(COMPAS, "Los Compas", 10)
    wa.store.chat(ESCUELA, "Escuela 3B", 20)
    sent = []

    async def send(jid, text):
        sent.append((jid, text))

    wa.send = send
    tools = Toolbox(MagicMock(), MagicMock(), MagicMock())
    tools.attach_whatsapp(wa)
    brain = make_brain(Quiet(), tools=tools, router=True)

    async def talk(*lines):
        for line in lines:
            task = asyncio.create_task(brain.on_chat(line))
            for _ in range(50):
                await asyncio.sleep(0)
                if task.done() or brain.pending:
                    break
            if task.done():
                task.result()
        for _ in range(50):
            await asyncio.sleep(0)
        return [m for m in outbox if m["type"] in ("say", "confirm")]

    return talk, sent, wa, brain


async def test_the_whole_order_asks_what_is_missing_and_sends(post):
    talk, sent, _, _ = post
    out = await talk("manda un mensaje a un grupo que tengo en whatsapp", "los compas", "que ya voy", "sí")
    assert [m["text"] for m in out] == ["¿A qué grupo?", "¿Qué les digo?", "¿Le mando a Los Compas: «Ya voy»?", "Listo, ya lo mandé."]
    assert out[0]["listen"] and out[1]["listen"] and out[2]["say"] == "¿Lo mando?"
    assert sent == [(COMPAS, "Ya voy")]


async def test_nothing_is_sent_without_a_yes(post):
    talk, sent, _, _ = post
    await talk("manda un mensaje al grupo Los Compas que ya voy", "no")
    await talk("manda un mensaje al grupo Los Compas", "olvídalo")
    assert not sent


async def test_a_group_order_never_picks_a_person(post):
    talk, sent, _, _ = post
    await talk("manda un mensaje al grupo de la escuela que ya voy", "mándalo")
    assert sent == [(ESCUELA, "Ya voy")]


async def test_an_unknown_group_asks_again_and_keeps_the_text(post):
    talk, sent, _, _ = post
    out = await talk("manda un mensaje al grupo Zapatos que ya voy", "los conpas", "va")
    assert out[0]["text"].startswith("No encontré ese grupo") and sent == [(COMPAS, "Ya voy")]


async def test_another_order_drops_the_draft(post):
    talk, sent, _, brain = post
    await talk("manda un mensaje a un grupo de whatsapp")
    assert brain.mailing("sube el volumen") is None and brain.draft[0] is None and not sent


async def test_without_a_session_it_says_so_first(post):
    talk, sent, wa, _ = post
    (wa.path / "vinculada").unlink()
    out = await talk("manda un mensaje a un grupo de whatsapp")
    assert "no está vinculado" in out[0]["text"] and not sent


ORDER = "manda un mensaje al grupo Los Compas que llego a las 5"


def cards(outbox):
    return [m["note"] for m in outbox if m["type"] == "confirm"]


async def test_the_card_carries_who_and_what(post, outbox):
    talk, sent, _, _ = post
    await talk(ORDER, "sí")
    assert cards(outbox) == [{"to": "Los Compas", "net": "WhatsApp", "text": "Llego a las 5", "open": False, "secs": 60.0, "max": 2000}]
    assert [m["type"] for m in outbox if m["type"].startswith("confirm")] == ["confirm", "confirm_done"] and sent == [(COMPAS, "Llego a las 5")]


async def test_a_change_is_shown_again_before_sending(post, outbox):
    talk, sent, _, _ = post
    out = await talk(ORDER, "cambia las 5 por las 6")
    assert not sent and [c["text"] for c in cards(outbox)] == ["Llego a las 5", "Llego a las 6"] and out[-1]["say"] == "¿Así lo mando?"
    await talk("agrégale que lleven refrescos", "va, mándalo")
    assert sent == [(COMPAS, "Llego a las 6, lleven refrescos")]


async def test_modify_without_saying_what_asks_and_then_takes_the_new_text(post, outbox):
    talk, sent, _, _ = post
    out = await talk(ORDER, "modifícalo")
    assert out[-1]["say"] == "¿Cómo lo pongo?" and cards(outbox)[-1]["open"] and not sent
    await talk("ya no voy, perdón")
    assert cards(outbox)[-1]["text"] == "Ya no voy, perdón" and not cards(outbox)[-1]["open"] and not sent
    await talk("sí")
    assert sent == [(COMPAS, "Ya no voy, perdón")]


async def test_the_notch_sends_what_it_shows(post, outbox):
    talk, sent, _, brain = post
    await talk(ORDER)
    cid = next(iter(brain.pending))
    await brain.handle({"type": "confirm_edit", "id": cid, "on": True})
    await talk("sí")
    assert not sent and brain.pending and len(cards(outbox)) == 1
    await brain.handle({"type": "confirm_reply", "id": cid, "ok": True, "text": "Llego a las 7\ncon Ana"})
    await talk()
    assert sent == [(COMPAS, "Llego a las 7\ncon Ana")] and not brain.pending and not brain.notes


async def test_leaving_the_editor_goes_back_to_asking(post, outbox):
    talk, sent, _, brain = post
    await talk(ORDER)
    cid = next(iter(brain.pending))
    for on in (True, False):
        await brain.handle({"type": "confirm_edit", "id": cid, "on": on})
        await talk()
    assert brain.pending and not sent
    await talk("no")
    assert not sent and not brain.pending


@pytest.mark.parametrize("text", ["x" * 2001, "\x07"])
async def test_a_text_that_does_not_fit_is_not_sent(post, text):
    talk, sent, _, brain = post
    await talk(ORDER)
    await brain.handle({"type": "confirm_reply", "id": next(iter(brain.pending)), "ok": True, "text": text})
    await talk()
    assert not sent and not brain.pending


async def test_another_order_drops_the_message(post):
    talk, sent, _, _ = post
    await talk(ORDER)
    await talk("manda un mensaje al grupo Escuela 3B que ya voy")
    await talk("sí")
    assert sent == [(ESCUELA, "Ya voy")]


ME = "5210000000009@s.whatsapp.net"


@pytest.mark.parametrize("said", ["mis notas personales de whatsapp", "mi mismo", "mi mismo número", "mi número", "mis notas de whatsapp", "mi propio chat"])
async def test_a_note_to_myself_goes_to_my_own_number(post, said):
    talk, sent, wa, _ = post
    wa.store.person("5210000000008@s.whatsapp.net", "Notas Número Mi Mismo", True)
    await wa.on({"ev": "me", "jid": ME})
    out = await talk(f"manda un mensaje a {said} que diga comprar leche", "sí")
    assert out[0]["text"] == "¿Le mando a tu propio chat: «Comprar leche»?" and sent == [(ME, "Comprar leche")]


async def test_without_my_number_nobody_gets_the_note(post):
    talk, sent, _, _ = post
    out = await talk("manda un mensaje a mis notas que diga comprar leche")
    assert "tu número" in out[-1]["text"] and not sent
