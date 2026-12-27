import numpy as np
import pytest

from sapo.voice.engine import WakeMatcher
from sapo.voice.speech import GEMINI_RATE, reads, review


@pytest.mark.parametrize(("text", "said"), [
    ("Son las 12:59.", "Son las doce cincuenta y nueve."),
    ("Son las 3:00.", "Son las tres."),
    ("El dólar está a 18.45 pesos.", "El dólar está a dieciocho punto cuarenta y cinco pesos."),
    ("Mañana hay 23 grados y 40% de lluvia.", "Mañana hay veintitrés grados y cuarenta por ciento de lluvia."),
    ("Cuesta 1,250 pesos.", "Cuesta mil doscientos cincuenta pesos."),
    ("Trabajos con 53.5 gigas.", "Trabajos con cincuenta y tres punto cinco gigas."),
    ("Son las 12:59.", "Son las 12:59."),
])
def test_numbers_read_aloud_are_not_a_mistake(text, said):
    score = reads(text, said)
    assert score == 1.0
    assert review(text, np.zeros(int(GEMINI_RATE * len(text) * 0.1), dtype=np.float32), said, score)[1] == 1.0


def test_a_wrong_number_is_still_told_apart():
    assert reads("Son las 12:59.", "Hola, ¿cómo te ayudo?") < 0.6
    assert reads("Son 12 pesos.", "Son trece pesos.") < 1.0


@pytest.mark.parametrize("said", ["Oye esapo, abre spotify", "Oyye, Esapo, abre spotify", "o esapo, abre spotify", "Ho esapo, abre spotify", "Oh, esapo. abre spotify", "oye, sapo, abre spotify"])
@pytest.mark.parametrize("phrase", ["sapo", "oye sapo"])
def test_a_name_glued_to_the_greeting_wakes(said, phrase):
    hit = WakeMatcher(phrase).match(said)
    assert hit.found and hit.rest == "abre spotify"


@pytest.mark.parametrize("said", ["vi un esapo en el rio", "le dije a esapo que no", "oye esa puerta", "oye zapatero", "hoy es apple el que gana", "me gusta el sapo"])
@pytest.mark.parametrize("phrase", ["sapo", "oye sapo"])
def test_talk_does_not_wake(said, phrase):
    assert not WakeMatcher(phrase).match(said).found
