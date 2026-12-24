import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.arranger import engine as E
from app.engine.arranger import parts as PT


def _fx(profile, seed):
    sp = E.generate({"profile": profile, "seed": seed, "seconds": 150})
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
