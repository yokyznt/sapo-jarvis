import json
from pathlib import Path

import pytest

from sapo.ordenes import Plan, clasificador, medir, route, tokens

FRASES = Path(__file__).parent / "frases"


def cargar(nombre):
    return [json.loads(l) for l in open(FRASES / nombre, encoding="utf8") if l.strip()]


def test_devuelve_plan_con_contrato():
    p = route("abre spotify")
    assert isinstance(p, Plan)
    assert p.herramienta == "apps.abrir"
    assert p.args == {"nombre": "spotify"}
    assert p.capa == "reglas"
    assert not p.needs_llm


@pytest.mark.parametrize(
    "texto,herramienta,args",
    [
        ("bájale tantito", "sistema.volumen", {"cambio": -10}),
        ("súbele", "sistema.volumen", {"cambio": 10}),
        ("pon el volumen al setenta y cinco", "sistema.volumen", {"nivel": 75}),
        ("silencia la compu", "sistema.silencio", {"on": True}),
        ("pon música de queen en youtube", "musica.poner", {"busqueda": "queen", "donde": "youtube"}),
        ("pon la pausa", "musica.control", {"accion": "pausa"}),
        ("siguiente", "musica.control", {"accion": "siguiente"}),
        ("cierra todo", "apps.minimizar", {"nombre": "todo"}),
        ("abre youtube", "web.abrir", {"url": "youtube.com"}),
        ("recuérdame mañana a las 8 llamar al banco", "recordatorios.crear", {"texto": "llamar al banco", "cuando": "mañana a las 8"}),
        ("cuánto es 3 por 4 más 2", "calcular", {"expresion": "3*4+2"}),
        ("guarda un clip de 30 segundos", "obs.clip", {"segundos": 30}),
        ("deja de grabar", "obs.grabar", {"on": False}),
        ("dile a hermes que corra los tests", "hermes.escribir", {"texto": "corra los tests"}),
        ("cómo está el clima en monterrey", "clima.consultar", {"ciudad": "monterrey"}),
        ("cambia la escena a juego", "obs.escena", {"nombre": "juego"}),
    ],
)
def test_atajos(texto, herramienta, args):
    p = route(texto)
    assert p.herramienta == herramienta
    assert p.args == args


@pytest.mark.parametrize("texto", ["apaga la compu", "borra notas.txt", "mándale un whatsapp a ana que ya voy", "reinicia la pc"])
def test_peligrosas_piden_confirmacion(texto):
    assert route(texto).confirmar


def test_inofensivas_no_piden_confirmacion():
    assert not route("sube el volumen").confirmar


def test_orden_compuesta():
    p = route("abre spotify, pon gym y bájale tantito")
    assert p.herramienta == "plan"
    assert [x["herramienta"] for x in p.pasos] == ["apps.abrir", "musica.poner", "sistema.volumen"]
    assert p.pasos[1]["args"]["donde"] == "spotify"
    assert p.pasos[2]["args"] == {"cambio": -10}
    assert not p.needs_llm


def test_condicion_temporal_pide_llm():
    assert route("suspende la compu en cuanto termines de bajar el volumen").needs_llm


def test_mensaje_sin_texto_pide_llm():
    p = route("avísale a juan por discord")
    assert p.herramienta == "discord.enviar"
    assert p.needs_llm


def test_contexto_resuelve_pronombres():
    p = route("ciérrala", {"ventana": "chrome"})
    assert p.herramienta == "apps.cerrar" and p.args == {"nombre": "chrome"}
    p = route("bórralo", {"ultimo": "notas.txt"})
    assert p.herramienta == "archivos.borrar" and p.args == {"ruta": "notas.txt"}


def test_charla_no_es_orden():
    for t in ("qué onda sapo cómo estás", "cuéntame un chiste", "te quiero sapo"):
        p = route(t)
        assert p.herramienta == "charla"
        assert p.capa != "reglas"


def test_baja_confianza_pide_llm_sin_inventar_accion():
    p = route("apaga la luz")
    assert p.herramienta == "charla"
    assert p.needs_llm
    assert p.get("sugerencia")


def test_vacio_es_charla():
    assert route("").herramienta == "charla"
    assert route(None).herramienta == "charla"


def test_numeros_en_palabras():
    assert tokens("setenta y cinco")[0] == ["75"]
    assert tokens("veinte")[0] == ["20"]


def test_no_muta_contexto():
    ctx = {"ventana": "chrome"}
    route("abre spotify y ciérralo", ctx)
    assert ctx == {"ventana": "chrome"}


def test_clasificador_ligero():
    h, score, margen = clasificador().predecir("que hora es")
    assert h == "sistema.hora"
    assert 0 <= score <= 1.0001


def test_latencia_atajos():
    route("abre spotify")
    clasificador()
    peor = max(medir(t)[1] for t in ("abre spotify", "bájale tantito", "siguiente", "pon música de queen", "abre spotify, pon gym y bájale tantito"))
    assert peor < 50


@pytest.mark.parametrize("archivo,minimo", [("frases.jsonl", 95.0), ("frases_extra.jsonl", 95.0)])
def test_banco(archivo, minimo):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "medir"))
    from bench_router import paso_ok

    frases = cargar(archivo)
    ok = sum(all(paso_ok(f, route(f["texto"], f.get("contexto") or {}))) for f in frases)
    assert 100 * ok / len(frases) >= minimo
