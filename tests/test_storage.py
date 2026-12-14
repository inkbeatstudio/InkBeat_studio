import importlib
import os

import pytest


@pytest.fixture()
def sto(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "home" / "torch"))
    monkeypatch.delenv("INKBEAT_DEFAULT_TORCH_HOME", raising=False)
    (tmp_path / "home").mkdir()
    from app.engine import storage

    importlib.reload(storage)
    storage.apply()
    yield storage
    os.environ.pop("INKBEAT_DEFAULT_TORCH_HOME", None)


def _fill(root, n=5):
    (root / "soundbank" / "essentials").mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (root / "soundbank" / "essentials" / f"s{i}.wav").write_bytes(bytes([i]) * (1000 + i))
    (root / "samples").mkdir(exist_ok=True)
    (root / "samples" / "mine.wav").write_bytes(b"x" * 321)


def test_library_move_and_back(sto, tmp_path):
    from app.engine import soundbank

    src = sto.library_base()
    _fill(src)
    dest = tmp_path / "disk_d"
    dest.mkdir()
    info = sto.check("library", str(dest))
    assert info["files"] == 6 and info["to"].endswith("InkBeat Library")
    res = sto.move("library", str(dest))
    new = dest / "InkBeat Library"
    assert res["path"] == str(new) and res["left"] == 0
    assert sto.library_base() == new
    assert soundbank.root() == new / "soundbank"
    assert (new / "samples" / "mine.wav").read_bytes() == b"x" * 321
    assert not any(p.is_file() for p in src.rglob("*"))
    with pytest.raises(ValueError):
        sto.check("library", str(dest))
    back = sto.reset("library")
    assert back["files"] == 6 and sto.library_base() == src
    assert (src / "soundbank" / "essentials" / "s4.wav").stat().st_size == 1004
    assert not new.exists()


def test_move_rolls_back_on_cancel(sto, tmp_path):
    src = sto.library_base()
    _fill(src, 20)
    dest = tmp_path / "disk_e"
    dest.mkdir()
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return calls["n"] > 8

    with pytest.raises(InterruptedError):
        sto.move("library", str(dest), cancel=stop)
    assert not (dest / "InkBeat Library").exists()
    assert sto.library_base() == src
    assert sum(1 for p in src.rglob("*") if p.is_file()) == 21


def test_models_move_sets_torch_home(sto, tmp_path):
    from app.engine import extra_models

    m = sto.models_base()
    (m / "inkbeat").mkdir(parents=True)
    (m / "inkbeat" / "model.bin").write_bytes(b"m" * 2048)
    dest = tmp_path / "disk_f"
    dest.mkdir()
    sto.move("models", str(dest))
    assert os.environ["TORCH_HOME"] == str(dest / "InkBeat Models")
    assert extra_models.folder() == dest / "InkBeat Models" / "inkbeat"
    assert (dest / "InkBeat Models" / "inkbeat" / "model.bin").stat().st_size == 2048
    sto.apply()
    assert os.environ["TORCH_HOME"] == str(dest / "InkBeat Models")


def test_check_rejects_bad_targets(sto, tmp_path):
    _fill(sto.library_base())
    with pytest.raises(ValueError):
        sto.check("library", "relative/path")
    with pytest.raises(ValueError):
        sto.check("library", str(sto.library_base() / "inner"))
    busy = tmp_path / "busy" / "InkBeat Library"
    busy.mkdir(parents=True)
    (busy / "x.txt").write_text("1")
    with pytest.raises(ValueError):
        sto.check("library", str(tmp_path / "busy"))
    with pytest.raises(ValueError):
        sto.check("nope", str(tmp_path))
