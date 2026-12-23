import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _env(tmp_path, monkeypatch):
    from app.engine import storage as STO

    home = tmp_path / "home"
    app = tmp_path / "app"
    home.mkdir()
    app.mkdir()
    monkeypatch.setattr(STO.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(STO, "APP_DIR", app)
    monkeypatch.setattr(STO, "WINDOWS", True)
    monkeypatch.delenv("INKBEAT_NO_APP_HOME", raising=False)
    monkeypatch.setenv("INKBEAT_DEFAULT_TORCH_HOME", str(home / ".cache" / "torch"))
    monkeypatch.setattr(STO, "default_library", lambda: home / "Docs" / "_library")
    for k in ("UV_CACHE_DIR", "PIP_CACHE_DIR", "TORCH_HOME"):
        monkeypatch.delenv(k, raising=False)
    return STO, home, app


def test_fresh_install_keeps_modules_in_app_folder(tmp_path, monkeypatch):
    STO, home, app = _env(tmp_path, monkeypatch)
    STO.apply()
    assert STO.models_base() == app / "data" / "InkBeat Models"
    assert STO.library_base() == app / "data" / "InkBeat Library"
    assert STO.os.environ["TORCH_HOME"] == str(app / "data" / "InkBeat Models")
    assert STO.os.environ["UV_CACHE_DIR"].startswith(str(app / "data"))
    assert STO.suggest() == {}


def test_existing_modules_stay_and_move_is_suggested(tmp_path, monkeypatch):
    STO, home, app = _env(tmp_path, monkeypatch)
    old = home / ".cache" / "torch" / "inkbeat"
    old.mkdir(parents=True)
    (old / "model.bin").write_bytes(b"x" * 10)
    STO.apply()
    assert STO.models_base() == home / ".cache" / "torch"
    assert STO.suggest() == {"models": str(app / "data")}
    STO.keep("models")
    assert STO.suggest() == {}
    assert json.loads((home / ".inkbeat" / "storage.json").read_text(encoding="utf-8"))["models_kept"] is True
