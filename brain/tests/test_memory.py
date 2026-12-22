import sqlite3

from sapo.memory import Memory


def test_messages_order_and_limit(memory):
    for i in range(10):
        memory.add_message("user" if i % 2 == 0 else "sapo", f"m{i}")
    assert memory.recent_messages(3) == [("sapo", "m7"), ("user", "m8"), ("sapo", "m9")]


def test_events(memory):
    memory.add_event("petted", 0.2)
    memory.add_event("thrown", 0.9)
    assert memory.recent_events(5) == [("petted", 0.2), ("thrown", 0.9)]


def test_facts_dedupe_and_search(memory):
    assert memory.add_fact("Le gusta Roblox")
    assert not memory.add_fact("Le  gusta   Roblox")
    assert not memory.add_fact("   ")
    memory.add_fact("Se llama Dylan")
    assert memory.facts() == ["Le gusta Roblox", "Se llama Dylan"]
    assert memory.search("juega roblox?") == ["Le gusta Roblox"]


def test_old_plain_tables_are_sealed_and_erased(tmp_path):
    path = tmp_path / "memoria.db"
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE messages (id INTEGER PRIMARY KEY, ts REAL, role TEXT, text TEXT);
        CREATE TABLE heard (id INTEGER PRIMARY KEY, ts REAL, text TEXT);
        CREATE TABLE facts (id INTEGER PRIMARY KEY, ts REAL, text TEXT UNIQUE);
        INSERT INTO messages VALUES (1, 1, 'user', 'platica-secreta');
        INSERT INTO heard VALUES (1, 1, 'oido-secreto');
        INSERT INTO facts VALUES (1, 1, 'dato-secreto');
        """
    )
    db.commit()
    db.close()
    m = Memory(path)
    assert m.facts() == ["dato-secreto"] and m.recent_messages(5) == []
    m.close()
    assert b"secret" not in path.read_bytes()


def test_only_facts_persist_and_sealed(tmp_path):
    path = tmp_path / "Sapo" / "memoria.db"
    m = Memory(path)
    m.add_message("user", "hola")
    m.add_heard("oí algo privado")
    m.add_fact("tiene un perro")
    m.close()
    raw = path.read_bytes()
    assert b"hola" not in raw and b"privado" not in raw and b"perro" not in raw
    m2 = Memory(path)
    assert m2.recent_messages(5) == [] and m2.heard_count() == 0
    assert m2.facts() == ["tiene un perro"]
    assert m2.forget("perro") == 1
    m2.close()
    m2 = Memory(path)
    assert m2.facts() == []
    m2.close()


def test_custom_retriever_receives_index_calls():
    class Spy:
        def __init__(self):
            self.seen = []

        def index(self, kind, rowid, text):
            self.seen.append((kind, text))

        def search(self, query, k):
            return ["vector"]

    spy = Spy()
    m = Memory(":memory:", retriever=spy)
    m.add_message("user", "hola")
    m.add_fact("dato")
    assert spy.seen == [("message", "hola"), ("fact", "dato")]
    assert m.search("x") == ["vector"]
    m.close()


def test_old_plain_database_leaves_no_trace(tmp_path):
    import sqlite3

    from sapo.memory import Memory

    path = tmp_path / "memoria.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE messages (id INTEGER PRIMARY KEY, ts REAL, role TEXT, text TEXT);
        CREATE TABLE heard (id INTEGER PRIMARY KEY, ts REAL, text TEXT);
        CREATE TABLE facts (id INTEGER PRIMARY KEY, ts REAL, text TEXT);
        CREATE VIRTUAL TABLE facts_fts USING fts5(text, content='facts', content_rowid='id');
        INSERT INTO messages (ts, role, text) VALUES (1, 'user', 'mensajito');
        INSERT INTO heard (ts, text) VALUES (1, 'orejita');
        INSERT INTO facts (ts, text) VALUES (1, 'prefiere pistache');
        INSERT INTO facts_fts (rowid, text) VALUES (1, 'prefiere pistache');
    """)
    db.commit()
    db.close()
    for _ in range(2):
        memory = Memory(path)
        assert memory.all_facts() == ["prefiere pistache"]
        memory.close()
    raw = b"".join(p.read_bytes() for p in tmp_path.glob("memoria.db*"))
    assert not [w for w in (b"mensajito", b"orejita", b"pistache", b"facts_fts") if w in raw]
