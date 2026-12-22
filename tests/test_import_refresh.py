import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_refresh_imports_survives_concurrent_cache_changes(monkeypatch):
    import importlib

    from app.engine import modules as MD

    calls = []
    real = importlib.invalidate_caches

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise KeyError("D:\\InkBeat\\run.py")
        real()

    monkeypatch.setattr(importlib, "invalidate_caches", flaky)
    MD.refresh_imports()
    assert len(calls) == 2
    monkeypatch.setattr(importlib, "invalidate_caches", real)
    errs = []

    def work():
        for _ in range(200):
            sys.path_importer_cache[str(ROOT / "run.py")] = None
            try:
                MD.refresh_imports()
            except Exception as e:
                errs.append(e)

    ts = [threading.Thread(target=work) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errs


def test_status_uses_safe_refresh():
    src = (ROOT / "app" / "engine" / "modules.py").read_text(encoding="utf-8")
    assert src.count("importlib.invalidate_caches()") == 1
    assert "importlib.invalidate_caches()" not in (ROOT / "app" / "engine" / "extra_models.py").read_text(encoding="utf-8")
