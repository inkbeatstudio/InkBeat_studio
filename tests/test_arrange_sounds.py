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
    assert inst["type"] == "drums"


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
