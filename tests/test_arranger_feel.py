import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.arranger import engine as E


def _tracks(profile, seed=3, seconds=120):
    sp = E.generate({"profile": profile, "seed": seed, "seconds": seconds})
    return sp, {t["role"]: t for t in sp["tracks"]}


def test_laid_back_chords_in_soul_genres():
    for g in ("rnb", "lofi"):
        _, T = _tracks(g)
        offs = [n["start_tick"] % 240 for n in T["chords"]["notes"]]
        late = sum(1 for o in offs if 4 <= o <= 40)
        assert late / len(offs) > 0.6


def test_straight_genres_stay_on_grid():
    _, T = _tracks("pop")
    offs = [min(n["start_tick"] % 240, 240 - n["start_tick"] % 240) for n in T["chords"]["notes"]]
    assert sum(1 for o in offs if o <= 12) / len(offs) > 0.9


def test_bass_locks_to_kick():
    _, T = _tracks("pop", seed=5)
    kicks = {n["start_tick"] for n in T["drums"]["notes"] if n["pitch"] in (35, 36)}
    near = 0
    for n in T["bass"]["notes"]:
        d = min((abs(k - n["start_tick"]) for k in kicks), default=999)
        if d <= 120:
            near += 1
            assert d == 0
    assert near


def test_pad_opens_through_long_breakdown():
    sp, T = _tracks("house", seed=1, seconds=150)
    bd = next(s for s in sp["sections"] if s["kind"] == "breakdown")
    a = bd["start_bar"] * sp["meter"]["numerator"]
    cut = dict((round(t, 2), v) for t, v in T["pad"]["automation"]["cut"])
    assert cut[a] < 3000 and max(v for t, v in cut.items() if a < t < a + bd["bars"] * 4) >= 9000
