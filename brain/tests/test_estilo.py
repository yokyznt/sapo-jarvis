import json
from types import SimpleNamespace

import pytest

from sapo.brain import Brain
from sapo.estilo import Estilo, describe, learnable, merge, profile
from sapo.personality import spoken_style
from sapo.whatsapp import Chats

ANA = "5210000000001@s.whatsapp.net"
LUIS = "5210000000002@s.whatsapp.net"
MINE = ["q onda wey", "jaja simon", "xq no vienes tmb", "va q va 😂", "neta? jaja", "ntp ahorita llego", "q paso wey", "jaja ok", "tmb yo 😂", "sale pues"]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def chats(n=3, chat=ANA, start=1000):
    store = Chats()
    store.person(ANA, "Ana", True)
    store.person(LUIS, "Luis", True)
    items, ts = [], start
    for i in range(n):
        for j, text in enumerate(MINE):
            ts += 30
            items.append({"id": f"in{i}-{j}", "chat": chat, "sender": chat, "mine": False, "ts": ts, "text": f"oye vas al cine {j}"})
            ts += 30
            items.append({"id": f"me{i}-{j}", "chat": chat, "sender": "", "mine": True, "ts": ts, "text": text})
            ts += 4000
    store.add(items)
    return store


def test_profile_reads_the_chat_way_of_writing():
    p = profile(MINE, 0.4)
    assert p["samples"] == 10 and p["lowercaseRate"] == 1.0 and p["laugh"] == "jaja"
    assert {"q", "tmb"} <= set(p["abbrevs"]) and "wey" in p["fillers"] and p["topEmojis"] == ["😂"]
    text = describe(p)
    assert text.startswith("Estilo (10 mensajes)") and "abrevia" in text and "varios mensajes seguidos" in text
    spoken = spoken_style(text)
    assert "abrevia" not in spoken and "acentos" not in spoken and "minúscula" not in spoken


@pytest.mark.parametrize("text", ["🤖 va, ahorita te digo", "https://ejemplo.com/x", "tu codigo es 482913", "mi contraseña es gato", "[archivo] foto.jpg", "x" * 401, "Reenviado: cadena"])
def test_what_is_never_learned(text):
    assert not learnable(text)
    assert profile([text])["samples"] == 0


def test_learns_from_memory_and_keeps_only_numbers_on_disk(home):
    store = chats()
    store.add([{"id": "r1", "chat": ANA, "sender": "", "mine": True, "ts": 99999, "text": "🤖 respuesta automatica secreta"}])
    est = Estilo(lambda: store)
    assert est.samples() == 30
    assert "automatica" not in json.dumps(est.general)
    assert est.chats[ANA]["samples"] == 30 and est.describe(ANA).startswith("Estilo (30")
    examples = est.examples(LUIS, "vas al cine o q", 8)
    assert len(examples) == 8 and examples[0][0].startswith("oye vas al cine")
    blob = (home / "estilo.json").read_bytes()
    assert b"sealed" in blob and b"cine" not in blob and b"5210000" not in blob and b"Ana" not in blob


def test_small_chats_mix_with_the_general_profile():
    store = chats()
    store.add([{"id": "l1", "chat": LUIS, "sender": "", "mine": True, "ts": 500000, "text": "Hola, ¿cómo estás?"}])
    est = Estilo(lambda: store)
    est.refresh()
    assert LUIS not in est.chats and LUIS in est.partial
    assert est.describe(LUIS).startswith("Estilo (32")


def test_switch_and_erase(home):
    store = chats()
    est = Estilo(lambda: store, clock=lambda: 10**9)
    assert est.samples() == 30
    est.turn(False)
    assert not est.learning() and est.general["samples"] == 0 and est.samples() == 30
    est.erase()
    assert est.samples() == 0 and est.examples(ANA, "cine") == []
    est.turn(True)
    assert est.samples() == 0


def test_phone_profile_is_weighted_and_como_yo_keeps_old_behavior(home):
    phone = SimpleNamespace(profile=lambda: {"samples": 90, "avgWords": 10.0, "lowercaseRate": 0.0, "laugh": "xd", "fillers": ["bro"], "topEmojis": []}, describe=lambda: "Estilo del cel")
    empty = Estilo(lambda: None, home / "vacio.json", phone=phone)
    assert empty.voice() == "Estilo del cel"
    est = Estilo(lambda: chats(), phone=phone)
    m = est.merged()
    assert m["samples"] == 120 and m["laugh"] == "xd" and 0.2 < m["lowercaseRate"] < 0.3
    assert est.voice().startswith("Estilo (120")
    assert merge({"samples": 0}, {"samples": 0})["samples"] == 0
    assert Estilo(lambda: None, home / "vacio.json").voice() == ""


def test_pen_uses_the_learned_style_only_with_enough_messages():
    few = SimpleNamespace(estilo=SimpleNamespace(samples=lambda: 29, describe=lambda: "Estilo (29 mensajes)"))
    many = SimpleNamespace(estilo=SimpleNamespace(samples=lambda: 30, describe=lambda: "Estilo (30 mensajes)"))
    assert Brain.penned(few) == "" and Brain.penned(many) == "Estilo (30 mensajes)"
    assert Brain.penned(SimpleNamespace(estilo=None)) == ""
