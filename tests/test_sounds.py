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


def test_genre_pack_has_takes_for_main_hits(bank):
    GB, SB, root = bank
    items = GB.build("trap")
    ids = {i["id"]: i for i in items}
    takes = GB.takes("trap")
    assert {ids[b]["role"] for b in takes} == set(GB.TAKES)
    for base, lst in takes.items():
        assert len(lst) == GB.TAKES[ids[base]["role"]] - 1
        assert not any(t in ids for t in lst)
        y0, _ = sf.read(str(root / base.split(":", 1)[1]))
        for t in lst:
            y, sr = sf.read(str(root / t.split(":", 1)[1]))
            assert sr == 44100 and np.isfinite(y).all()
            r0, r1 = np.sqrt(np.mean(y0 ** 2)), np.sqrt(np.mean(y ** 2))
            assert abs(20 * np.log10(r1 / r0)) < 3
    hat = next(b for b in takes if ids[b]["role"] == "hat")
    a, _ = sf.read(str(root / hat.split(":", 1)[1]))
    b, _ = sf.read(str(root / takes[hat][0].split(":", 1)[1]))
    n = min(len(a), len(b))
    assert abs(np.corrcoef(a[:n, 0], b[:n, 0])[0, 1]) < 0.9
    st = {s["id"]: s for s in GB.status()}["trap"]
    assert st["takes"] == takes


def test_takes_added_to_existing_pack_without_rebuild(bank, monkeypatch):
    GB, SB, root = bank
    real = GB._take_jobs
    monkeypatch.setattr(GB, "_take_jobs", lambda *a: [])
    items = GB.build("lofi")
    monkeypatch.setattr(GB, "_take_jobs", real)
    before = {p.name: p.read_bytes() for p in (root / "genre_lofi").glob("*.flac")}
    import json

    ip = root / "genre_lofi" / "index.json"
    d = json.loads(ip.read_text(encoding="utf-8"))
    d.pop("takes", None)
    ip.write_text(json.dumps(d), encoding="utf-8")
    assert GB.takes("lofi") == {}
    assert GB.add_takes("lofi") == sum(n - 1 for n in GB.TAKES.values())
    assert GB.add_takes("lofi") == 0
    after = {p.name: p.read_bytes() for p in (root / "genre_lofi").glob("*.flac")}
    assert all(after[k] == v for k, v in before.items())
    assert [i["id"] for i in GB.all_items() if i["genre"] == "lofi"] == [i["id"] for i in items]
