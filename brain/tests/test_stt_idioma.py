from sapo.voice.client import foreign


def test_english_from_precise_is_foreign():
    for text in ["Mechanism.", "Mechanizing?", "Okay, that's on.", "How.", "What time is it?"]:
        assert foreign(text), text


def test_spanish_commands_are_not_foreign():
    for text in [
        "qué hora son",
        "que hora es",
        "abre spotify",
        "pon minecraft",
        "escríbele por WhatsApp a Panther y dile que se calle.",
        "pon una canción de Víctor Mendivil",
        "de la casa",
        "apaga la compu",
        "sube el volumen",
        "",
    ]:
        assert not foreign(text), text
