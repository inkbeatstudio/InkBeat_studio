import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.arranger import engine as E
from app.engine.arranger import parts as PT


def _fx(profile, seed):
    sp = E.generate({"profile": profile, "seed": seed, "seconds": 150, "sound": "light"})
    t = next((t for t in sp["tracks"] if t["role"] == "fx"), None)
    return sp, t


def test_impact_lands_on_chorus_downbeat():
    hits = 0
    for seed in range(6):
        sp, t = _fx("trap", seed)
        assert t and PT.fx_kind(t["instrument_ref"]) == "impact"
        starts = {s["start_tick"]: s["kind"] for s in sp["sections"]}
        for n in t["notes"]:
            assert starts.get(n["start_tick"]) in ("chorus", "drop")
            hits += 1
    assert hits >= 6


def test_riser_ends_where_chorus_starts():
    sp, t = _fx("ua_pop", 0)
    assert PT.fx_kind(t["instrument_ref"]) == "riser"
    ends = {s["end_tick"] for s in sp["sections"]}
    assert all(n["start_tick"] + n["duration_tick"] + 10 in ends for n in t["notes"])


def test_calm_genres_get_a_short_swell_before_chorus():
    found = 0
    for seed in range(4):
        sp, t = _fx("lofi", seed)
        if not t:
            continue
        assert PT.fx_kind(t["instrument_ref"]) == "swell"
        nxt = {s["end_tick"]: sp["sections"][i + 1]["kind"] for i, s in enumerate(sp["sections"][:-1])}
        for n in t["notes"]:
            assert nxt.get(n["start_tick"] + n["duration_tick"] + 10) == "chorus"
            found += 1
    assert found


def test_fx_kind_names():
    assert PT.fx_kind({"preset": "Удар (імпакт)"}) == "impact"
    assert PT.fx_kind({"preset": "Вітер"}) == "swell"
    assert PT.fx_kind({"preset": "Райзер (шум)"}) == "riser"


def test_full_sound_gets_transitions_that_land_on_time():
    from app.engine.arranger import candy as CY

    seen = set()
    for g in ("trap", "ua_pophouse", "lofi", "rock", "dnb"):
        for seed in range(4):
            sp = E.generate({"profile": g, "seed": seed, "seconds": 120})
            t = next(t for t in sp["tracks"] if t["role"] == "fx")
            assert CY.is_kit(t["instrument_ref"])
            starts = {s["start_tick"]: s["kind"] for s in sp["sections"]}
            ends = {s["end_tick"] for s in sp["sections"]}
            for n in t["notes"]:
                seen.add(n["pitch"])
                if n["pitch"] in CY.SECONDS:
                    assert n["start_tick"] + n["duration_tick"] + 6 in ends
                    real = n["duration_tick"] / sp["ppq"] * 60 / sp["bpm"]
                    assert abs(real - CY.SECONDS[n["pitch"]]) < 0.05
                elif n["pitch"] in (CY.IMPACT, CY.SUBDROP):
                    assert starts[n["start_tick"]] in CY.BIG
    assert {CY.REVCYM, CY.IMPACT, CY.DOWN, CY.VINYL} <= seen and seen & {CY.RISER4, CY.RISER2, CY.SWEEP}


def test_new_sound_packs_are_bundled_and_loops_are_seamless():
    import numpy as np
    import soundfile as sf

    from app.engine import content as CT

    for pid, sub in (("obx", "obx"), ("fxkit", "fxkit")):
        for inst in CT._pack(pid)["instruments"]:
            for z in inst["zones"]:
                y, sr = sf.read(str(CT.BUNDLED / sub / z["path"]), always_2d=True)
                assert 0.8 < np.abs(y).max() <= 0.95
                if z["loop"]:
                    a, b = z["loop"]
                    assert 0 <= a < b <= len(y)
                    if pid == "obx":
                        jump = np.abs(y[b - 1] - y[a]).max()
                        usual = np.percentile(np.abs(np.diff(y[a:b], axis=0)).max(1), 99.5)
                        assert jump <= 3 * usual + 0.02, (inst["id"], z["path"])
