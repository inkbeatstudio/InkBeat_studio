import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

sf = pytest.importorskip("soundfile")


@pytest.fixture()
def bank(tmp_path, monkeypatch):
    from app.engine import genrebank as GB
    from app.engine import soundbank as SB

    monkeypatch.setattr(SB, "root", lambda: tmp_path)
    return GB, SB, tmp_path


def test_sound_engine_renders_clean_audio():
    from app.engine import sounddesign as S

    rng = np.random.default_rng(1)
    for y in (S.finish(S.kick(rng)), S.finish(S.snare(rng)), S.finish(S.hat(rng))):
        assert y.size > 1000 and np.isfinite(y).all()
        assert 0.3 < np.abs(y).max() <= 1.0
        assert abs(float(np.mean(y))) < 0.02


def test_genre_pack_has_samples_loops_and_midi(bank):
    GB, SB, root = bank
    items = GB.build("lofi")
    assert len(items) >= 50
    roles = {i["role"] for i in items}
    assert {"kick", "snare", "hat", "808", "drums", "bass", "chords", "melody", "full"} <= roles
    for it in items:
        p = root / it["id"].split(":", 1)[1]
        assert p.exists(), it["id"]
    loop = next(i for i in items if i["role"] == "chords")
    y, sr = sf.read(str(root / loop["id"].split(":", 1)[1]))
    assert sr == 44100 and np.abs(y).max() > 0.2
    assert abs(len(y) / sr - loop["bars"] * 4 * 60 / loop["bpm"]) < 0.6
    assert loop.get("midi") and (root / loop["midi"].split(":", 1)[1]).read_bytes()[:4] == b"MThd"
    listed = [i for i in GB.all_items() if i["genre"] == "lofi"]
    assert listed and all("notes" not in i for i in listed)
    assert any(i.get("has_notes") for i in listed)
    n = GB.notes(loop["id"])
    assert n and n["notes"] and n["key"] == loop["key"]
    st = {s["id"]: s for s in GB.status()}["lofi"]
    assert st["built"]
