import itertools
import random
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from app.engine import living as LV, polish as PO
from app.engine.arranger import engine as E, fusion as FU, profiles as PR

UI = Path(__file__).resolve().parents[1] / "app" / "ui"


@pytest.mark.parametrize("text,want", [("хіп-хоп + трап", ["hiphop", "trap"]), ("хіп хоп і трап", ["hiphop", "trap"]), ("суміш трапу, хаусу та фонку", ["trap", "house", "phonk"]),
                                       ("український поп-хіт з елементами трапу", ["ua_pop", "trap"]), ("r&b and house", ["rnb", "house"]), ("drum & bass x metal", ["dnb", "metal"])])
def test_mix_is_understood_from_words(text, want):
    assert FU.named(text) == want


@pytest.mark.parametrize("text", ["трап з піаніно", "поп-рок", "drum & bass", "техно хаус", "рок з епічним оркестром", "лоу-фай хіп-хоп", "реп про дощ і хаос", "сумний реп з гітарою", ""])
def test_one_genre_stays_one(text):
    assert FU.named(text) == []


def test_each_genre_gives_its_part():
    a, b, p = PR.get("hiphop"), PR.get("trap"), FU.fuse("hiphop", ["trap"])
    assert p["drums"] == a["drums"] and p["arch"] == a["arch"] and p["hats"] == b["drums"]
    assert p["bass"] == b["bass"] and p["chords"] == b["chords"] and p["alts"]["bass"] == b["alts"]["bass"]
    assert p["name"] == f"{a['name']} + {b['name']}"
    t = FU.fuse("house", ["rnb", "ethno"])
    assert t["lead"] == PR.get("ethno")["lead"] and t["bass"] == PR.get("rnb")["bass"] and t["alts"]["lead"] == PR.get("ethno")["alts"]["lead"]
    assert FU.fuse("rock", []) == PR.get("rock") and FU.fuse("rock", ["rock"]) == PR.get("rock")


def test_tempo_suits_both():
    for a, b in itertools.permutations(PR.PROFILES, 2):
        lo, hi = FU.tempo(tuple(PR.get(a)["bpm"]), tuple(PR.get(b)["bpm"]))
        x, y = PR.get(a)["bpm"]
        assert x - 2 <= lo <= hi <= y + 2, (a, b)


def test_any_mix_makes_a_song():
    r = random.Random(7)
    for i in range(40):
        g = r.sample(list(PR.PROFILES), r.choice((2, 2, 3)))
        sp = E.generate({"genres": g, "seconds": 60, "seed": i})
        assert sp["genre"] == g[0] and sp["fusion"] == g[1:] and not sp["report"]["issues"], g
        assert {"drums", "bass"} & {t["role"] for t in sp["tracks"]} or "cinematic" in g or "chillout" in g


def test_mix_repeats_and_single_genre_is_untouched():
    a = E.generate({"genres": ["Хіп-хоп", "Трап"], "seconds": 60, "seed": 3})
    b = E.generate({"genres": ["hiphop", "trap"], "seconds": 60, "seed": 3})
    assert [t["notes"] for t in a["tracks"]] == [t["notes"] for t in b["tracks"]]
    x = E.generate({"genres": ["Рок"], "preset": "Рок", "seconds": 60, "seed": 3})
    y = E.generate({"preset": "Рок", "seconds": 60, "seed": 3})
    assert "fusion" not in y and [t["notes"] for t in x["tracks"]] == [t["notes"] for t in y["tracks"]]


def test_live_sound_knows_the_mix():
    a = LV.request({"genre": "hiphop", "melody": "guide"}, {"fusion": ["trap"]})
    assert "hip hop and hard modern trap fusion" in a["prompt"] and "808" in a["prompt"] and a["prompt"].isascii()
    assert LV.request({"genre": "phonk", "melody": "guide"}, {"fusion": ["house"]})["denoise"] <= LV.CALM["phonk"]


def test_understand_and_request_accept_a_mix():
    from app import server as SV

    c, h = SV.app.test_client(), {"X-InkBeat": "1"}
    r = c.post("/api/arrange/understand", json={"genres": ["Хіп-хоп", "Трап"]}, headers=h).get_json()
    assert r["genre_id"] == "hiphop" and [x["id"] for x in r["fusion"]] == ["hiphop", "trap"]
    assert c.post("/api/arrange/understand", json={"prompt": "рок"}, headers=h).get_json()["fusion"] == []
    assert SV._arr_req({"genres": ["a", "b", "c", "d"]})["genres"] == ["a", "b", "c"] and SV._arr_req({"genres": "x"})["genres"] == []
    assert "/ui/genremix.js" in (UI / "index.html").read_text(encoding="utf-8")


def test_master_is_even_and_safe():
    sr = 44100
    t = np.arange(sr * 8) / sr
    beat = (np.sin(2 * np.pi * 70 * t) * np.exp(-6 * (t % 0.5)))[:, None]
    air = np.random.default_rng(0).normal(0, 0.02, (len(t), 2))
    y = (0.5 * beat + air).astype(np.float32)
    assert np.abs(sum(PO.bands(y, sr)) - y).max() < 1e-3
    z = PO.master(y, sr)
    assert z.shape == y.shape and np.abs(z).max() <= PO.TOP + 1e-6 and np.isfinite(z).all()
    low = lambda v: np.percentile(PO._level((PO.bands(v, sr)[0] ** 2).mean(1), sr, 0.09), [20, 90])
    a, b = low(y), low(PO.knead(y, sr))
    assert b[1] - b[0] < a[1] - a[0]
    assert not PO.master(np.zeros((sr * 2, 2), np.float32), sr).any()


def test_takes_are_made_and_the_best_is_first(tmp_path, monkeypatch):
    src = tmp_path / "s.wav"
    sf.write(src, np.random.default_rng(0).normal(0, 0.1, 22050 * 6), 22050)
    seeds = []

    def make(a, folder, progress):
        seeds.append(a["seed"])
        out = folder / f"{len(seeds)}.wav"
        sf.write(out, sf.read(src)[0], 22050)
        return out

    monkeypatch.setattr(LV, "listen", lambda files: [0.0, 0.2, 0.1])
    rows = LV.create({"denoise": 0.6, "level": "live", "melody": "guide", "seed": 4}, tmp_path, src, make, takes=9)
    assert [r["path"].name for r in rows] == ["2.wav", "3.wav", "1.wav"] and len(set(seeds)) == 3
    monkeypatch.setattr(LV, "listen", lambda files: None)
    assert len(LV.create({"denoise": 0.6, "seed": None}, tmp_path, src, make, takes=2)) == 2


def test_verse_and_chorus_can_be_different_genres():
    q = {"genres": ["rnb", "house"], "seconds": 90, "seed": 4}
    a, b = E.generate(dict(q, mix_way="turns")), E.generate(q)
    assert a["fusion_way"] == "turns" and b["fusion_way"] == "blend"
    beat = a["ppq"]
    kicks = [n["start_tick"] for t in a["tracks"] if t["role"] == "drums" for n in t["notes"] if n["pitch"] in (35, 36)]
    def four(kind):
        s = next(x for x in a["sections"] if x["kind"] == kind)
        bars = range(s["start_tick"], s["end_tick"] - beat * 4, beat * 4)
        return sum(all(any(abs(k - (at + i * beat)) < beat / 8 for k in kicks) for i in range(4)) for at in bars) / max(1, len(bars))
    assert four("chorus") > four("verse")
    assert [FU.owner(k, ["a", "b", "c"]) for k in ("verse", "chorus", "bridge")] == ["a", "b", "c"]
    assert FU.owner("bridge", ["a", "b"]) == "a"


def test_turns_share_a_tempo_fair_to_both():
    assert 100 <= sum(FU.meet(["hiphop", "house"])) / 2 <= 110
    for a, b in itertools.permutations(PR.PROFILES, 2):
        lo, hi = FU.meet([a, b])
        at = (lo + hi) / 2
        for g in (a, b):
            mid = sum(PR.get(g)["bpm"]) / 2
            assert min(max(at / (mid * k), mid * k / at) for k in (0.5, 1, 2)) < 1.27, (a, b, lo, hi)


def test_way_and_roles_come_from_the_request():
    assert FU.way({"prompt": "куплет хіп-хоп, приспів хаус"}) == "turns" and FU.way({"prompt": "хіп-хоп + трап"}) == "blend"
    p = FU.fuse("hiphop", ["trap"], {"bass": "hiphop", "drums": "trap"})
    assert p["bass"] == PR.get("hiphop")["bass"] and p["drums"] == PR.get("trap")["drums"] and p["arch"] == PR.get("hiphop")["arch"]
    assert FU.roles({"mix_roles": {"bass": "Трап", "lead": "rock", "x": "trap"}}, ["hiphop", "trap"]) == {"bass": "trap"}
    r = random.Random(11)
    for i in range(24):
        g = r.sample(list(PR.PROFILES), r.choice((2, 3)))
        sp = E.generate({"genres": g, "seconds": 60, "seed": i, "mix_way": r.choice(("blend", "turns")), "mix_roles": {k: r.choice(g) for k in FU.SAY}})
        assert not sp["report"]["issues"], g


def _song(tmp_path, sr=22050):
    t = np.arange(sr * 32) / sr
    f = tmp_path / "s.wav"
    sf.write(str(f), np.stack([0.2 * np.sin(2 * np.pi * 220 * t)] * 2, 1), sr)
    return f


def _meta():
    kinds = [("verse", 0, 8), ("chorus", 8, 16), ("verse", 16, 24), ("chorus", 24, 32)]
    return {"fusion": ["trap"], "fusion_way": "turns", "ppq": 960, "sections": [{"kind": k, "start_tick": a * 1920, "end_tick": b * 1920} for k, a, b in kinds]}


def test_live_sound_takes_turns(tmp_path):
    src = _song(tmp_path)
    a = LV.request({"genre": "hiphop", "melody": "guide", "bpm": 120, "seed": 1}, _meta())
    assert [t["spans"] for t in a["turns"]] == [[[0, 8], [16, 24]], [[8, 16], [24, 32]]]
    assert "hip hop" in a["turns"][0]["prompt"] and "trap" in a["turns"][1]["prompt"]
    seen = []

    def make(args, folder, say):
        x, sr = sf.read(args["src"], always_2d=True)
        seen.append(len(x) / sr)
        t = np.arange(int(len(x) / sr * 48000)) / 48000
        f = folder / f"m{len(seen)}.wav"
        sf.write(str(f), np.stack([0.2 * np.sin(2 * np.pi * (440 if "808" in args["prompt"] else 330) * t)] * 2, 1), 48000)
        return f

    out = LV.braid(make, a["turns"], a["beat"])(dict(a, src=str(src)), tmp_path, lambda f: None)
    y, sr = sf.read(str(out), always_2d=True)
    assert abs(len(y) / sr - 32) < 0.01 and sum(seen) < 32 * 1.3 and not list((tmp_path / "_src").glob("*"))
    for at, hz in ((3, 330), (12, 440), (20, 330), (28, 440)):
        z = np.abs(np.fft.rfft(y[at * sr:(at + 1) * sr, 0]))
        assert abs(int(z.argmax()) - hz) <= 1
    assert np.abs(y).max() < 0.45


def test_turns_need_a_clear_form():
    ok = _meta()
    assert not LV.spans(dict(ok, genre="hiphop", fusion_way="blend"), 0.5) and not LV.spans(dict(ok, genre="hiphop", sections=[{"kind": "verse"}]), 0.5)
    assert not LV.spans(dict(ok, genre="hiphop", sections=ok["sections"][:1]), 0.5) and "turns" not in LV.request({"genre": "hiphop"}, dict(ok, fusion_way=None))


def test_each_genre_brings_its_own_instruments():
    sp = E.generate({"genres": ["rock", "techno"], "seconds": 80, "seed": 5, "mix_way": "turns"})
    by = {t["id"]: t for t in sp["tracks"]}
    assert by["arr_chords"]["instrument_ref"].get("program") == 30 and by["arr_chords_2"]["instrument_ref"].get("engine") == "synth" and by["arr_arp"]["mix"]["pan"] == 0.8
    own = FU.split(sp)
    for t in sp["tracks"]:
        if t["role"] != "fx":
            spans = own["techno" if t["id"].endswith("_2") else "rock"]
            assert t["notes"] and all(any(a <= n["start_tick"] < b for a, b in spans) for n in t["notes"])
    assert all(not t["id"].endswith("_2") for t in E.generate({"genres": ["rock", "techno"], "seconds": 60, "seed": 5})["tracks"])
    js = (UI / "arranger.js").read_text(encoding="utf-8")
    assert "g.arr.spans" in js


def test_ducking_follows_its_own_drums(tmp_path):
    from app.engine.arranger import adapter as AD

    sp = E.generate({"genres": ["rock", "techno"], "seconds": 60, "seed": 5, "mix_way": "turns"})
    gens, tracks = AD.gens_and_tracks(sp, tmp_path, [], 0.5, 200)
    import json

    assert "arr_drums_2" in json.dumps(tracks["arr_bass_2"]["fx"]) and "arr_drums_2" not in json.dumps(tracks["arr_bass"]["fx"])
    assert next(g for g in gens if g["id"] == "arr_bass_2")["arr"]["spans"]
