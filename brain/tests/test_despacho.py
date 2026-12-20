import asyncio
import json
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from sapo.despacho import _plan, cuando, despachar, llamada
from sapo.tools import Toolbox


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


FRASES = Path(__file__).parent / "frases" / "frases.jsonl"
NOMBRES = set(Toolbox(MagicMock()).tools)


class CajaFalsa:
    def __init__(self):
        self.tools = {n: None for n in NOMBRES}
        self.llamadas = []

    async def run(self, name, args, game=False, ask=None):
        self.llamadas.append((name, args))


def ejecutar(frase):
    caja = CajaFalsa()
    calls = despachar(frase, caja.tools)
    for c in calls or []:
        asyncio.run(caja.run(c["function"]["name"], c["function"]["arguments"]))
    return calls, caja.llamadas


@pytest.mark.parametrize(
    "frase",
    [
        "mándale un whatsapp a Juan que ya llegué",
        "mándale a Juan por discord que entre a la llamada",
        "manda a la Paty que ya voy y ponme un recordatorio en 10 minutos",
    ],
)
def test_mensajes_con_confirmacion_no_se_ejecutan(frase):
    calls, ejecutadas = ejecutar(frase)
    assert calls is None and ejecutadas == []


@pytest.mark.parametrize(
    "frase",
    [
        "bájale al brillo",
        "empieza a grabar",
        "cambia a la escena de charla",
        "busca mi tarea de historia",
        "copia fotos a documentos",
        "mueve el reporte al escritorio",
        "renombra examen a examen final",
        "qué recordatorios tengo",
        "dile a hermes que revise el correo",
        "acuérdate que mi clave de la bici es azul",
        "olvida lo de la bici",
        "qué te dije de Juan",
    ],
)
def test_sin_herramienta_en_el_toolbox_no_se_inventa(frase):
    assert despachar(frase, NOMBRES) is None


@pytest.mark.parametrize("accion,frase", [("shutdown", "apaga la compu"), ("restart", "reinicia la compu")])
def test_apagar_y_reiniciar_piden_confirmar(accion, frase):
    calls = despachar(frase, NOMBRES)
    assert nombres(calls) == [("power", {"action": accion})]
    pc = MagicMock()
    box = Toolbox(pc)

    async def no(_):
        return False

    r = asyncio.run(box.run("power", calls[0]["function"]["arguments"], ask=no))
    assert "no confirmó" in r.text and not pc.power.called
    r = asyncio.run(box.run("power", calls[0]["function"]["arguments"], ask=None))
    assert "no confirmó" in r.text and not pc.power.called


def banco():
    return [json.loads(l)["texto"] for l in FRASES.read_text(encoding="utf8").splitlines() if l.strip()]


def test_cobertura_del_banco_no_baja():
    assert sum(despachar(t, NOMBRES) is not None for t in banco()) >= 114


def test_p95_por_orden_bajo_500_ms():
    ms = []
    for t in banco():
        _plan.cache_clear()
        t0 = time.perf_counter()
        despachar(t, NOMBRES)
        ms.append((time.perf_counter() - t0) * 1000)
    ms.sort()
    assert ms[int(len(ms) * 0.95)] < 500
