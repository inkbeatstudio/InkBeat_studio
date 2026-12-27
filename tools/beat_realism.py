import argparse
import json
import sys
from pathlib import Path

STYLE = {"dnb": "dnb", "halftime": "halftime", "breaks": "breaks", "garage": "garage", "dembow": "dembow", "afro": "afro", "phonk": "phonk", "drill": "drill",
         "boombap": "boombap", "lofi": "lofi", "pop": "pop"}


def hist(rows: list) -> dict:
    out = {}
    for lane in ("k", "s", "h"):
        h = [0.0] * 32
        for w in rows:
            for i in w[lane]:
                h[i] += 1
        n = max(1, len(rows))
        out[lane] = [x / n for x in h]
    return out


def real(two: dict) -> dict:
    g = lambda *ls: {i for x in ls for i, _ in two.get(x, [])}
    return {"k": g("k"), "s": g("s", "c"), "h": g("h", "o")}


def made(pat: dict) -> dict:
    g = lambda *ls: {b * 16 + i for x in ls for b, bar in enumerate(pat.get(x) or []) for i, c in enumerate(bar) if c != "."}
    return {"k": g("k"), "s": g("s", "c", "r"), "h": g("h", "o", "y")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("test")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    a = ap.parse_args()
    sys.path.insert(0, a.root)
    from app.engine.arranger import grooves as G

    data = json.loads(Path(a.test).read_text(encoding="utf-8"))
    total = []
    for fam, style in STYLE.items():
        rows = data.get(fam) or []
        if len({r[0] for r in rows}) < 3:
            continue
        ref = [real(r[2]) for r in rows]
        bpm = sorted(r[1] for r in rows)[len(rows) // 2]
        gen, seen = [], set()
        for seed in range(200):
            pats = G.lanes(style, bpm, 4, seed)["pats"]
            m = made(pats[(seed * 2654435761 & 0xFFFFFFFF) % len(pats)])
            gen.append(m)
            seen.add(json.dumps({k: sorted(v) for k, v in m.items()}))
        x, y = hist(ref), hist(gen)
        d = sum(abs(p - q) for lane in x for p, q in zip(x[lane], y[lane])) / 96
        total.append(d)
        print(f"{fam:10s} відкладених {len(rows):4d}  відмінність {d:.3f}  різних бітів {len(seen)}")
    print("середнє", round(sum(total) / max(1, len(total)), 3))


if __name__ == "__main__":
    main()
