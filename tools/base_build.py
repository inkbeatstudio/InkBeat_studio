import argparse
import json
import math
import random
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "app" / "engine" / "data" / "song_ears.json"


def read(folder: Path) -> list:
    out = []
    for f in sorted(folder.rglob("part_*.json")):
        for k, v in json.loads(f.read_text(encoding="utf-8")).items():
            if v.get("song"):
                out.append(dict(v, id=int(k)))
    return out


def merge(rows: list) -> dict:
    ctrls: Counter = Counter()
    loops: Counter = Counter()
    ears = []
    for r in rows:
        p = r.get("pack") or {}
        total = sum(n for n, _ in p.get("ctrls") or []) or 1
        for n, k in p.get("ctrls") or []:
            ctrls[json.dumps(k)] += n / total
        for k in filter(plain, p.get("loops") or []):
            loops[json.dumps(k)] += 1
        if r["song"].get("ear") and r["song"].get("ear_v") == 2:
            ears.append(r["song"]["ear"])
    out = {"songs": len(rows), "ctrls": [[round(n, 3), json.loads(k)] for k, n in sorted(ctrls.items(), key=lambda x: (-x[1], x[0]))[:120]], "loops": [[n, json.loads(k)] for k, n in sorted(loops.items(), key=lambda x: (-x[1], x[0]))[:60]]}
    if len(ears) >= 5:
        out["ear"] = [round(float(x), 3) for x in np.mean(ears, 0)]
    return out


def plain(k: list) -> bool:
    good = {(0, 1), (3, 0), (5, 1), (7, 1), (8, 0), (10, 0), (7, 0)} if k[0] else {(0, 0), (2, 1), (4, 1), (5, 0), (7, 0), (9, 1), (10, 0), (5, 1)}
    t = [tuple(x) for x in k[1:]]
    return len(set(t)) >= 2 and sum(x not in good for x in t) <= 1


def chord_table(rows: list) -> dict:
    t: dict = {}
    for n, k in rows:
        for a, b in zip(k[1:], k[2:]):
            t.setdefault((k[0], tuple(a)), Counter())[tuple(b)] += n
    return t


def surprise(k: list, tables: list) -> float:
    s = 0.0
    for a, b in zip(k[1:], k[2:]):
        p = 1e-3
        for w, t in tables:
            c = t.get((k[0], tuple(a)))
            p += w * (c[tuple(b)] / sum(c.values()) if c else 1 / 49)
        s -= math.log2(p)
    return s / 7


def check(rows: list) -> dict:
    from app.engine.arranger import tunemodel as TM

    st = TM.styles()
    by: dict = {}
    for r in rows:
        by.setdefault(r["genre"], []).append(r)
    res = {"акорди": {"без": [], "з": []}, "манера": {"без": [], "з": []}}
    for g, rs in sorted(by.items()):
        names = [x for x in TM.GROUPS.get(g, ("pop",)) if x in st]
        now = chord_table([[n / st[x]["songs"], [int(m == "minor")] + k] for x in names for m in ("major", "minor") for n, k in st[x]["loops"][m]])
        base = Counter()
        for x in names:
            for n, k in ((c[0], c[1]) for c in st[x]["ctrl"]):
                base[tuple(k)] += n / st[x]["songs"]
        for i in range(5):
            tr, te = [r for j, r in enumerate(rs) if j % 5 != i], [r for j, r in enumerate(rs) if j % 5 == i]
            m = merge(tr)
            new = chord_table(m["loops"])
            own = Counter({tuple(k): n for n, k in m["ctrls"]})
            for r in te:
                p = r.get("pack") or {}
                for k in filter(plain, p.get("loops") or []):
                    res["акорди"]["без"].append(surprise(k, [(1.0, now)]))
                    res["акорди"]["з"].append(surprise(k, [(0.7, now), (0.3, new)]))
                for n, k in p.get("ctrls") or []:
                    f = lambda c: sum((c1 / max(1e-9, sum(c.values()))) * 0.25 ** sum(abs(a - b) for a, b in zip(q, k)) for q, c1 in c.items())
                    a, b = f(base), f(own) if own else 0.0
                    res["манера"]["без"].append(-math.log2(a + 1e-4))
                    res["манера"]["з"].append(-math.log2(0.7 * a + 0.3 * b + 1e-4))
    return {k: {q: round(statistics.fmean(v), 3) for q, v in x.items()} for k, x in res.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    A = ap.parse_args()
    random.seed(1)
    rows = read(A.folder)
    by: dict = {}
    for r in rows:
        by.setdefault(r["genre"], []).append(r)
    print(len(rows), {g: len(v) for g, v in sorted(by.items())})
    print("нот біт/подію, менше краще", json.dumps(check(rows), ensure_ascii=False))
    ears = {g: m["ear"] for g, v in sorted(by.items()) for m in [merge(v)] if m.get("ear")}
    OUT.write_text(json.dumps({"v": 2, "songs": len(rows), "ears": ears}, separators=(",", ":")), encoding="utf-8")
    print(OUT.stat().st_size)


if __name__ == "__main__":
    main()
