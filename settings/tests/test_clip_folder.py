import json
import sqlite3
from pathlib import Path

import pytest

from sapo_prefs import carpetas
from sapo_prefs.api import Api


@pytest.fixture(autouse=True)
def sapo_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SAPO_HOME", str(tmp_path / "sapo"))
    (tmp_path / "sapo").mkdir()
    return tmp_path


class Frame:
    def __init__(self, answer):
        self.answer = answer
        self.start = None

    def maximized(self):
        return False

    def pick_folder(self, start):
        self.start = start
        return self.answer


def medal(base, value=None):
    (base / "store").mkdir(parents=True)
    (base / "store" / "settings.json").write_text(json.dumps({"recorder": {"clipFolder": "C:\\Medal"}}), "utf-8")
    (base / "store" / "user.json").write_text(json.dumps({"userId": 7}), "utf-8")
    if value is not None:
        db = sqlite3.connect(base / "medal-7.db")
        db.execute("create table key_values (key text, value blob)")
        db.execute("insert into key_values values ('ClipFolder', ?)", (value,))
        db.commit()
        db.close()
    return base


def test_both_copies_of_the_module_match():
    mine = Path(carpetas.__file__).read_text("utf-8")
    assert mine == (Path(__file__).parents[2] / "brain" / "sapo" / "carpetas.py").read_text("utf-8")


def test_medal_folder_comes_from_its_database(tmp_path):
    assert carpetas.default("medal", medal=medal(tmp_path / "a", b"xD:\\\\m\\\\")) == Path("D:/m/Clips")
    long = ("D:/" + "x" * 20).encode()
    assert carpetas.medal_root(medal(tmp_path / "b", bytes([0xC7, len(long)]) + long)) == Path(long.decode())
    assert carpetas.medal_root(medal(tmp_path / "c")) == Path("C:/Medal")
    assert carpetas.medal_root(medal(tmp_path / "d", b"\xff")) == Path("C:/Medal")
    assert carpetas.default("medal", medal=tmp_path / "nada") is None


def test_other_methods_have_a_default(tmp_path):
    assert carpetas.default("native", videos=tmp_path) == carpetas.default("obs", videos=tmp_path) == tmp_path / "Sapo Clips"
    assert carpetas.default("gamebar", videos=tmp_path) is not None


def test_pick_and_go_back_to_the_default(tmp_path):
    api = Api()
    assert not api.pick_clip_folder()["ok"]
    chosen = tmp_path / "Mis clips"
    chosen.mkdir()
    api._frame = Frame(str(chosen))
    assert api.pick_clip_folder() == {"ok": True, "value": str(chosen)}
    assert api.state()["config"]["clips"]["folder"] == str(chosen)
    api._frame = Frame(None)
    assert api.pick_clip_folder() == {"ok": True, "value": None}
    assert api._frame.start == str(chosen)
    assert api.state()["config"]["clips"]["folder"] == str(chosen)
    api._frame = Frame(str(tmp_path / "no existe"))
    assert not api.pick_clip_folder()["ok"]
    assert api.set("clips", "folder", "")["ok"]
    assert set(api.state()["clip_folders"]) == {"obs", "native", "medal", "gamebar"}
