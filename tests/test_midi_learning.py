import io
import json
import random
import threading
import zipfile

import mido
import numpy as np
import pytest


def midi(seed=0, bars=8, wide=False, drums=False, meter=None, bass_only=False, step=120, off=0):
    r = random.Random(seed)
    m = mido.MidiFile(ticks_per_beat=480)

    def track(name, ch, notes):
        t = mido.MidiTrack()
        m.tracks.append(t)
        t.append(mido.MetaMessage("track_name", name=name, time=0))
        if meter:
            t.append(mido.MetaMessage("time_signature", numerator=meter[0], denominator=meter[1], time=0))
        ev = sorted([(a, 1, p) for a, d, p in notes] + [(a + d, 0, p) for a, d, p in notes])
        last = 0
        for a, on, p in ev:
            t.append(mido.Message("note_on" if on else "note_off", channel=ch, note=p, velocity=90 if on else 0, time=a - last))
            last = a

    if drums:
        track("Drums", 9, [(i * 240, 60, 36 + 2 * (i % 2)) for i in range(bars * 8)])
    else:
        roots = [57, 53, 50, 52]
        if not bass_only:
            pool = [57, 64, 72, 60, 76, 69] if wide else [69, 71, 72, 74]
            track("Lead", 0, [(b * 1920 + s * step + (off * r.randrange(1, 60) if off else 0), step, r.choice(pool)) for b in range(bars) for s in ((0, 3, 6, 8, 11, 14) if wide else (0, 4, 8, 12))])
            track("Chords", 1, [(b * 1920, 1900, roots[b % 4] + x) for b in range(bars) for x in ((0, 3, 7) if b % 4 in (0, 2) else (0, 4, 7))])
        track("Bass", 2, [(b * 1920 + s * 480, 400, roots[b % 4] - 24) for b in range(bars) for s in range(4)])
    f = io.BytesIO()
    m.save(file=f)
    return f.getvalue()


@pytest.fixture()
def ml(tmp_path, monkeypatch):
    from app.engine.arranger import learn as LN, midilearn as ML

    monkeypatch.setattr(ML, "path", lambda: tmp_path / "m.json")
    monkeypatch.setattr(LN, "path", lambda: tmp_path / "l.json")
    ML._C.clear()
    return ML


def test_reader_finds_melody_key_and_chords():
    from app.engine.arranger import midiread as MR

    s = MR.parse(midi(1))
    assert (s["tonic"], s["mode"]) == (9, 1) and s["bars"] == 8 and len(s["mel"]) == 32
    assert [c[0] for c in s["chords"][::2]] == [0, 8, 5, 7] * 2
    short = MR.parse(midi(1, bars=2))
    assert short["bars"] == 8 and len(short["mel"]) == 32
    assert MR.parse(midi(1, bars=16), 2)["bars"] == 8


@pytest.mark.parametrize("raw", [midi(drums=True), midi(meter=(3, 4)), midi(bass_only=True), b"MThd", b"abc", midi(2, step=97, off=7, wide=True)])
def test_unsuitable_files_are_explained(ml, tmp_path, raw):
    f = tmp_path / "a.mid"
    f.write_bytes(raw)
    with pytest.raises(ValueError) as e:
        ml.add("rock", f)
    assert "Traceback" not in str(e.value) and len(str(e.value)) > 15


def test_archive_teaches_and_nothing_personal_stays(ml, tmp_path):
    f = tmp_path / "pack.zip"
    with zipfile.ZipFile(f, "w") as z:
        for i in range(4):
            z.writestr(f"Набір/Wide {i}.mid", midi(i, wide=True))
        z.writestr("Набір/Drums.mid", midi(drums=True))
        z.writestr("__MACOSX/x.mid", b"0")
        z.writestr("readme.txt", "hi")
    r = ml.add("rock", f)
    assert (r["ok"], r["same"], len(r["bad"])) == (4, 0, 1)
    assert ml.add("rock", f)["same"] == 4
    g = ml.guide("rock")
    assert g["n"] == 4 and np.array(g["gap"]).shape == (16, 33) and len(g["iv"]) == 25 and ml.guide("rock", 1)["gap"] == g["gap"] and any(ml.guide("rock", i)["aims"] for i in range(20))
    assert np.array(g["iv"])[[4, 5, 6, 18, 19, 20]].mean() > np.array(g["iv"])[[10, 11, 13, 14]].mean()
    assert ml.status()[0]["active"]
    with pytest.raises(ValueError):
        ml.add("auto", f)
    ml.remove("rock", ml.status()[0]["files"][0]["id"])
    assert ml.status()[0]["count"] == 3
    ml.remove("rock")
    assert ml.status() == [] and ml.guide("rock") is None


def test_learned_notes_change_new_melodies_and_can_be_switched_off(ml, tmp_path):
    from app.engine import arranger as AR
    from app.engine.arranger import learn as LN

    for i in range(6):
        f = tmp_path / f"{i}.mid"
        f.write_bytes(midi(i, wide=True))
        ml.add("rock", f)

    def leaps(on):
        LN.set_on(on)
        out = []
        for s in range(5):
            r = LN.enrich({"preset": "rock", "seconds": 80, "seed": s, "quality": "fast"}, "rock", s)
            assert ("midi" in r) == on
            sp = AR.generate(r)
            assert not sp["warnings"]
            ps = [n["pitch"] for n in next(t for t in sp["tracks"] if t["role"] == "lead")["notes"]]
            out.append(np.mean([abs(a - b) for a, b in zip(ps, ps[1:])]))
        return np.mean(out)

    assert leaps(True) > leaps(False) + 0.4


def test_short_phrases_do_not_break_the_score(ml, tmp_path):
    for i in range(3):
        f = tmp_path / f"{i}.mid"
        f.write_bytes(midi(i))
        ml.add("rock", f)
    goal = ml.aim(next(g for g in (ml.guide("rock", i) for i in range(40)) if g["aims"]), 3.0)
    for o in ([], [[0, 4, 24]], [[0, 4, 24], [4, 4, 26]], [[0, 4, 24], [4, 4, 26], [8, 4, 24]]):
        assert np.isfinite(ml.score(goal, o, [(0, 1)] * 16, False))


def test_learned_files_survive_a_new_network(ml, tmp_path, monkeypatch):
    for i in range(3):
        f = tmp_path / f"{i}.mid"
        f.write_bytes(midi(i, wide=True))
        ml.add("rock", f)
    monkeypatch.setattr(ml.TM, "mark", lambda: "other")
    got = [ml.guide("rock", i) for i in range(20)]
    assert any(g["aims"] for g in got) and not np.any(got[0]["gap"]) and ml.status()[0]["active"]


def test_every_genre_has_real_manners():
    from app.engine.arranger import profiles as PR, tunemodel as TM

    for g in PR.PROFILES:
        a = TM.aims(g, 1)
        assert a and len(a) == 2 and len(a[0][0]) == 6 and np.isfinite(a[0][1]).all()
        assert str(a) == str(TM.aims(g, 1))
    assert len({str(TM.aims("rock", s)) for s in range(40)}) > 25


def test_upload_route(ml, tmp_path, monkeypatch):
    from app import server as SV

    monkeypatch.setattr(SV.P, "workspace", lambda: tmp_path)
    c = SV.app.test_client()
    send = lambda g, n: c.post("/api/arrange/learn/midi", data={"genre": g, "files": [(io.BytesIO(midi(i)), n % i) for i in range(3)]})
    assert send("auto", "a%d.mid").status_code == 400 and send("trap", "a%d.txt").status_code == 400
    j = send("trap", "a%d.mid").get_json()["job"]
    for _ in range(600):
        x = c.get(f"/api/process/{j}").get_json()
        if x["status"] not in ("queued", "running"):
            break
        threading.Event().wait(0.05)
    assert x["status"] == "done" and x["result"]["ok"] == 3, json.dumps(x, ensure_ascii=False)[:500]
    assert c.get("/api/arrange/learn").get_json()["midi"][0]["count"] == 3
    assert c.post("/api/arrange/learn", json={"genre": "trap", "midi": True}).get_json()["midi"] == []
    assert not [x for x in (tmp_path / "_uploads").iterdir()]
