import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_run_cli_finds_env_packages_without_pythonpath(tmp_path, monkeypatch):
    from app.engine import sidecar

    monkeypatch.setattr(sidecar, "base", lambda: tmp_path)
    d = sidecar.env_dir("demo")
    (d / "ib_demo_pkg").mkdir(parents=True)
    (d / "ib_demo_pkg" / "__init__.py").write_text("VALUE = 42\n", encoding="utf-8")
    (d / "inkbeat_env.json").write_text(json.dumps({"specs": []}), encoding="utf-8")
    out = sidecar.run_cli("demo", "import sys, ib_demo_pkg; print('OK', ib_demo_pkg.VALUE, sys.argv[1:])", ["a", "b"], env={"PYTHONPATH": ""})
    assert any(line.startswith("OK 42 ['a', 'b']") for line in out)
