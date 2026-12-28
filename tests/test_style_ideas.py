import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_learn import ln, song


def rich(i, **kw):
    s = song(i, 118.0)
    s.update(key={"tonic": 9, "mode": "minor"}, chords=[[b * 4, b * 4 + 4, (9 + [0, 8, 3, 10][b % 4]) % 12, ["m", "", "", ""][b % 4]] for b in range(64)], height=58.0,
             tone={"curve": [float(-k) for k in range(28)], "lufs": -9.0 - i})
    s.update(kw)
    return s


def test_learned_songs_give_chords_mood_and_tone_in_a_new_key(ln):
    from app.engine import arranger as AR

    for i in range(4):
        ln.add("ua_pophouse", f"p{i}", rich(i))
    st = ln.status()
    assert st["style"] == 4 and st["style_ready"] and ln.pick(5) == "ua_pophouse"
    same = 0
    for seed in range(1, 13):
        req = ln.enrich({"preset": "ua_pophouse", "seconds": 110, "quality": "fast"}, "ua_pophouse", seed, True)
        assert req["mood"] == "dark" and "chords" not in req["reference"]
        spec = AR.generate(dict(req, seed=seed))
        assert not spec["warnings"], spec["warnings"]
        assert spec["tone"]["lufs"] == -10.5 and len(spec["tone"]["curve"]) == 28
        t = spec["key"]["tonic"] if "tonic" in spec["key"] else None
        ch = next(s for s in spec["sections"] if s["kind"] in ("chorus", "drop"))
        deg = [(c["root"] - t) % 12 for c in spec["chords"] if ch["start_tick"] <= c["start_tick"] < ch["end_tick"]][:4]
        same += deg == [0, 8, 3, 10]
    assert 4 <= same < 12


def test_same_song_learned_twice_counts_once_and_auto_finds_genre(ln):
    ln.add("trap", "a", rich(1))
    ln.add("ua_pophouse", "b", rich(1))
    assert ln.status()["style"] == 1
    ln.add("auto", "c", rich(2))
    assert ln.status()["style"] == 2 and not ln.status()["style_ready"] and ln.pick(1) is None


def test_ideas_are_different_and_the_chosen_one_becomes_the_song(tmp_path, monkeypatch):
    import soundfile as sf

    from app.engine import arranger as AR
    from app.engine.arranger import adapter as AD, ideas as ID

    if not ID.ready():
        pytest.skip("немає нативного рушія")
    monkeypatch.setattr(AD, "ensure_sounds", lambda *a, **k: [])
    monkeypatch.setitem(ID.POOL, "fast", 4)
    req = {"preset": "ua_poprap", "seconds": 100, "quality": "fast", "sound": "light"}
    got = ID.make(req, 11, lambda r, f="main", s=0: ID.flavored(r, "ua_poprap", f, s), [], tmp_path, 3)
    assert len({x["seed"] for x in got}) == 3
    for x in got:
        y, sr = sf.read(tmp_path / x["file"])
        assert 8 < len(y) / sr < 34 and 0.3 < np.abs(y).max() < 1.0
        assert -16 < 20 * np.log10(np.sqrt((y ** 2).mean())) < -7
    assert len({(x["chords"], x["lead"]) for x in got}) == 3 and [x["flavor"] for x in got] == ["main", "drive", "deep"]
    same = ID.flavored(dict(req, seed=got[1]["seed"]), "ua_poprap", got[1]["flavor"], got[1]["shift"])
    a = AR.generate(same)
    b = AR.generate_best(same, [], 1)
    assert [t["notes"] for t in a["tracks"]] == [t["notes"] for t in b["tracks"]]
    assert round(b["bpm"]) == got[1]["bpm"] and b["key"]["name"] == got[1]["key"]


def test_tone_table_matches_the_mixer_and_match_moves_towards_target():
    import re

    from app.engine.arranger import tone as TN

    js = (ROOT / "app" / "ui" / "arranger.js").read_text(encoding="utf-8")
    blk = js[js.index("const ARG_REF = {"):]
    rows = dict(re.findall(r"(\w+): \{ lufs: -?[\d.]+, style: \"\w+\", c: (\[\[.*?\]\]) \}", blk[:blk.index("\n};")]))
    assert {k: eval(v) for k, v in rows.items()} == TN.TARGET
    y = np.random.default_rng(1).normal(0, 0.1, (2, 44100 * 6)).astype("float32")
    want = TN.target("trap")
    gap = lambda c: float(np.abs(np.array(c) - np.array(want)).mean())
    assert gap(TN.curve(TN.match(y, 44100, want), 44100)) < gap(TN.curve(y, 44100)) - 2


def test_my_style_request_and_connection_check(monkeypatch):
    from app import server as SV
    from app.engine.arranger import learn as LN, registry as RG

    monkeypatch.setattr(LN, "pick", lambda seed: "trap" if seed % 2 else "house")
    got, mine = SV._style({"preset": "my_style", "seed": 3})
    assert mine and got["preset"] == "trap" and got["seed"] == 3
    monkeypatch.setattr(LN, "pick", lambda seed: None)
    got, mine = SV._style({"preset": "my_style"})
    assert not mine and got["surprise"] and "preset" not in got
    calls = []
    monkeypatch.setattr(RG, "enabled", lambda: True)
    monkeypatch.setattr(RG, "_post", lambda path, data, t: calls.append((path, data)) or RG._NET.update(online=True))
    monkeypatch.setitem(RG._NET, "online", None)
    RG.ping()
    assert calls == [("/v1/health", None)] and RG._NET["online"] is True
