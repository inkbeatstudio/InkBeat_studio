import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]


def test_lead_voices_are_alive():
    from app.engine.arranger import profiles as PR

    for g, p in PR.PROFILES.items():
        for a in p["alts"]["lead"]:
            assert a.get("preset") != "Трап-флейта", g
            assert a.get("preset") != "Вокальний синт" or a.get("pack"), g


def test_harmony_is_as_loud_as_in_real_songs():
    from app.engine.arranger import mixplan as MP, profiles as PR

    for p in PR.PROFILES.values():
        t = MP.targets(p["arch"], bool(p.get("riff")))
        bed = 10 * np.log10(sum(10 ** (t[k] / 10) for k in ("chords", "pad", "counter")))
        assert -6.5 <= bed <= 6.5 and t["pad"] < t["chords"]


def test_modern_chords_and_bed_in_verses():
    from app.engine import arranger as AR

    rich = plain = 0
    for s in range(12):
        sp = AR.generate({"preset": "ua_pop", "seconds": 90, "seed": s, "quality": "fast"})
        assert not sp["warnings"]
        rich += sum(c["quality"] not in ("", "m") for c in sp["chords"])
        plain += sum(c["quality"] in ("", "m") for c in sp["chords"])
        pad = next(t for t in sp["tracks"] if t["role"] == "pad")["notes"]
        for v in (x for x in sp["sections"] if x["kind"] == "verse"):
            assert any(v["start_tick"] <= n["start_tick"] < v["end_tick"] for n in pad)
    assert rich > 0.35 * (rich + plain)
    metal = AR.generate({"preset": "metal", "seconds": 90, "seed": 1, "quality": "fast"})
    assert not any(c["quality"] in ("m9", "maj9", "madd9") for c in metal["chords"])


@pytest.mark.parametrize("inst", ["backtothefuture", "rollingbass", "thickunison", "j60pwmpluck", "j60sawpluck", "riffstructure", "halogenic", "heverlybills"])
def test_recorded_synths_sound_at_the_written_pitch(inst):
    packs = json.loads((ROOT / "app/engine/data/content_packs.json").read_text(encoding="utf-8"))["packs"]
    zones = next(i for p in packs if p["id"] == "obx" for i in p["instruments"] if i["id"] == inst)["zones"]
    assert min(z["lo"] for z in zones) == 0 and max(z["hi"] for z in zones) == 127
    for z in zones:
        y, sr = sf.read(str(ROOT / "app/content/obx" / Path(z["path"]).name), dtype="float32", always_2d=True)
        y = y.mean(1)[int(0.05 * sr):int(1.5 * sr)]
        spec = np.abs(np.fft.rfft(y * np.hanning(len(y)), 1 << 18))
        q = np.fft.rfftfreq(1 << 18, 1 / sr)
        f0 = 440 * 2 ** ((z["root"] - 69) / 12)
        at = lambda f: spec[(q > f * 0.97) & (q < f * 1.03)].max()
        assert at(f0) > 1.5 * at(f0 / 2)
