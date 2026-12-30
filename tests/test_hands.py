import json

import numpy as np
import pytest

from app.engine import arranger as AR
from app.engine.arranger import edmmodel as EM, hands as HA


def song(g, seed, **kw):
    sp = AR.generate({"preset": g, "seconds": 90, "seed": seed, "quality": "fast", **kw})
    assert not sp["warnings"]
    return sp


def part(sp, role):
    return next(t["notes"] for t in sp["tracks"] if t["role"] == role)


def onsets(sp, s, notes):
    q = sp["ppq"] // 4
    bars = [set() for _ in range(s["bars"])]
    for n in notes:
        i = round((n["start_tick"] - s["start_tick"]) / q)
        if 0 <= i < 16 * s["bars"]:
            bars[i // 16].add(i % 16)
    return bars


def test_hand_knows_the_instrument():
    assert HA.hand({"engine": "gm", "program": 0}) == HA.KEYS
    assert HA.hand({"engine": "gm", "program": 24}) == HA.GUITAR
    assert HA.hand({"engine": "synth", "preset": "Суперсо-пад"}) == HA.SYNTH
    assert HA.hand({"engine": "synth", "preset": "x", "pack": ["obx", "spacekies"]}) == HA.KEYS


@pytest.mark.parametrize("genre", ["ua_pop", "ballad", "rnb", "lofi"])
def test_chords_grow_inside_a_part(genre):
    fresh = total = 0
    for seed in range(8):
        sp = song(genre, seed)
        for s in sp["sections"]:
            if s["kind"] in ("verse", "chorus") and s["bars"] >= 8:
                b = onsets(sp, s, part(sp, "chords"))
                total += 1
                fresh += b[3] != b[1] or b[7] != b[5]
    assert total and fresh / total > 0.7


def test_played_chords_are_not_machine_tight():
    spread, tight = [], []
    for seed in range(5):
        for out, g in ((spread, "ballad"), (tight, "trance")):
            sp = song(g, seed)
            q = sp["ppq"] // 4
            ms = 60000 / sp["bpm"] / sp["ppq"]
            out += [((n["start_tick"] + q // 2) % q - q // 2) * ms for n in part(sp, "chords")]
    assert 5 < np.std(spread) < 25
    assert np.std(tight) < 5


def test_no_early_notes_and_no_doubled_keys():
    for g in ("ua_pop", "trap", "ballad", "house", "indie_folk"):
        for seed in range(4):
            sp = song(g, seed)
            ns = sorted((n["pitch"], n["start_tick"], n["duration_tick"]) for n in part(sp, "chords"))
            assert all(a[0] != b[0] or b[1] >= a[1] + a[2] - 60 for a, b in zip(ns, ns[1:]))
            assert all(n[1] >= 0 and n[1] + n[2] <= sp["total_ticks"] for n in ns)


def test_robotic_setting_stays_exact():
    sp = song("trance", 3, humanize=0)
    q = sp["ppq"] // 4
    ns = part(sp, "chords")
    assert ns and all(n["start_tick"] % q == 0 for n in ns)


def test_house_stabs_differ_between_songs():
    for style in EM.CHORDS:
        got = {json.dumps(EM.pattern("c", style, "drop", 1.0, s, False)) for s in range(60)}
        assert "null" not in got and len(got) >= 8, style
