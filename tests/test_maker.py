import json
import threading

import numpy as np
import pytest
import soundfile as sf

from app.engine import maker as MK, project as P
from app.engine.arranger import profiles as PR


def test_every_genre_has_an_opening():
    assert set(MK.OPEN) == set(PR.PROFILES)
    for g, t in MK.OPEN.items():
        assert t.isascii() and " instrumental" in t and len(t) < 260 and MK._short(g) and MK._rest(g)


def test_request_understands_words_mixes_and_limits():
    a = MK.request({"prompt": "сумний трап зі скрипкою, 2 хвилини", "seed": 1})
    assert a["genres"] == ["trap"] and a["seconds"] == 120 and "сумний трап" in a["caption"] and a["opening"].isascii()
    b = MK.request({"genres": ["rock", "techno"], "mix_way": "turns", "seed": 1})
    assert "verses are explosive rock" in b["opening"] and "choruses switch to relentless peak-time techno" in b["opening"] and b["way"] == "turns"
    c = MK.request({"genres": ["hiphop", "trap", "rnb"], "seed": 1, "seconds": 9999, "key": "A minor"})
    assert "blends" in c["opening"] and c["seconds"] == MK.MOST and c["keyscale"] == "A minor" and len(c["genres"]) == 3
    assert MK.request({"preset": "Драм-енд-бейс", "seed": 3})["bpm"] in range(170, 178) and MK.request({"preset": "Рок", "seed": 3}) == MK.request({"preset": "Рок", "seed": 3})
    assert MK.request({"surprise": True, "seed": 9})["genres"][0] in MK.OPEN and MK.request({"preset": "Рок", "bpm": 101})["bpm"] == 101


def test_track_names_come_from_the_plan():
    assert MK.voice("warm piano and an expressive alto saxophone", "other") == ("Мелодія: саксофон", 65)
    assert MK.voice("a pitched-up vocal chop sample", "vocals")[0] == "Вокальні семпли" and MK.voice("", "other")[0] == "Мелодія"


def _noise(gain, sr=44100, sec=4, seed=0):
    return (np.random.default_rng(seed).normal(0, gain, (2, sr * sec))).astype("float32")


def test_quiet_parts_join_and_the_rest_is_heard():
    from app.engine.album import lufs

    st = {"drums": _noise(0.12), "bass": _noise(0.05, seed=1), "guitar": _noise(0.03, seed=2), "piano": _noise(0.004, seed=3), "other": _noise(0.02, seed=4)}
    kinds = {k: k for k in st}
    P.join_quiet(st, kinds)
    assert set(st) == {"drums", "bass", "guitar", "other"} == set(kinds)
    was = lufs(st["other"], 44100) - lufs(st["drums"], 44100)
    P.lift_quiet(st, kinds, 44100)
    now = lufs(st["other"], 44100) - lufs(st["drums"], 44100)
    assert now > was + 5 and now > -9.5 and np.abs(sum(st.values())).max() <= 0.971


def _ready(monkeypatch, tmp_path):
    from app.engine import compose as CM, sidecar

    calls = {}

    def run(key, task, args, progress=None, **kw):
        calls["compose"] = args
        progress(1.0)
        return {"plan": {"caption": args["opening"] + " with a trumpet", "bpm": str(args["bpm"]), "timesignature": "4", "keyscale": "A minor"}, "codes": [1, 2, 3]}

    def song(args, folder, progress=None):
        calls["song"] = args
        folder.mkdir(parents=True, exist_ok=True)
        f = folder / "x.wav"
        sf.write(str(f), _noise(0.1).T, 44100)
        progress(1.0)
        return f

    monkeypatch.setattr(P, "workspace", lambda: tmp_path)
    monkeypatch.setattr(sidecar, "run", run)
    monkeypatch.setattr(CM, "song", song)
    monkeypatch.setattr(MK, "composer", lambda: "song_plan_17")
    return calls


def test_make_goes_from_plan_to_project(monkeypatch, tmp_path):
    calls = _ready(monkeypatch, tmp_path)

    def analyze(job):
        calls["job"] = job
        job.progress, job.project_id = 1.0, "p1"
        return "p1"

    monkeypatch.setattr(P, "analyze", analyze)
    seen = []
    r = MK.make({"preset": "Рок", "seed": 4, "seconds": 40}, lambda f, m=None: seen.append(f))
    assert r["pid"] == "p1" and r["live"] and r["song"] == "x.wav" and all(b >= a - 1e-6 for a, b in zip(seen, seen[1:]))
    assert calls["song"]["codes"] == [1, 2, 3] and calls["song"]["duration"] == 40 and "trumpet" in calls["song"]["prompt"]
    assert calls["job"].made["genres"] == ["rock"] and calls["job"].made["keyscale"] == "A minor"


def test_make_can_be_cancelled(monkeypatch, tmp_path):
    _ready(monkeypatch, tmp_path)
    ended = threading.Event()

    def analyze(job):
        while not job.cancel:
            ended.wait(0.02)
        ended.set()
        raise P.Cancelled()

    monkeypatch.setattr(P, "analyze", analyze)

    times = []

    def say(f, m=None):
        times.append(m)
        if times.count("Розкладаю запис на доріжки й ноти…") > 1:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        MK.make({"preset": "Рок", "seed": 4, "seconds": 40}, say)
    assert ended.wait(2)


def test_server_says_what_is_missing():
    from app import server as SV

    c, h = SV.app.test_client(), {"X-InkBeat": "1"}
    o = c.get("/api/make/options", headers=h).get_json()
    assert not o["ready"] and {x["key"] for x in o["need"]} == {"song", "song_plan_17"}
    assert c.post("/api/make", json={}, headers=h).status_code == 400


def test_song_receives_the_codes(monkeypatch, tmp_path):
    from app.engine import compose as CM

    got = {}
    monkeypatch.setattr(CM, "need", lambda k: None)
    monkeypatch.setattr(CM, "_song_run", lambda payload, out, title, want, progress=None: got.update(payload) or out)
    CM.song({"task": "text2music", "prompt": "x", "instrumental": True, "codes": [5, 6], "duration": 30}, tmp_path)
    assert got["codes"] == [5, 6] and json.dumps(got)
