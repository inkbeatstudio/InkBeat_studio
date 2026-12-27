import json
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def test_learned_beats_keep_the_character_of_the_genre():
    from app.engine.arranger import grooves as GR

    fam = GR._loops()
    assert {"trap", "house", "techno", "synthwave"} <= set(fam) and all(len(fam[g]) >= 40 for g in ("trap", "house", "techno", "synthwave"))
    on = lambda p, *ls: {h[0] for ln in ls for h in p["lanes"].get(ln, [])}
    for p in fam["trap"]:
        assert 0 in on(p, "k") and {8, 24} <= on(p, "s", "c") and not on(p, "s", "c") & {4, 12, 20, 28}
    for g in ("house", "techno"):
        for p in fam[g]:
            assert {0, 4, 8, 12, 16, 20, 24, 28} <= on(p, "k") and len(on(p, "k")) <= 10
    back = {4, 12, 20, 28}
    for g in ("breaks", "garage", "phonk", "boombap", "lofi", "pop"):
        assert len(fam[g]) >= 40 and all(back <= on(p, "s", "c") and 0 in on(p, "k") for p in fam[g]), g
    for p in fam["halftime"]:
        assert {8, 24} <= on(p, "s") and not on(p, "s") & {0, 16}
    for p in fam["dembow"]:
        assert len({x % 16 for x in on(p, "s")} & {3, 6, 11, 14}) >= 3 and not on(p, "s") & back


def test_808_follows_the_learned_kick():
    from app.engine import arranger as AR

    seen = set()
    for seed in range(1, 13):
        sp = AR.generate({"preset": "trap", "seconds": 90, "seed": seed, "meter": [4, 4]})
        by = {t["role"]: t["notes"] for t in sp["tracks"]}
        sec = next(s for s in sp["sections"] if s["kind"] == "chorus")
        a, b = sec["start_tick"], sec["start_tick"] + 8 * sp["ppq"]
        kick = sorted(n["start_tick"] for n in by["drums"] if n["pitch"] == 36 and a <= n["start_tick"] < b)
        bass = [n["start_tick"] for n in by["bass"] if a <= n["start_tick"] < b]
        assert sum(any(abs(k - x) < 120 for x in bass) for k in kick) >= 0.9 * len(kick)
        seen.add(tuple(round((k - a) / 240) for k in kick))
    assert len(seen) >= 8


def test_edm_patterns_are_two_bars_and_near_the_style():
    from app.engine.arranger import edmmodel as EM

    for part, table in (("c", EM.CHORDS), ("b", EM.BASS)):
        for style, canon in table.items():
            pool = EM.ranked(part, canon)
            assert len(pool) >= 4, (part, style)
            for _, _, pat in pool:
                assert all(0 <= x[0] < 32 for x in pat)
                for half in (0, 1):
                    assert all(x[0] + x[1] <= 16 for x in EM.bar_of(pat, half))


def test_analog_bass_is_bundled_and_in_tune(tmp_path, monkeypatch):
    from app.engine import content as CT

    monkeypatch.setattr(CT, "library_root", lambda: tmp_path)
    monkeypatch.setattr(CT, "_fetch", lambda *a, **k: pytest.fail("потрібен інтернет"))
    CT.install("se1")
    for inst in CT._pack("se1")["instruments"]:
        zones = CT.pack_zones("se1", inst["id"])["zones"]
        assert len(zones) == 13 and zones[0]["lo"] == 0 and zones[-1]["hi"] == 127
        for z in zones[4:9]:
            y, sr = sf.read(str(CT.file_path(z["file"])))
            y = y if y.ndim == 1 else y.mean(1)
            x = y[int(0.04 * sr):int(0.26 * sr)]
            want = 440 * 2 ** ((z["root"] - 69) / 12)
            t = np.arange(len(x)) / sr
            power = lambda f: abs(np.sum(x * np.hanning(len(x)) * np.exp(-2j * np.pi * f * t)))
            best = max((sum(power(want * h * 2 ** (c / 1200)) for h in (1, 2, 3)), c) for c in range(-100, 101, 10))[1]
            assert abs(best) <= 40, (inst["id"], z["root"], best)


def test_loop_reader_hears_known_rhythm(tmp_path):
    import loop_beats as LB
    from app.engine import samplegen as G

    rng = np.random.default_rng(2)
    bpm, sr = 140.0, 44100
    step = 60 / bpm / 4
    y = np.zeros(int(64 * step * sr) + sr)
    want = {"k": {0, 10, 20, 26, 32, 42, 52, 58}, "s": {8, 24, 40, 56}, "h": set(range(0, 64, 2))}
    shots = {"k": 0.9 * G.kick(rng), "s": 0.6 * G.snare(rng), "h": 0.25 * G.hat(rng)}
    for ln, on in want.items():
        for i in on:
            a = int(i * step * sr)
            y[a:a + len(shots[ln])] += shots[ln][: len(y) - a]
    f = tmp_path / "140bpm_x.wav"
    sf.write(f, y[: int(64 * step * sr)] / 1.6, sr)
    got = LB.transcribe(f, LB.bpm_of(f), {36, 38, 42})["lanes"]
    assert {i for i, _ in got["k"]} == want["k"]
    assert want["s"] <= {i for i, _ in got["s"]} and want["h"] <= {i for i, _ in got["h"]}
