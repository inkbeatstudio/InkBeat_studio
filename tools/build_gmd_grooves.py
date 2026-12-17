import argparse
import csv
import io
import json
import zipfile
from pathlib import Path

import mido

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "gmd_grooves.json"

LANE = {36: "k", 38: "s", 40: "s", 37: "r", 42: "h", 22: "h", 44: "h", 46: "o", 26: "o", 51: "y", 59: "y", 53: "y",
        49: "x", 55: "x", 57: "x", 52: "x", 48: "t1", 50: "t1", 45: "t2", 47: "t2", 43: "t4", 58: "t4"}
FAMILY = [("punk", "punk"), ("rock/indie", "indie"), ("rock/halftime", "halftime"), ("rock", "rock"), ("hiphop", "hiphop"),
          ("soul", "soul"), ("gospel", "soul"), ("pop", "pop"), ("country", "country"), ("funk", "funk"), ("reggae", "reggae"),
          ("afrobeat", "afro"), ("latin", "latin")]
PER_FAMILY = 128


def family(style: str) -> str | None:
    for pre, fam in FAMILY:
        if style == pre or style.startswith(pre + "/"):
            return fam
    return None


def hits(data: bytes):
    m = mido.MidiFile(file=io.BytesIO(data))
    tpb = m.ticks_per_beat
    t = 0
    out = []
    for msg in mido.merge_tracks(m.tracks):
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0 and msg.note in LANE:
            out.append((t / tpb, LANE[msg.note], msg.velocity))
    return out


def windows(hs: list, bpm: float):
    if not hs:
        return []
    end = max(b for b, _, _ in hs)
    res = []
    bar = 0
    while (bar + 2) * 4 <= end + 0.5:
        a, b = bar * 4 - 0.125, (bar + 2) * 4 - 0.125
        w = [h for h in hs if a <= h[0] < b]
        bar += 2
        grid = {}
        for beat, lane, vel in w:
            q = (beat - (a + 0.125)) * 4
            step = int(round(q))
            off = q - step
            if not 0 <= step < 32:
                continue
            key = (lane, step)
            if key not in grid or grid[key][0] < vel:
                grid[key] = (vel, round(off, 2))
        lanes = {}
        for (lane, step), (vel, off) in grid.items():
            lanes.setdefault(lane, []).append([step, vel, off])
        k = len(lanes.get("k", []))
        sn = len(lanes.get("s", [])) + len(lanes.get("r", []))
        cyc = len(lanes.get("h", [])) + len(lanes.get("y", [])) + len(lanes.get("o", []))
        toms = sum(len(lanes.get(x, [])) for x in ("t1", "t2", "t4"))
        if k < 2 or sn < 2 or cyc < 6 or toms > 2:
            continue
        for v in lanes.values():
            v.sort()
        sig = "|".join(f"{ln}:" + "".join("x" if any(s == i for s, _, _ in lanes[ln]) else "." for i in range(32)) for ln in sorted(lanes))
        res.append({"bpm": bpm, "sig": sig, "lanes": lanes, "density": len(grid)})
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip")
    a = ap.parse_args()
    z = zipfile.ZipFile(a.zip)
    names = {n.split("groove/", 1)[-1]: n for n in z.namelist()}
    rows = list(csv.DictReader(io.TextIOWrapper(z.open(names["info.csv"]), encoding="utf-8")))
    fams: dict[str, list] = {}
    seen = set()
    for r in rows:
        if r["beat_type"] != "beat" or r["time_signature"] != "4-4":
            continue
        fam = family(r["style"])
        if not fam:
            continue
        for w in windows(hits(z.read(names[r["midi_filename"]])), float(r["bpm"])):
            if (fam, w["sig"]) in seen:
                continue
            seen.add((fam, w["sig"]))
            w["drummer"] = r["drummer"]
            fams.setdefault(fam, []).append(w)
    out = {"source": "Groove MIDI Dataset v1.0.0 (Google LLC, CC BY 4.0)", "families": {}}
    for fam, ws in sorted(fams.items()):
        ws.sort(key=lambda w: (w["density"], w["bpm"], w["sig"]))
        step = max(1, len(ws) // PER_FAMILY)
        pick = ws[::step][:PER_FAMILY]
        out["families"][fam] = [{"bpm": w["bpm"], "lanes": w["lanes"]} for w in pick]
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print({k: len(v) for k, v in out["families"].items()}, OUT.stat().st_size)


if __name__ == "__main__":
    main()
