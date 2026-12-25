import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import build_pop_model as M


def real(data: Path, held: bool) -> list:
    out = []
    for d in sorted(data.iterdir()):
        if d.is_dir() and d.name.isdigit() and (int(d.name) % M.HELD == 0) == held:
            try:
                s = M.load(d)
            except Exception:
                s = None
            if s:
                bars = M.melody_bars(s)
                out.append({"notes": [(k * 16 + a, ln, p) for k in sorted(bars) for a, ln, p in bars[k]], "tonic": s["tonic"], "mode": s["mode"], "chord": lambda b, s=s: M.chord_of(s, b)})
    return out


def made(genre: str, n: int, seed: int) -> list:
    from app.engine import arranger as AR
    from app.engine.arranger import theory as T

    out = []
    for i in range(n):
        sp = AR.generate({"preset": genre, "seconds": 150, "seed": seed + i * 977, "meter": [4, 4], "quality": "fast"})
        lead = next((t for t in sp["tracks"] if t["role"] == "lead"), None)
        if not lead:
            continue
        s16 = sp["ppq"] // 4
        notes = [(round(x["start_tick"] / s16), max(1, round(x["duration_tick"] / s16)), x["pitch"]) for x in lead["notes"]]

        def ch(b, sp=sp):
            t = b * sp["ppq"]
            c = next((c for c in sp["chords"] if c["start_tick"] <= t < c["end_tick"]), None)
            if not c:
                return None
            iv = T.QUALITY.get(c["quality"], T.QUALITY[""])
            return c["root"] % 12, iv[1] % 12, iv[2] % 12 if len(iv) > 2 else 7, ""

        out.append({"notes": notes, "tonic": sp["key"]["tonic"], "mode": sp["key"]["mode"], "chord": ch})
    return out


def feats(songs: list) -> dict:
    f = {k: Counter() for k in ("крок", "пара кроків", "місце в такті", "довжина", "нот у такті", "діапазон 4 тактів", "повтор ритму", "акордові ноти")}
    for s in songs:
        ns = s["notes"]
        bars = {}
        for st, ln, p in ns:
            bars.setdefault(st // 16, []).append((st % 16, ln, p))
            f["місце в такті"][st % 16] += 1
            f["довжина"][min(12, ln)] += 1
            c = s["chord"](st / 4)
            if c:
                f["акордові ноти"][(st % 8 == 0, (p - c[0]) % 12 in (0, c[1], c[2]))] += 1
        prev = None
        for a, b in zip(ns, ns[1:]):
            if b[0] - a[0] > 8:
                prev = None
                continue
            d = max(-9, min(9, b[2] - a[2]))
            f["крок"][d] += 1
            if prev is not None:
                f["пара кроків"][(max(-4, min(4, prev)), max(-4, min(4, d)))] += 1
            prev = d
        for k, v in bars.items():
            f["нот у такті"][min(14, len(v))] += 1
            if k + 1 in bars and k + 2 in bars:
                x, y, z = (frozenset(q[0] for q in bars[k + i]) for i in range(3))
                f["повтор ритму"][(round(4 * len(x & y) / len(x | y)), round(4 * len(x & z) / len(x | z)))] += 1
            if k % 4 == 0:
                ps = [q[2] for i in range(4) for q in bars.get(k + i, [])]
                if len(ps) > 6:
                    f["діапазон 4 тактів"][min(24, max(ps) - min(ps))] += 1
    return f


def js(a: Counter, b: Counter) -> float:
    na, nb = sum(a.values()) or 1, sum(b.values()) or 1
    r = 0.0
    for k in set(a) | set(b):
        p, q = a[k] / na, b[k] / nb
        m = (p + q) / 2
        r += (p * math.log2(p / m) if p else 0) / 2 + (q * math.log2(q / m) if q else 0) / 2
    return math.sqrt(max(0.0, r))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--genres", default="Український поп-хіт,ballad,Ліричний R&B,Інді-фолк")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    held = feats(real(Path(a.data), True))
    rows = {"інші справжні пісні": feats(real(Path(a.data), False))}
    for g in a.genres.split(","):
        rows[g] = feats(made(g, a.n, 1000))
    res = {k: {x: round(js(v[x], held[x]), 3) for x in held} for k, v in rows.items()}
    for k, v in res.items():
        v["разом"] = round(sum(v.values()) / len(held), 3)
        print(f"{k:24s}", v)
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
