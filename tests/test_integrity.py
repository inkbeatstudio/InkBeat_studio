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
