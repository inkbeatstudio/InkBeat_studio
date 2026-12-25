import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
UI = ROOT / "app" / "ui"


def pink(n, seed=1):
    r = np.random.default_rng(seed)
    f = np.fft.rfftfreq(n, 1 / 44100)
    x = np.fft.irfft(np.fft.rfft(r.standard_normal(n)) / np.sqrt(np.maximum(f, 5)), n)
    return (0.3 * x / np.abs(x).max()).astype(np.float32)


def cut(src, name):
    i = src.index("function " + name + "(")
    d = 0
    for j in range(src.index("{", i), len(src)):
        d += {"{": 1, "}": -1}.get(src[j], 0)
        if d == 0:
            return src[i:j + 1]
    raise AssertionError(name)


@pytest.mark.skipif(not shutil.which("node"), reason="node недоступний")
def test_pink_noise_reads_flat_in_the_browser(tmp_path):
    fin = (UI / "finish.js").read_text(encoding="utf-8")
    arr = (UI / "arranger.js").read_text(encoding="utf-8")
    fft = next(cut(t, "fft") for t in (p.read_text(encoding="utf-8") for p in sorted(UI.glob("*.js"))) if "function fft(" in t)
    third = fin[fin.index("const THIRD"):fin.index("})();") + 5]
    pink(44100 * 20).tofile(tmp_path / "p.f32")
    js = f"""{third}\n{fft}\n{cut(fin, "thirdOctave")}\n{cut(arr, "arrBandPow")}
const b=require("fs").readFileSync({json.dumps(str(tmp_path / "p.f32"))}),L=new Float32Array(b.buffer,b.byteOffset,b.length/4);
const buf={{sampleRate:44100,numberOfChannels:1,length:L.length,getChannelData:()=>L}};
console.log(JSON.stringify({{f:THIRD,a:thirdOctave(buf),b:arrBandPow(buf).map((x)=>10*Math.log10(x))}}));"""
    r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    for k in ("a", "b"):
        x = [math.log2(f) for f in r["f"] if 100 <= f <= 10000]
        y = [v for f, v in zip(r["f"], r[k]) if 100 <= f <= 10000]
        assert abs(np.polyfit(x, y, 1)[0]) < 0.3, k


def test_pink_noise_reads_flat_on_the_server():
    from app.engine import mixrefs as MR

    y = pink(44100 * 20)
    c = MR.curve(np.vstack([y, y]), 44100)
    x = [math.log2(f) for f in MR.BANDS if 100 <= f <= 10000]
    v = [a for f, a in zip(MR.BANDS, c) if 100 <= f <= 10000]
    assert abs(np.polyfit(x, v, 1)[0]) < 0.3


def test_genre_curves_fall_like_released_music():
    src = (UI / "arranger.js").read_text(encoding="utf-8")
    block = src[src.index("const ARG_REF = {"):src.index("const ARG_PEAK_GAP")]
    curves = {m.group(1): dict(map(tuple, json.loads(m.group(2)))) for m in re.finditer(r"(\w+): \{[^\n]*?c: (\[\[.*?\]\])", block)}
    assert len(curves) == 15
    for k, c in curves.items():
        slope = (c[10000] - c[100]) / math.log2(100)
        assert -3.2 < slope < -1.3, (k, slope)
        assert c[60] > c[1000] + 4, k


def test_recorded_instruments_are_not_cut_to_a_click(tmp_path, monkeypatch):
    from app.engine import content as CT

    z = {"file": "a.wav", "lo": 40, "hi": 42, "root": 41, "a": 0.001, "h": 0.0, "d": 0.001, "s": 0.0, "r": 0.02}
    d = tmp_path / "meatbass" / "pizz"
    d.mkdir(parents=True)
    (d / "zones.json").write_text(json.dumps({"zones": [z, dict(z, d=1.2)]}), encoding="utf-8")
    monkeypatch.setattr(CT, "pack_dir", lambda pid: tmp_path / pid)
    monkeypatch.setattr(CT, "outdated", lambda pid: False)
    a, b = CT.pack_zones("meatbass", "pizz")["zones"]
    assert a["s"] == 1.0 and a["r"] >= 0.1 and b["s"] == 0.0 and b["d"] == 1.2
    mix = {"tracks": {"x": {"inst": {"src": {"kind": "pack", "pack": "meatbass", "inst": "pizz"}, "zones": [dict(z), dict(z, d=1.2)]}}}}
    assert CT.refresh_mix(mix) == 1 and mix["tracks"]["x"]["inst"]["zones"][0]["s"] == 1.0
