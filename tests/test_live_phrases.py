import math

import numpy as np
import pytest
import soundfile as sf

from app.engine import phrases as PH
from app.engine.arranger import engine as E
from app.engine.arranger import phrase as PX
from app.engine.arranger import profiles as PR

ROWS = PH.catalog()["rows"]


@pytest.fixture()
def here(monkeypatch, tmp_path):
    monkeypatch.setattr(PH, "library", lambda: tmp_path)

    def raw(pid):
        r = ROWS[pid]
        f = tmp_path / f"{pid}.wav"
        if not f.exists():
            t = np.arange(int(r["beats"] * 60 / r["bpm"] * PH.SR)) / PH.SR
            f0 = 220 * 2 ** ((r["key"] - 9) / 12)
            env = np.exp(-3 * (t * r["bpm"] / 60 % 1))
            sf.write(str(f), (0.3 * env * np.sin(2 * np.pi * f0 * t)).astype("float32"), PH.SR)
        return f

    monkeypatch.setattr(PH, "raw", raw)
    monkeypatch.setattr("app.engine.creative._stretch_hq", lambda y, sr, f, s=0.0: np.stack([np.interp(np.linspace(0, y.shape[1] - 1, int(round(y.shape[1] * f))), np.arange(y.shape[1]), c) for c in y]).astype("float32"))
    return tmp_path


def test_every_phrase_can_be_named_and_used():
    assert len(ROWS) > 100 and all(g in PH.TASTE for g in PR.PROFILES)
    at = 0
    for r in ROWS.values():
        assert r["at"] == at and r["lic"] in PH.LICENSES and r["user"] and r["inst"] in PH.INST and 0 <= r["key"] < 12
        at += r["len"]
    c = PH.credit(next(iter(ROWS)))
    assert c["url"].startswith("https://freesound.org/s/") and c["user"] in PH.credits_text([c])


def test_every_genre_finds_its_phrases():
    for g, p in PR.PROFILES.items():
        got = PH.heroes([g], *p["bpm"], seed=3, authors=True)
        assert got, g
        assert all(ROWS[i]["lic"] == "cc0" for i in PH.heroes([g], *p["bpm"], seed=3))
    a, b = (PH.heroes(["lofi"], 72, 86, seed=s)[0] for s in (1, 1))
    assert a == b


def test_a_phrase_moves_to_the_key_and_tempo():
    r = {"key": 9, "mode": "minor", "bpm": 140, "beats": 16, "roots": [[9, 3], [5, 4], [0, 4], [7, 4]]}
    assert PH.shift(r, 0, "minor") == 3 and PH.shift(r, 0, "major") == 0 and PH.pace(140, 70)[1] == 0.5
    assert PH.chords(r, 140, 0, "minor", 8) == [[0, 2, 0, "m"], [2, 4, 8, ""], [4, 6, 3, ""], [6, 8, 10, ""]]


def test_notes_play_the_whole_phrase_again(here):
    pid = next(i for i, r in ROWS.items() if r["kind"] == "melody" and r["beats"] == 16)
    bpm = ROWS[pid]["bpm"]
    z = PH.cut(pid, bpm, 0)
    assert z["beats"] == 16 and [x["lo"] for x in z["zones"][::2]] == list(range(PH.LOW, PH.LOW + 16)) and all(x["fixed"] for x in z["zones"])
    notes = PH.straight(16, 0, 32)
    assert sum(n[1] for n in notes) == 32 and {n[2] for n in notes} == {PH.LOW + k for k in (0, 4, 8, 12)}
    cut = PH.breathing(notes, 5)
    assert len(cut) == len(notes) and sum(n[1] for n in cut) < 32 and [n[2] for n in cut] == [n[2] for n in notes]


def test_only_whole_bars_with_the_same_chord_change_places():
    loop = [[0, 4, 9, "m"], [4, 8, 5, ""], [8, 12, 9, "m"], [12, 16, 7, ""]]
    got = PH.turned(16, 0, 64, 3, loop)
    plain = PH.straight(16, 0, 64)
    assert got != plain and [n[:2] for n in got] == [n[:2] for n in plain]
    for n, k in zip(got, plain):
        assert n[2] == k[2] or {n[2] - PH.LOW, k[2] - PH.LOW} == {0, 8}
    assert PH.turned(16, 0, 64, 3, [[0, 4, 9, "m"], [4, 8, 5, ""], [8, 12, 0, ""], [12, 16, 7, ""]]) == plain


def test_my_own_loops_are_learned(monkeypatch, tmp_path):
    lib, folder = tmp_path / "lib", tmp_path / "loops"
    lib.mkdir(), folder.mkdir()
    monkeypatch.setattr(PH, "library", lambda: lib)
    sr, bpm = 44100, 120
    t = np.arange(int(2 * sr)) / sr
    bars = [np.exp(-1.5 * (t % 0.5)) * sum(np.sin(2 * np.pi * 440 * 2 ** ((m - 69) / 12) * t) for m in c) * 0.1 for c in ((57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62))]
    sf.write(str(folder / "my piano 120bpm.wav"), np.concatenate(bars), sr)
    sf.write(str(folder / "talk.wav"), np.zeros(sr * 3), sr)
    got = PH.learn([folder])
    assert got["mine"] == 1 and got["seen"] == 2
    row = next(iter(PH.mine()["rows"].values()))
    assert row["bpm"] == bpm and row["beats"] == 16 and row["inst"] == "keys" and row["lic"] == "own"
    assert [r for r, _ in row["roots"]][::2] == [9, 5, 0, 7]
    assert PH.raw(row["id"]).name == "my piano 120bpm.wav" and row["id"] in PH.rows()
    assert PH.credits_text([PH.credit(row["id"])]).count("piano") == 0
    assert PH.cut(row["id"], 120, 0)["beats"] == 16
    assert PH.learn([])["mine"] == 0


def test_a_project_is_only_notes(here):
    for g in ("trap", "ua_pop", "house", "rock"):
        q = PX.prepare({"preset": g, "seed": 3, "seconds": 45, "authors": True})
        s = E.generate(q)
        PX.dress(s)
        roles = {t["role"]: t for t in s["tracks"]}
        assert {"drums", "bass", "chords"} <= set(roles) and not {"pad", "arp", "counter"} & set(roles)
        assert roles["chords"]["instrument_ref"]["phrase"] and roles["chords"]["notes"] and s["credits"][0]["id"] == q["phrase"]["id"]
        want = PH.chords(ROWS[q["phrase"]["id"]], s["bpm"], s["key"]["tonic"], s["key"]["mode"], 8)
        assert s["chords"][0]["root"] == want[0][2]
        assert max(n["start_tick"] + n["duration_tick"] for n in roles["chords"]["notes"]) <= s["total_ticks"] + 20
        lo, hi = PR.PROFILES[g]["bpm"]
        assert lo <= s["bpm"] <= hi


def test_the_phrase_can_be_changed(here):
    pid = next(i for i, r in ROWS.items() if r["kind"] == "melody" and r["beats"] in (16, 32))
    base = {"id": pid, "bpm": ROWS[pid]["bpm"], "key": ROWS[pid]["key"], "mode": ROWS[pid]["mode"], "seed": 2, "sections": [{"kind": "intro", "start_bar": 0, "bars": 4}, {"kind": "chorus", "start_bar": 4, "bars": 8}]}
    a, b = PX.line(dict(base, way="as")), PX.line(dict(base, way="breath"))
    assert a["inst"]["type"] == "multi" and a["notes"] != b["notes"] and b["phrase"]["way"] == "breath"
    only = PX.line(dict(base, way="as", where="loud"))
    assert min(n[0] for n in only["notes"]) == 16
    with pytest.raises(ValueError):
        PX.line(dict(base, id="нема"))


def test_no_internet_is_said_plainly(monkeypatch, tmp_path):
    monkeypatch.setattr(PH, "library", lambda: tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    with pytest.raises(RuntimeError, match="інтернет"):
        PH.raw(next(iter(ROWS)))
    assert math.isclose(PH.pace(100, 200)[0], 0)
