import argparse
import json
import pickle
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tune_data as TD
import tune_genres as TG
import tune_train as TT

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "tune_styles.json"
ROM = ["I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII"]
MIN = {0: "i", 1: "bII", 2: "ii", 3: "III", 5: "iv", 7: "v", 8: "VI", 10: "VII"}
SCALE = {0: (0, 2, 4, 5, 7, 9, 11), 1: (0, 2, 3, 5, 7, 8, 10)}


def held(s):
    return sum(ord(c) * (i + 1) for i, c in enumerate(s.get("id", ""))) % 7 == 0


def loops(songs, mode, need):
    seen = defaultdict(set)
    for n, s in enumerate(songs):
        if s["mode"] != mode:
            continue
        c = s["chords"]
        for b in range(0, len(c) - 7, 8):
            w = c[b:b + 8]
            if any(r not in SCALE[mode] and not (q == 0 and r in (1, 3, 8, 10)) for r, q in w):
                continue
            t = tuple((r, {1: 1, 4: 1, 6: 6}.get(q, 0), q) for r, q in w)
            if len({x[:2] for x in t}) < 2 or sum(t[i][:2] != t[i + 1][:2] for i in range(7)) > 5:
                continue
            seen[tuple(x[:2] for x in t)].add(s["id"])
    out = [[len(v), [list(x) for x in k]] for k, v in seen.items() if len(v) >= need]
    return sorted(out, key=lambda x: -x[0])[:160]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("genres")
    ap.add_argument("songs")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--out", default=str(OUT))
    A = ap.parse_args()
    every = [s for s in pickle.load(open(A.genres, "rb")) if held(s) == A.test]
    pop = [dict(s, id=f"p{i}", tags=["pop909"]) for i, s in enumerate(pickle.load(open(A.songs, "rb"))) if s["dom"] == 0 and (i % 7 == 0) == A.test]
    groups = {g: [s for s in every if g in s["tags"]] for g in TG.GROUPS}
    groups["pop909"] = pop
    out = {}
    for g, songs in groups.items():
        if len(songs) < 20:
            continue
        c = Counter(tuple(int(v) for v in w[2][:6]) for w in TT.windows(songs, 4))
        out[g] = {"songs": len(songs), "minor": round(sum(s["mode"] for s in songs) / len(songs), 3), "ctrl": [[n, list(k)] for k, n in c.most_common(400) if n >= 2 or len(songs) < 60],
                  "loops": {m: loops(songs, k, 3 if len(songs) >= 100 else 2) for k, m in ((0, "major"), (1, "minor"))}}
    Path(A.out).write_text(json.dumps(out, separators=(",", ":")))
    names = lambda k, m: " ".join((MIN if m else {i: r for i, r in enumerate(ROM)}).get(r, "?") + ("m" if q == 1 and not m else "°" if q == 6 else "") for i, (r, q) in enumerate(k) if i % 2 == 0)
    for g, v in out.items():
        print(g, v["songs"], v["minor"], len(v["ctrl"]), {m: len(x) for m, x in v["loops"].items()})
        for m in ("major", "minor"):
            print("   ", m, " | ".join(f"{n}×{names(k, m == 'minor')}" for n, k in v["loops"][m][:9]))


if __name__ == "__main__":
    main()
