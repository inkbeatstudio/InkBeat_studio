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
    assert "hip hop and dark trap fusion" in a["prompt"] and "808" in a["prompt"] and a["prompt"].isascii()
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
