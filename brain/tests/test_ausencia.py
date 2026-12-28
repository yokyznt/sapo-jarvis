import pytest

from sapo.ausencia import AWAY, KEEP, RECALL, Ausencia, digest, span
from sapo.rapidas import wants


class Desk:
    def __init__(self):
        self.now, self.touched = 100_000.0, 100_000.0
        self.away = Ausencia(lambda: self.now - self.touched, lambda: self.now)

    def wait(self, seconds):
        for _ in range(int(seconds // 60)):
            self.now += 60
            assert self.away.step() is None

    def touch(self):
        self.touched = self.now
        return self.away.step()


def test_returning_tells_what_arrived_only_while_away():
    d = Desk()
    d.away.note("message", "WhatsApp", "Antes")
    d.wait(AWAY + 60)
    d.away.note("message", "WhatsApp", "Ana")
    d.away.note("message", "WhatsApp", "Ana")
    d.away.note("hermes", "Hermes")
    d.wait(3600)
    seconds, text = d.touch()
    assert seconds == AWAY + 60 + 3600
    assert text == "Ana te mandó 2 mensajes por WhatsApp. Hermes terminó una tarea."
    assert d.touch() is None
    d.now += 120
    d.away.note("message", "WhatsApp", "Después")
    assert d.away.answer() == "Estuviste fuera 1 hora. " + text


def test_what_arrives_before_ten_minutes_still_counts():
    d = Desk()
    d.wait(120)
    d.away.note("reminder", "Recordatorio", "sacar la ropa")
    d.wait(AWAY)
    assert d.touch()[1] == "Sonó tu recordatorio: sacar la ropa."


def test_short_or_quiet_absences_say_nothing():
    d = Desk()
    d.wait(300)
    d.away.note("message", "Discord", "Ana")
    assert d.touch() is None and d.away.answer() == "No te has ido, no te perdiste de nada."
    d.now += 5
    d.wait(AWAY + 60)
    assert d.touch() is None and d.away.answer().endswith("No pasó nada.")
    d.now += RECALL + 1
    assert d.away.answer() == "No te has ido, no te perdiste de nada."


def test_asking_by_voice_without_touching_anything():
    d = Desk()
    d.wait(AWAY + 60)
    d.away.note("message", "Discord", "Ana")
    assert d.away.answer() == "Estuviste fuera 11 minutos. Te escribió Ana por Discord."


def test_digest_puts_the_urgent_first_and_groups_the_rest():
    items = [{"kind": "notice", "app": "Steam", "title": ""}, {"kind": "notice", "app": "Steam", "title": ""}, {"kind": "hermes", "app": "Hermes", "title": ""}, {"kind": "hermes", "app": "Hermes", "title": ""}, {"kind": "ask", "app": "Hermes", "title": ""}]
    assert digest(items) == "Hermes te está esperando. Hermes terminó 2 tareas. Hubo avisos de Steam."
    assert digest([]) == ""


def test_memory_is_short():
    away = Ausencia()
    for i in range(KEEP + 10):
        away.note("notice", str(i))
    assert len(away.kept) == KEEP


@pytest.mark.parametrize(("seconds", "said"), [(20, "1 minuto"), (660, "11 minutos"), (3600, "1 hora"), (5400, "1 hora y media"), (7260, "2 horas")])
def test_span(seconds, said):
    assert span(seconds) == said


@pytest.mark.parametrize("said", ["q me perdí", "oye sapo, ¿qué me perdí?", "de q me perdi", "me perdí de algo?", "qué me perdí mientras no estaba", "quién me escribió mientras no estaba", "q paso cuando no estaba", "qué llegó mientras andaba fuera"])
def test_asked(said):
    assert wants(said) == ("quick_private", {"kind": "ausencia"})


@pytest.mark.parametrize("said", ["me perdí en el juego", "qué me perdí del capítulo", "qué pasó", "qué pasó en el partido", "quién me escribió", "me perdí"])
def test_not_asked(said):
    assert wants(said) is None
