import json
import random

import numpy as np
import pytest

from app.engine import arranger as AR
from app.engine.arranger import harmony as HM, hooks as HK, progressions as PG, theory as T, tunemodel as TM, tunes as TU

MINOR = {0, 2, 3, 5, 7, 8, 10}
LOOP = [(0, 1), (0, 1), (8, 0), (8, 0), (3, 0), (3, 0), (10, 0), (10, 0)] * 2


def line(kind="chorus", arch="pop", seed=1):
    return HK.compose(LOOP, MINOR, 8, 40, 26, kind, arch, random.Random(seed), 0.9)


def test_rhythms_are_written_correctly():
    for fam, rows in HK.RHYTHMS.items():
        for s in rows + HK.CLOSE:
            assert len(s) == HK.UNIT and set(s) <= set("x-.") and 3 <= s.count("x") <= 13, (fam, s)
    assert set(HK.FEEL) >= {"pop", "trap", "rock", "house"}


@pytest.mark.parametrize("arch", ["pop", "house", "rnb", "ballad", "rock", "latin", "trap"])
def test_a_hook_repeats_and_comes_home(arch):
    same = 0
    for seed in range(12):
        o = line(arch=arch, seed=seed)
        ps = [p for _, _, p in o]
        assert all(p % 12 in MINOR for p in ps) and 8 <= min(ps) and max(ps) <= 40
        assert all(a[0] + a[1] <= b[0] for a, b in zip(o, o[1:])) and o[-1][0] + o[-1][1] <= HK.TOP
        run = best = 1
        for a, b in zip(ps, ps[1:]):
            run = run + 1 if a == b else 1
            best = max(best, run)
        assert best <= 4
        a, d, p = o[-1]
        r, q = LOOP[a // 8]
        assert d >= 4 and TM.CHROMA[q][(p - r) % 12]
        beat = [frozenset(x % 32 for x, _, _ in o if x // 32 == u) for u in range(4)]
        same += beat[0] in beat[1:3]
    assert same >= 10


def test_songs_do_not_share_hooks():
    got = {json.dumps(line(seed=s)) for s in range(60)}
    assert len(got) == 60
    assert line(seed=4) == line(seed=4)


def test_progressions_parse_and_lead_somewhere():
    for mode, bank in (("minor", PG.MINOR), ("major", PG.MAJOR)):
        for rows in bank.values():
            for p in rows:
                toks = p.split()
                assert len(toks) == 4 and toks[0] not in ("V", "v")
                for t in toks:
                    T.degree_chord(0, mode, t)
    for arch in PG.KIND:
        for mode in ("minor", "major"):
            got = [PG.loops(arch, mode, s) for s in range(60)]
            assert len({json.dumps(g) for g in got}) >= 25
            assert all(set(g) == {"main", "hook", "alt", "bridge"} for g in got)
            assert PG.loops(arch, mode, 3) == PG.loops(arch, mode, 3)


def test_song_melody_is_not_a_ringtone():
    for g in ("ua_pop", "rnb", "house", "ballad", "synthwave"):
        for seed in range(5):
            sp = AR.generate({"preset": g, "seconds": 90, "seed": seed, "quality": "fast"})
            assert not sp["warnings"]
            q = sp["ppq"] // 4
            lead = sorted((n["start_tick"], n["pitch"]) for t in sp["tracks"] if t["role"] == "lead" for n in t["notes"])
            for s in sp["sections"]:
                if s["kind"] not in ("chorus", "drop") or s["bars"] < 8:
                    continue
                ns = [(round((a - s["start_tick"]) / q), p) for a, p in lead if s["start_tick"] - q // 2 <= a < s["start_tick"] + 128 * q]
                if not ns:
                    continue
                assert 8 <= len(ns) <= 48
                run = best = 1
                for a, b in zip(ns, ns[1:]):
                    run = run + 1 if a[1] == b[1] and b[0] - a[0] <= 2 else 1
                    best = max(best, run)
                assert best <= 4


def test_learned_midi_still_uses_the_network():
    class C:
        spec = {"midi": {"aims": [1]}}
        p = {"lead": "pop"}

        def steps(self):
            return 16

    assert not HK.on(C())
    C.spec = {}
    assert HK.on(C())


def test_chord_changes_keep_the_tune():
    o = line(seed=2)
    other = [(5, 1), (5, 1), (10, 0), (10, 0), (3, 0), (3, 0), (8, 0), (8, 0)] * 2
    got = HK.fit(o, other, MINOR, 8, 40)
    assert [x[:2] for x in got] == [x[:2] for x in o]
    assert np.mean([abs(a[2] - b[2]) for a, b in zip(o, got)]) < 2
