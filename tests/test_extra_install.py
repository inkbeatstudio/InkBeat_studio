import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _setup(monkeypatch, visible, outs):
    from app.engine import extra_models as X

    calls = []
    monkeypatch.setitem(X.CATALOG, "tst", {"title": "t", "about": "", "pip": ["pkg==1", "dep"], "module": "pkg_mod", "file": None, "size": 0})

    def pip(specs, progress=None, lo=0.02, hi=0.3, expect=120.0, extra=None):
        calls.append((list(specs), list(extra or [])))
        if progress:
            progress(hi)
        return outs[len(calls) - 1]

    seq = iter(visible)
    monkeypatch.setattr(X, "_pip", pip)
    monkeypatch.setattr(X, "_make_visible", lambda it: next(seq))
    return X, calls


def test_reinstalls_main_package_when_not_visible(monkeypatch):
    X, calls = _setup(monkeypatch, [False, True], ["ok", "ok"])
    seen = []
    X._install_pip("tst", seen.append, 0.95)
    assert calls == [(["pkg==1", "dep"], []), (["pkg==1"], ["--force-reinstall", "--no-deps"])]
    assert seen and seen[-1] == 0.95


def test_explains_write_protected_folder(monkeypatch):
    X, _ = _setup(monkeypatch, [False, False], ["Defaulting to user installation because normal site-packages is not writeable", "ok"])
    with pytest.raises(RuntimeError, match="захищена від запису"):
        X._install_pip("tst", None, 0.95)


def test_running_module_is_not_probed(monkeypatch):
    from app.engine import extra_models as X

    monkeypatch.setitem(X.STATE, "piano", {"running": True, "progress": 0.1, "stage": "Встановлюю пакет"})
    assert X.path("piano") is None
    X._STATUS.update(t=0.0, data=None)
    st = X.status()["models"]["piano"]
    assert st["stage"] == "Встановлюю пакет" and st["running"]


def test_status_is_cached_and_does_not_import_modules(monkeypatch):
    from app.engine import extra_models as X

    calls = []
    real = X._status
    monkeypatch.setattr(X, "_status", lambda: calls.append(1) or real())
    X._STATUS.update(t=0.0, data=None)
    X.status()
    X.status()
    assert len(calls) == 1
    monkeypatch.setitem(X.CATALOG, "imp", {"title": "t", "about": "", "pip": ["x"], "module": "json", "import_check": True, "file": None, "size": 0})
    monkeypatch.setattr(X.importlib, "import_module", lambda *a: (_ for _ in ()).throw(AssertionError("imported")))
    X._STATUS.update(t=0.0, data=None)
    assert X.status()["models"]["imp"]["ready"] is True


def test_activity_pill_names_what_is_happening():
    src = (ROOT / "app" / "ui" / "loading.js").read_text(encoding="utf-8")
    assert "function ldWhat" in src and "Перевіряю модулі…" in src and "Складаю аранжування…" in src
