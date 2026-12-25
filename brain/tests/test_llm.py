import asyncio
import json
import subprocess
from types import SimpleNamespace

import httpx
import pytest

from sapo import hardware
from sapo.config import Settings
from sapo.hardware import pick_profile
from sapo.llm import Ollama, Router


def test_profiles():
    s = Settings()
    gpu = pick_profile(s, vram=8151)
    assert (gpu.name, gpu.model, gpu.num_gpu, gpu.game_model, gpu.game_num_gpu) == ("gpu", "qwen3.5:4b", None, "qwen3.5:2b", 0)
    cpu = pick_profile(s, vram=4096)
    assert (cpu.name, cpu.model, cpu.num_gpu) == ("cpu", "qwen3.5:2b", 0)
    assert pick_profile(s, vram=0).name == "cpu"


def slow(*args, **kwargs):
    raise subprocess.TimeoutExpired("nvidia-smi", 5)


@pytest.mark.parametrize("run,profile", [(slow, "gpu"), (lambda *a, **k: SimpleNamespace(stdout=""), "gpu"), (lambda *a, **k: SimpleNamespace(stdout="4096\n"), "cpu")])
def test_a_busy_pc_does_not_lose_the_gpu(monkeypatch, run, profile):
    monkeypatch.setattr(hardware.shutil, "which", lambda name: name)
    monkeypatch.setattr(hardware.subprocess, "run", run)
    monkeypatch.setattr(hardware, "registry_mb", lambda: 8151)
    assert pick_profile(Settings()).name == profile


def fake_ollama(log):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        log.append((request.url.path, body))
        if request.url.path == "/api/chat":
            return httpx.Response(200, json={"message": {"content": '{"say":"hola","mood":"happy","action":"none"}'}})
        return httpx.Response(200, json={})

    return Ollama("http://ollama.test", 80, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


async def test_router_game_switch():
    log = []
    router = Router(pick_profile(Settings(), vram=8151), fake_ollama(log))
    await router.complete([{"role": "user", "content": "hola"}])
    path, body = log[-1]
    assert body["model"] == "qwen3.5:4b" and body["think"] is False
    assert body["options"]["num_predict"] == 80 and "num_gpu" not in body["options"]
    router.unload_after = router.reload_after = 0
    await router.set_game(True)
    await asyncio.gather(*router.tasks)
    assert log[-1] == ("/api/generate", {"model": "qwen3.5:4b", "keep_alive": 0})
    await router.complete([{"role": "user", "content": "hola"}])
    assert log[-1][1]["model"] == "qwen3.5:2b" and log[-1][1]["options"]["num_gpu"] == 0
    await router.set_game(False)
    await asyncio.sleep(0)
    await asyncio.gather(*router.tasks)
    assert ("/api/generate", {"model": "qwen3.5:2b", "keep_alive": 0}) in log
    assert log[-1] == ("/api/generate", {"model": "qwen3.5:4b", "keep_alive": -1})


async def test_think_fallback_when_unsupported():
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if "think" in body:
            return httpx.Response(400, json={"error": "model does not support think"})
        return httpx.Response(200, json={"message": {"content": "{}"}})

    o = Ollama("http://x", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert await o.chat("m", []) == "{}"
    assert await o.chat("m", []) == "{}"
    assert len(calls) == 3


async def test_game_switch_waits_before_touching_gpu():
    log = []
    router = Router(pick_profile(Settings(), vram=8151), fake_ollama(log))
    router.unload_after = 0.2
    router.reload_after = 0.1
    for _ in range(5):
        await router.set_game(True)
        await asyncio.sleep(0.02)
        await router.set_game(False)
        await asyncio.sleep(0.02)
    await asyncio.sleep(0.3)
    assert not [b for p, b in log if p == "/api/generate"]
    await router.set_game(True)
    assert router.game
    await asyncio.sleep(0.3)
    assert log[-1] == ("/api/generate", {"model": "qwen3.5:4b", "keep_alive": 0})
    n = len(log)
    await router.set_game(False)
    await asyncio.sleep(0.03)
    await router.set_game(True)
    await asyncio.sleep(0.3)
    assert len(log) == n
