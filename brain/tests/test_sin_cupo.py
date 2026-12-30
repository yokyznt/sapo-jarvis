import asyncio
import json

import httpx
import pytest

from sapo.config import Settings, static_config
from sapo.gemini import Gemini
from sapo.hardware import pick_profile
from sapo.llm import CLOUD_STREAM, DAY_REST, Ollama, Router

DAY = {"error": {"code": 429, "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
MINUTE = {"error": {"code": 429, "details": [{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]}, {"retryDelay": "9s"}]}}
ASK = [{"role": "user", "content": "hola"}]


def lines(text):
    return (json.dumps({"message": {"content": text}, "done": False}) + "\n" + json.dumps({"done": True}) + "\n").encode()


def sse(text):
    return f"data: {json.dumps({'candidates': [{'content': {'parts': [{'text': text}]}}]})}\r\n\r\n".encode()


def router(ollama, gemini):
    local = Ollama("http://ollama.test", client=httpx.AsyncClient(transport=httpx.MockTransport(ollama)))
    cloud = Gemini(lambda: "k", client=httpx.AsyncClient(transport=httpx.MockTransport(gemini)))
    out = Router(pick_profile(Settings(), vram=8151), local, gemini=cloud, config=static_config(provider="gemini"))
    out.now = 1000.0
    out.clock = lambda: out.now
    out.stream_lead = out.tools_lead = 0.05
    return out


def after(delay, *answers):
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        await asyncio.sleep(delay)
        return answers[min(len(calls), len(answers)) - 1]()

    return handler, calls


async def say(r):
    return "".join([c async for c in r.stream(ASK)])


async def took(job):
    start = asyncio.get_running_loop().time()
    out = await job
    return out, asyncio.get_running_loop().time() - start


async def test_a_slow_cloud_does_not_make_him_wait():
    local, _ = after(0, lambda: httpx.Response(200, content=lines("local")))
    cloud, _ = after(3, lambda: httpx.Response(200, content=sse("nube")))
    r = router(local, cloud)
    text, secs = await took(say(r))
    assert text == "local" and secs < 1 and r.last == "ollama"


async def test_a_quick_cloud_never_wakes_the_local_model():
    local, calls = after(0, lambda: httpx.Response(200, content=lines("local")))
    cloud, _ = after(0, lambda: httpx.Response(200, content=sse("nube")))
    r = router(local, cloud)
    r.stream_lead = 1
    assert await say(r) == "nube" and calls == [] and r.last == "gemini"


async def test_the_cloud_still_wins_if_it_answers_before_the_local_model():
    local, calls = after(2, lambda: httpx.Response(200, content=lines("local")))
    cloud, _ = after(0.2, lambda: httpx.Response(200, content=sse("nube")))
    r = router(local, cloud)
    text, secs = await took(say(r))
    assert text == "nube" and secs < 1.5 and len(calls) == 1


async def test_with_a_game_open_the_local_model_does_not_run_early():
    local, calls = after(0, lambda: httpx.Response(200, content=lines("local")))
    cloud, _ = after(0.3, lambda: httpx.Response(200, content=sse("nube")))
    r = router(local, cloud)
    r.game = True
    assert await say(r) == "nube" and calls == []


async def test_a_day_without_quota_is_not_asked_again_every_two_minutes():
    local, _ = after(0, lambda: httpx.Response(200, content=lines("local")))
    cloud, calls = after(0, lambda: httpx.Response(429, json=DAY))
    r = router(local, cloud)
    assert await say(r) == "local" and len(calls) == len(CLOUD_STREAM)
    r.now += 600
    assert await say(r) == "local" and len(calls) == len(CLOUD_STREAM)
    r.now += DAY_REST
    assert await say(r) == "local" and len(calls) == 2 * len(CLOUD_STREAM)


async def test_a_minute_without_quota_comes_back_when_google_says():
    local, _ = after(0, lambda: httpx.Response(200, content=lines("local")))
    cloud, calls = after(0, *[lambda: httpx.Response(429, json=MINUTE)] * len(CLOUD_STREAM), lambda: httpx.Response(200, content=sse("nube")))
    r = router(local, cloud)
    r.stream_lead = 1
    assert await say(r) == "local"
    r.now += 5
    assert await say(r) == "local" and len(calls) == len(CLOUD_STREAM)
    r.now += 5
    assert await say(r) == "nube"


def tool(name):
    return {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": {}}}]}, "done": True}


@pytest.mark.parametrize("delay", [0, 3])
async def test_tools_do_not_wait_for_a_cloud_that_fails(delay):
    local, _ = after(0, lambda: httpx.Response(200, json=tool("local")))
    cloud, _ = after(delay, lambda: httpx.Response(429, json=DAY))
    r = router(local, cloud)
    msg, secs = await took(r.chat_tools(ASK, [{"type": "function", "function": {"name": "local", "parameters": {}}}]))
    assert msg["tool_calls"][0]["function"]["name"] == "local" and secs < 1 and r.last == "ollama"


async def test_a_slow_model_is_raced_by_the_next_one():
    async def cloud(request):
        slow = CLOUD_STREAM[0] in request.url.path
        await asyncio.sleep(3 if slow else 0)
        return httpx.Response(200, content=sse("lento" if slow else "rapido"))

    r = router(after(0, lambda: httpx.Response(200, content=lines("local")))[0], cloud)
    r.game, r.cloud_lead = True, 0.05
    text, secs = await took(say(r))
    assert text == "rapido" and secs < 1


async def test_a_busy_model_is_asked_again_soon():
    local, _ = after(0, lambda: httpx.Response(200, content=lines("local")))
    cloud, _ = after(0, *[lambda: httpx.Response(503, json={"error": {"code": 503}})] * len(CLOUD_STREAM), lambda: httpx.Response(200, content=sse("nube")))
    r = router(local, cloud)
    r.stream_lead = 1
    assert await say(r) == "local"
    r.now += 10
    assert await say(r) == "nube"
