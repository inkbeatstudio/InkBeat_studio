import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine import mixrefs as MR
from app.engine import project as P


def _song(tmp_path, pid, side):
    d = tmp_path / pid / "stems"
    d.mkdir(parents=True)
    rng = np.random.default_rng(1)
    n = 32000 * 25
    m = rng.standard_normal(n) * 0.1
    s = rng.standard_normal(n) * 0.1 * side
    sf.write(str(d / "other.wav"), np.stack([m + s, m - s], 1), 32000)
    return pid


def test_width_follows_side_energy(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "workspace", lambda: tmp_path)
    monkeypatch.setattr(MR, "_arch", lambda pid: "pop")
    monkeypatch.setattr(P, "load_project", lambda pid: {"title": pid})
    a = MR.song(_song(tmp_path, "narrow", 0.1))
    b = MR.song(_song(tmp_path, "wide", 0.7))
    assert a["width"] < -15 and -5 < b["width"] < 0
    assert len(a["curve"]) == 28 and abs(np.mean(a["curve"][6:26])) < 0.05
    assert (tmp_path / "wide" / "cache" / "mixref.json").exists()
    assert MR.cached("wide")["width"] == b["width"]
    t = MR.targets("pop", [a, b])
    assert t["n"] == 2 and t["same"] == 2 and len(t["curve"]) == 28
    assert MR.targets("rock", [a])["same"] == 0


def test_short_or_empty_projects_are_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "workspace", lambda: tmp_path)
    (tmp_path / "empty").mkdir()
    assert MR.song("empty") is None
    assert MR.targets("pop", []) is None


def test_doctor_checks_are_wired():
    js = (ROOT / "app" / "ui" / "doctor.js").read_text(encoding="utf-8")
    for name in ("docWide(", "docSpace(", "docPhone(", "/api/doctor/refs"):
        assert name in js
