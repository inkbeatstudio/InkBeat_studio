import statistics
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RING = {"Плак", "Фьюче-плак", "Дзвіночок (FM)", "Арфа (синт)", "Marimba", "Kalimba", "Vibraphone", "Harp"}


def _name(t):
    r = t["instrument_ref"]
    return r.get("preset") or r.get("name")


@pytest.mark.parametrize("genre", ["trap", "ua_rap", "drill", "emorap", "ua_pop", "house", "edm", "rnb", "ballad"])
def test_melody_sings_instead_of_ringing(genre):
    from app.engine import arranger as AR

    names, mids = set(), []
    for seed in range(12):
        s = AR.generate({"profile": genre, "seed": seed * 17 + 3, "seconds": 80})
        t = next(t for t in s["tracks"] if t["role"] == "lead")
        names.add(_name(t))
        mids.append(statistics.median(n["pitch"] for n in t["notes"]))
        assert max(n["pitch"] for n in t["notes"]) <= 86
    assert not names & RING and len(names) >= 2
    assert statistics.mean(mids) <= 73


def test_every_lead_voice_exists():
    from app.engine.arranger import audio_score as AS, profiles as P

    syn = AS.presets()["synth"]
    for p in P.PROFILES.values():
        for refs in (p.get("alts") or {}).values():
            for r in refs:
                assert r.get("engine") != "synth" or r["preset"] in syn, r
    for bank in P.VOICES.values():
        for r in bank:
            assert r["engine"] == "gm" or r["preset"] in syn, r


def test_chosen_voice_leads_the_melody():
    from app.engine import arranger as AR

    for voice, want in (("violin", {"Violin"}), ("sax", {"Alto Sax"}), ("bells", RING)):
        s = AR.generate({"profile": "trap", "seed": 4, "seconds": 60, "voice": voice})
        assert _name(next(t for t in s["tracks"] if t["role"] == "lead")) in want
    ui = (ROOT / "app/ui/coauthor.js").read_text(encoding="utf-8")
    from app.engine.arranger import profiles as P

    assert all(f'["{v}",' in ui for v in P.VOICES)


def _fake(good=True):
    def infill(dst, tracks, bpb, a, b, targets, seed=None, temperature=1.0, progress=None, cancel=None):
        out = {}
        line = [0, 2, 3, 5, 7, 5, 3, 2]
        for r in targets:
            ns = []
            for bar in range(a, b):
                for i, q in enumerate((0, 1, 1.5, 2.5, 3)):
                    p = 57 + line[(bar + i) % 8] if good else 57
                    ns.append([bar * bpb + q, 0.5, p + 12 if r == "lead" else p, 90])
            out[r] = ns
        return out

    return infill


@pytest.mark.parametrize("genre", ["ua_pop", "trap", "rock", "house"])
def test_module_notes_are_placed_into_every_repeat(genre):
    from app.engine import arranger as AR
    from app.engine.arranger import cowrite as CW

    s = AR.generate({"profile": genre, "seed": 7, "seconds": 120, "meter": [4, 4], "key": "A minor"})
    drums = [t["notes"] for t in s["tracks"] if t["role"] == "drums"]
    before = next(t for t in s["tracks"] if t["role"] == "lead")["notes"]
    r = CW.write(s, Path("."), infill=_fake(), tries=1)
    assert any("lead" in p["roles"] for p in r["parts"])
    lead = next(t for t in s["tracks"] if t["role"] == "lead")["notes"]
    assert lead != before and [t["notes"] for t in s["tracks"] if t["role"] == "drums"] == drums
    assert not s["warnings"] and all(a["start_tick"] <= b["start_tick"] for a, b in zip(lead, lead[1:]))
    assert all(n["start_tick"] + n["duration_tick"] <= s["total_ticks"] for n in lead)
    assert all(28 <= n["pitch"] <= 60 for t in s["tracks"] if t["role"] == "bass" for n in t["notes"])


def test_best_of_two_keeps_our_part_when_module_is_worse():
    from app.engine import arranger as AR
    from app.engine.arranger import cowrite as CW

    s = AR.generate({"profile": "ua_pop", "seed": 7, "seconds": 90, "meter": [4, 4]})
    before = [list(t["notes"]) for t in s["tracks"]]
    r = CW.write(s, Path("."), infill=_fake(False), tries=1, better=True)
    assert all(not p["roles"] for p in r["parts"]) and [t["notes"] for t in s["tracks"]] == before


def test_exact_lines_move_real_notes_into_the_project():
    from app.engine import arranger as AR
    from app.engine.arranger import reference as REF

    mel = [[4 + i, 0.9, [69, 72, 76, 74][i % 4], 90] for i in range(60)]
    chords = [[4 + 4 * b, 3.5, p, 80] for b in range(15) for p in (57, 60, 64)]
    bass = [[4 + 2 * i, 1.5, 33 + (i % 2) * 7, 95] for i in range(30)]
    tracks = [{"id": "a", "kind": "piano", "is_drums": False, "enabled": True, "notes": chords}, {"id": "b", "kind": "vocals", "is_drums": False, "enabled": False, "notes": mel},
              {"id": "c", "kind": "bass", "is_drums": False, "enabled": True, "notes": bass}]
    lines = REF.exact_lines(tracks, 4.0, 68.0)
    assert lines["lead_kind"] == "vocals" and len(lines["lead"]) == 60 and lines["lead"][0][0] == 0
    s = AR.generate({"profile": "ua_pop", "seed": 3, "key": "A minor", "meter": [4, 4], "bpm": 120, "modulate": False, "quality": "fast",
                     "sections_exact": [{"kind": "verse", "bars": 8, "energy": 0.6}, {"kind": "chorus", "bars": 8, "energy": 0.9}],
                     "reference": {"sections": [["lead", "bass", "chords"]] * 2, "roles": ["lead", "bass", "chords"], "melody": True, "lines": lines}})
    assert s["exact"] == {"lead": 60, "bass": 30}
    got = [n["pitch"] % 12 for t in s["tracks"] if t["role"] == "lead" for n in t["notes"]]
    assert got == [n[2] % 12 for n in mel]
    assert REF.exact_lines(tracks[:1], 4.0, 68.0)["lead"] == []


def test_interface_offers_voice_and_composer():
    ui = ROOT / "app/ui"
    home, create = (ui / "home.js").read_text(encoding="utf-8"), (ui / "create.js").read_text(encoding="utf-8")
    assert "req.composer = st.who" in home and "req.voice = st.voice" in home and "exact: true, quality" in create
    srv = (ROOT / "app/server.py").read_text(encoding="utf-8")
    assert 'composer in ("module", "best")' in srv
