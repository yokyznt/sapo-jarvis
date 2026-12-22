import hashlib
import io
import json
import tarfile
import time

import pytest

from sapo.voice import models


def pack(tmp_path, name, marker):
    data = b"modelo"
    path = tmp_path / f"{name}.tar.bz2"
    with tarfile.open(path, "w:bz2") as tar:
        info = tarfile.TarInfo(f"{name}/{marker}")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return path


@pytest.fixture
def fake(tmp_path, monkeypatch):
    path = pack(tmp_path, "voz", "model.onnx")
    good = models.Model("voz", path.as_uri(), "model.onnx", "MIT", path.stat().st_size, hashlib.sha256(path.read_bytes()).hexdigest())
    monkeypatch.setattr(models, "MODELS", {"tts": good})
    return good


def test_real_models_have_a_fixed_hash():
    for model in models.MODELS.values():
        assert model.url.startswith("https://github.com/") and len(model.sha256) == 64 and model.size > 0


def test_downloads_and_leaves_nothing_else(tmp_path, fake):
    root = tmp_path / "models"
    assert models.main(root) == 0
    assert [p.name for p in root.iterdir()] == ["voz"] and (root / "voz" / "model.onnx").read_bytes() == b"modelo"


def test_rejects_a_changed_file(tmp_path, fake, monkeypatch):
    monkeypatch.setattr(models, "MODELS", {"tts": models.Model(fake.name, fake.url, fake.marker, fake.license, fake.size, "0" * 64)})
    root = tmp_path / "models"
    assert models.main(root) == 1
    assert [p.name for p in root.iterdir()] == [models.STATUS]
    assert json.loads((root / models.STATUS).read_text("utf-8"))["error"] == "huella"


def test_no_network(tmp_path, fake, monkeypatch):
    monkeypatch.setattr(models, "MODELS", {"tts": models.Model("voz", "http://127.0.0.1:9/x.tar.bz2", "model.onnx", "MIT", 1, "0" * 64)})
    root = tmp_path / "models"
    assert models.main(root) == 1 and json.loads((root / models.STATUS).read_text("utf-8"))["error"] == "red"


def test_only_one_download_at_a_time(tmp_path, fake):
    root = tmp_path / "models"
    root.mkdir()
    (root / models.STATUS).write_text(json.dumps({"at": time.time(), "done": 1, "total": 9, "error": ""}), "utf-8")
    assert models.main(root) == 0 and not (root / "voz").exists()
