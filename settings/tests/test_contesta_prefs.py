import pytest

from sapo_prefs import api, contesta


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


def test_answering_starts_off_and_is_sealed(sapo_home):
    a = api.Api()
    assert contesta.state() == {"modo": "apagado", "chats": [], "cuando": "ocupado", "avisado": False, "aprender": True, "n": 0, "estilo": ""}
    assert a.answers_set("chats", ["Ana", " ana ", "Los Compas"])["answers"]["chats"] == ["Ana", "Los Compas"]
    assert a.answers_set("modo", "sugerir")["answers"]["avisado"] is False
    assert a.answers_set("modo", "solo")["answers"]["avisado"] is True
    assert a.answers_set("cuando", "siempre")["answers"]["cuando"] == "siempre"
    assert b"Compas" not in (sapo_home / "contesta.json").read_bytes()
    for key, bad in (("modo", "todo"), ("cuando", 1), ("chats", "Ana"), ("aprender", "si"), ("otro", True)):
        assert not a.answers_set(key, bad)["ok"]


def test_forgetting_the_style_keeps_the_switch(sapo_home):
    contesta._write("estilo.json", {"aprender": True, "n": 40, "describe": "Estilo (40 mensajes): cortos.", "perfil": {"samples": 40}})
    a = api.Api()
    assert a.answers_state()["n"] == 40
    assert a.answers_set("aprender", False)["answers"]["estilo"]
    after = a.answers_set("olvidar", True)["answers"]
    assert after["aprender"] is False and after["n"] == 0 and after["estilo"] == ""
    assert "perfil" not in contesta._read("estilo.json")
