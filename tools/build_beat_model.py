import argparse
import json
from collections import Counter
from pathlib import Path

import loop_beats as LB

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "loop_grooves.json"
SETS = {"trap": "trap", "hse": "house", "tech": "techno", "retro": "synthwave"}
BACK = {"trap": {8}, "house": {4, 12}, "techno": {4, 12}, "synthwave": {4, 12}}


def lanes_of(loop: dict, have: set) -> list:
    ln = dict(loop["lanes"])
    if "s" in ln and 38 not in have and 40 not in have:
        ln["c"] = ln.pop("s")
    out = []
    for w in range(0, loop["n"] - 31, 32):
        out.append({k: [[i - w, v] for i, v in hs if w <= i < w + 32] for k, hs in ln.items()})
    return out


def family(genre: str, two: dict) -> str | None:
    k = {i for i, _ in two.get("k", [])}
    s = {i for i, _ in two.get("s", []) + two.get("c", [])}
    h = {i for i, _ in two.get("h", []) + two.get("o", [])}
    if 0 not in k or not 2 <= len(k) <= 16 or len(s) > 9 or not 6 <= len(h) <= 32:
        return None
    if genre in ("house", "techno") and {0, 4, 8, 12, 16, 20, 24, 28} <= k and len(k) <= 10:
        clean = s - k | s & {4, 12, 20, 28}
        if clean and not {4, 12, 20, 28} <= clean:
            clean = set()
        for lane in ("s", "c"):
            if lane in two:
                two[lane] = [x for x in two[lane] if x[0] in clean]
        if not clean and genre == "house":
            two["c"] = [[i, 104] for i in (4, 12, 20, 28)]
        return genre if len(clean) <= 7 else None
    if not s or 0 in s or 16 in s:
        return None
    if genre == "trap":
        if len(k) > 11 or len(k & s) > 1:
            return None
        if {8, 24} <= s and not s & {4, 12, 20, 28}:
            return "trap"
        if 6 in s and (s & {14, 20, 22, 30}) and not s & {4, 8, 12, 24}:
            return "drill"
        if {4, 12, 20, 28} <= s:
            return "trap_slow"
        return None
    if not {4, 12, 20, 28} <= s or len(s) > 8:
        return None
    if genre in ("house", "techno"):
        return None
    return genre if len(k) <= 12 and not s & {0, 8, 16, 24} else None


def key(two: dict) -> tuple:
    return tuple(tuple(i for i, _ in two.get(k, [])) for k in ("k", "s", "c", "h", "o"))


def close(a: tuple, b: tuple) -> float:
    x = {(l, i) for l, r in enumerate(a) for i in r}
    y = {(l, i) for l, r in enumerate(b) for i in r}
    return len(x & y) / max(1, len(x | y))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wavs")
    ap.add_argument("labels")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--per", type=int, default=90)
    a = ap.parse_args()
    fams, stat = {}, Counter()
    for folder, genre in SETS.items():
        files = sorted(p for p in (Path(a.wavs) / folder).rglob("*.wav") if not p.name.startswith("."))
        labs = {p.stem: p for p in (Path(a.labels) / folder).rglob("*.json")} if (Path(a.labels) / folder).exists() else {}
        for f in files:
            stat[folder, "петель"] += 1
            if f.stem in labs:
                have = set(next(iter(json.loads(labs[f.stem].read_text()).values()))["pitch"])
            else:
                have = {36, 38, 42, 46}
            if not (have & {36, 35} and (genre in ("house", "techno") or have & {38, 39, 40}) and have & {42, 44, 46}):
                continue
            try:
                loop = LB.transcribe(f, LB.bpm_of(f), have)
            except Exception as e:
                stat[folder, type(e).__name__] += 1
                continue
            if not loop:
                continue
            wins = lanes_of(loop, have)
            good = [(w, family(genre, w)) for w in wins]
            good = [(w, g) for w, g in good if g]
            if len(good) < 0.5 * len(wins):
                continue
            stat[folder, "придатних"] += 1
            seen = []
            for w, g in good:
                if all(close(key(w), x) < 0.9 for x in seen):
                    seen.append(key(w))
                    fams.setdefault(g, []).append((f.stem, loop["bpm"], w))
    out = {}
    for g, xs in fams.items():
        keep, per = [], Counter()
        for stem, bpm, w in sorted(xs, key=lambda x: x[0][::-1]):
            if per[stem] >= 1 or any(close(key(w), key(o)) > 0.8 for _, o in keep):
                continue
            per[stem] += 1
            keep.append((bpm, w))
            if len(keep) >= a.per:
                break
        out[g] = [{"bpm": b, "lanes": {k: [[i, v, 0] for i, v in hs] for k, hs in w.items() if hs}} for b, w in keep]
    Path(a.out).write_text(json.dumps({"v": 1, "families": out}, separators=(",", ":")), encoding="utf-8")
    print(dict(stat))
    print({k: len(v) for k, v in out.items()}, Path(a.out).stat().st_size)
    for g, v in out.items():
        for p in v[:3]:
            print(g, p["bpm"], {k: "".join("x" if i in {q[0] for q in hs} else "." for i in range(32)) for k, hs in p["lanes"].items()})


if __name__ == "__main__":
    main()
