import re
from pathlib import Path

from sapo.limpieza import clean_old

SAPO = Path(__file__).resolve().parents[1] / "sapo"
SPOKEN = re.compile(r"\b(?:text|command|quick|body|query|note|arguments|title)\b(?!\s*=)")
CALL = re.compile(r"^\s*(?:log\.\w+|print)\((.*)\)\s*$")


def test_old_plain_files_are_cleaned(tmp_path):
    (tmp_path / "recuerdos").mkdir()
    (tmp_path / "cache" / "tts").mkdir(parents=True)
    (tmp_path / "cache" / "tts" / "a.wav").write_bytes(b"x")
    (tmp_path / "notch").mkdir()
    (tmp_path / "notch" / "lugar.json").write_text("{}")
    (tmp_path / "config.json").write_text("{}")
    gone = []
    clean_old(tmp_path, gone.append)
    assert gone == [tmp_path / "recuerdos"]
    assert not (tmp_path / "cache" / "tts").exists() and not (tmp_path / "notch" / "lugar.json").exists()
    assert (tmp_path / "config.json").exists()


ROOT = SAPO.parents[1]
SOURCES = [*SAPO.rglob("*.py"), *(ROOT / "settings" / "sapo_prefs").rglob("*.py"), *(ROOT / "pc" / "src").rglob("*.cs")]
WRITES = re.compile(r"write_text|write_bytes|save_json\(|save_sealed\(|sqlite3\.connect|File\.WriteAll|new StreamWriter")


def test_every_server_and_disk_writer_is_declared():
    doc = (ROOT / "SECURITY.md").read_text("utf-8")
    hosts, writers = set(), set()
    for path in SOURCES:
        code = path.read_text("utf-8-sig")
        hosts |= {h for h in re.findall(r"(?:https?|wss?)://([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)", code) if not h.startswith("127.")}
        if WRITES.search(code):
            writers.add(path.name)
    assert sorted(h for h in hosts if f"`{h}`" not in doc) == []
    assert sorted(w for w in writers if f"`{w}`" not in doc) == []


def test_logs_never_carry_what_was_said():
    bad = []
    for path in SAPO.rglob("*.py"):
        if path.name == "chat.py":
            continue
        for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            m = CALL.match(line)
            if m and SPOKEN.search(re.sub(r'(?<!f)"[^"]*"', "", m.group(1))):
                bad.append(f"{path.name}:{n}: {line.strip()}")
    assert bad == []
