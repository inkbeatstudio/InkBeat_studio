import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_model_ships_without_melodies_and_with_notice():
    from app.engine.arranger import popmodel as PM

    m = PM.model()
    assert m["songs"] > 600 and m["held"] > 60 and set(m) == {"v", "songs", "held", "half", "ioi", "step", "chord_tone", "nll", "form", "prog", "comp"}
    assert len(m["comp"]) > 200 and PM.FILE.stat().st_size < 400000
    assert "POP909" in (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")


def test_learned_rhythm_stays_inside_the_bar():
    from app.engine.arranger import popmodel as PM

    rng = random.Random(4)
    for dens in ("sparse", "mid", "busy"):
        seen = set()
        for _ in range(200):
            r = PM.rhythm(rng, dens)
            assert all(a + b <= 16 and b > 0 for a, b in r) and all(x[0] + x[1] <= y[0] for x, y in zip(r, r[1:]))
            for v in (PM.vary_rhythm(rng, r), PM.breath(rng, r)):
                assert v and all(a + b <= 16 and b > 0 for a, b in v)
            seen.add(tuple(r))
        assert len(seen) > 40


def test_piano_part_is_not_one_bar_on_repeat():
    from app.engine import arranger as AR
    from app.engine.arranger import theory as T

    for seed in range(1, 7):
        sp = AR.generate({"preset": "ballad", "seconds": 120, "seed": seed, "meter": [4, 4]})
        ch = next(t for t in sp["tracks"] if t["role"] == "chords")
        bar, s16 = 4 * sp["ppq"], sp["ppq"] // 4
        shapes, off, n = set(), 0, 0
        for b in range(sp["total_ticks"] // bar):
            ns = [x for x in ch["notes"] if b * bar - s16 // 2 <= x["start_tick"] < (b + 1) * bar - s16 // 2]
            shapes.add(tuple(sorted({round((x["start_tick"] - b * bar) / s16) for x in ns})))
        mod = (sp.get("modulation") or {}).get("start_tick", 10 ** 9)
        for x in ch["notes"]:
            if x["start_tick"] < mod:
                c = next((c for c in sp["chords"] if c["start_tick"] <= x["start_tick"] + s16 // 2 < c["end_tick"]), None)
                if c:
                    n += 1
                    off += x["pitch"] % 12 not in T.chord_pcs(c["root"], c["quality"])
        assert len(shapes) >= 5 and off / n < 0.035
        assert len({x["velocity"] for x in ch["notes"]}) > 15


def test_every_genre_and_meter_is_valid_with_the_model():
    from app.engine import arranger as AR
    from app.engine.arranger import profiles as PR

    for g in PR.PROFILES:
        for meter in ([4, 4], [3, 4], [6, 8]):
            sp = AR.generate({"preset": g, "seconds": 60, "seed": 11, "meter": meter, "quality": "fast"})
            assert not sp["warnings"], (g, meter, sp["warnings"][:2])


def test_generation_without_the_model_file(monkeypatch):
    from app.engine import arranger as AR
    from app.engine.arranger import popmodel as PM

    monkeypatch.setitem(PM._CACHE, "m", None)
    sp = AR.generate({"preset": "ballad", "seconds": 60, "seed": 2})
    assert not sp["warnings"] and any(t["role"] == "chords" for t in sp["tracks"])


def test_melodies_stay_close_to_real_songs():
    r = json.loads((ROOT / "docs" / "benchmark" / "melody_realism_2.0.0.json").read_text(encoding="utf-8"))
    a, b = r["до 1.9.0"], r["після 2.0.0"]
    for g in ("Український поп-хіт", "Ліричний R&B", "Інді-фолк"):
        assert b[g]["разом"] < 0.75 * a[g]["разом"]


def test_melody_and_chords_use_different_instruments():
    from app.engine.arranger import engine as E
    from app.engine.arranger import profiles as PR

    for g in ("ua_pop", "trap", "rnb", "lofi", "techhouse", "house"):
        p = PR.get(g)
        for seed in range(40):
            assert E._voice_id(E._pick_inst(p, "lead", seed)) != E._voice_id(E._pick_inst(p, "chords", seed)), (g, seed)
