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
    assert max(offs) <= 90 and sum(offs) / len(offs) < 30
    _, T = _tracks("trance")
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
    sp, T = next((x for x in (_tracks("house", seed=k, seconds=170) for k in range(1, 20)) if any(s["kind"] == "breakdown" and s["bars"] >= 8 for s in x[0]["sections"])))
    bd = next(s for s in sp["sections"] if s["kind"] == "breakdown" and s["bars"] >= 8)
    a = bd["start_bar"] * sp["meter"]["numerator"]
    cut = dict((round(t, 2), v) for t, v in T["pad"]["automation"]["cut"])
    assert cut[a] < 3000 and max(v for t, v in cut.items() if a < t < a + bd["bars"] * 4) >= 9000


def test_open_hat_rings_until_next_hat():
    from app.engine.arranger import parts as PT

    ns = [[0, 240, 46, 100], [960, 240, 42, 90], [1920, 240, 46, 100], [9000, 240, 36, 100]]
    out = {n[0]: n[1] for n in PT.choke(ns, 960) if n[2] == 46}
    assert out[0] == 960 and out[1920] == 1920


def test_chord_top_note_is_voiced_louder():
    from types import SimpleNamespace
    from app.engine.arranger import parts as PT

    C = SimpleNamespace(human=1.0, swing=0.0, spec={"seed": 1}, s16=240, ppq=960, p={"arch": "pop"}, kicks={})
    out = PT.humanize(C, [[0, 900, 60, 80], [0, 900, 64, 80], [0, 900, 67, 80], [0, 900, 72, 80]] * 50, "chords")
    avg = lambda p: sum(n[3] for n in out if n[2] == p) / 50
    assert avg(72) - avg(64) > 6
