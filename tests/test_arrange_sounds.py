import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.arranger import adapter as AD
from app.engine.arranger import engine as E


def _spec(profile):
    return E.generate({"profile": profile, "seed": 2, "seconds": 60})


def test_needs_list_genre_kit_and_recorded_packs(monkeypatch):
    monkeypatch.setattr(AD, "_pk_ready", lambda gid: False)
    monkeypatch.setattr(AD, "_installed", lambda p, i: False)
    need = AD.sound_needs(_spec("trap"))
    assert need["kits"] == ["trap"]
    assert need["packs"]


def test_light_sound_needs_nothing(monkeypatch):
    monkeypatch.setattr(AD, "_installed", lambda p, i: False)
    sp = _spec("rock")
    sp["sound"] = "light"
    assert AD.sound_needs(sp) == {"kits": [], "packs": {}}


def test_ensure_builds_and_installs_and_survives_offline(monkeypatch):
    from app.engine import content as CT, genrebank as GB

    monkeypatch.delenv("INKBEAT_NO_FETCH", raising=False)
    monkeypatch.setattr(AD, "_pk_ready", lambda gid: False)
    monkeypatch.setattr(AD, "_installed", lambda p, i: False)
    built, got = [], []
    monkeypatch.setattr(GB, "build", lambda gid, progress=None, **k: built.append(gid) or [])

    def fail(p, progress=None, cancel=None, only=None):
        got.append((p, tuple(only)))
        raise OSError("немає мережі")

    monkeypatch.setattr(CT, "install", fail)
    seen = []
    notes = AD.ensure_sounds(_spec("trap"), lambda f, m=None: seen.append(f))
    assert built == ["trap"] and got
    assert len(notes) == len(got)
    assert all(0 <= f <= 1 for f in seen)


def test_cancel_is_not_swallowed(monkeypatch):
    from app.engine import content as CT

    monkeypatch.delenv("INKBEAT_NO_FETCH", raising=False)
    monkeypatch.setattr(AD, "_pk_ready", lambda gid: True)
    monkeypatch.setattr(AD, "_installed", lambda p, i: False)

    def stop(*a, **k):
        raise RuntimeError("Скасовано.")

    monkeypatch.setattr(CT, "install", stop)
    try:
        AD.ensure_sounds(_spec("rock"))
    except RuntimeError as e:
        assert str(e) == "Скасовано."
    else:
        raise AssertionError("скасування проковтнуто")


def test_unbuilt_genre_kit_uses_recorded_drum_machine(monkeypatch, tmp_path):
    monkeypatch.setattr(AD, "_pk_ready", lambda gid: False)
    reasons = []
    inst, _ = AD.resolve_instrument(tmp_path, {"engine": "kit", "kit": "trap", "pk": "trap", "gm_kit": 25}, "drums", reasons, "best")
    assert inst["type"] == "multi" and inst["drums"]
    inst, _ = AD.resolve_instrument(tmp_path, {"engine": "kit", "kit": "trap", "pk": "trap", "gm_kit": 25}, "drums", [], "light")
    assert inst["type"] == "multi" and inst["src"]["kit"] == "trap1"


def test_recorded_guitar_gets_amp_chain():
    inst = {"type": "multi", "src": {"kind": "pack", "pack": "blackgreen", "inst": "green"}}
    amp = AD._amp({"engine": "gm", "program": 30}, inst)
    assert [x[0] for x in amp] == ["eq", "drive", "eq"] and amp[1][1] == "Гітара: дисторшн"
    assert AD._amp({"engine": "gm", "program": 29}, inst)[1][1] == "Гітара: овердрайв"
    assert AD._amp({"engine": "gm", "program": 30}, {"type": "multi", "src": {"kind": "gs"}}) == []
    assert AD._amp({"engine": "gm", "program": 27}, inst) == []


def test_amp_presets_exist_in_ui():
    js = (ROOT / "app" / "ui" / "plugins.js").read_text(encoding="utf-8")
    for name in {n for v in AD.AMP.values() for _, n in v}:
        assert f'"{name}"' in js


def _fake_kit(monkeypatch, live=True):
    from app.engine import genrebank as GB, soundbank as SB, content as CT

    roles = ["kick", "kick", "snare", "snare", "clap", "hat", "hat", "open", "crash", "ride", "perc", "perc"]
    items = [{"id": f"sb:genre_x/{i:03d}.flac", "name": f"X · {r} {i}", "kind": "hit", "role": r} for i, r in enumerate(roles)]
    monkeypatch.setattr(SB, "_read_index", lambda p: items)
    monkeypatch.setattr(GB, "takes", lambda gid: {"sb:genre_x/000.flac": ["sb:genre_x/100.flac", "sb:genre_x/101.flac"]})
    monkeypatch.setattr(AD, "_sonicpi_ready", lambda: False)
    live_z = [{"file": "pack:vcsl_perc/perc/z0.wav", "lo": n, "hi": n, "vlo": 0, "vhi": 127, "root": n, "gain": 1} for n in (39, 42, 44, 46, 54, 69, 70)]
    monkeypatch.setattr(AD, "_installed", lambda p, i: live and (p, i) == AD.LIVE_PACK)
    monkeypatch.setattr(CT, "pack_zones", lambda p, i: {"zones": live_z})


def test_genre_kit_covers_every_arranger_note(monkeypatch):
    from app.engine.arranger import grooves as GR

    _fake_kit(monkeypatch, live=False)
    k = AD.genre_kit("trap")
    have = {z["lo"] for z in k["zones"]}
    assert set(GR.NOTE.values()) <= have
    assert set(GR.PERC.values()) <= have
    kick = [z for z in k["zones"] if z["lo"] == 36]
    assert len(kick) == 3 and {z["seq"] for z in kick} == {1, 2, 3} and all(z["seqn"] == 3 for z in kick)
    assert k["drums"] and k["type"] == "multi"


def test_live_hats_only_in_live_genres(monkeypatch):
    _fake_kit(monkeypatch)
    trap = AD.genre_kit("trap")
    rnb = AD.genre_kit("rnb")
    src = lambda k, n: {z["file"].split(":")[0] for z in k["zones"] if z["lo"] == n}
    assert src(trap, 54) == {"pack"}
    monkeypatch.setattr(AD, "pro_kit", lambda pk, take=0: ("", []))
    trap, rnb = AD.genre_kit("trap"), AD.genre_kit("rnb")
    assert src(trap, 42) == {"sb"} and src(rnb, 42) == {"pack"}
    assert src(trap, 39) == {"pack"} and src(AD.genre_kit("techno"), 39) == {"sb"}


def test_producer_kits_are_complete_and_clean():
    import numpy as np
    import soundfile as sf

    from app.engine import content as CT

    pack = CT._pack("prokits")
    ids = {i["id"] for i in pack["instruments"]}
    for fam, n in AD.PRO_KITS.values():
        assert {f"{fam}{k + 1}" for k in range(n)} <= ids
    for inst in pack["instruments"]:
        assert {z["lo"] for z in inst["zones"]} == {35, 36, 37, 38, 39, 40, 42, 44, 46}
        for z in inst["zones"]:
            y, sr = sf.read(str(CT.BUNDLED / "kits" / z["path"]), always_2d=True)
            m = np.abs(y).max(1)
            assert 0.85 < m.max() < 0.93 and m[-20:].max() < 0.01 and 0 < z["gain"] < 3
            if inst["id"].startswith(("trap", "drill")) and z["lo"] == 38:
                late = m[int(0.2 * sr):]
                assert not late.size or late.max() < 0.1, inst["id"]


def test_beat_genres_repeat_one_riff_and_leave_room_for_voice():
    from app.engine.arranger import engine as E

    for g in ("trap", "drill", "emorap", "ua_rap", "boombap", "lounge_rap"):
        sp = E.generate({"preset": g, "seconds": 90, "seed": 21})
        by = {t["role"]: t["notes"] for t in sp["tracks"]}
        verses = [s for s in sp["sections"] if s["kind"] == "verse"]
        assert verses and not any(s["start_tick"] <= n["start_tick"] < s["end_tick"] - sp["ppq"] // 16 for s in verses for n in by.get("lead", []))
        bar = sp["ppq"] * sp["meter"]["numerator"]
        s = max(verses, key=lambda x: x["bars"])
        line = lambda b: [round((n["start_tick"] - s["start_tick"] - b * bar) / (bar / 16)) for n in by["chords"] if b * bar <= n["start_tick"] - s["start_tick"] < (b + 2) * bar]
        a, c = set(line(0)), set(line(4))
        assert len(a & c) >= 0.5 * max(1, len(a | c)), g
