import pytest

from sapo.config import BrainConfig


class Llm:
    def __init__(self):
        self.calls = 0

    async def chat(self, *a, **k):
        self.calls += 1
        return '{"say": "hola", "mood": "happy", "action": "none"}'


def test_chatty_off_by_default():
    assert BrainConfig().chatty is False
    assert BrainConfig.parse({"chatty": True}).chatty is True


@pytest.mark.asyncio
async def test_quiet_brain_never_talks_alone(make_brain, outbox, clock):
    llm = Llm()
    brain = make_brain(llm, chatty=False)
    clock.t = 10_000
    assert brain.spontaneous_ok() is False
    assert await brain.tick() is False
    await brain.on_event("ignored", 0.9)
    await brain.on_event("petted", 0.1)
    await brain.on_win("focus")
    for _ in range(3):
        await brain.on_heard("oye que onda con el proyecto de la escuela hoy")
    assert llm.calls == 0
    assert all(m["type"] != "say" for m in outbox)
    assert {"type": "croak", "kind": "feliz"} in outbox


@pytest.mark.asyncio
async def test_quiet_brain_still_warns(make_brain, outbox, clock):
    brain = make_brain(Llm(), chatty=False)
    await brain.on_win("battery_low")
    assert any(m["type"] == "say" for m in outbox)
