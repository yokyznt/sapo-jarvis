import copy
import json

import pytest

from sapo_prefs import store
from sapo_prefs.api import Api


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path))
    return tmp_path


ETAPA_2 = {
    "pc": {"skin": "clasico", "energy": "Normal", "size": 1, "pin": {"x": 960, "y": -250}, "sounds": True, "volume": 0.6},
    "brain": {"provider": "ollama", "ollama_model": "qwen3.5:4b", "persona": "como_yo", "comment_minutes": 10, "ambient": False, "roast_minutes": 30},
    "voice": {"enabled": True, "wake": "oye sapo", "engine": "gemini", "voice": "ef_dora", "pitch": 2.5, "speed": 1.08, "mic": "", "speaker": ""},
    "startup": {"autostart": False},
    "experimento": {"x": 1},
}

PLANO = {
    "skin": "sapo",
    "energy": "Zen",
    "volume": 0.3,
    "provider": "gemini",
    "voice": "em_alex",
    "engine": "local",
    "mic": "Micro USB",
    "autostart": True,
    "custom": [1, 2],
}

GEMINI_VIEJA = {
    "brain": {"ambient": True, "attention": False},
    "voice": {"engine": "gemini", "voice": "em_santa", "gemini_voice": "puck", "speed": 1.2},
}

MINUSCULAS = {"voice": {"engine": "gemini", "voice": "zephyr", "listen": "apagado"}, "brain": {"ambient": True}}


def test_etapa_2_config():
    got = store.migrate(ETAPA_2)
    assert got["voice"]["voice"] == "Zephyr"
    assert got["voice"]["listen"] == "palabra"
    assert got["brain"]["personality"] == "como_yo"
    assert "persona" not in got["brain"]
    assert got["brain"]["ambient"] is False
    assert got["brain"]["roast_minutes"] == 30 and got["brain"]["ollama_model"] == "qwen3.5:4b"
    assert got["experimento"] == {"x": 1}
    assert got["pc"] == ETAPA_2["pc"] and got["startup"] == {"autostart": False}


def test_claves_sueltas_de_la_raiz():
    got = store.migrate(PLANO)
    assert got == {
        "pc": {"skin": "sapo", "energy": "Zen", "volume": 0.3},
        "brain": {"provider": "gemini"},
        "voice": {"voice": "em_alex", "engine": "local", "mic": "Micro USB"},
        "startup": {"autostart": True},
        "custom": [1, 2],
    }


def test_voz_kokoro_con_gemini_voice_y_ambient():
    got = store.migrate(GEMINI_VIEJA)
    assert got["voice"] == {"engine": "gemini", "voice": "Puck", "gemini_voice": "puck", "speed": 1.2, "listen": "siempre"}
    assert got["brain"] == {"ambient": True, "attention": False}


def test_listen_existente_manda_y_nombre_se_normaliza():
    got = store.migrate(MINUSCULAS)
    assert got["voice"] == {"engine": "gemini", "voice": "Zephyr", "listen": "apagado"}


def test_raiz_no_pisa_la_seccion():
    got = store.migrate({"skin": "viejo", "pc": {"skin": "nuevo"}})
    assert got == {"skin": "viejo", "pc": {"skin": "nuevo"}}


def test_voice_texto_con_voice_dict_ausente_y_brain_texto():
    assert store.migrate({"voice": "ef_dora"}) == {"voice": {"voice": "Zephyr"}}
    assert store.migrate({"brain": "ollama"}) == {"brain": {"provider": "ollama"}}


@pytest.mark.parametrize("cfg", [ETAPA_2, PLANO, GEMINI_VIEJA, MINUSCULAS, {}, {"voice": 3}, {"voice": {"voice": None}}])
def test_idempotente_y_no_muta(cfg):
    original = copy.deepcopy(cfg)
    once = store.migrate(cfg)
    assert cfg == original
    assert store.migrate(once) == once


def test_config_nueva_queda_igual():
    nueva = store.effective()
    cfg = {"pc": {"skin": "clasico"}, "voice": {"listen": "siempre", "voice": "Kore", "engine": "gemini"}, "brain": {"ambient": True, "personality": "tierno"}}
    assert store.migrate(cfg) == cfg
    assert nueva["voice"]["voice"] == "Zephyr"


def test_se_aplica_al_cargar(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps(PLANO), "utf-8")
    cfg = store.effective()
    assert cfg["pc"]["accessory"] == "none" and cfg["pc"]["volume"] == 0.3
    assert cfg["voice"]["engine"] == "local" and cfg["voice"]["voice"] == "em_alex" and cfg["voice"]["mic"] == "Micro USB"
    assert cfg["startup"]["autostart"] is True
    assert json.loads((sapo_home / "config.json").read_text("utf-8")) == PLANO


def test_primera_escritura_deja_el_archivo_migrado(sapo_home):
    (sapo_home / "config.json").write_text(json.dumps(ETAPA_2), "utf-8")
    assert Api().set("pc", "size", 2)["ok"]
    data = json.loads((sapo_home / "config.json").read_text("utf-8"))
    assert data["voice"]["voice"] == "Zephyr" and data["voice"]["listen"] == "palabra"
    assert data["brain"]["personality"] == "como_yo" and data["experimento"] == {"x": 1}
    assert data["pc"]["size"] == 2


def test_migrate_file(sapo_home):
    assert store.migrate_file() is False
    assert not (sapo_home / "config.json").exists()
    (sapo_home / "config.json").write_text(json.dumps(GEMINI_VIEJA), "utf-8")
    assert store.migrate_file() is True
    assert store.migrate_file() is False
    assert json.loads((sapo_home / "config.json").read_text("utf-8"))["voice"]["voice"] == "Puck"
    assert not (sapo_home / "config.json.tmp").exists()
