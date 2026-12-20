import pytest

from sapo.contexto import Ctx
from sapo.despacho import despachar
from sapo.tools import Toolbox

from .test_tools import NOW, FakePC, ToolLLM, instant


def nombres(calls):
    return None if calls is None else [(c["function"]["name"], c["function"]["arguments"]) for c in calls]


def hacer(ctx, frase):
    calls = despachar(frase, None, ctx)
    for c in calls or []:
        ctx.tras(c["function"]["name"], c["function"]["arguments"])
    return nombres(calls)


def test_sin_contexto_no_adivina():
    assert despachar("ciérrala") is None
    assert despachar("ábrelo otra vez", None, Ctx()) is None


def test_cierra_lo_que_acaba_de_abrir():
    ctx = Ctx()
    assert hacer(ctx, "abre spotify") == [("open_app", {"name": "spotify"})]
    assert hacer(ctx, "ciérrala") == [("close_window", {"title": "spotify"})]


def test_abrelo_otra_vez_tras_cerrar():
    ctx = Ctx()
    hacer(ctx, "abre spotify")
    hacer(ctx, "ciérrala")
    assert hacer(ctx, "ábrelo otra vez") == [("open_app", {"name": "spotify"})]
    assert hacer(ctx, "ábrelo de nuevo") == [("open_app", {"name": "spotify"})]


def test_cancion_se_repite_con_ponla_otra_vez():
    ctx = Ctx()
    ctx.tras("play_music", {"query": "gym", "where": "spotify"})
    assert ctx.tipo == "cancion"
    assert hacer(ctx, "ponla otra vez") == [("play_music", {"query": "gym"})]


def test_carpeta_se_reabre():
    ctx = Ctx()
    ctx.tras("open_folder", {"name": "descargas"})
    assert hacer(ctx, "ábrelo otra vez") == [("open_folder", {"name": "descargas"})]


def test_sube_mas_repite_el_ultimo_paso_de_volumen():
    ctx = Ctx()
    ctx.tras("volume", {"action": "up", "percent": 20})
    assert hacer(ctx, "súbele más") == [("volume", {"action": "up", "percent": 20})]
    assert hacer(ctx, "bájale más") == [("volume", {"action": "down", "percent": 20})]


def test_sube_mas_sin_historial_usa_el_paso_normal():
    assert nombres(despachar("súbele más", None, Ctx())) == [("volume", {"action": "up", "percent": 10})]


def test_otra_herramienta_olvida_el_paso_de_volumen():
    ctx = Ctx()
    ctx.tras("volume", {"action": "up", "percent": 30})
    ctx.tras("open_app", {"name": "chrome"})
    assert ctx.volumen is None


def test_ventana_activa_resuelve_ciérrala():
    ctx = Ctx()
    ctx.foco("YouTube - Google Chrome", "chrome.exe")
    assert hacer(ctx, "ciérrala") == [("close_window", {"title": "chrome"})]
    assert ctx.router()["ventana"] == "chrome"


def test_mencion_reciente_gana_a_la_ventana_activa():
    ctx = Ctx()
    ctx.foco("Bloc de notas", "notepad.exe")
    ctx.tras("open_app", {"name": "spotify"})
    assert hacer(ctx, "ciérrala") == [("close_window", {"title": "spotify"})]


def test_mencion_caduca_si_el_foco_se_va_a_otro_lado():
    ctx = Ctx()
    ctx.foco("Bloc de notas", "notepad.exe")
    ctx.tras("open_app", {"name": "spotify"})
    ctx.foco("Discord", "Discord.exe")
    assert hacer(ctx, "ciérrala") == [("close_window", {"title": "Discord"})]


def test_mencion_sigue_si_el_foco_llega_a_la_app():
    ctx = Ctx()
    ctx.foco("Bloc de notas", "notepad.exe")
    ctx.tras("open_app", {"name": "spotify"})
    ctx.foco("Spotify Premium", "Spotify.exe")
    assert ctx.sitio == "spotify"


def test_herramienta_fallida_no_actualiza():
    ctx = Ctx()
    ctx.tras("open_app", {"name": "spotify"}, ok=False)
    assert ctx.nombre == ""


def test_argumentos_como_json():
    ctx = Ctx()
    ctx.tras("window", '{"action": "maximize", "title": "chrome"}')
    assert ctx.nombre == "chrome" and ctx.tipo == "ventana"


def test_frases_compuestas_con_contexto_previo():
    ctx = Ctx()
    ctx.tras("open_app", {"name": "chrome"})
    assert hacer(ctx, "minimízala y abre spotify") == [("window", {"action": "minimize", "title": "chrome"}), ("open_app", {"name": "spotify"})]


@pytest.fixture
def caja(tmp_path):
    return Toolbox(FakePC(tmp_path), now=lambda: NOW, sleep=instant)


async def test_brain_actualiza_el_contexto_tras_cada_herramienta(make_brain, caja):
    brain = make_brain(ToolLLM([]), tools=caja, router=True)
    await brain.handle({"type": "chat", "text": "abre spotify"})
    assert (brain.ctx.tipo, brain.ctx.nombre) == ("app", "spotify")
    assert nombres(brain.fast("ciérrala")) == [("close_window", {"title": "spotify"})]
    await brain.handle({"type": "chat", "text": "pon el volumen a 20"})
    assert brain.ctx.volumen is None
    assert nombres(brain.fast("ábrelo otra vez")) == [("open_app", {"name": "spotify"})]


async def test_brain_encadena_frases_de_voz(make_brain, caja):
    brain = make_brain(ToolLLM([]), tools=caja, router=True)
    pc = caja.pc
    await brain.handle({"type": "chat", "text": "bájale tantito"})
    await brain.handle({"type": "chat", "text": "bájale más"})
    assert pc.level == 30
