import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine import integrity as I


def _tree(tmp: Path):
    (tmp / "app" / "ui").mkdir(parents=True)
    (tmp / "app" / "data").mkdir()
    (tmp / "app" / "ui" / "a.js").write_text("1", encoding="utf-8")
    (tmp / "app" / "data" / "user.json").write_text("{}", encoding="utf-8")
    (tmp / "run.py").write_text("x", encoding="utf-8")
    (tmp / "requirements.txt").write_text("", encoding="utf-8")


def test_manifest_finds_missing_and_changed(tmp_path):
    _tree(tmp_path)
    I.write(tmp_path, "9.9.9")
    m = I.build(tmp_path, "9.9.9")
    assert "app/ui/a.js" in m["files"] and "app/data/user.json" not in m["files"] and "app/manifest.json" not in m["files"]
    assert I.check(tmp_path)["ok"]
    (tmp_path / "app" / "ui" / "a.js").write_text("22", encoding="utf-8")
    (tmp_path / "run.py").unlink()
    r = I.check(tmp_path)
    assert not r["ok"] and r["missing"] == ["run.py"] and r["changed"] == ["app/ui/a.js"] and r["version"] == "9.9.9"


def test_same_size_change_needs_deep_check(tmp_path):
    _tree(tmp_path)
    I.write(tmp_path, "1")
    (tmp_path / "app" / "ui" / "a.js").write_text("2", encoding="utf-8")
    assert I.check(tmp_path)["ok"] and not I.check(tmp_path, deep=True)["ok"]


def test_no_manifest_is_fine(tmp_path):
    _tree(tmp_path)
    assert I.check(tmp_path) == {"ok": True, "known": False, "missing": [], "changed": []}


def test_write_json_retries_when_file_is_busy(tmp_path, monkeypatch):
    import os
    from app.engine import jsonio

    f = tmp_path / "mix.json"
    real = os.replace
    calls = {"n": 0}

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("busy")
        return real(a, b)

    monkeypatch.setattr(jsonio.os, "replace", flaky)
    jsonio.write_json(f, {"a": 1})
    assert f.read_text(encoding="utf-8").strip().startswith("{") and calls["n"] == 3
    monkeypatch.setattr(jsonio.os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("busy")))
    jsonio.write_json(f, {"a": 2}, None)
    assert '"a": 2' in f.read_text(encoding="utf-8")
    assert not list(tmp_path.glob("*.tmp"))
