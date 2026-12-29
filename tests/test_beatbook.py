import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.engine import arranger as AR
from app.engine.arranger import beatbook as BB, grooves as G, profiles as PR

ROOT = Path(__file__).resolve().parents[1]


def test_every_genre_has_a_written_beat():
    for g, p in PR.PROFILES.items():
        assert p["drums"] in BB.BOOK, g
    for style, b in BB.BOOK.items():
        for key in ("k", "K", "s", "h", "H", "O", "g", "p", "t"):
            for s in b.get(key) or []:
                for bar in s.split("|") if s else []:
                    assert len(bar) == 16 and set(bar) <= set("Xxo-."), (style, key, bar)


@pytest.mark.parametrize("style,steps", [("pop", {4, 12}), ("rnb", {4, 12}), ("boombap", {4, 12}), ("rock", {4, 12}), ("dnb", {4, 12}), ("trap", {8}), ("halftime", {8})])
def test_backbeat_never_moves(style, steps):
    for seed in range(60):
        for p in BB.pats(style, seed):
            for bar in p.get("s") or p["r"]:
                assert {i for i, c in enumerate(bar) if c == "x"} == steps
            assert p["k"][0][0] == "x"


def test_hats_breathe_and_stay_under_the_snare():
    for style in ("pop", "trap", "rnb", "house", "lofi", "boombap"):
        for seed in range(20):
            p = BB.pats(style, seed)[2]
            v = [x for bar in p["_vel"].get("h", []) for x in bar if x]
            back = [x for ln in ("s", "c") for bar in p["_vel"].get(ln, []) for x in bar if x]
            assert not v or (max(v) < np.median(back) and max(v) - min(v) >= 4)


def test_beats_differ_between_songs_and_parts():
    for style in ("pop", "trap", "rnb", "rock", "house", "drill"):
        got = {json.dumps({k: v for k, v in BB.pats(style, s)[2].items() if k[0] != "_"}, sort_keys=True) for s in range(60)}
        assert len(got) >= 15, (style, len(got))
        assert BB.pats(style, 5) == BB.pats(style, 5)
    assert sum(BB.pats("pop", s)[0] != BB.pats("pop", s)[2] for s in range(30)) == 30


def test_trap_song_keeps_the_snare_on_three():
    for seed in range(6):
        sp = AR.generate({"preset": "trap", "seconds": 80, "seed": seed, "quality": "fast"})
        assert not sp["warnings"]
        q = sp["ppq"] // 4
        s = next(x for x in sp["sections"] if x["kind"] == "chorus")
        for b in (x for x in range(s["bars"] - 1) if (x + 1) % 8):
            t0 = s["start_tick"] + b * 16 * q
            hit = {round((n["start_tick"] - t0) / q) for n in next(t for t in sp["tracks"] if t["role"] == "drums")["notes"] if n["pitch"] == 38 and t0 - q // 2 <= n["start_tick"] < t0 + 16 * q - q // 2}
            assert hit == {8}


def test_kit_hits_have_full_tails_and_vary():
    from app.engine.arranger import adapter as AD

    for kid in ("trap5", "pop3", "rnb2", "house1", "drill1"):
        for note in (36, 38, 39):
            y, sr = sf.read(str(ROOT / f"app/content/kits/{kid}_{note}.flac"), always_2d=True)
            assert len(y) / sr >= 0.3 and np.abs(np.diff(y[:, 0])).max() < 1.2 and np.abs(y[-1]).max() < 0.01
    z = AD._alive([{"lo": 42, "hi": 42, "gain": 1.0, "tune": 0}, {"lo": 36, "hi": 36, "gain": 1.0}])
    hats = [x for x in z if x["lo"] == 42]
    assert len(hats) == 4 and len({x["tune"] for x in hats}) == 4 and {x["seq"] for x in hats} == {1, 2, 3, 4}


def test_other_meters_still_get_drums():
    assert G.lanes("rock", 120, 3).get("book") is None
    sp = AR.generate({"preset": "rock", "seconds": 60, "seed": 2, "meter": 3, "quality": "fast"})
    assert next(t for t in sp["tracks"] if t["role"] == "drums")["notes"]
