import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def ln(tmp_path, monkeypatch):
    from app.engine.arranger import learn as LN

    monkeypatch.setattr(LN, "path", lambda: tmp_path / "learned.json")
    return LN


def song(i, bpm=142.0):
    kinds = [("intro", 4, 0.4), ("verse", 16, 0.6), ("chorus", 8, 1.0), ("verse", 16, 0.65), ("chorus", 16, 1.0), ("outro", 4, 0.3)]
    beat = [[0, 36, 110], [8, 38, 105], [10 + i % 3, 36, 96], [16, 36, 110], [24, 38, 105]]
    line = [[0, 6, 0, 108], [6, 4, 0, 90], [10 + i % 3, 4, 7, 96], [16, 8, 0, 108], [24, 8, 0, 100]]
    on = ["bass", "chords", "drums", "lead"]
    return {"title": f"Пісня {i}", "bpm": bpm + i, "bpb": 4, "sections": [{"kind": k, "bars": b, "energy": e, "roles": on if k in ("verse", "chorus") else ["chords"]} for k, b, e in kinds],
            "roles": on, "kinds": {"drums": 1, "bass": 1}, "beat": [beat if k in ("verse", "chorus") else None for k, _, _ in kinds],
            "bass": [line if k in ("verse", "chorus") else None for k, _, _ in kinds], "groove": {"0": 0.0, "2": 0.02, "8": 0.03}, "levels": {"bass": 2.0, "chords": -5.0, "lead": -4.0}, "seconds": 108.0}


def test_genre_needs_three_songs_and_can_be_switched_off(ln):
    req = {"preset": "Трап", "seconds": 110}
    for i in range(2):
        ln.add("trap", f"p{i}", song(i))
    assert ln.enrich(req, "trap", 5) == req and not ln.status()["genres"][0]["active"]
    ln.add("trap", "p2", song(2))
    assert ln.status()["genres"][0]["active"] and "reference" in ln.enrich(req, "trap", 5)
    assert ln.enrich(req, "house", 5) == req
    ln.set_on(False)
    assert ln.enrich(req, "trap", 5) == req
    ln.set_on(True)
    ln.remove("trap", "p0")
    assert ln.status()["genres"][0]["count"] == 2
    with pytest.raises(ValueError):
        ln.add("нема", "p", song(0))


def test_learned_song_uses_rhythm_groove_and_levels_with_new_notes(ln):
    from app.engine import arranger as AR

    for i in range(4):
        ln.add("trap", f"p{i}", song(i))
    shapes = set()
    for seed in range(1, 9):
        req = ln.enrich({"preset": "Трап", "seconds": 110, "quality": "fast"}, "trap", seed)
        assert 136 <= req["bpm"] <= 148 and not req["reference"].get("chords")
        spec = AR.generate(dict(req, seed=seed))
        assert not spec["warnings"], spec["warnings"]
        by = {t["role"]: t for t in spec["tracks"]}
        assert {"drums", "bass", "lead", "chords"} <= set(by)
        bar, s16 = 4 * spec["ppq"], spec["ppq"] // 4
        sec = next(s for s in spec["sections"] if s["kind"] == "chorus")
        got = sorted({round((n["start_tick"] - sec["start_tick"]) / s16) for n in by["bass"]["notes"] if sec["start_tick"] <= n["start_tick"] < sec["start_tick"] + bar - s16 // 2})
        assert got[:2] == [0, 6] and got[2] in (10, 11, 12)
        shapes.add(tuple(got))
        roots = {(c["root"] + iv) % 12 for c in spec["chords"] for iv in (0, 7)}
        mod = spec.get("modulation")
        assert mod or all(n["pitch"] % 12 in roots for n in by["bass"]["notes"] if sec["start_tick"] <= n["start_tick"] < sec["start_tick"] + bar)
        assert max(n["start_tick"] + n["duration_tick"] for t in spec["tracks"] for n in t["notes"]) <= spec["total_ticks"] + bar
        assert spec["role_targets"]["bass"] == pytest.approx(-0.5, abs=0.01)
    assert len(shapes) > 1


def test_levels_never_break_the_balance(ln):
    from app.engine.arranger import reference as REF
    from app.engine.arranger.mixplan import TARGET_DB

    t = REF.role_targets({"bass": 9.0, "perc": -24.0, "pad": 9.0, "drums": 5.0, "zzz": 1})
    assert set(t) == {"bass", "perc", "pad"} and all(abs(t[k] - TARGET_DB[k]) <= 3.0 for k in t)


def test_bass_and_groove_are_read_from_notes():
    from app.engine.arranger import reference as REF

    sec = [{"start": 0.0, "end": 32.0, "bars": 8}]
    chords = [{"start": b * 4.0, "end": b * 4 + 4.0, "root": (9, 5)[b % 2], "label": "x"} for b in range(8)]
    notes = [[b * 4 + x, 0.9, 33 + (0 if b % 2 == 0 else -4) + up, 100] for b in range(8) for x, up in ((0.0, 0), (1.5, 0), (2.5, 7))]
    assert [x[:3] for x in REF._bass(notes, sec, chords, 4)[0]] == [[0, 4, 0], [6, 4, 0], [10, 4, 7]]
    hats = [[b * 4 + i * 0.5 + (0.02 if i % 2 else 0.0), 0.1, 42, 90] for b in range(16) for i in range(8)]
    g = REF._groove(hats, 0.0, 0.5, 4)
    assert g["0"] == 0 and g["2"] == pytest.approx(0.04, abs=0.002) and g["4"] == 0
    assert REF._groove(hats, 0.0, 1.0, 4) == {}
    kick = [[b * 4 + x, 0.1, p, 100] for b in range(8) for x, p in ((0.0, 36), (2.0, 38), (2.5 + (b % 2) * 0.5, 36))]
    beat = REF._beat(kick, sec, 4)[0]
    assert [x[0] for x in beat if x[1] == 36] == [0, 10, 16, 28]
    late = [x for x in kick if x[0] % 4]
    assert REF._beat(late, sec, 4) == [None]
    form = [{'kind': 'verse', 'bars': 4, 'roles': ['pad']}, {'kind': 'chorus', 'bars': 16, 'roles': ['drums', 'bass']}, {'kind': 'verse', 'bars': 8, 'roles': ['pad']}]
    REF._edges(form)
    assert [x['kind'] for x in form] == ['intro', 'chorus', 'outro']


def test_learning_endpoints(ln, monkeypatch, tmp_path):
    import io
    import time

    import app.server as SV
    from app.engine.arranger import reference as REF

    host = {"Host": "127.0.0.1:8760"}
    own = dict(host, Origin="http://127.0.0.1:8760")
    c = SV.app.test_client()
    c.get("/", headers=host)
    monkeypatch.setattr(SV, "_pdir", lambda pid: tmp_path)
    monkeypatch.setattr(REF, "analyse", lambda pid: song(int(pid[-1])))
    assert c.post("/api/arrange/learn", json={"genre": "trap", "pids": []}, headers=own).status_code == 400
    job = c.post("/api/arrange/learn", json={"genre": "trap", "pids": ["a1", "a2", "a3"]}, headers=own).get_json()["job"]
    for _ in range(100):
        j = c.get(f"/api/process/{job}", headers=own).get_json()
        if j["status"] != "running":
            break
        time.sleep(0.02)
    assert j["status"] == "done", j
    r = c.get("/api/arrange/learn", headers=own).get_json()
    assert r["genres"][0]["count"] == 3 and r["genres"][0]["active"] and len(r["all"]) > 30
    queued = []
    monkeypatch.setattr(SV.QUEUE, "put", queued.append)
    r = c.post("/api/arrange/learn/files", data={"genre": "trap", "files": [(io.BytesIO(b"x"), "нова.wav")]}, headers=own).get_json()
    assert len(r["jobs"]) == 1 and queued[0].learn == "trap" and len(ln.pending()) == 1
    queued[0].status, queued[0].project_id = "done", "a4"
    SV._learn_done(queued[0])
    SV.JOBS.pop(queued[0].id, None)
    assert ln.status()["genres"][0]["count"] == 4 and not ln.pending()
