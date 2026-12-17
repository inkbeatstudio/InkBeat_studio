import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class R:
    def __init__(self, code, out, err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def _fresh(M, monkeypatch, stamp="s1"):
    monkeypatch.setattr(M, "_stamp", lambda: stamp)
    M.CHECK.update(stamp=None, ok=False, out="", info={}, busy=False)
    M.STATE["running"] = False


def test_engine_probe_runs_outside_and_caches(monkeypatch):
    from app.engine import modules as M

    _fresh(M, monkeypatch)
    calls = []

    def run(args, **kw):
        calls.append(args)
        return R(0, 'IBOK{"v": "2.6.0+cpu", "cuda": false, "gpu_ok": false, "name": "", "mps": false}\n')

    monkeypatch.setattr(M.subprocess, "run", run)
    assert M.engine_check() and M.engine_check()
    assert len(calls) == 1 and calls[0][0] == sys.executable and "import json, torch, torchaudio" in calls[0][2]
    assert M.engine_info()["v"] == "2.6.0+cpu" and not M.engine_bad()


def test_broken_engine_reported_and_never_ready_while_installing(monkeypatch):
    from app.engine import modules as M

    _fresh(M, monkeypatch)
    monkeypatch.setattr(M.subprocess, "run", lambda *a, **k: R(1, "", "Traceback\nImportError: DLL load failed while importing _C: The specified module could not be found.\n"))
    assert not M.engine_check()
    assert M.engine_bad()
    assert "DLL load failed" in M.reason()
    M.CHECK.update(stamp=None)
    M.STATE["running"] = True
    try:
        assert not M.engine_check()
        assert M.CHECK["stamp"] is None
    finally:
        M.STATE["running"] = False


def test_ensure_engine_waits_for_install_and_honours_cancel(monkeypatch):
    from app.engine import modules as M

    _fresh(M, monkeypatch)
    M.STATE["running"] = True
    said, n = [], {"k": 0}

    class Stop(Exception):
        pass

    def prog(_):
        n["k"] += 1
        if n["k"] > 1:
            raise Stop()

    monkeypatch.setattr(M.time, "sleep", lambda s: None)
    try:
        try:
            M.ensure_engine(prog, said.append)
        except Stop:
            pass
        else:
            raise AssertionError("cancel ignored")
    finally:
        M.STATE["running"] = False
    assert said and "встановлюється" in said[0]


def test_status_never_imports_torch_in_process(monkeypatch):
    from app.engine import extra_models as X, modules as M

    _fresh(M, monkeypatch, None)
    before = set(sys.modules)
    X.status()
    M.status()
    assert "torch" not in set(sys.modules) - before


def test_auto_installs_instrument_sounds_first(monkeypatch):
    from app.engine import extra_models as X

    order = []
    monkeypatch.setattr(X, "_auto_sounds", lambda: order.append("sounds"))
    monkeypatch.setattr(X, "has_engine", lambda wait=True: order.append("engine") or True)
    monkeypatch.setattr(X, "auto_list", lambda: [])
    X._auto_run(True)
    assert order[:2] == ["sounds", "engine"]
