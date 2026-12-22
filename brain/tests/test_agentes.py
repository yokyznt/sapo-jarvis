import asyncio
import json
import sqlite3
import time

import pytest

from sapo.agentes import AgentError, Agents, Chat, ClaudeChats, HermesChats, pick, understand

from tests.conftest import FakeLLM


@pytest.mark.parametrize(
    "text, op, app, name, body",
    [
        ("dile al chat roadmap de hermes que suba los cambios", "write", "hermes", "roadmap", "Suba los cambios"),
        ("escribe en el chat del sapo de claude: corre las pruebas", "write", "claude", "sapo", "Corre las pruebas"),
        ("en el chat fruit spire de hermes escribe que arregle el menú", "write", "hermes", "fruit spire", "Arregle el menú"),
        ("dile a hermes en el chat roadmap que haga el PR", "write", "hermes", "roadmap", "Haga el PR"),
        ("dile a claude que siga", "write", "claude", "", "Siga"),
        ("¿qué dice el chat roadmap de hermes?", "read", "hermes", "roadmap", ""),
        ("qué chats tengo en claude", "list", "claude", "", ""),
        ("muéstrame los chats de hermes", "list", "hermes", "", ""),
        ("detén a hermes", "stop", "hermes", "", ""),
        ("detén el chat roadmap de hermes", "stop", "hermes", "roadmap", ""),
        ("abre el chat roadmap de hermes", "open", "hermes", "roadmap", ""),
    ],
)
def test_orders(text, op, app, name, body):
    order = understand(text)
    assert order and (order.op, order.app, order.name, order.body) == (op, app, name, body)


@pytest.mark.parametrize("text", ["dile a hermes que siga con el sapo", "abre claude", "abre hermes", "para la música", "qué opinas de claude", "mándale a mi mamá: compré pan"])
def test_other_phrases_stay_out(text):
    assert understand(text) is None


def test_pick_never_guesses():
    chats = [Chat("hermes", "1", "Sapo notch", 3), Chat("hermes", "2", "Sapo voz", 2), Chat("hermes", "3", "Roadmap", 1)]
    assert pick(chats, "roadmap").id == "3" and pick(chats, "sapo voz").id == "2" and pick(chats, "rodmap").id == "3"
    for name in ("sapo", "cocina", ""):
        with pytest.raises(AgentError):
            pick(chats, name)


@pytest.fixture
def hermes(tmp_path):
    path = tmp_path / "state.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE sessions (id TEXT, source TEXT, title TEXT, last_activity_at REAL, started_at REAL, hidden INT, archived INT, message_count INT);
        CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, content TEXT, active INT, display_kind TEXT);
        INSERT INTO sessions VALUES ('a', 'desktop', 'Roadmap', 100, 1, 0, 0, 2), ('b', 'desktop', NULL, 90, 1, 0, 0, 1),
            ('c', 'subagent', 'Oculto', 99, 1, 0, 0, 1), ('d', 'desktop', 'Archivado', 98, 1, 0, 1, 1);
        INSERT INTO messages (session_id, role, content, active, display_kind) VALUES
            ('a', 'user', 'sube todo', 1, NULL), ('a', 'assistant', 'Ya quedó el PR.', 1, NULL), ('a', 'user', 'nota interna', 1, 'hidden'),
            ('b', 'user', '[{"type": "text", "text": "arregla el menú"}]', 1, NULL);
    """)
    db.commit()
    db.close()
    return HermesChats(path)


def write_claude(root, name, title, cwd, entry="cli"):
    folder = root / "p"
    folder.mkdir(parents=True, exist_ok=True)
    rows = [
        {"type": "user", "message": {"content": "hola"}, "cwd": str(cwd), "entrypoint": entry},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "Listo el cambio."}]}},
        {"type": "user", "isMeta": True, "message": {"content": "meta"}},
        {"type": "ai-title", "aiTitle": title},
    ]
    (folder / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows), "utf-8")


async def test_reads_both_apps(hermes, tmp_path):
    root = tmp_path / "projects"
    write_claude(root, "uno", "Sapo pruebas", tmp_path)
    write_claude(root, "dos", "Automático", tmp_path, "sdk-cli")
    agents = Agents(hermes, ClaudeChats(root), clock=lambda: 160)
    assert [c.title for c in await agents.chats("hermes")] == ["Roadmap", "arregla el menú"]
    assert [c.title for c in await agents.chats("claude")] == ["Sapo pruebas"]
    assert await agents.read("hermes", "roadmap") == "«Roadmap», hace 1 min. Hermes: Ya quedó el PR."
    assert "Listo el cambio" in await agents.read("claude", "sapo")


async def test_claude_works_in_background_and_never_twice(hermes, tmp_path):
    root = tmp_path / "projects"
    write_claude(root, "uno", "Sapo pruebas", tmp_path)
    ran, said = [], []

    def run(chat, text):
        ran.append((chat.id, text))
        time.sleep(0.1)
        return "Pasaron todas."

    async def announce(line, ok):
        said.append((line, ok))

    agents = Agents(hermes, ClaudeChats(root), run, clock=lambda: time.time() + 100)
    agents.announce = announce
    chat = await agents.find("claude", "sapo")
    await agents.write("claude", chat, "corre las pruebas")
    with pytest.raises(AgentError):
        await agents.write("claude", chat, "otra vez")
    await asyncio.gather(*agents.working.values())
    assert ran == [("uno", "corre las pruebas")] and said == [("Claude en «Sapo pruebas»: Pasaron todas.", True)]
    agents.clock = time.time
    with pytest.raises(AgentError):
        await agents.write("claude", await agents.find("claude", "sapo"), "tecleando a mano")


async def test_brain_writes_in_the_named_hermes_chat(make_brain, outbox, hermes):
    brain = make_brain(FakeLLM())
    brain.agents.sources["hermes"] = hermes
    text = "dile al chat roadmap de hermes que suba los cambios"
    await brain.handle({"type": "chat", "text": text})
    assert not [m for m in outbox if m["type"] == "hermes_order"]
    assert "No veo a Hermes" in outbox[-1]["text"]
    await brain.handle({"type": "hermes_status", "composer": True, "sent": None})
    for ok, words in ((True, "Listo"), (False, "Hermes no pudo")):
        outbox.clear()
        task = asyncio.create_task(brain.handle({"type": "chat", "text": text}))
        while not (orders := [m for m in outbox if m["type"] == "hermes_order"]):
            await asyncio.sleep(0.01)
        assert (orders[0]["op"], orders[0]["session"], orders[0]["text"]) == ("write", "a", "Suba los cambios")
        await brain.handle({"type": "hermes_status", "composer": True, "sent": ok, "rid": orders[0]["rid"]})
        await task
        said = [m for m in outbox if m["type"] == "say"][-1]
        assert words in said["text"] and said["private"]
