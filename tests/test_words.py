import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.arranger import command as C, engine as E, grooves as G, variants as V

UI = ROOT / "app" / "ui"
TRACKS = [{"id": "d", "role": "drums", "name": "Барабани", "inst": "Трап"}, {"id": "b", "role": "bass", "name": "Бас", "inst": "808 з глайдом"},
          {"id": "c", "role": "chords", "name": "Акорди", "inst": "Salamander Grand Piano — Рояль"}, {"id": "l", "role": "lead", "name": "Мелодія", "inst": "Соло-скрипка"},
          {"id": "k", "role": "counter", "name": "Контрмелодія", "inst": "Flute"}]
SECS = [{"i": i, "kind": k} for i, k in enumerate(["intro", "verse", "prechorus", "chorus", "verse", "chorus", "outro"])]


@pytest.mark.parametrize("text,want", [
    ("зроби бас гучнішим", [("vol", ["b"], None)]), ("прибери флейту", [("off", ["k"], None)]), ("додай напруги перед приспівом", [("tension", [], [3, 5])]),
    ("бас і ударні трохи тихіше", [("vol", ["b", "d"], None)]), ("у другому куплеті прибери ударні", [("off", ["d"], [4])]),
    ("у приспіві мелодію гучніше, а акорди тихіше", [("vol", ["l"], [3, 5]), ("vol", ["c"], [3, 5])]), ("заміни скрипку на саксофон", [("inst", ["l"], None)]),
    ("інша мелодія в приспіві", [("regen", ["l"], [3, 5])]), ("трохи швидше", [("tempo", [], None)]), ("вище на два тони", [("key", [], None)]),
    ("make the bass louder and remove the flute", [("vol", ["b"], None), ("off", ["k"], None)]), ("a different melody in the chorus", [("regen", ["l"], [3, 5])]),
    ("останній приспів потужніший", [("power", [], [5])]), ("плавне закінчення", [("fade", [], [6])]), ("скасуй", [("undo", [], None)])])
def test_commands(text, want):
    r = C.parse(text, TRACKS, SECS)
    assert [(o["op"], o["ids"], o["sec"]) for o in r["ops"]] == want and not r["unknown"]


def test_command_values_scope_and_unknown():
    one = lambda t, **k: C.parse(t, TRACKS, SECS, **k)["ops"][0]
    assert one("бочку гучніше на 2 дб")["db"] == 2 and one("бочку гучніше на 2 дб")["pads"] == [35, 36]
    assert one("темп 128")["bpm"] == 128 and one("тональність ля мінор")["to"] == "A minor" and one("нижче на 3 півтони")["semis"] == -3
    assert one("зроби бас гучнішим", scope=[1])["sec"] == [1] and one("додай скрипку")["voices"] == ["violin"]
    assert C.parse("зроби красиво", TRACKS, SECS) == {"ops": [], "unknown": ["зроби красиво"]}
    assert C.parse("прибери вокал", TRACKS, SECS)["unknown"] and C.parse("", TRACKS, SECS)["ops"] == []


def test_every_example_is_understood():
    js = (UI / "words.js").read_text(encoding="utf-8")
    ideas = re.findall(r'"([^"]+)"', re.search(r"const WB_IDEAS = \[(.+?)\];", js).group(1))
    en = (UI / "i18n_en.js").read_text(encoding="utf-8")
    table = json.loads(re.search(r"I18N_EN = (\{.+\});", en, re.S).group(1)) if re.search(r"I18N_EN = (\{.+\});", en, re.S) else {}
    assert len(ideas) >= 8
    for x in ideas:
        for t in filter(None, (x, table.get(x))):
            r = C.parse(t, TRACKS, SECS)
            assert r["ops"] and not r["unknown"], t


def test_section_variant_changes_only_that_section():
    spec = E.generate({"preset": "Трап", "seconds": 90, "seed": 21})
    sec = next(s for s in spec["sections"] if s["kind"] in ("chorus", "drop"))
    ppq = spec["ppq"]
    old = [[t["role"], [[n["start_tick"] / ppq, n["pitch"]] for n in t["notes"] if sec["start_tick"] <= n["start_tick"] < sec["end_tick"]]] for t in spec["tracks"]]
    parts = V.best(spec, ["lead", "bass", "drums"], [sec["id"]], 5, None, 6, [old])
    assert {p["role"] for p in parts} == {"lead", "bass", "drums"}
    for p in parts:
        assert p["notes"] and all(sec["start_tick"] <= n[0] < sec["end_tick"] for n in p["notes"])
    was = {(round(a * 4), b) for a, b in dict(old)["lead"]}
    new = V._grid(next(p["notes"] for p in parts if p["role"] == "lead"), ppq)
    assert V._same(was, new) < 0.6
    assert V.voice_ref("violin")["program"] == 40 and V.voice_ref("choir") and V.voice_ref("немає") is None


def test_learned_beats_cover_genres():
    fam = G._loops()
    assert {"dnb", "halftime", "breaks", "garage", "dembow", "afro", "drill", "phonk", "boombap", "lofi", "pop", "cine", "trap", "house", "techno"} <= set(fam)
    for style in ("halftime", "garage", "dembow", "afro", "drill", "phonk", "lofi", "pop", "cine", "breaks", "dnb"):
        bpm = {"dnb": 174, "halftime": 142, "drill": 142, "phonk": 135, "garage": 132, "breaks": 130, "dembow": 95, "afro": 105, "lofi": 80, "pop": 112, "cine": 110}[style]
        got = {json.dumps({k: v for k, v in p.items() if not k.startswith("_")}, sort_keys=True) for s in range(60) for p in G.lanes(style, bpm, 4, s)["pats"]}
        assert len(got) >= 12, style
    notices = (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert "Freesound Loop Dataset" in notices and "HH-LFBB" not in notices


def test_words_ui_wiring():
    idx = (UI / "index.html").read_text(encoding="utf-8")
    js = (UI / "words.js").read_text(encoding="utf-8")
    assert idx.index("/ui/native.js") < idx.index("/ui/words.js") < idx.index("/ui/simple.js")
    assert "//" not in js.replace("://", "") and "/*" not in js
    for op in ("vol", "power", "off", "on", "solo", "tone", "low", "space", "pan", "shift", "tempo", "key", "inst", "add", "regen", "dense", "tension", "fade"):
        assert f'"{op}"' in js, op
    arr = (UI / "arranger.js").read_text(encoding="utf-8")
    assert "arrFold(g);" in arr[arr.index("function arrApply"):]
