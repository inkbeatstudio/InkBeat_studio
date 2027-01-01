import numpy as np
import pytest

from app.engine.arranger import engine as E, profiles as PR, soundprint as SP
from app.engine.arranger.tone import THIRD


def test_every_genre_has_a_print():
    for g, p in PR.PROFILES.items():
        goal = SP.of(SP.name({"genre": g, "arch": p["arch"]}))
        assert goal and {"drums", "bass", "music"} <= set(goal["groups"]), g
        assert all(len(v["curve"]) == len(THIRD) for v in goal["groups"].values())


@pytest.mark.parametrize("genre", ["hiphop", "ua_pop", "trap", "rnb"])
def test_bass_and_chords_leave_rests(genre):
    for seed in range(4):
        spec = E.generate({"profile": genre, "seconds": 60, "seed": seed})
        bar = spec["ppq"] * 4
        for t in spec["tracks"]:
            if t["role"] in ("bass", "chords"):
                v = SP.sounding([(n["start_tick"], n["duration_tick"]) for n in t["notes"]], bar)
                assert v <= (0.93 if t["role"] == "bass" else 0.96), (t["role"], v)


def test_equalizer_moves_sound_towards_the_recording():
    sr = 44100
    rng = np.random.default_rng(1)
    y = np.vstack([rng.normal(0, 0.1, sr * 6)] * 2).astype(np.float32)
    got = SP.plan({"drums": y}, "pop", sr)
    want = np.array(SP.of("pop")["groups"]["drums"]["curve"])
    sel = np.array([60 <= f <= 10000 for f in THIRD])
    far = lambda x: float(np.abs(SP.center(SP.power(x, sr), "drums") - want)[sel].mean())
    assert far(SP.through(y, sr, "drums", got["drums"])) < 0.75 * far(y)


def test_old_projects_can_switch_it_off():
    spec = E.generate({"profile": "trap", "seconds": 30, "seed": 1})
    assert SP.wanted(spec)
    spec["soundprint"] = False
    assert not SP.wanted(spec)
