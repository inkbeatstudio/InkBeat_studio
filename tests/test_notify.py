import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "app" / "ui"


def test_notify_loads_right_after_app_and_overrides_toast():
    idx = (UI / "index.html").read_text(encoding="utf-8")
    assert '<script src="/ui/app.js"></script>\n<script src="/ui/notify.js"></script>' in idx
    js = (UI / "notify.js").read_text(encoding="utf-8")
    assert re.search(r"^toast = function\(msg, err = false, action = null, opts = \{\}\)", js, re.M)
    assert "//" not in js.replace("://", "") and "/*" not in js
    assert "toast-x" in js and 'aria-label' in js
    assert 'if (opts.sticky) return it;' in js


def test_existing_toast_calls_stay_compatible():
    calls = 0
    for f in UI.glob("*.js"):
        if f.name.startswith("i18n") or f.name == "notify.js":
            continue
        text = f.read_text(encoding="utf-8")
        calls += len(re.findall(r"\btoast\(", text))
        assert not re.search(r"\btoast\([^;\n]*,\s*\{\s*sev", text), f.name
    assert calls > 500


def test_save_failure_is_kept_as_critical_notification():
    js = (UI / "recovery.js").read_text(encoding="utf-8")
    assert 'key: "save-fail", sticky: true' in js and 'ntfResolve("save-fail")' in js


def test_i18n_covers_notify_strings():
    js = (UI / "notify.js").read_text(encoding="utf-8")
    en = (UI / "i18n_en.js").read_text(encoding="utf-8")
    texts = set(re.findall(r'tr\("([^"]+)"\)', js))
    texts |= set(re.findall(r'(?:info|success|warning|error): "([^"]+)"', js))
    missing = [t for t in texts if f'"{t}":' not in en]
    assert missing == []
