import argparse
import json
import re
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import build_beat_model as BM

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "loop_grooves.json"
SAME = {"dembow": 0.8, "afro": 0.8, "cine": 0.85, "garage": 0.8}
BACK = {4, 12, 20, 28}
FOUR = {0, 4, 8, 12, 16, 20, 24, 28}


def steps(two: dict, lane: str, low: int = 0) -> set:
    return {i for i, v in two.get(lane, []) if v >= low}


def key(two: dict) -> tuple:
    return BM.key(two) + (tuple(i for i, _ in two.get("t4", [])),)


def windows(loop: dict) -> list:
    return [{k: [[i - w, v] for i, v in hs if w <= i < w + 32] for k, hs in loop["lanes"].items()} for w in range(0, loop["n"] - 31, 32)]


def families(two: dict, bpm: float, tags: set) -> list:
    k, s, h = steps(two, "k"), steps(two, "s", 60), steps(two, "h") | steps(two, "o")
    out = []
    if 0 not in k or not 2 <= len(k) <= 18 or not 4 <= len(h) <= 32:
        return out
    four, off = FOUR <= k, k - FOUR
    clean = not s & {0, 16}
    if "lofi" in tags:
        return ["lofi"] if BACK <= s and clean and len(k) <= 10 and off and not k & {4, 12} and len(s) <= 9 else []
    if "pop" in tags:
        return ["pop"] if BACK <= s and clean and len(k) <= 10 and len(s) <= 9 and len(h) >= 8 and not four else []
    if 155 <= bpm <= 186 and len(s & BACK) >= 3 and clean and not four and len(k) <= 10 and off and len(s) <= 11 and not k & {4, 12}:
        out.append("dnb")
    if 128 <= bpm <= 152 and {8, 24} <= s and not s & BACK and clean and len(k) <= 9 and len(s) <= 5 and not four and len(h) <= 20:
        out.append("halftime")
    if 98 <= bpm <= 150 and BACK <= s and clean and not k & BACK and off and 3 <= len(k) <= 10 and len(s) <= 11:
        out.append("breaks")
    if 112 <= bpm <= 145 and BACK <= s and clean and len(s) <= 7 and not four and 8 not in k and off and len(k) <= 8 and not k & {4, 12}:
        out.append("garage")
    if 126 <= bpm <= 150 and four and len(k) <= 10 and len(h) >= 8 and len(s) <= 8 and not s & {0, 8, 16, 24}:
        out.append("trance" if bpm >= 132 else "edm")
    three = [len({x - b for x in s} & {3, 6, 11, 14}) for b in (0, 16)]
    if 80 <= bpm <= 118 and sum(three) >= 6 and len(s) <= 10 and not s & BACK and {0, 16} <= k and len(k & FOUR) >= 5:
        out.append("dembow")
    roll = [bool({x - b for x in s} & {3}) and bool({x - b for x in s} & {6, 7}) and bool({x - b for x in s} & {10, 11, 12}) for b in (0, 16)]
    if 85 <= bpm <= 125 and all(roll) and "dembow" not in out and not four and len(s) <= 12 and not s & {0, 8, 16, 24} and off:
        out.append("afro")
    if 120 <= bpm <= 170 and BACK <= s and clean and len(s) <= 7 and off and 4 <= len(k) <= 11 and not k & {4, 12}:
        out.append("phonk")
    if 120 <= bpm <= 170 and 8 in s and s & {22, 24, 26, 27, 28} and not s & {0, 4, 12, 16, 20} and len(s) <= 6 and {0, 3, 6} <= h and len(h) <= 22 and len(k) <= 9:
        out.append("drill")
    if 60 <= bpm <= 100 and BACK <= s and clean and len(s) <= 8 and not k & {4, 12} and len(k) <= 10 and off:
        out.append("boombap")
    return out


def ensemble(two: dict) -> dict | None:
    k, s = dict(map(tuple, two.get("k", []))), dict(map(tuple, two.get("s", [])))
    if 0 not in k or not 5 <= len(k) <= 20 or not 4 <= len(set(k) | set(s)) <= 26:
        return None
    toms = {i: v for i, v in s.items() if i not in k}
    return {"k": sorted([i, v] for i, v in k.items()), "t4": sorted([i, max(40, v - 14)] for i, v in toms.items())}


def held(stem: str) -> bool:
    return zlib.crc32(stem.encode()) % 5 == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", nargs="+")
    ap.add_argument("--fsl-meta", default="")
    ap.add_argument("--credits", default="")
    ap.add_argument("--per", type=int, default=90)
    ap.add_argument("--test", default="")
    a = ap.parse_args()
    fams, test = defaultdict(list), defaultdict(list)
    meta = json.loads(Path(a.fsl_meta).read_text(encoding="utf-8")) if a.fsl_meta else {}
    for f in a.raw:
        name = Path(f).stem
        for line in open(f, encoding="utf-8"):
            stem, loop = json.loads(line)
            tags = {name} | set(loop.get("g") or [])
            wins = windows(loop)
            if name == "fsl" and re.search(r"action percussion ens|taiko drumloop|action music|hi-toms and taikos", meta.get(stem, {}).get("name", ""), re.I):
                for w in filter(None, map(ensemble, wins)):
                    fams["cine"].append((name, stem, loop["bpm"], w))
                continue
            if held(stem):
                for w in wins:
                    for g in families(w, loop["bpm"], tags):
                        test[g].append([stem, loop["bpm"], w])
                continue
            for w in wins:
                for g in families(w, loop["bpm"], tags):
                    fams[g].append((name, stem, loop["bpm"], w))
    if a.test:
        Path(a.test).write_text(json.dumps(test), encoding="utf-8")
    data = json.loads(OUT.read_text(encoding="utf-8"))
    used = set()
    for g, xs in sorted(fams.items()):
        keep, per, left = [], Counter(), Counter()
        for name, stem, bpm, w in sorted(xs, key=lambda x: (x[0] != "fsl", x[1][::-1])):
            if per[name, stem] >= 2 or left[name] >= a.per * 0.75 or any(BM.close(key(w), key(o)) > SAME.get(g, 0.72) for *_, o in keep):
                continue
            per[name, stem] += 1
            left[name] += 1
            keep.append((name, stem, bpm, w))
            if len(keep) >= a.per:
                break
        data["families"][g] = [{"bpm": b, "lanes": {k: [[i, v, 0] for i, v in hs] for k, hs in w.items() if hs}} for _, _, b, w in keep]
        used |= {s for n, s, *_ in keep if n == "fsl"}
        print(g, len(xs), "→", len(keep), dict(Counter(n for n, *_ in keep)))
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print({k: len(v) for k, v in data["families"].items()}, OUT.stat().st_size)
    if a.fsl_meta and a.credits:
        rows = defaultdict(list)
        for i in sorted(used, key=int):
            m = meta[i]
            rows[m["username"], "CC0 1.0" if "zero" in m["license"] else "CC BY " + re.search(r"/by/([\d.]+)", m["license"]).group(1)].append(i)
        Path(a.credits).write_text("\n".join(f"{u} ({lic}): {', '.join(ids)}" for (u, lic), ids in sorted(rows.items(), key=lambda x: x[0][0].lower())), encoding="utf-8")


if __name__ == "__main__":
    main()
