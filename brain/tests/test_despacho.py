import pytest

from sapo.despacho import cuando, despachar, llamada


def nombres(calls):
    return [(c["function"]["name"], c["function"]["arguments"]) for c in calls]


def test_varios_pasos_en_una_frase():
    assert nombres(despachar("abre spotify, pon gym y bájale tantito")) == [
        ("open_app", {"name": "spotify"}),
        ("play_music", {"query": "gym", "where": "spotify"}),
        ("volume", {"action": "down", "percent": 10}),
    ]


@pytest.mark.parametrize(
    "frase,esperado",
    [
        ("bloquea la compu", ("lock_pc", {})),
        ("pon el volumen a 20", ("volume", {"action": "set", "percent": 20})),
        ("cuánto es 15 por 12", ("calcular", {"expresion": "15*12"})),
        ("maximiza chrome", ("window", {"action": "maximize", "title": "chrome"})),
        ("reinicia la compu", ("power", {"action": "restart"})),
    ],
)
def test_frases_directas(frase, esperado):
    assert nombres(despachar(frase)) == [esperado]


def test_charla_y_memoria_van_al_modelo():
    assert despachar("cómo estás sapito") is None
    assert despachar("acuérdate que mi clave de la bici es azul") is None


def test_herramienta_que_no_existe_va_al_modelo():
    assert despachar("bloquea la compu", {"get_time"}) is None


def test_cuando():
    assert cuando("en 10 minutos") == {"minutes": 10}
    assert cuando("en 2 horas") == {"minutes": 120}
    assert cuando("a las 7 de la tarde") == {"at": "19:00"}
    assert cuando("el martes") is None


def test_llamada_desconocida():
    assert llamada("discord.enviar", {"destino": "juan"}) is None
    assert llamada("web.abrir", {"url": "youtube.com"}) == ("open_url", {"url": "https://youtube.com"})
