import json
import random
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))

LOOP = [(0, 1)] * 4 + [(8, 0)] * 4 + [(3, 0)] * 4 + [(10, 0)] * 5


def _spec(genre, seed=3, seconds=150, **k):
    from app.engine import arranger as AR

    sp = AR.generate({"preset": genre, "seconds": seconds, "seed": seed, "quality": "fast", **k})
    assert not sp["warnings"], sp["warnings"]
    return sp


def _part(sp, role):
    return next((t["notes"] for t in sp["tracks"] if t["role"] == role), [])


def test_bass_network_follows_kick_and_roots():
    from app.engine.arranger import bassmodel as BM

    assert BM.load()
    kick = [b * 16 + k for b in range(8) for k in (0, 6, 10)]
    x = BM.features(LOOP, [], kick, [b * 16 + 4 for b in range(8)], 2, 1)
    a = BM.sample(x, 6, np.random.default_rng(1), pull=1.3)
    assert a == BM.sample(x, 6, np.random.default_rng(1), pull=1.3)
    hits = [np.mean([s[t] >= BM.ON for t in kick]) for s, _ in a]
    free = [np.mean([s[t] >= BM.ON for t in range(128) if t % 16 in (1, 5, 9, 13)]) for s, _ in a]
    assert np.mean(hits) > 0.6 > 0.3 > np.mean(free)
    assert all(s[0] >= BM.ON and s[t] != BM.HOLD for s, _ in a for t in range(1, 128) if s[t - 1] == BM.REST)


@pytest.mark.parametrize("genre", ["ua_pop", "rock", "rnb", "boombap"])
def test_bass_is_steady_in_range_and_not_monotone(genre):
    pcs = []
    for seed in (3, 4, 6):
        sp = _spec(genre, seed, 90)
        ns = _part(sp, "bass")
        assert ns and all(23 <= n["pitch"] <= 60 for n in ns)
        c = next(s for s in sp["sections"] if s["kind"] in ("chorus", "drop"))
        got = [n for n in ns if c["start_tick"] <= n["start_tick"] < c["end_tick"]]
        assert len(got) >= c["bars"] * 1.5
        pcs.append(len({n["pitch"] for n in got}))
    assert max(pcs) >= 4


def test_story_changes_the_last_chorus_and_the_second_verse():
    from app.engine.arranger import engine as E, story as ST

    seen, moved = set(), 0
    for seed in range(14):
        sp = _spec("ua_pop", seed, 170)
        tale = ST.plan(sp, E.PR.get("ua_pop"))
        seen.add(tale["twist"])
        assert tale["last"] == [s for s in sp["sections"] if s["kind"] in ("chorus", "drop")][-1]["id"]
        lead, sec = _part(sp, "lead"), {}
        for s in sp["sections"]:
            if s["kind"] == "verse" and s["bars"] >= 8:
                sec[s["index"]] = [(n["start_tick"] - s["start_tick"] + 60) // 240 * 100 + n["pitch"] for n in lead if s["start_tick"] <= n["start_tick"] < s["start_tick"] + 8 * 3840]
        if 1 in sec and 2 in sec:
            moved += sec[1] != sec[2]
    assert len(seen) >= 3 and moved >= 5


def test_playing_techniques_fit_the_instrument():
    from app.engine.arranger import perform as PF

    line = [[i * 1.5, 1.2 if i % 3 else 0.9, 60 + (i * 5) % 9, 90] for i in range(24)]
    vio, cc = PF.play(line, {"engine": "gm", "program": 40}, "lead", 90, 1)
    assert cc["1"] and all(0 <= x <= 1 for _, x in cc["1"]) and all(-1 <= x <= 1 for _, x in cc.get("pb", []))
    assert all(b[0] >= a[0] for k in cc for a, b in zip(cc[k], cc[k][1:]))
    assert PF.play(line, {"engine": "gm", "program": 40}, "lead", 90, 1) == (vio, cc)
    for ref in ({"engine": "gm", "program": 0}, {"engine": "synth", "preset": "Плак"}):
        assert PF.play(line, ref, "lead", 90, 1) == (line, {})
    chord = [[0, 2, p, 90] for p in (60, 64, 67)] * 3
    assert PF.play(chord, {"engine": "gm", "program": 27}, "lead", 90, 1)[1] == {}
    flute, _ = PF.play([[i * 0.5, 0.5, 72 + i % 3, 90] for i in range(64)], {"engine": "gm", "program": 73}, "lead", 80, 1)
    assert any(b[0] - a[0] - a[1] > 0.2 for a, b in zip(flute, flute[1:]))
    m = PF.mods({"pb": [[0, -0.5], [0.1, 0]], "1": [[0, 0], [1, 0.3]]}, [0, 1, 60, 90], 0.5)
    assert m["bend"][0] == [0, -100.0] and m["vib"][-1] == [0.5, 18.0]


def test_performance_reaches_the_project_and_the_preview(tmp_path):
    from app.engine.arranger import adapter as AD, audio_score as AS

    sp, lead = next((sp, t) for sp in (_spec("ballad", k, 60) for k in range(24)) for t in sp["tracks"] if t["role"] == "lead" and t.get("cc"))
    plan, _ = AS.plan_from_spec(sp, tmp_path)
    t = next(t for t in plan["tracks"] if t["id"] == lead["id"])
    assert any(len(n) > 4 and n[4].get("vib") for n in t["notes"])
    _, tracks = AD.gens_and_tracks(sp, tmp_path, [], 60 / sp["bpm"], 100)
    assert tracks[lead["id"]]["cc"] == lead["cc"] and tracks[lead["id"]]["ccFor"]


@pytest.fixture()
def lk(tmp_path, monkeypatch):
    from app.engine.arranger import commons as CO, liking as LK

    monkeypatch.setattr(LK, "path", lambda: tmp_path / "l.json")
    monkeypatch.setattr(CO, "path", lambda: tmp_path / "c.json")
    monkeypatch.setattr(CO, "sync_soon", lambda force=False: None)
    return LK


def test_choices_teach_what_the_listener_likes(lk):
    n, rng = lk.size(), np.random.default_rng(4)
    true = np.zeros(n)
    true[[2, 8, 30]] = 1.5, -1.2, 1.0
    for _ in range(80):
        a, b = rng.normal(0, 1, (2, n)).clip(-3, 3)
        if (a - b) @ true < 0:
            a, b = b, a
        st = lk.vote(a.tolist(), b.tolist(), "trap")
    assert st["n"] == 80 and st["active"] and st["hit"] >= 65
    w = np.array(lk.weights())
    assert w[2] > 0 > w[8] and np.corrcoef(w, true)[0, 1] > 0.5
    lk.set_on(False)
    assert lk.weights() is None
    lk.set_on(True)
    assert lk.reset()["n"] == 0 and lk.weights() is None


def test_liking_changes_melodies_and_stays_repeatable(lk):
    from app.engine import arranger as AR

    w = [0.0] * lk.size()
    w[0], w[2] = 1.6, 1.6
    n = {}
    for k, v in (("plain", None), ("wide", w), ("calm", [-x for x in w])):
        rows = []
        for seed in range(6):
            r = {"preset": "ua_pop", "seconds": 80, "seed": seed, "quality": "fast", "liking": v}
            sp = AR.generate(r)
            assert _part(AR.generate(r), "lead") == _part(sp, "lead")
            ps = [x["pitch"] for x in _part(sp, "lead")]
            rows.append((len(ps), max(ps) - min(ps)))
        n[k] = np.mean(rows, 0)
    assert n["wide"][0] > n["calm"][0] and n["wide"][1] >= n["calm"][1]


def test_expired_pair_is_reported(lk):
    with pytest.raises(ValueError):
        lk.choose("nope", 0)


def test_shared_liking_needs_people_or_a_mentor(tmp_path):
    import registry as SV

    st = SV.Store(tmp_path / "r.db")
    st.key = "k" * 40
    ask = lambda: SV.answer(st, "/v1/know/model", {"id": "f" * 32})["liking"]
    for i in range(2):
        SV.answer(st, "/v1/know/liking", {"id": f"{i:032x}", "n": 40, "w": [0.5] * 82})
    assert ask() is None
    SV.answer(st, "/v1/know/teach", {"id": f"{1:032x}", "key": "k" * 40})
    assert ask() == [0.5] * 82
    SV.answer(st, "/v1/know/liking", {"id": f"{2:032x}", "n": 40, "w": [-0.5] * 82})
    assert 0 < ask()[0] < 0.5
    for bad in ({"n": 5, "w": [0.1] * 82}, {"n": 50, "w": [9] * 82}, {"n": 50, "w": "x"}):
        with pytest.raises(SV.Bad):
            SV.answer(st, "/v1/know/liking", {"id": "a" * 32, **bad})
    SV.answer(st, "/v1/know/forget", {"id": f"{1:032x}"})
    assert ask() is None


def test_new_song_takes_the_place_of_a_background_pair(tmp_path, monkeypatch):
    import time

    from app import server as SV
    from app.engine.arranger import ideas as ID, liking as LK

    monkeypatch.setattr(SV.P, "workspace", lambda: tmp_path)
    monkeypatch.setattr(ID, "ready", lambda: True)

    def slow(given, seed, prepare, folder, progress, cancel):
        for _ in range(2000):
            if cancel():
                raise InterruptedError("cancelled")
            time.sleep(0.01)
        return {}

    monkeypatch.setattr(LK, "make", slow)
    c = SV.app.test_client()

    def state(j):
        return c.get(f"/api/process/{j}").get_json()["status"]

    def until(j, *want):
        for _ in range(500):
            if state(j) in want:
                return state(j)
            time.sleep(0.01)
        return state(j)

    a = c.post("/api/arrange/duel", json={}).get_json()["job"]
    time.sleep(0.1)
    b = c.post("/api/arrange/duel", json={}).get_json()["job"]
    assert until(a, "cancelled") == "cancelled" and state(b) == "running"
    SV._arr_turn(lambda f, m=None: None)
    try:
        assert until(b, "cancelled") == "cancelled"
        monkeypatch.setattr(SV, "ARR_WAIT", 0.2)
        with pytest.raises(SV.Busy):
            SV._arr_turn(lambda f, m=None: None)
    finally:
        SV.ARR_LOCK.release()
    assert not SV.DUELS


def test_genre_centres_pull_only_known_sound():
    import json

    from app.engine.arranger import genreid as GI, profiles as PR

    ears = json.loads(GI.FILE.with_name("song_ears.json").read_text(encoding="utf-8"))["ears"]
    assert len(ears) >= 15 and set(ears) <= set(PR.PROFILES)
    ok = 0
    for g, e in ears.items():
        got = GI._pull(np.array(e, np.float32), list(PR.PROFILES))
        assert set(got) == set(PR.PROFILES)
        ok += max(ears, key=got.get) == g
    assert ok == len(ears)
