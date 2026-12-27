import pytest

from sapo.borrador import amend, clean, note
from sapo.protocol import ProtocolError, decode

CASES = [
    ("Llego a las 5, espérenme afuera", False, "sí", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "si", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "mandalo", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "sí, mándalo", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "dale", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "va", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "ok", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "orale", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "si porfa", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "sí mándaselo a los compas", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "así está bien", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "perfecto, mándalo", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "manda lo", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "así mándalo", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "va, mándalo ya", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "simon", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "asi", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "sí, así está bien", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "claro", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "arre", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "mándalo así", ("send", "")),
    ("Llego a las 5, espérenme afuera", False, "no", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "nel", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "cancela", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "olvídalo", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "ya no", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "mejor no", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "bórralo", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "no mandes nada", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "claro que no", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "no lo mandes", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "déjalo", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", False, "modifícalo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "cámbialo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "quiero cambiarlo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "espera", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "así no", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "sí pero", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "sí pero más bonito", ("write", "sí pero más bonito")),
    ("Llego a las 5, espérenme afuera", False, "cambia el mensaje", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "cámbiale la hora", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "ponle un emoji", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "agrégale algo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "edítalo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "corrígelo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "no me gusta", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "quiero modificarlo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "sí pero sin lo de la escuela", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "espérate", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "no, cámbialo", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "cambia las 5 por las 6", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", False, "cambia el 5 por 6", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", False, "cámbiale 5 por 6", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", False, "no, cambia afuera por adentro", ("ask", "Llego a las 5, espérenme adentro")),
    ("Llego a las 5, espérenme afuera", False, "si pero cambia afuera x adentro", ("ask", "Llego a las 5, espérenme adentro")),
    ("Llego a las 5, espérenme afuera", False, "en vez de 5 pon 6", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", False, "donde dice afuera no pongas nada", None),
    ("Llego a las 5, espérenme afuera", False, "cámbialo por ya no voy", ("ask", "Ya no voy")),
    ("Llego a las 5, espérenme afuera", False, "cambia el mensaje por ya no voy", ("ask", "Ya no voy")),
    ("Llego a las 5, espérenme afuera", False, "cámbialo a: ya no voy", ("ask", "Ya no voy")),
    ("Llego a las 5, espérenme afuera", False, "no, mejor dile que llego a las 7", ("ask", "Llego a las 7")),
    ("Llego a las 5, espérenme afuera", False, "no, dile que ya no voy", ("ask", "Ya no voy")),
    ("Llego a las 5, espérenme afuera", False, "mejor diles que ya no voy", ("ask", "Ya no voy")),
    ("Llego a las 5, espérenme afuera", False, "mejor que diga nos vemos mañana", ("ask", "Nos vemos mañana")),
    ("Llego a las 5, espérenme afuera", False, "sí pero dile que llego a las 6", ("ask", "Llego a las 6")),
    ("Llego a las 5, espérenme afuera", False, "dile q ya voy", ("ask", "Ya voy")),
    ("Llego a las 5, espérenme afuera", False, "agrégale que lleven refrescos", ("ask", "Llego a las 5, espérenme afuera, lleven refrescos")),
    ("Llego a las 5, espérenme afuera", False, "agrega que lleven refrescos", ("ask", "Llego a las 5, espérenme afuera, lleven refrescos")),
    ("Llego a las 5, espérenme afuera", False, "añádele gracias", ("ask", "Llego a las 5, espérenme afuera, gracias")),
    ("Llego a las 5, espérenme afuera", False, "ponle al final gracias", ("ask", "Llego a las 5, espérenme afuera, gracias")),
    ("Llego a las 5, espérenme afuera", False, "también dile que lleven refrescos", ("ask", "Llego a las 5, espérenme afuera, lleven refrescos")),
    ("Llego a las 5, espérenme afuera", False, "sí pero agrégale que lleven refrescos", ("ask", "Llego a las 5, espérenme afuera, lleven refrescos")),
    ("Llego a las 5, espérenme afuera", False, "ponle al principio hola", ("ask", "Hola, llego a las 5, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", False, "quítale lo de espérenme afuera", ("ask", "Llego a las 5")),
    ("Llego a las 5, espérenme afuera", False, "quita espérenme afuera", ("ask", "Llego a las 5")),
    ("Llego a las 5, espérenme afuera", False, "quítale afuera", ("ask", "Llego a las 5, espérenme")),
    ("Llego a las 5, espérenme afuera", False, "quita lo del perro", ("ask", "")),
    ("Llego a las 5, espérenme afuera", False, "sube el volumen", None),
    ("Llego a las 5, espérenme afuera", False, "qué hora es", None),
    ("Llego a las 5, espérenme afuera", False, "pon música", None),
    ("Llego a las 5, espérenme afuera", False, "abre chrome", None),
    ("Llego a las 5, espérenme afuera", False, "no, pon que ya voy", ("ask", "Ya voy")),
    ("Llego a las 5, espérenme afuera", False, "dile a Ana que hola", ("ask", "")),
    ("Llego a las 5, espérenme afuera", True, "ya no voy, perdón", ("ask", "Ya no voy, perdón")),
    ("Llego a las 5, espérenme afuera", True, "no puedo ir hoy", ("ask", "No puedo ir hoy")),
    ("Llego a las 5, espérenme afuera", True, "sí voy", ("ask", "Sí voy")),
    ("Llego a las 5, espérenme afuera", True, "que diga ya voy", ("ask", "Ya voy")),
    ("Llego a las 5, espérenme afuera", True, "no", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", True, "olvídalo", ("cancel", "")),
    ("Llego a las 5, espérenme afuera", True, "así déjalo", ("ask", "Llego a las 5, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", True, "sí", ("ask", "Llego a las 5, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", True, "cambia las 5 por las 6", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", True, "voy en camino", ("ask", "Voy en camino")),
    ("Llego a las 5, espérenme afuera", True, "mañana paso a las 3", ("ask", "Mañana paso a las 3")),
    ("Ya voy!", False, "agrégale que lleven refrescos", ("ask", "Ya voy! Lleven refrescos")),
    ("Llego a las 5, espérenme afuera", False, "cambia las cinco por las seis", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las 5, espérenme afuera", False, "no, cambia cinco por seis", ("ask", "Llego a las 6, espérenme afuera")),
    ("Llego a las cinco", False, "cambia las 5 por las 6", ("ask", "Llego a las 6")),
    ("Llego a las 5", False, "cambia las cinco por mañana temprano", ("ask", "Llego a mañana temprano")),
]


@pytest.mark.parametrize("text,opened,said,want", CASES)
def test_ways_of_answering(text, opened, said, want):
    ready = note("¿Le mando a Los Compas: «{}»?", "Los Compas", "WhatsApp", text)
    ready.open = opened
    assert amend(said, ready) == want


def test_a_name_or_a_text_with_braces_is_shown_as_is():
    ready = note("¿Le mando a {x}: «{}»?", "{x}", "WhatsApp", "usa {} y {0}")
    assert ready == ready.asks == "¿Le mando a {x}: «usa {} y {0}»?"


def test_a_new_text_is_cleaned_and_measured():
    ready = note("«{}»", "Ana", "WhatsApp", "hola", 10)
    assert ready.put("  uno \r\n\r\n\r\n dos\x07 ") and ready.body == "uno\n\ndos"
    assert not ready.put("   ") and not ready.put("x" * 11) and ready.body == "uno\n\ndos"
    assert clean("👨\u200d👩\u200d👧 ❤\ufe0f") == "👨\u200d👩\u200d👧 ❤\ufe0f"


def test_the_reply_may_bring_the_new_text():
    assert decode('{"type":"confirm_reply","id":"a","ok":true,"text":"Ya voy"}') == {"type": "confirm_reply", "id": "a", "ok": True, "text": "Ya voy"}
    assert decode('{"type":"confirm_edit","id":"a","on":true}') == {"type": "confirm_edit", "id": "a", "on": True}
    for raw in ('{"type":"confirm_reply","id":"a","ok":true,"text":" "}', '{"type":"confirm_reply","id":"a","ok":true,"text":7}', '{"type":"confirm_edit","id":"a"}'):
        with pytest.raises(ProtocolError):
            decode(raw)
