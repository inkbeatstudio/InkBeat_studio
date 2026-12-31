import copy
from pathlib import Path

import pytest

from app.engine import ear as EA, producer as PD
from app.engine.arranger import engine as E, ideas as ID, profiles as PR

NEW = ("hiphop_old", "hiphop_new", "dnb_rave", "dnb_trap", "drumstep")


@pytest.mark.parametrize("text,want", [("хіп-хоп старої школи", "hiphop_old"), ("біт нової школи", "hiphop_new"), ("драмстеп", "drumstep"), ("дабстеп", "dubstep"), ("рейв драм-енд-бейс", "dnb_rave"), ("драм-енд-бейс", "dnb"), ("хіп-хоп", "hiphop")])
def test_new_genres_are_understood(text, want):
    assert PR.match(text) == want


def test_new_genres_make_songs():
    for g in NEW:
        lo, hi = PR.get(g)["bpm"]
        for seed in range(4):
            sp = E.generate({"profile": g, "seconds": 70, "seed": seed})
            assert sp["genre"] == g and not sp["report"]["issues"] and lo <= sp["bpm"] <= hi
            assert {"drums", "bass", "chords", "lead"} <= {t["role"] for t in sp["tracks"]}


def test_trap_verse_turns_into_a_fast_drop():
    from app.engine.arranger import grooves as G

    p = G.lanes("trapdnb", 172, 4, 3)["pats"]
    assert "x" == p[0]["s"][0][8] and p[0]["s"][0][4] == "." and p[2]["s"][0][4] == "x" and p[2]["s"][0][12] == "x"


def test_rock_has_two_guitars_and_no_organ():
    for seed in range(6):
        sp = E.generate({"profile": "rock", "seconds": 80, "seed": seed})
        by = {t["role"]: t for t in sp["tracks"]}
        assert by["chords"]["mix"]["pan"] == -0.8 and by["arp"]["mix"]["pan"] == 0.8 and by["arp"]["instrument_ref"]["program"] == 30
        assert all(t["instrument_ref"].get("preset") != "Орган" for t in sp["tracks"])
        near = {n["pitch"] for n in by["arp"]["notes"]}
        assert near <= {n["pitch"] for n in by["chords"]["notes"]} and sp["role_targets"]["arp"] == sp["role_targets"]["chords"]


def test_drums_are_not_crushed():
    for g in ("dnb", "rock", "trap", "ua_pop"):
        sp = E.generate({"profile": g, "seconds": 50, "seed": 1})
        fx = [f[0] for f in next(t for t in sp["tracks"] if t["role"] == "drums")["fx"]]
        assert "drive" not in fx and "transient" not in fx and ("comp" in fx) == (g != "dnb")


def _fake(monkeypatch, score):
    monkeypatch.setattr(EA, "ready", lambda: True)
    monkeypatch.setattr(ID, "ready", lambda: True)
    monkeypatch.setattr(ID, "level", lambda s, c=None: None)
    made = {}

    def preview(spec, out, cancel=None):
        made[str(out)] = copy.deepcopy(spec)
        Path(out).write_bytes(b"x")
        return 1.0

    monkeypatch.setattr(ID, "preview", preview)
    monkeypatch.setattr(EA, "hear", lambda files, genres=None: [{"joy": score(made[str(f)]), "clean": 7.0, "useful": 7.0, "score": score(made[str(f)])} for f in files])


def test_producer_keeps_only_what_helps(monkeypatch):
    sp = E.generate({"profile": "trap", "seconds": 50, "seed": 2})
    was = sp["role_targets"]["chords"]
    _fake(monkeypatch, lambda s: 7.0 + 0.1 * (s["role_targets"]["chords"] - was))
    r = PD.improve(sp, "ultimate")
    assert r["steps"][0]["what"] == "підняти акорди на 2,5 дБ" and len(r["steps"]) == 1 and r["after"]["score"] > r["before"]["score"]
    assert sp["role_targets"]["chords"] == round(was + 2.5, 1)
    _fake(monkeypatch, lambda s: 7.0)
    sp = E.generate({"profile": "trap", "seconds": 50, "seed": 2})
    old = copy.deepcopy(sp)
    r = PD.improve(sp, "studio")
    assert r["steps"] == [] and sp["tracks"] == old["tracks"] and PD.improve(sp, "fast") is None


def test_producer_may_change_the_voice_but_not_a_chosen_one(monkeypatch):
    sp = E.generate({"profile": "trap", "seconds": 50, "seed": 2})
    now = next(t for t in sp["tracks"] if t["role"] == "lead")["instrument_ref"]
    _fake(monkeypatch, lambda s: 7.0 + (next(t for t in s["tracks"] if t["role"] == "lead")["instrument_ref"] != now))
    r = PD.improve(copy.deepcopy(sp), "studio", {"lead"})
    assert r["steps"] == []
    r = PD.improve(sp, "studio")
    assert "іншим інструментом" in r["steps"][0]["what"] and next(t for t in sp["tracks"] if t["role"] == "lead")["instrument_ref"] != now


def test_genre_likeness():
    assert EA.likeness({"Drum and bass": 0.18, "Dubstep": 0.0}, ["dnb"]) == 1.0 and EA.likeness({"Rock music": 0.0}, ["rock"]) == 0.0 and EA.likeness({}, ["ballad"]) is None
    assert EA.likeness({"Drum and bass": 0.09, "Rock music": 0.09}, ["dnb", "rock"]) == 0.75
    known = {g for _, gs in EA.CLASSES.values() for g in gs}
    assert known <= set(PR.PROFILES) and set(NEW) <= known
    assert not EA.styles_ready() and EA.styles(["a.wav"]) is None
