import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _ref():
    pat = [[0, 36, 110], [4, 36, 110], [8, 36, 110], [12, 36, 110], [4, 38, 105], [12, 38, 105], [2, 42, 70], [6, 42, 70], [10, 42, 70], [14, 42, 70]]
    chords = []
    t = 0.0
    for i in range(24):
        root, kind = [(9, "m"), (5, ""), (0, ""), (7, "")][i % 4]
        chords.append([t, t + 4.0, root, kind])
        t += 4.0
    return {"pid": "x", "title": "Зразок", "bpm": 124.0, "bpb": 4, "key": {"tonic": 9, "mode": "minor"},
            "sections": [{"kind": "intro", "bars": 4, "energy": 0.4, "roles": ["chords", "pad"]},
                         {"kind": "verse", "bars": 8, "energy": 0.6, "roles": ["bass", "chords", "drums", "lead"]},
                         {"kind": "chorus", "bars": 8, "energy": 1.0, "roles": ["bass", "chords", "drums", "lead", "pad"]},
                         {"kind": "outro", "bars": 4, "energy": 0.4, "roles": ["chords", "pad"]}],
            "roles": ["bass", "chords", "drums", "lead", "pad"], "kinds": {"drums": 1, "bass": 1, "piano": 1, "vocals": 1, "pad": 1},
            "drums": [None, pat, pat, None], "chords": chords, "seconds": 46.0}


def test_reference_plan_is_followed():
    from app.engine.arranger import engine as E, reference as REF

    ref = _ref()
    assert REF.guess_genres(ref)[0] in ("house", "ua_pophouse", "ua_slap", "techhouse", "deephouse", "afrohouse", "ethno", "melodic_techno", "techno", "edm")
    req = REF.request(ref, "dance_pop", seed=11)
    spec = E.generate(req)
    assert spec["bpm"] == 124.0 and spec["key"]["tonic"] == 9 and spec["key"]["mode"] == "minor"
    assert [(s["kind"], s["bars"]) for s in spec["sections"]] == [("intro", 4), ("verse", 8), ("chorus", 8), ("outro", 4)]
    bar = 4 * spec["ppq"]
    labels = [(c["start_tick"] // bar, c["root"]) for c in spec["chords"]]
    assert labels[:4] == [(0, 9), (1, 5), (2, 0), (3, 7)]
    roles = {t["role"]: t for t in spec["tracks"]}
    intro = spec["sections"][0]
    for r in ("bass", "lead"):
        if r in roles:
            assert not [n for n in roles[r]["notes"] if intro["start_tick"] <= n["start_tick"] < intro["end_tick"]]
    dr = roles["drums"]
    v = spec["sections"][1]
    first = sorted((n["start_tick"] - v["start_tick"], n["pitch"]) for n in dr["notes"] if v["start_tick"] <= n["start_tick"] < v["start_tick"] + bar and n["pitch"] in (36, 38, 42))
    s16 = spec["ppq"] // 4
    assert (0, 36) in first and (4 * s16, 38) in first and (2 * s16, 42) in first
    assert not spec["warnings"] or all("помил" not in str(w).lower() for w in spec["warnings"])
    assert E.generate(req)["tracks"] == spec["tracks"]


def test_reference_options_can_be_turned_off():
    from app.engine.arranger import engine as E, reference as REF

    ref = _ref()
    req = REF.request(ref, "dance_pop", seed=12, keep_chords=False, keep_drums=False, keep_tempo=False, melody=False)
    spec = E.generate(req)
    assert "lead" not in {t["role"] for t in spec["tracks"]}
    assert "bpm" not in req and req["reference"]["drums"] is None and req["reference"]["chords"] is None


def test_plain_generation_unchanged_by_reference_code():
    from app.engine.arranger import engine as E

    a = E.generate({"preset": "Трап", "seconds": 40, "seed": 5})
    assert "reference" not in a


def test_cymbal_split_separates_hats_from_crash():
    from app.engine import drumnet

    sr = 44100
    rng = np.random.default_rng(1)
    n = sr * 4
    hat = np.zeros(n, np.float32)
    crash = np.zeros(n, np.float32)
    from scipy.signal import butter, lfilter

    b, a = butter(4, 7000 / (sr / 2), "high")
    for k in range(14):
        t = int((0.25 + k * 0.25) * sr)
        ln = int(0.05 * sr)
        hat[t:t + ln] += (lfilter(b, a, rng.standard_normal(ln)) * np.exp(-np.arange(ln) / (0.012 * sr))).astype(np.float32) * 0.6
    ln = int(3.5 * sr)
    crash[: ln] += (lfilter(*butter(2, 3000 / (sr / 2), "high"), rng.standard_normal(ln)) * np.exp(-np.arange(ln) / (1.2 * sr))).astype(np.float32) * 0.25
    mix = np.stack([hat + crash, hat + crash])
    h, c, ev = drumnet.split_cymbals(mix, sr)
    assert np.allclose(h + c, mix, atol=1e-4)
    e_hat_in_h = float(np.sum(h.mean(0) * hat)) / float(np.sum(hat * hat))
    e_crash_in_c = float(np.sum(c.mean(0) * crash)) / float(np.sum(crash * crash))
    assert e_hat_in_h > 0.6 and e_crash_in_c > 0.85


def test_bench_matching():
    sys.path.insert(0, str(ROOT / "tools"))
    import analysis_bench as AB

    ref = [(0.0, 60), (0.5, 62), (1.0, 64)]
    est = [(0.02, 60), (0.5, 61), (1.04, 64), (2.0, 65)]
    h, nr, ne = AB.match(ref, est)
    assert (h, nr, ne) == (2, 3, 4)
    assert AB.match(ref, est, pitch=False)[0] == 3
    assert AB.prf(2, 3, 4)["f"] == round(2 * 0.5 * (2 / 3) / (0.5 + 2 / 3), 4)


def test_half_tempo_reference_is_doubled_for_genre():
    from app.engine.arranger import engine as E, reference as REF

    ref = _ref()
    ref["bpm"] = 62.0
    req = REF.request(ref, "rock", seed=3)
    assert req["bpm"] == 124.0 and [s["bars"] for s in req["sections_exact"]] == [8, 16, 16, 8]
    assert req["reference"]["pat_bars"] == 2 and max(st for st, _, _ in req["reference"]["drums"][1]) == 28
    spec = E.generate(req)
    bar = 4 * spec["ppq"]
    assert spec["chords"][1]["start_tick"] == 2 * bar and spec["bpm"] == 124.0


def test_part_extras_finds_toms_and_crash():
    from app.engine import drumnet as D

    sr = 44100
    n = sr * 4
    t = np.arange(int(0.4 * sr)) / sr
    rng = np.random.default_rng(3)
    parts = {k: np.zeros(n, np.float32) for k in D.PARTS}
    for at, f0 in ((0.5, 110.0), (1.0, 160.0), (1.5, 230.0), (2.0, 110.0)):
        i = int(at * sr)
        parts["toms"][i:i + len(t)] += (np.sin(2 * np.pi * f0 * t) * np.exp(-t / 0.12)).astype(np.float32) * 0.8
    for at in (0.0, 1.0, 2.0, 3.0):
        i = int(at * sr)
        parts["kick"][i:i + len(t)] += (np.sin(2 * np.pi * 55 * t) * np.exp(-t / 0.08)).astype(np.float32)
    ln = int(1.4 * sr)
    i = int(2.5 * sr)
    from scipy.signal import butter, lfilter

    parts["cymbals"][i:i + ln] += (lfilter(*butter(2, 3000 / (sr / 2), "high"), rng.standard_normal(ln)) * np.exp(-np.arange(ln) / (0.7 * sr))).astype(np.float32) * 0.5
    base = [{"t": 0.0, "note": 36, "vel": 100}, {"t": 1.0, "note": 36, "vel": 100}, {"t": 2.0, "note": 36, "vel": 100}, {"t": 3.0, "note": 36, "vel": 100}]
    ev = D.part_extras(parts, sr, base, 0.5)
    toms = [e for e in ev if e["note"] in (45, 47, 50)]
    assert len(toms) >= 2 and all(abs(e["t"] - round(e["t"] * 2) / 2) < 0.03 for e in toms)
    assert any(e["note"] == 49 and abs(e["t"] - 2.5) < 0.05 for e in ev)
    assert sum(e["note"] == 36 for e in ev) == 4
