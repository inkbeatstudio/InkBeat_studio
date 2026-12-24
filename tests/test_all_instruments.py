import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine import separation as S

pytest.importorskip("librosa")

SR = 22050


def _tone(f, n=SR * 3, amp=0.2):
    t = np.arange(n) / SR
    y = amp * np.sin(2 * np.pi * f * t)
    return np.stack([y, y]).astype(np.float32)


def test_split_with_rest_keeps_the_sum():
    a, b, c = _tone(220), _tone(1760), _tone(5000, amp=0.1)
    target = a + b + c
    out = S.split_with_rest(target, {"low": a, "high": b}, sr=SR, chunk_s=1.0)
    assert set(out) == {"low", "high", "other"}
    total = sum(out.values())
    assert np.abs(total - target).max() < 1e-3
    e = lambda x: float(np.mean(x ** 2))
    assert e(out["other"] - c) < 0.2 * e(c)


def test_refine_all_adds_parts_and_backing(monkeypatch):
    from app.engine import bandnet, extra_models

    n = SR * 3
    strings, flute, lead, back = _tone(330), _tone(2000), _tone(440), _tone(660)
    res = {"vocals": lead + back, "drums": _tone(60), "bass": _tone(80), "guitar": np.zeros((2, n), np.float32), "piano": np.zeros((2, n), np.float32), "other": strings + flute}
    fake = {"lead-vocal": lead, "back-vocal": back, "strings": strings, "woodwind": flute}
    monkeypatch.setattr(extra_models, "path", lambda k: Path("x.ckpt") if k == "allinst" else None)
    monkeypatch.setattr(S, "device_name", lambda: "cpu")
    monkeypatch.setattr(bandnet, "load", lambda p, dev, keep=None: keep)
    monkeypatch.setattr(bandnet, "release", lambda: None)

    def run(keep, audio, sr, dev, overlap=1.25, progress=None):
        return np.stack([fake.get(S.ALL_NAMES[i], np.zeros_like(audio)) for i in keep])

    monkeypatch.setattr(bandnet, "run", run)
    out = S.refine_all(res, SR)
    assert {"backing", "strings", "woodwinds"} <= set(out)
    assert "brass" not in out and "synth" not in out
    before, after = sum(res.values()), sum(out.values())
    assert np.abs(before - after).max() < 2e-3


def test_all_mode_falls_back_without_module(monkeypatch):
    from app.engine import extra_models

    monkeypatch.setattr(extra_models, "path", lambda k: None)
    seen = []
    monkeypatch.setattr(S, "separate", S.separate)
    orig = S.separate

    def fake_sep(audio, sr, key="6", progress=None, log=None):
        if key == "all":
            return orig(audio, sr, key, progress, log)
        seen.append(key)
        return {"vocals": audio}, sr

    monkeypatch.setattr(S, "separate", fake_sep)
    S.separate(np.zeros((2, 100), np.float32), SR, "all", None, seen.append)
    assert "best" in seen


def test_head_names_match_the_model():
    assert len(S.ALL_NAMES) == 53 and len(set(S.ALL_NAMES)) == 53
    assert all(h in S.ALL_NAMES for h in S.ALL_HEADS)
    assert S.ALL_NAMES == sorted(S.ALL_NAMES)
    assert "organ" in S.STEM_INFO


def test_bandnet_keeps_only_chosen_heads():
    from app.engine import bandnet

    sd = {"layers.0.x": 1, "mask_estimators.0.a": 0, "mask_estimators.5.a": 5, "mask_estimators.9.b": 9}
    out = bandnet._subset(sd, [9, 5])
    assert out == {"layers.0.x": 1, "mask_estimators.0.b": 9, "mask_estimators.1.a": 5}


def test_sustained_pad_fragments_are_merged_but_chord_changes_kept():
    from app.engine.cleanup import Note, merge_sustained

    ns = [Note(0.0, 0.3, 60, 0.5), Note(0.0, 2.0, 64, 0.5), Note(0.0, 2.0, 67, 0.5),
          Note(0.32, 0.9, 60, 0.4), Note(0.95, 2.0, 60, 0.4),
          Note(2.0, 4.0, 60, 0.5), Note(2.0, 4.0, 65, 0.5), Note(2.0, 4.0, 69, 0.5)]
    out = merge_sustained(ns, None)
    c = sorted((round(n.start, 2), round(n.end, 2)) for n in out if n.pitch == 60)
    assert c == [(0.0, 2.0), (2.0, 4.0)]
    assert len(out) == 6
