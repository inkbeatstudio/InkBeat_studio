from app.engine.arranger import engine as E
from app.engine.arranger import audio_score as AS
from app.engine.arranger import profiles as PR
from app.engine.arranger import stage as SG


def _ends(spec, role, part):
    return [n for t in spec["tracks"] if t["role"] == role for n in t["notes"] if part(n)]


def test_every_genre_announces_the_chorus():
    for g in PR.PROFILES:
        s = E.generate({"preset": g, "seconds": 90, "seed": 4})
        q = s["ppq"]
        for a, b in SG.edges(s):
            end = b["start_tick"]
            rise = _ends(s, "fx", lambda n: n["start_tick"] < end - q and n["start_tick"] + n["duration_tick"] > end - q)
            assert rise, g
            drums = _ends(s, "drums", lambda n: end - 2 * q <= n["start_tick"] + q // 12 < end)
            hits = [n for n in drums if n["pitch"] in SG.HITS]
            quiet = not [n for n in drums if n["start_tick"] + q // 12 >= end - q]
            assert quiet or len(hits) >= 2, g


def test_bass_breathes_before_the_chorus():
    spec = {"ppq": 960, "sections": [{"kind": "verse", "bars": 4, "start_tick": 0}, {"kind": "chorus", "bars": 4, "start_tick": 15360}]}
    got = SG.holes(spec, [[11520, 3840, 40, 90], [15360, 960, 40, 100]])
    assert got == [[11520, 3360, 40, 90], [15360, 960, 40, 100]]
    assert SG.holes(spec, [[11520, 960, 40, 90]]) == [[11520, 960, 40, 90]]


def test_transitions_are_loud_enough_even_when_not_heard_in_the_chorus():
    kit = {"engine": "synth", "pack": ["fxkit", "kit"]}
    row = lambda i, r, ref: {"id": i, "role": r, "instrument_ref": ref, "mix": {"vol": 0.0, "pan": 0}}
    spec = {"arch": "house", "tracks": [row("d", "drums", {}), row("c", "chords", {}), row("x", "fx", kit)]}
    a = AS.plan_balance(spec, {"d": -16.0, "c": -20.0})
    b = AS.plan_balance(spec, {"d": -16.0, "c": -20.0, "x": -45.0})
    assert a["tracks"]["x"]["to"] == b["tracks"]["x"]["to"] and a["tracks"]["d"]["to"] == b["tracks"]["d"]["to"]
    assert a["tracks"]["x"]["to"] > -12


def test_same_seed_gives_the_same_song():
    a, b = (E.generate({"preset": "rock", "seconds": 60, "seed": 9}) for _ in range(2))
    assert [t["notes"] for t in a["tracks"]] == [t["notes"] for t in b["tracks"]]
