import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import check_clean as CC
import i18n_add as IA


def test_name_hashes_catch_words_without_naming_them():
    w = "".join(chr(c) for c in (99, 108, 97, 117, 100, 101))
    assert hashlib.sha256(w.encode()).hexdigest()[:16] in CC.NAME_HASHES
    assert hashlib.sha256(b"opus").hexdigest()[:16] not in CC.NAME_HASHES
    assert CC.PY_COMMENT.match("  # x") and not CC.PY_COMMENT.match("#!/usr/bin/env python3")
    assert CC.JS_COMMENT.match("  // x") and not CC.JS_COMMENT.match('  const u = "http://x";')


def test_i18n_add_keeps_existing(tmp_path, monkeypatch):
    f = tmp_path / "i18n_en.js"
    f.write_text('const I18N_EN = {"А":"A"};\n', encoding="utf-8")
    monkeypatch.setattr(IA, "F", f)
    assert IA.add({"А": "X", "Б": "B"}) == 1
    s = f.read_text(encoding="utf-8")
    assert json.loads(s[s.index("{"):s.rindex("}") + 1]) == {"А": "A", "Б": "B"}
    assert s.endswith(";\n")


@pytest.mark.skipif(not shutil.which("node"), reason="node unavailable")
def test_i18n_missing_runs():
    r = subprocess.run(["node", str(ROOT / "tools" / "i18n_missing.js"), "finish.js", "--json"], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0
    assert isinstance(json.loads(r.stdout or "{}"), dict)
