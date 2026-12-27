import json

import numpy as np
import soundfile as sf

from app.engine import content as CT
from app.engine import project as P
from app.engine.arranger import engine as E, soundmatch as SM


def _kit(kid):
    out = {}
    for z in next(i for i in CT._pack("prokits")["instruments"] if i["id"] == kid)["zones"]:
        y, _ = sf.read(str(CT.BUNDLED / "kits" / z["path"]), always_2d=True)
        out[z["lo"]] = y.mean(1)
    return out


def test_song_drums_find_the_closest_clean_kit(tmp_path, monkeypatch):
    kit = _kit("drill2")
    sr = 44100
    y = np.random.default_rng(1).normal(0, 0.002, (2, sr * 16)).astype(np.float32)
    ev = []
    for i in range(16):
        n = (36, 42, 38, 46)[i % 4]
        a = i * sr
        y[:, a:a + len(kit[n])] += kit[n] * 0.6
        ev.append({"t": i * 1.0, "note": n, "vel": 100})
    d = tmp_path / "p1"
    (d / "stems").mkdir(parents=True)
    (d / "cache").mkdir()
    sf.write(str(d / "stems" / "dr.wav"), y.T, sr)
    (d / "cache" / "dr_drums.json").write_text(json.dumps(ev), encoding="utf-8")
    monkeypatch.setattr(P, "workspace", lambda: tmp_path)
    monkeypatch.setattr(P, "load_project", lambda pid: {"tracks": [{"id": "dr", "role": "drums", "kind": "drums"}, {"id": "g", "role": "poly", "kind": "guitar"}]})
    got = SM.from_project("p1")
    assert got["kit"] == "drill2" and got["comp"] == "guitar"
    refs = SM.instruments(got, "trap", "woodwinds")
    assert refs["drums"]["pro"] == "drill2" and refs["lead"]["program"] == 73 and refs["chords"]["program"] == 27


def test_song_melody_turns_the_riff_off():
    line = [[i * 2.0, 1.0, 69 + i % 5, 90] for i in range(60)]
    sp = E.generate({"preset": "trap", "seconds": 90, "seed": 3, "reference": {"sections": [], "roles": [], "drums": None, "chords": None, "melody": True, "lines": {"lead": line, "bass": []}}})
    assert sp["no_riff"] and sp["exact"]["lead"] > 12
    assert any(t["role"] == "lead" and len(t["notes"]) > 12 for t in sp["tracks"])
