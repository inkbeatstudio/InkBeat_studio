import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.engine.arranger import soundprint as SP
from app.engine.arranger.audio_score import loudness


def measure(f: Path, cache: Path) -> dict:
    from app.engine import mixrefs as MR, project as P, separation as SE

    keep = cache / (f.stem + ".json")
    if keep.exists():
        return json.loads(keep.read_text(encoding="utf-8"))
    y, sr = P.load_audio(f)
    y = y if y.shape[0] == 2 else np.repeat(y[:1], 2, 0)
    got, gsr = SE.separate(y, sr, "best")
    music = [v for k, v in got.items() if k not in ("drums", "bass")]
    groups = {"drums": got["drums"], "bass": got["bass"], "music": sum(music)}
    lv = {k: loudness(v, gsr) for k, v in groups.items()}
    row = {"width": round(MR.width(y, sr), 1), "air": round(SP.air(y, sr), 1), **MR.dynamics(y, sr), "power": [round(float(x), 2) for x in SP.power(y, sr)], "groups": {}}
    for k, v in groups.items():
        p = SP.power(v, gsr)
        if p is None or lv[k] is None or lv["drums"] is None:
            continue
        row["groups"][k] = {"curve": [round(float(x), 2) for x in SP.center(p, k)], "level": round(lv[k] - lv["drums"], 1), "air": round(SP.air(v, gsr), 1), "width": round(MR.width(v, gsr), 1)}
    keep.write_text(json.dumps(row), encoding="utf-8")
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("list")
    ap.add_argument("--cache", required=True)
    a = ap.parse_args()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    out = {}
    for arch, files in json.loads(Path(a.list).read_text(encoding="utf-8")).items():
        rows = [measure(Path(f), cache) for f in files if Path(f).exists()]
        if not rows:
            continue
        med = lambda xs: float(np.median(xs))
        one = {"n": len(rows), **{k: round(med([r[k] for r in rows]), 1) for k in ("width", "air", "plr", "lufs")}, "groups": {}}
        for g in SP.GROUPS:
            have = [r["groups"][g] for r in rows if g in r["groups"] and r["groups"][g]["level"] > -24]
            if have:
                one["groups"][g] = {"curve": [round(float(x), 1) for x in np.median([h["curve"] for h in have], axis=0)], **{k: round(med([h[k] for h in have]), 1) for k in ("level", "air", "width")}}
        out[arch] = one
        print(arch, one["n"], {k: one[k] for k in ("width", "air", "plr", "lufs")}, {g: (v["level"], v["air"], v["width"]) for g, v in one["groups"].items()}, flush=True)
    SP.FILE.write_text(json.dumps({"v": 1, "arch": out}, ensure_ascii=False), encoding="utf-8")


main()
