import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_model_is_complete_and_credited():
    from app.engine.arranger import genremodel as GM, profiles as P

    m = GM.model()
    assert {"forms", "prog", "melody", "bass", "strum", "drums"} <= set(m) and GM.FILE.stat().st_size < 700000
    for table, part in ((GM.FORM, "forms"), (GM.PROG, "prog"), (GM.MEL, "melody")):
        for g, fam in table.items():
            assert g in P.PROFILES and (fam is None or fam in m[part]), (g, fam)
    text = (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert all(x in text for x in ("Harmonix Set", "ChoCo", "PDMX", "GuitarSet"))


def test_every_learned_progression_is_playable():
    from app.engine.arranger import genremodel as GM, theory as T

    for g in GM.PROG:
        for mode in ("major", "minor"):
            for split in (True, False):
                for _, p in GM._pool(g, mode, "any", split):
                    assert len(p) == 4 and all(1 <= len(b.split("/")) <= (2 if split else 1) for b in p)
                    for b in p:
                        for x in b.split("/"):
                            root, kind = T.degree_chord(0, mode, x)
                            assert 0 <= root < 12 and kind in T.QUALITY


def test_learned_forms_fill_the_song_and_keep_a_peak():
    from app.engine.arranger import genremodel as GM

    seen = set()
    for g in ("ua_pop", "rock", "trap", "edm", "rnb"):
        for bars in (32, 45, 70, 96):
            for seed in range(12):
                f = GM.form(g, bars, 0.75, seed)
                if f is None:
                    continue
                assert sum(x["bars"] for x in f) == bars and any(x["kind"] in ("chorus", "drop") for x in f)
                assert all(0 < x["energy"] <= 1 for x in f)
                seen.add(tuple(x["kind"] for x in f))
    assert len(seen) > 40


def test_chord_change_in_the_middle_of_a_bar_is_followed():
    from app.engine import arranger as AR
    from app.engine.arranger import theory as T

    found = 0
    for seed in range(1, 60):
        s = AR.generate({"profile": "ballad", "seed": seed, "seconds": 90, "meter": [4, 4], "modulate": False})
        bar = 4 * s["ppq"]
        cuts = [c for c in s["chords"] if c["start_tick"] % bar]
        assert all(a["end_tick"] == b["start_tick"] for a, b in zip(s["chords"], s["chords"][1:]))
        for c in cuts:
            tones = T.chord_pcs(c["root"], c["quality"])
            for t in s["tracks"]:
                if t["role"] == "pad":
                    held = [n for n in t["notes"] if n["start_tick"] < c["start_tick"] - 240 and n["start_tick"] + n["duration_tick"] > c["start_tick"] + 240]
                    new = [n for n in t["notes"] if abs(n["start_tick"] - c["start_tick"]) < 120]
                    assert not held and all(n["pitch"] % 12 in tones for n in new)
                    found += len(new)
    assert found > 20


def test_bass_leans_on_the_kick():
    from app.engine.arranger import genremodel as GM

    kicks = [0, 6, 10, 16, 22, 26]
    hit = tot = 0
    for seed in range(200):
        p = GM.bass_pattern("rnb", "rnb", kicks, 0.8, "chorus", seed, False)
        if p:
            on = {x[0] for x in p}
            hit += len(on & set(kicks))
            tot += len(kicks)
            assert p[0][0] == 0 and all(0 <= x[0] < 32 for x in p)
    assert tot and hit / tot > 0.6


def test_guitar_patterns_strum_and_pick():
    from app.engine.arranger import genremodel as GM

    st = [p for s in range(60) if (p := GM.strum_pattern("strum", 110, 0.8, "chorus", s, False))]
    ar = [p for s in range(60) if (p := GM.strum_pattern("gtr_arp", 100, 0.6, "verse", s, False))]
    assert len(st) > 25 and len(ar) > 25
    thick = lambda ps: sum(h[2] for p in ps for h in p) / sum(len(p) for p in ps)
    assert thick(st) > 2.4 > 2.1 >= thick(ar)
    assert {h[4] for p in st for h in p} == {1, -1}


def test_genre_melody_table_is_used():
    from app.engine.arranger import genremodel as GM, popmodel as PM

    a = [PM.phrase_plan(random.Random(s), "mid", GM.melody_table("rock")) for s in range(30)]
    b = [PM.phrase_plan(random.Random(s), "mid") for s in range(30)]
    assert a != b
    m = GM.melody_table("rock")
    assert 0 <= PM.rhythm_naturalness([[0, 4, 8, 12]] * 4, m) <= 1
    assert PM.rhythm_naturalness([[0, 4, 8, 12]] * 4, m) > PM.rhythm_naturalness([[1, 3, 9, 13, 15]] * 4, m)


@pytest.mark.parametrize("genre", ["rock", "indie_folk", "lofi", "reggaeton", "metal", "dnb", "deephouse", "trap"])
def test_same_seed_gives_the_same_song(genre):
    from app.engine import arranger as AR

    pick = lambda s: json.dumps([s["sections"], s["chords"], [t["notes"] for t in s["tracks"]]])
    req = {"profile": genre, "seed": 77, "seconds": 90}
    a = AR.generate(req)
    assert pick(a) == pick(AR.generate(req)) and not a["warnings"] and not a["report"]["issues"]


def test_benchmark_shows_progress():
    old = json.loads((ROOT / "docs/benchmark/genre_realism_2.1.0.json").read_text(encoding="utf-8"))
    new = json.loads((ROOT / "docs/benchmark/genre_realism_2.2.0.json").read_text(encoding="utf-8"))
    assert set(old) == set(new) and all(new[g]["разом"] < old[g]["разом"] for g in old)
