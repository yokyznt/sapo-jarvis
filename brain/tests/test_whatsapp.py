import json

import pytest

from sapo.despacho import despachar
from sapo.whatsapp import Chats, WhatsApp, WhatsAppError, understand

ANA = "5210000000001@s.whatsapp.net"
LUIS = "5210000000002@s.whatsapp.net"


def msg(mid, chat, text, mine=False, ts=1000, name=""):
    return {"id": mid, "chat": chat, "alt": "", "sender": "" if mine else chat, "name": name, "mine": mine, "ts": ts, "text": text}


@pytest.fixture
def wa(tmp_path):
    w = WhatsApp(tmp_path / "whatsapp")
    w.path.mkdir()
    (w.path / "vinculada").touch()
    w.store = Chats()
    w.store.person(ANA, "Ana López", True)
    w.store.person(LUIS, "Luis", True)
    w.store.add([msg("1", ANA, "ya llegué a la casa", ts=1000), msg("2", LUIS, "vamos al cine", ts=2000)], live=True)
    return w


def test_reads_and_searches(wa):
    assert "Ana López (1): ya llegué a la casa" in wa.overview()
    assert "vamos al cine" in wa.conversation("luis")
    assert "Luis" in wa.lookup("cine")
    with pytest.raises(WhatsAppError):
        wa.conversation("Pedro")


def test_ambiguous_contact_never_guesses(wa):
    wa.store.person("5210000000003@s.whatsapp.net", "Ana Ruiz", True)
    with pytest.raises(WhatsAppError, match="varios"):
        wa.pick("ana")


def test_chats_never_touch_disk(wa):
    wa.publish()
    for p in wa.path.rglob("*"):
        assert p.is_dir() or (b"cine" not in p.read_bytes() and b"521000" not in p.read_bytes())


def test_session_is_sealed_at_rest(wa):
    (wa.path / "sesion.db").write_bytes(b"llave-de-sesion")
    wa.seal()
    assert not (wa.path / "sesion.db").exists()
    assert b"llave" not in (wa.path / "sesion.sello").read_bytes()
    wa.unseal()
    assert (wa.path / "sesion.db").read_bytes() == b"llave-de-sesion"


async def test_unlink_erases_everything(wa):
    (wa.path / "sesion.db").write_bytes(b"x")
    wa.seal()
    await wa.unlink()
    assert [p.name for p in wa.path.iterdir()] == ["estado.json"] and wa.store is None
    assert json.loads((wa.path / "estado.json").read_text("utf-8"))["linked"] is False


def test_send_and_read_orders():
    names = {"whatsapp_send", "whatsapp_read", "whatsapp_chats", "whatsapp_search"}
    calls = despachar("mándale un whatsapp a Juan que ya llegué", names)
    assert calls[0]["function"]["name"] == "whatsapp_send"
    assert calls[0]["function"]["arguments"]["to"].lower() == "juan"
    assert calls[0]["function"]["arguments"]["text"] == "ya llegué"
    assert understand("léeme los mensajes de Ana")[1] == {"who": "ana"}
    assert understand("qué mensajes nuevos tengo en whatsapp") == ("whatsapp_chats", {"unread": True})
    assert understand("lee mis mensajes de whatsapp") == ("whatsapp_chats", {"unread": False})
    assert understand("qué me escribió Luis") == ("whatsapp_read", {"who": "luis"})
    assert understand("busca cine en whatsapp") == ("whatsapp_search", {"query": "cine"})
    assert understand("pon música") is None and understand("abre whatsapp") is None


async def test_a_lost_session_unlinks_and_tells(wa):
    told = []

    async def lost():
        told.append(1)

    wa.on_lost = lost
    await wa.lose()
    assert told == [1]
    assert json.loads((wa.path / "estado.json").read_text("utf-8"))["linked"] is False
