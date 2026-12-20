import asyncio

import pytest

from sapo.agent import Agent, es_alto
from sapo.tools import Result, Toolbox

from .test_tools import NOW, FakePC, ToolLLM, instant


def llamadas(n):
    return [{"function": {"name": "get_time", "arguments": {"n": i}}} for i in range(n)]


class Reloj:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.mark.parametrize("frase", ["ya", "Para", "¡cancela!", "detente", "para sapo", "ya porfa", "  Detente. "])
def test_palabras_de_alto(frase):
    assert es_alto(frase)


@pytest.mark.parametrize("frase", ["ya no", "para el volumen", "pon música", "ya acabé", "detente un momento", ""])
def test_no_son_alto(frase):
    assert not es_alto(frase)


async def test_corre_un_paso_a_la_vez_y_avisa():
    orden, avisos = [], []

    async def ejecutar(call):
        orden.append(call["function"]["arguments"]["n"])
        return Result("ok")

    async def aviso(linea):
        avisos.append(linea)

    agent = Agent(ejecutar, aviso)
    hechos = await agent.correr(llamadas(3))
    assert orden == [0, 1, 2] and len(hechos) == 3 and agent.motivo is None
    assert len(avisos) == 3 and avisos[0].startswith("1 de 3")
    assert not agent.corriendo


async def test_un_solo_paso_no_avisa():
    avisos = []

    async def aviso(linea):
        avisos.append(linea)

    async def ejecutar(call):
        return Result("ok")

    await Agent(ejecutar, aviso).correr(llamadas(1))
    assert avisos == []


async def test_tope_de_pasos():
    corridas = []

    async def ejecutar(call):
        corridas.append(1)
        return Result("ok")

    agent = Agent(ejecutar)
    hechos = await agent.correr(llamadas(20))
    assert len(hechos) == 12 and len(corridas) == 12 and agent.motivo == "pasos"


async def test_tope_de_tiempo_con_reloj_falso():
    reloj = Reloj()

    async def ejecutar(call):
        reloj.t += 50
        return Result("ok")

    agent = Agent(ejecutar, reloj=reloj)
    hechos = await agent.correr(llamadas(10))
    assert len(hechos) == 4 and agent.motivo == "tiempo"


async def test_bloqueo_corta_sin_motivo():
    async def ejecutar(call):
        return Result("bloqueado", ok=False, blocked=True)

    agent = Agent(ejecutar)
    assert len(await agent.correr(llamadas(3))) == 1


async def test_cancelar_fuera_de_una_corrida_no_hace_nada():
    async def ejecutar(call):
        return Result("ok")

    agent = Agent(ejecutar)
    assert agent.cancelar() is False
    assert len(await agent.correr(llamadas(2))) == 2


class LentaBox(Toolbox):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.corridas = []
        self.empezo = asyncio.Event()
        self.suelta = asyncio.Event()

    async def run(self, name, args, game=False, ask=None):
        self.corridas.append(name)
        self.empezo.set()
        await self.suelta.wait()
        return Result("ok: listo")


@pytest.fixture
def lenta(tmp_path):
    return LentaBox(FakePC(tmp_path), now=lambda: NOW, sleep=instant)


@pytest.mark.parametrize("palabra", ["para", "ya", "cancela", "detente"])
async def test_orden_de_alto_detiene_antes_del_siguiente_paso(make_brain, outbox, lenta, palabra):
    brain = make_brain(ToolLLM([]), tools=lenta, router=True)
    tarea = asyncio.create_task(brain.handle({"type": "chat", "text": "abre spotify, abre chrome y bájale tantito"}))
    await asyncio.wait_for(lenta.empezo.wait(), 5)
    assert brain.agent.corriendo
    await brain.handle({"type": "chat", "text": palabra})
    lenta.suelta.set()
    await asyncio.wait_for(tarea, 5)
    assert lenta.corridas == ["open_app"]
    assert outbox[-1]["type"] == "say" and outbox[-1]["text"] == "Va, me detengo."
    assert not any(m.get("text") == "Va, me detengo." for m in outbox[:-1])


async def test_ya_sin_agente_corriendo_sigue_su_camino(make_brain, outbox, lenta):
    brain = make_brain(ToolLLM([]), tools=lenta, router=True)
    assert not brain.agent.corriendo
    await brain.handle({"type": "chat", "text": "ya"})
    assert lenta.corridas == []


async def test_orden_de_un_paso_igual_que_antes(make_brain, outbox, lenta):
    lenta.suelta.set()
    brain = make_brain(ToolLLM([]), tools=lenta, router=True)
    await brain.handle({"type": "chat", "text": "bloquea la compu"})
    assert lenta.corridas == ["lock_pc"]
    assert not any(m["type"] == "say" and "1 de 1" in m["text"] for m in outbox)


async def test_plan_largo_avisa_cada_paso(make_brain, outbox, lenta):
    lenta.suelta.set()
    brain = make_brain(ToolLLM([]), tools=lenta, router=True)
    await brain.handle({"type": "chat", "text": "abre spotify, abre chrome y bájale tantito"})
    assert lenta.corridas == ["open_app", "open_app", "volume"]
    dichos = [m["text"] for m in outbox if m["type"] == "say"]
    assert dichos[0].startswith("1 de 3") and dichos[1].startswith("2 de 3") and dichos[2].startswith("3 de 3")
