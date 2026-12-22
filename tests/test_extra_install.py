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
    st = X.status()["models"]["piano"]
    assert st["stage"] == "Встановлюю пакет" and st["running"]
