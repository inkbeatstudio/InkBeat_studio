import json
import re
from pathlib import Path

import pytest

from app.engine.arranger import beatriff as BR, chops as CH, engine as E, mixplan as MP, profiles as PR, shape as SH, theory as T

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("text", ["хіп-хоп", "Хіп хоп про місто", "hip hop", "hip-hop beat", "hiphop", "олдскул біт"])
def test_hip_hop_is_a_genre_of_its_own(text):
    assert PR.match(text) == "hiphop"


def test_neighbour_genres_keep_their_words():
    assert PR.match("лоу-фай хіп-хоп") == "lofi" and PR.match("український реп") == "ua_rap" and PR.match("бум-бек") == "boombap"
    assert PR.match("поп-реп") == "ua_poprap" and PR.match("трап") == "trap" and PR.match("", "Хіп-хоп") == "hiphop"


def test_hip_hop_is_offered_in_the_interface():
    js = (ROOT / "app" / "ui" / "sgpresets.js").read_text(encoding="utf-8")
    assert 'cat: "rap", n: "Хіп-хоп"' in js
    assert '"Хіп-хоп":"Hip-hop"' in (ROOT / "app" / "ui" / "i18n_en.js").read_text(encoding="utf-8")


def _song(seed, **kw):
    return E.generate({"preset": "Хіп-хоп", "seconds": 100, "seed": seed, **kw})


def test_hip_hop_songs_have_a_beat_a_bass_and_a_loop():
    for seed in range(8):
        sp = _song(seed)
        by = {t["role"]: t["notes"] for t in sp["tracks"]}
        assert 84 <= sp["bpm"] <= 98 and len(by["drums"]) > 100 and len(by["bass"]) > 30 and len(by["chords"]) > 60
        assert sp["genre"] == "hiphop"


def test_the_sample_is_cut_and_stays_in_the_chord():
    for seed in range(12):
        sp = _song(seed)
        chords = next(t["notes"] for t in sp["tracks"] if t["role"] == "chords")
        shift = sp.get("modulation") or {}
        inside = total = 0
        for n in chords:
            c = next((c for c in sp["chords"] if c["start_tick"] <= n["start_tick"] + 40 < c["end_tick"]), None)
            if c is None or shift and n["start_tick"] >= shift["start_tick"]:
                continue
            total += 1
            inside += n["pitch"] % 12 in T.chord_pcs(c["root"], c["quality"])
        assert inside / total > 0.6, (seed, inside / total)


def test_verse_is_chopped_and_chorus_is_open():
    v, c = CH.plan(5, False, False), CH.plan(5, True, False)
    assert CH.WHOLE not in v and c.count(CH.WHOLE) == 2 and v[0] == v[2]
    for row in CH.CUTS + CH.TURNS:
        assert row[0][0] == 0 and all(a + n <= b for (a, _, n), (b, _, _) in zip(row, row[1:])) and row[-1][0] + row[-1][2] <= 16
        assert all(src <= at for at, src, _ in row)


def test_the_sampled_loop_opens_for_the_chorus():
    seen = 0
    for seed in range(12):
        sp = _song(seed)
        pts = CH.muffle(sp, "chords")
        assert CH.muffle(sp, "bass") == [] and all(b[0] >= a[0] for a, b in zip(pts, pts[1:]))
        if pts:
            seen += 1
            assert pts[-1][1] == CH.OPEN and min(p[1] for p in pts) >= 4000
            assert MP.automation(sp, "chords", sp["arch"])["cut"]
    assert seen >= 4


def test_every_song_has_even_parts_and_an_ending():
    for g in PR.PROFILES:
        for sec in (60, 110, 180, 260):
            for seed in range(3):
                sp = E.plan({"preset": g, "seconds": sec, "seed": seed})
                S = sp["sections"]
                bars = sum(x["bars"] for x in S)
                if sp["meter"]["numerator"] != 4 or bars < 24:
                    continue
                assert all(x["bars"] % 4 == 0 for x in S[:-1]), (g, sec, seed)
                assert S[-1]["kind"] == "outro" and 4 <= S[-1]["bars"] <= 12
                assert any(x["kind"] in SH.HOOK for x in S) and S[-2]["kind"] in SH.BIG + ("verse",)


def test_the_hook_arrives_in_time():
    for g in ("ua_pop", "hiphop", "trap", "house", "rock", "rnb"):
        late = []
        for seed in range(20):
            sp = E.plan({"preset": g, "seconds": 150, "seed": seed})
            t = 0
            for x in sp["sections"]:
                if x["kind"] in SH.HOOK:
                    break
                t += x["bars"] * 240 / sp["bpm"]
            late.append(t)
        assert max(late) < 62 and sorted(late)[10] < 48, (g, late)


def test_club_music_keeps_its_beat():
    for g in ("house", "techhouse", "techno", "trance", "deephouse"):
        share = []
        for seed in range(20):
            sp = E.plan({"preset": g, "seconds": 150, "seed": seed})
            act = E.active_roles(sp, PR.get(g))
            share.append(sum(x["bars"] for x in sp["sections"] if {"drums", "bass"} <= set(act[x["id"]]) and x["kind"] != "outro") / sum(x["bars"] for x in sp["sections"]))
        assert sum(share) / len(share) > 0.58, g


def test_asked_sections_are_left_alone():
    want = [{"kind": "verse", "bars": 7}, {"kind": "chorus", "bars": 13}, {"kind": "verse", "bars": 9}]
    sp = E.plan({"preset": "ua_pop", "seconds": 60, "seed": 1, "sections_exact": want})
    assert [(x["kind"], x["bars"]) for x in sp["sections"]] == [("verse", 7), ("chorus", 13), ("verse", 9)]


def test_second_voice_sings_from_the_second_chorus():
    hit = 0
    for seed in range(12):
        sp = E.generate({"preset": "ua_pop", "seconds": 150, "seed": seed})
        by = {t["role"]: t["notes"] for t in sp["tracks"]}
        for s in sp["sections"]:
            if s["kind"] != "chorus" or s["index"] < 2:
                continue
            lead = {n["start_tick"] // 60: n["pitch"] for n in by.get("lead", []) if s["start_tick"] <= n["start_tick"] < s["end_tick"]}
            low = [n for n in by.get("counter", []) if s["start_tick"] <= n["start_tick"] < s["end_tick"]]
            hit += sum(3 <= lead.get(n["start_tick"] // 60, 0) - n["pitch"] <= 24 for n in low) >= 6
    assert hit >= 6


def test_master_equalizer_sees_the_body_of_the_sound():
    js = (ROOT / "app" / "ui" / "arranger.js").read_text(encoding="utf-8")
    fn = js[js.index("async function arrMixRef"):js.index("function arrSmooth")]
    bands = re.findall(r'\{ type: "\w+", f: (\d+), g: [^}]+\}', fn)
    fq = json.loads(re.search(r"const FQ = (\[[^\]]+\]);", fn)[1])
    assert len(bands) == len(fq) == 10 and any(90 <= int(f) <= 130 for f in bands) and any(150 <= int(f) <= 320 for f in bands)
    used = {fx[1] for r in ("chords", "pad", "lead", "counter") for fx in MP.chain(r, "pop", {"engine": "synth", "preset": "x"}) if fx[0] == "eq"}
    assert used == {"Гармонія: тіло"}
