import os
from datetime import date, datetime

import pytest

from sapo import llm
from sapo.animo import Giggle, calm, hears, unlaugh
from sapo.facts import countdown, verified
from sapo.personality import Persona, spoken_style
from sapo.recall import crutches
from sapo.tools import small_talk, wants_tools
from tests.test_stream import StreamLLM

WORDS = Persona("es").strings["tool_words"]


@pytest.mark.parametrize(
    "text,out",
    [
        ("Va, ahí te lo dejo jajajaja", "Va, ahí te lo dejo"),
        ("Se te borró, jajaja, y ni guardaste.", "Se te borró, y ni guardaste."),
        ("No manches jajaja. Es Canberra.", "No manches. Es Canberra."),
        ("Jajaja sí, claro.", "Sí, claro."),
        ("¿Neta? Jajaja, no sé.", "¿Neta? no sé."),
        ("Va jaja xd.", "Va."),
        ("jajaja", ""),
        ("Trabaja en Jalisco con jamón...", "Trabaja en Jalisco con jamón..."),
    ],
)
def test_unlaugh(text, out):
    assert unlaugh(text) == out


def test_calm_keeps_one_short_laugh():
    assert calm("Jajajajaja no, jajaja, ya.", True) == ("Jajaja no, ya.", True)


def test_giggle_is_rare():
    g = Giggle()
    kept = []
    for _ in range(20):
        g.start()
        kept.append("ja" in g.text("Qué cosas, jajaja."))
    assert kept[0] and sum(kept) == 3
    g = Giggle()
    g.start("insult")
    assert g.mood("laugh") == "happy" and g.text("Jajaja, no.") == "No."


@pytest.mark.parametrize("text,key", [("jaja qué menso eres xd", "funny"), ("eres un pendejo", "insult")])
def test_teasing_is_not_an_insult(text, key):
    assert hears(text) == key


CHAT = [
    "cuál es tu canción favorita", "qué opinas de mi día, estuvo pesado", "qué me recomiendas para aprender a programar", "cuál es la mejor app para tomar notas",
    "te gusta la música", "tuve un mal día", "me fue mal en la nota del examen", "qué programa usas", "cómo se borra una mancha de tinta", "mi hora favorita es la noche",
    "sabes programar", "la música de mi vecino está bien fuerte", "por qué se apaga mi celular solo", "quién inventó la web", "me copiaron la tarea", "cómo se guarda el aguacate",
    "buenos días sapo", "estoy buscando trabajo", "se me borró la tarea que llevaba", "quiero aprender a programar juegos",
]
ORDERS = [
    "qué hora es", "sabes qué hora es", "qué día es hoy", "sube el volumen", "puedes abrir discord", "necesito que cierres chrome", "está muy fuerte la música", "qué canción está sonando",
    "podrías poner música tranquila", "la siguiente canción", "quiero que abras el navegador", "oye sapo quiero que cierres esa ventana", "cuánto le falta al temporizador",
    "puedes borrar el archivo que descargué ayer", "quita la música por favor", "cuánto volumen tengo", "qué ventanas tengo abiertas", "abre youtube y busca gatos",
]


@pytest.mark.parametrize("text", CHAT)
def test_talk_does_not_wake_the_tools(text):
    assert small_talk(text) or not wants_tools(text, WORDS)


@pytest.mark.parametrize("text", ORDERS)
def test_orders_still_reach_the_tools(text):
    assert wants_tools(text, WORDS) and not small_talk(text)


def test_written_habits_are_not_spoken():
    style = 'Estilo (de 90 mensajes): mensajes muy cortos (unas 3 palabras en promedio); casi nunca pone punto final; se ríe escribiendo "jajaja"; muletillas frecuentes: ya, wey.'
    assert spoken_style(style) == ""
    assert spoken_style(style.replace("ya, wey", "ya, wey, neta")) == "muletillas frecuentes: neta."
    assert spoken_style("mucho 'neta' y 'jaja'") == "mucho 'neta' y 'jaja'"


async def test_only_laughing_back_still_says_something(make_brain, outbox):
    brain = make_brain(StreamLLM(["[laugh] Jajaja."]))
    brain.giggle.since = 0
    await brain.handle({"type": "chat", "text": "xd"})
    said = " ".join(m["text"] for m in outbox if m["type"] in ("say", "say_part"))
    assert said and "ja" not in said.lower() and said in brain.persona.strings["canned"]["funny"]


async def test_laughs_stop_after_the_first(make_brain, outbox):
    brain = make_brain(StreamLLM(["[laugh] Qué cosas dices, jajaja, no manches."]))
    for _ in range(3):
        await brain.handle({"type": "chat", "text": "te cuento algo"})
    said = [m["text"].lower() for m in outbox if m["type"] in ("say", "say_part")]
    assert sum("jajaja" in s for s in said) == 1


def test_last_habits_are_avoided_next():
    assert crutches(["Va wey, ¿y tú?"])[:2] == ["terminar con pregunta", "wey"]
    assert crutches(["Listo."]) == []


async def test_a_known_answer_survives_a_dead_model(make_brain, outbox):
    class Dead(StreamLLM):
        async def stream(self, messages, factual=False):
            raise ConnectionError("sin red")
            yield ""

    brain = make_brain(Dead([]))
    brain.known = "Son las 9:40"
    assert brain.speechless().say == "Son las 9:40" and brain.known == ""
    await brain.handle({"type": "chat", "text": "cuéntame algo"})
    assert outbox[-1]["text"] in brain.persona.strings["canned"]["error"]


@pytest.mark.parametrize(
    "text,today,said",
    [
        ("cuánto falta para navidad", date(2026, 12, 23), "faltan 2 días, cae en viernes 25 de diciembre de 2026"),
        ("¿cuántos días faltan para año nuevo?", date(2026, 12, 23), "faltan 9 días, cae en viernes 1 de enero de 2027"),
        ("cuánto falta para el 24 de diciembre", date(2026, 12, 23), "es mañana, jueves 24 de diciembre de 2026"),
        ("cuándo es navidad", date(2026, 12, 25), "es hoy, viernes 25 de diciembre de 2026"),
        ("cuánto falta para el 29 de febrero", date(2026, 12, 23), "faltan 433 días, cae en martes 29 de febrero de 2028"),
        ("cuánto falta para mi examen", date(2026, 12, 23), None),
        ("cuánto falta para el 31 de febrero", date(2026, 12, 23), None),
        ("dame una idea para navidad", date(2026, 12, 23), None),
    ],
)
def test_countdown(text, today, said):
    assert countdown(text, today) == said


def test_countdown_reaches_the_chat_and_prompt_has_the_date():
    assert "Dato verificado" in verified("cuánto falta para navidad")
    assert "miércoles 23 de diciembre de 2026, 09:05" in Persona("es").system_prompt([], datetime(2026, 12, 23, 9, 5))


@pytest.mark.skipif(os.name != "nt", reason="registro de Windows")
def test_ollama_finds_the_models_folder_in_the_registry(monkeypatch):
    import winreg

    monkeypatch.setenv("OLLAMA_MODELS", "E:/ya")
    assert llm.models_dir() == {}
    monkeypatch.delenv("OLLAMA_MODELS")
    monkeypatch.setattr(winreg, "QueryValueEx", lambda k, name: ("E:/modelos", 1))
    assert llm.models_dir() == {"OLLAMA_MODELS": "E:/modelos"}

    def missing(k, name):
        raise FileNotFoundError(name)

    monkeypatch.setattr(winreg, "QueryValueEx", missing)
    assert llm.models_dir() == {}


async def test_old_wey_is_not_shown_to_the_model(make_brain):
    llm = StreamLLM(["Va."])
    brain = make_brain(llm)
    brain.memory.add_message("sapo", "Ya quedó, wey.")
    await brain.handle({"type": "chat", "text": "gracias wey"})
    past = [m["content"] for m in llm.streams[-1] if m["role"] == "assistant"]
    assert past == ["Ya quedó."] and llm.streams[-1][-1]["content"].startswith("gracias wey")


def test_pet_words_do_not_close_every_reply():
    g = Giggle()
    said = []
    for _ in range(10):
        g.start()
        said.append(g.text("Ya quedó, compa. ¿Algo más, compa?"))
    assert said[0] == "Ya quedó, compa. ¿Algo más?" and sum("compa" in x for x in said) == 2


@pytest.mark.parametrize(
    "text,said",
    [
        ("Ya quedó, wey. ¿Algo más, wey?", "Ya quedó. ¿Algo más?"),
        ("Wey, no sé.", "No sé."),
        ("No mames wey, ya bájale.", "No mames, ya bájale."),
        ("¿Qué onda wey?", "¿Qué onda?"),
        ("¡Wey! Eso está bueno.", "Eso está bueno."),
        ("Mira, wey, así no.", "Mira, así no."),
        ("Está fácil. Güey, ponle ganas.", "Está fácil. Ponle ganas."),
        ("Es Samuel García, wey, aunque anda enredado", "Es Samuel García, aunque anda enredado"),
        ("No güey eso no", "No eso no"),
        ("Fue Alexander Graham Bell, ya.", "Fue Alexander Graham Bell."),
        ("Wey.", ""),
        ("--- No manches, me agarraste.", "No manches, me agarraste."),
        ("Dile a ese wey que venga", "Dile a ese wey que venga"),
        ("No seas wey.", "No seas wey."),
        ("Ya, tranquilo, ya casi.", "Ya, tranquilo, ya casi."),
    ],
)
def test_never_says_wey(text, said):
    assert Giggle().text(text) == said
