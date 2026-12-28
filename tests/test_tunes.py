import json
import random
import statistics
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "tests"))
from test_learn import ln, song
from test_wider_learning import KEY, SECS, tune

MINOR = {0, 2, 3, 5, 7, 8, 10}
LOOP = [(0, 1)] * 4 + [(8, 0)] * 4 + [(3, 0)] * 4 + [(10, 0)] * 4


def test_network_and_critic_are_present_and_deterministic():
    from app.engine.arranger import tunecritic as TK, tunemodel as TM

    assert TM.ready() and TK.load()
    c = np.array([[5, 3, 2, 4, 3, 3, 2, 2]] * 4)
    a, b = (TM.sample(LOOP, c, np.random.default_rng(3), 7, 30, MINOR) for _ in range(2))
    assert a == b
    for o, _ in a:
        assert len(o) >= 8 and all(7 <= p <= 30 and p % 12 in MINOR for _, _, p in o)
        assert all(x[0] + x[1] <= y[0] for x, y in zip(o, o[1:]))


def test_critic_prefers_a_song_to_noise_and_to_one_note():
    from app.engine.arranger import tunecritic as TK

    r = random.Random(1)
    bar = [[0, 2, 24], [2, 2, 27], [4, 3, 31], [7, 1, 29], [8, 4, 27], [12, 2, 26], [14, 2, 24]]
    tail = [[0, 4, 27], [4, 2, 26], [6, 2, 24], [8, 8, 22]]
    tuneful = [[b * 16 + a, d, p + (2 if b % 4 == 2 else 0)] for b in range(8) for a, d, p in (tail if b % 2 else bar)]
    noise = [[i * 2, 1, r.randrange(12, 40)] for i in range(60)]
    flat = [[i * 4, 2, 24] for i in range(32)]
    good = TK.score(tuneful, LOOP, False)
    assert good > TK.score(noise, LOOP, False) and good > TK.score(flat, LOOP, False)


@pytest.mark.parametrize("genre", ["ua_pop", "rnb", "house", "rock", "lofi", "ballad"])
def test_melodies_move_and_repeat_an_idea(genre):
    from app.engine import arranger as AR

    spans, kinds = [], []
    for seed in range(5):
        sp = AR.generate({"preset": genre, "seconds": 110, "seed": 40 + seed, "quality": "fast"})
        assert not sp["warnings"]
        lead = next(t for t in sp["tracks"] if t["role"] == "lead")["notes"]
        s = next(s for s in sp["sections"] if s["kind"] in ("chorus", "drop"))
        ps = [n["pitch"] for n in lead if s["start_tick"] <= n["start_tick"] < s["end_tick"]]
        spans.append(max(ps) - min(ps))
        kinds.append(len(set(ps)))
    assert statistics.mean(spans) >= 7 and statistics.mean(kinds) >= 5


def test_beats_answer_the_riff_in_the_chorus_only():
    from app.engine import arranger as AR

    for g in ("trap", "drill"):
        sp = AR.generate({"preset": g, "seconds": 120, "seed": 5, "quality": "fast"})
        lead = next(t for t in sp["tracks"] if t["role"] == "lead")["notes"]
        at = {s["kind"] for n in lead for s in sp["sections"] if s["start_tick"] <= n["start_tick"] < s["end_tick"]}
        assert "verse" not in at and "chorus" in at and len(lead) >= 10


def test_every_genre_has_chord_loops():
    from app.engine.arranger import tunemodel as TM

    for g in TM.GROUPS:
        rows = {json.dumps(TM.loops(g, "minor", s)) for s in range(12)}
        assert len(rows) >= 6, g


def ref(i, **k):
    raw = [[b * 4 + 0, b * 4 + 4, r, q] for b in range(68) for r, q in [((9, "m"), (5, ""), (0, ""), (7, ""))[b % 4]]]
    return dict(song(i), key=KEY, seconds=100 + 9 * i, lines={"lead": tune(i, 2, 5)}, chords=raw, sections=[dict(s, energy=0.5, roles=[]) for s in SECS], tone={"curve": [0.0] * 28, "lufs": -9}, **k)


def test_song_gets_a_passport_and_genre_can_be_corrected(ln, tmp_path, monkeypatch):
    from app.engine.arranger import commons as CO, genreid as GI

    monkeypatch.setattr(CO, "path", lambda: tmp_path / "c.json")
    y = np.random.default_rng(0).normal(0, 0.1, 44100 * 5).astype(np.float32)
    got = GI.hear(y, 44100)
    assert len(got["ear"]) == 24 and abs(sum(got["p"].values()) - 1) < 0.01
    ln.add("auto", "p1", ref(1, ear=got["ear"], ear_p=got["p"]), {"title": "Дощ", "artist": "Хтось", "genre": "Trap"})
    st = ln.status()
    g = st["genres"][0]
    i = g["songs"][0]["info"]
    assert i["key"] == "A minor" and i["bpm"] == 143 and i["guess"] and not g["songs"][0]["sure"]
    assert ln.load()["genres"][g["id"]]["p1"]["cycles"][0] == [1, [0, 1], [0, 1], [8, 0], [8, 0], [3, 0], [3, 0], [10, 0], [10, 0]]
    st = ln.move("p1", "house")
    assert [x["id"] for x in st["genres"]] == ["house"] and st["genres"][0]["songs"][0]["sure"]
    for bad in (("p1", "нема"), ("p9", "house")):
        with pytest.raises(ValueError):
            ln.move(*bad)


def test_mentor_teaches_everyone_from_three_songs(ln, tmp_path, monkeypatch):
    import registry as SV

    from app.engine.arranger import commons as CO, registry as RG

    st = SV.Store(tmp_path / "r.db")
    st.key = "k" * 40

    def post(path, data, timeout=20.0):
        try:
            return SV.answer(st, path, json.loads(json.dumps(data)))
        except SV.Bad as e:
            e.code = e.args[0]
            raise

    monkeypatch.delenv("INKBEAT_NO_FETCH", raising=False)
    monkeypatch.setattr(CO, "path", lambda: tmp_path / "c.json")
    monkeypatch.setattr(RG, "state_path", lambda: tmp_path / "r.json")
    monkeypatch.setattr(RG, "_post", post)
    monkeypatch.setattr(RG, "config", lambda: {"url": "x", "cert": "y"})
    monkeypatch.setattr(CO, "sync_soon", lambda force=False: None)
    with pytest.raises(ValueError):
        CO.teach("не той")
    assert not CO.load()["teacher"]
    for i in range(3):
        ln.add("phonk", f"p{i}", ref(i, ear=[0.1] * 24, ear_v=2))
    assert CO.teach("k" * 40)["teacher"]
    CO.sync(True)
    m = SV.answer(st, "/v1/know/model", {"id": "e" * 32})["genres"]["phonk"]
    assert m["songs"] == 3 and m["loops"] and m["ctrls"] and len(m["ear2"]) == 24
    ln.move("p0", "trap")
    CO.sync(True)
    assert "phonk" not in SV.answer(st, "/v1/know/model", {"id": "e" * 32})["genres"]
    CO.teach("")
    assert not CO.load()["teacher"]


@pytest.mark.parametrize("bad", [{"loops": [[1, [0, 0]]]}, {"loops": [[2] + [[0, 0]] * 8]}, {"ctrls": [[1, [9, 0, 0, 0, 0, 0]]]}, {"ear": [0.0] * 5}, {"ear": ["x"] * 24}, {"ear2": [0.0] * 3}])
def test_server_rejects_broken_new_fields(tmp_path, bad):
    import registry as SV
    from test_wider_learning import pack

    with pytest.raises(SV.Bad):
        SV.answer(SV.Store(tmp_path / "r.db"), "/v1/know/add", {"id": "a" * 32, "items": [dict(pack(1), **bad)]})
