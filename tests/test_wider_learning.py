import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "tests"))
from test_learn import ln, song

SECS = [{"kind": k, "bars": b} for k, b in (("intro", 4), ("verse", 16), ("chorus", 16), ("verse", 16), ("chorus", 16))]
KEY = {"tonic": 9, "mode": "minor"}


def tune(seed, jump=0, per_bar=4, base=69):
    rng, out, p = random.Random(seed), [], 0
    sc = (0, 2, 3, 5, 7, 8, 10)
    for bar in range(4, 68):
        for q in sorted(rng.sample(range(0, 16, 2), per_bar)):
            p += rng.choice([jump, -jump]) if jump else 0
            p = max(-6, min(8, p))
            out.append([(bar * 16 + q) / 4, 0.5, base + (p // 7) * 12 + sc[p % 7], 100])
    return out


def test_melody_manner_is_learned_without_copying_notes():
    from app.engine.arranger import manner as MN

    a = MN.of_lead(tune(1), SECS, KEY)
    assert a["feat"]["verse"] == 4.0 and a["feat"]["range"] == 0 and set(a["step"]["0"]) == {"0"}
    b = MN.of_lead(tune(2, 3, 7), SECS, KEY)
    assert b["feat"]["chorus"] == 7.0 and b["feat"]["range"] > 10
    assert "pitch" not in json.dumps(b) and MN.of_lead(tune(1)[:10], SECS, KEY) is None and MN.of_lead(tune(1), SECS, KEY, 3) is None
    assert MN.share(0) == 0 and MN.share(30) > MN.share(3) > 0.3


def test_new_songs_move_towards_the_learned_manner(ln):
    from app.engine import arranger as AR
    from app.engine.arranger import manner as MN

    def mean(jump, per_bar):
        ln.remove("ua_pop")
        for i in range(12):
            ln.add("ua_pop", f"p{i}", dict(song(i, 100.0), key=KEY, lines={"lead": tune(i, jump, per_bar)}, tone={"curve": [0.0] * 28, "lufs": -10}, sections=[dict(s, energy=0.7, roles=["lead", "drums", "bass", "chords"]) for s in SECS], beat=[], bass=[]))
        got = []
        for seed in range(1, 13):
            r = ln.enrich({"preset": "ua_pop", "seconds": 110, "quality": "fast", "mood": "bright"}, "ua_pop", seed)
            sp = AR.generate(dict(r, seed=seed))
            assert not sp["warnings"]
            assert 0 <= MN.fit(sp) <= 1
            got.append(MN.of_spec(sp))
        return [float(np.mean([g[k] for g in got])) for k in ("range", "chorus")]

    calm, wide = mean(0, 3), mean(3, 7)
    assert wide[0] > calm[0] + 1 and wide[1] > calm[1]


@pytest.fixture()
def server(tmp_path):
    import registry as SV

    return SV, SV.Store(tmp_path / "r.db")


def pack(i):
    from app.engine.arranger import commons as CO, manner as MN

    return {"uid": f"{i:032x}", **CO.pack("ua_pop", {"bpm": 100 + i, "key": KEY, "mel": MN.of_lead(tune(i, 2, 5), SECS, KEY)})}


def test_shared_knowledge_needs_several_people_and_hides_single_owners(server):
    SV, st = server
    ids = [f"{k:032x}" for k in range(1, 5)]
    for i in range(10):
        assert SV.answer(st, "/v1/know/add", {"id": ids[i % 2], "items": [pack(i)]})["saved"]
    assert SV.answer(st, "/v1/know/model", {"id": ids[0]})["genres"] == {}
    st.cache = None
    SV.answer(st, "/v1/know/add", {"id": ids[2], "items": [pack(20)]})
    m = SV.answer(st, "/v1/know/model", {"id": ids[3]})["genres"]["ua_pop"]
    assert m["people"] == 3 and m["songs"] == 11 and m["step"] and 4 <= m["feat"]["chorus"] <= 6
    assert "owner" not in json.dumps(m) and "uid" not in json.dumps(m)
    assert SV.answer(st, "/v1/know/forget", {"id": ids[2]}) == {"removed": 1}
    assert SV.answer(st, "/v1/know/model", {"id": ids[3]})["genres"] == {}
    from app.engine.arranger import genremodel as GM, manner as MN, popmodel as PM

    t = MN.blend(GM.melody_table("rock") or PM.model(), m, 0.5)
    plan = PM.phrase_plan(random.Random(1), "mid", t)
    assert len(plan["bars"]) == 2


@pytest.mark.parametrize("bad", [{"genre": "../x"}, {"bpm": 9999}, {"bpm": True}, {"feat": {"verse": "x"}}, {"step": {"99": {"0": 1}}}, {"half": {"a": {"0": 1}}}, {"ioi": {}}, {"step": {"0": {"0": -1}}}, {"step": {str(i): {str(j): 1 for j in range(-7, 8)} for i in range(-200, 200)}}])
def test_shared_knowledge_rejects_broken_items(server, bad):
    SV, st = server
    with pytest.raises(SV.Bad):
        SV.answer(st, "/v1/know/add", {"id": "a" * 32, "items": [dict(pack(1), **bad)]})


def test_client_shares_only_when_asked_and_only_numbers(ln, tmp_path, monkeypatch, server):
    from app.engine.arranger import commons as CO, registry as RG

    SV, st = server
    sent = []

    def post(path, data, timeout):
        sent.append((path, data))
        return SV.answer(st, path, json.loads(json.dumps(data)))

    monkeypatch.delenv("INKBEAT_NO_FETCH", raising=False)
    monkeypatch.setattr(CO, "path", lambda: tmp_path / "c.json")
    monkeypatch.setattr(RG, "state_path", lambda: tmp_path / "r.json")
    monkeypatch.setattr(RG, "_post", post)
    monkeypatch.setattr(RG, "config", lambda: {"url": "x", "cert": "y"})
    monkeypatch.setattr(CO, "sync_soon", lambda force=False: None)
    for i in range(3):
        ln.add("ua_pop", f"p{i}", dict(song(i), title="Таємна назва", seconds=100 + 9 * i, key=KEY, lines={"lead": tune(i, 2, 5)}, sections=[dict(s, energy=0.5, roles=[]) for s in SECS], tone={"curve": [0.0] * 28, "lufs": -9}))
    CO.sync()
    assert not sent
    CO.set_on(True)
    assert CO.sync()["sent"] == 3 and "Таємна" not in json.dumps(sent, ensure_ascii=False)
    n = len(sent)
    CO.sync()
    assert len(sent) == n
    CO.forget()
    assert not CO.load()["on"] and st.db.execute("SELECT count(*) FROM know").fetchone()[0] == 0


def test_listening_diary_gives_genres(tmp_path, monkeypatch):
    import urllib.error

    from app.engine.arranger import listens as LS

    monkeypatch.setattr(LS, "path", lambda: tmp_path / "l.json")
    assert [LS.of_tag(x) for x in ("Trap", "deep house", "k-pop", "indie rock", "trapeze", "pop")] == ["trap", "deephouse", "kpop", "indierock", None, "ua_pop"]
    monkeypatch.setattr(LS, "_get", lambda u: {"result": [{"genre": "trap", "hour": 1, "listen_count": 30}, {"genre": "deep house", "hour": 2, "listen_count": 10}]} if "genre-activity" in u else None)
    assert [g["id"] for g in LS.connect("user name")["genres"]] == ["trap", "deephouse"]
    got = [LS.pick(s) for s in range(400)]
    assert got.count("trap") > got.count("deephouse") > 0 and None in got

    def other(u):
        if "genre-activity" in u:
            return None
        if "recordings" in u:
            return {"payload": {"recordings": [{"recording_mbid": "a", "listen_count": 5}]}}
        return {"a": {"tag": {"recording": [], "artist": [{"tag": "techno", "count": 4, "genre_mbid": "g"}, {"tag": "seen live", "count": 9}]}}}

    monkeypatch.setattr(LS, "_get", other)
    assert LS.connect("x")["genres"][0]["id"] == "techno"

    def missing(u):
        raise urllib.error.HTTPError(u, 404, "no", {}, None)

    monkeypatch.setattr(LS, "_get", missing)
    for name in ("nobody", "a/b", ""):
        with pytest.raises(ValueError):
            LS.connect(name)
    assert LS.disconnect()["name"] == "" and LS.pick(1) is None


def test_choice_teaches_taste(tmp_path, monkeypatch):
    from app.engine import arranger as AR
    from app.engine.arranger import ideas as ID, taste as TS

    monkeypatch.setattr(TS, "path", lambda: tmp_path / "t.json")
    specs = [AR.generate({"preset": g, "seconds": 90, "seed": s, "quality": "fast"}) for s in range(1, 5) for g in ("lofi", "trap")]
    for sp in specs:
        ID.remember(sp)
    sp = AR.generate({"preset": "lofi", "seconds": 90, "seed": 1, "quality": "fast"})
    ID.SEEN.clear()
    for k in range(4):
        ID.remember(specs[2 * k])
        ID.SEEN[1000 + k] = TS.features(specs[2 * k + 1])
        assert ID.picked(specs[2 * k]["seed"], [1000 + k])
    assert TS.summary()["ratings"] == 4 and TS.score(specs[0]) > TS.score(specs[1])
    assert not ID.picked(424242, [])


def test_voice_library(tmp_path, monkeypatch):
    from app.engine import compose as CM, voices as VO

    monkeypatch.setattr(VO, "folder", lambda: tmp_path)
    sr = 44100
    t = np.arange(20 * sr) / sr
    y = np.sin(2 * np.pi * 220 * t + 0.4 * np.sin(2 * np.pi * 5 * t)) * 0.3 * ((t % 5) < 3)
    v = VO.add(np.stack([y, y]), sr, "Мій / голос", "made")
    assert 10 < v["seconds"] < 14 and v["high"] and abs(v["f0"] - 220) < 12 and VO.audio(v["id"]).is_file()
    assert VO.rename(v["id"], "Інша")["name"] == "Інша" and VO.items()[0]["kind"] == "made"
    with pytest.raises(ValueError):
        VO.add(np.zeros((1, sr * 10)), sr, "x", "own")
    assert VO.audio("../../etc/passwd") is None
    VO.remove(v["id"])
    assert VO.items() == []


def test_music_folder_is_followed_one_song_at_a_time(tmp_path, monkeypatch):
    from app import server as SV
    from app.engine.arranger import listens as LS, watch as WT

    monkeypatch.setattr(WT, "path", lambda: tmp_path / "w.json")
    monkeypatch.setattr(LS, "refresh", lambda: None)
    d = tmp_path / "Музика" / "Альбом"
    d.mkdir(parents=True)
    for n in ("a.mp3", "b.flac"):
        (d / n).write_bytes(b"0" * 300_000)
    (d / "c.jpg").write_bytes(b"0" * 300_000)
    (d / "short.wav").write_bytes(b"0" * 10)
    with pytest.raises(ValueError):
        WT.configure(str(tmp_path / "нема"), True)
    assert WT.configure(str(tmp_path / "Музика"), True) == {"dir": str(tmp_path / "Музика"), "on": True, "left": 2}
    began = []
    monkeypatch.setattr(SV, "_start", lambda f, form, learn=None: began.append((f[0].name, form["keep"], learn)))
    monkeypatch.setattr(SV, "JOBS", {})
    monkeypatch.setattr(SV, "PROC_JOBS", {})
    SV.TOUCH["at"] = time.time()
    assert not SV._watch_step()
    SV.TOUCH["at"] = 0
    assert SV._watch_step() and began == [("a.mp3", "0", "auto")]
    assert WT.owns(d / "a.mp3") and not WT.owns(tmp_path / "x.mp3")
    WT.done(d / "a.mp3")
    assert WT.following().name == "b.flac" and (d / "a.mp3").exists()
