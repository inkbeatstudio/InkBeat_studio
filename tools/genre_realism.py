import argparse
import json
import math
import os
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("held")
ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
ap.add_argument("--n", type=int, default=40)
ap.add_argument("--candidates", type=int, default=1)
ap.add_argument("--out", default="")
A = ap.parse_args()
os.environ["HOME"] = tempfile.mkdtemp(prefix="inkbeat_real_")
sys.path.insert(0, A.root)

from app.engine import arranger as AR
from app.engine.arranger import theory as T

GROUPS = {"pop": ("pop", "pop", "pop", ["ua_pop", "kpop", "dance_pop"]), "rock": ("rock", "rock", "rock", ["rock", "poprock", "indierock"]), "soul": ("rnb", "soul", "soul", ["rnb"]), "jazz": (None, "jazz", "jazz", ["lofi", "boombap"]),
          "folk": ("country", "folk", None, ["indie_folk"]), "edm": ("dance", None, None, ["edm", "house"]), "hiphop": ("hiphop", None, None, ["trap", "ua_rap"]), "world": ("latin", None, "latin", ["reggaeton", "afrobeats"])}
SC = {"minor": (0, 2, 3, 5, 7, 8, 10), "major": (0, 2, 4, 5, 7, 9, 11)}


def js(a, b):
    na, nb = sum(a.values()) or 1, sum(b.values()) or 1
    r = 0.0
    for k in set(a) | set(b):
        p, q = a.get(k, 0) / na, b.get(k, 0) / nb
        m = (p + q) / 2
        r += (p * math.log2(p / m) if p else 0) / 2 + (q * math.log2(q / m) if q else 0) / 2
    return math.sqrt(max(0.0, r))


def roots(p, mode):
    out = []
    for bar in p:
        for x in bar.split("/"):
            try:
                r = T.degree_chord(0, mode, x)
            except Exception:
                return []
            out.append((r[0], "m" if r[1].startswith("m") and not r[1].startswith("maj") else "d" if r[1] == "dim" else ""))
    return out


def held(d, form, prog, bass, mel):
    f = defaultdict(Counter)
    if form and form in d["forms"]:
        for ctx, row in d["forms"][form]["chain"].items():
            for k, n in row.items():
                f["форма"][(ctx.split()[1], k)] += n
        for k, row in d["forms"][form]["len"].items():
            for b, n in row.items():
                f["довжини частин"][(k, min(32, int(b)))] += n
    if prog and prog in d["prog"]:
        for mode, secs in d["prog"][prog].items():
            for rows in secs.values():
                for n, p in rows:
                    r = roots(p, mode)
                    for a, b in zip(r, r[1:]):
                        if a != b:
                            f["акорди"][(mode, a, b)] += n
    if bass and bass in d["bass"]:
        for w in d["bass"][bass]:
            for h in (0, 1):
                f["бас: щільність"][sum(x[0] // 16 == h for x in w)] += 1
            for q, ln, iv, up in w:
                f["бас: ритм"][q % 16] += 1
                f["бас: ноти"][iv % 12] += 1
    m = d["melody"].get(mel)
    if m:
        for k, row in m["half"].items():
            if k == "s":
                continue
            for z, n in row.items():
                x = int(k) | int(z) << 8
                f["мелодія: щільність"][min(14, bin(x).count("1"))] += n
                for i in range(16):
                    if x >> i & 1:
                        f["мелодія: ритм"][i] += n
        for g, row in m["ioi"].items():
            for ln, n in row.items():
                f["мелодія: довжина"][min(12, int(g))] += n
        for a, row in m["step"].items():
            if a == "s":
                for b, n in row.items():
                    f["мелодія: крок"][int(b)] += n
            else:
                for b, n in row.items():
                    f["мелодія: пара кроків"][(max(-4, min(4, int(a))), max(-4, min(4, int(b))))] += n
    return f


from app.engine.arranger import novelty as NV


def made(genres, n):
    f = defaultdict(Counter)
    for g in genres:
        for i in range(n):
            req = {"profile": g, "seconds": 170, "seed": 5000 + i * 977, "meter": [4, 4], "taste": False}
            sp = AR.generate(req) if A.candidates < 2 else AR.generate_best(req, [], A.candidates, audio=False)
            bar, s16 = 4 * sp["ppq"], sp["ppq"] // 4
            ks = ["S"] + [s["kind"] for s in sp["sections"]] + ["E"]
            for a, b in zip(ks, ks[1:]):
                f["форма"][(a, b)] += 1
            for s in sp["sections"]:
                f["довжини частин"][(s["kind"], min(32, s["bars"]))] += 1
            mode, ton = sp["key"]["mode"], sp["key"]["tonic"]
            cs = [((c["root"] - ton) % 12, "m" if c["quality"].startswith("m") and not c["quality"].startswith("maj") else "d" if c["quality"] == "dim" else "") for c in sp["chords"]]
            for a, b in zip(cs, cs[1:]):
                if a != b:
                    f["акорди"][(mode, a, b)] += 1
            mod = sp.get("modulation") or {}
            for t in [x for x in sp["tracks"] if x["role"] != "lead"] + [{"role": "lead", "notes": NV.main_line(sp)}]:
                ns = sorted((x["start_tick"], x["pitch"]) for x in t["notes"])
                if t["role"] == "bass":
                    per = Counter()
                    for a, p in ns:
                        q = round(a / s16)
                        up = mod.get("semitones", 0) if mod and a >= mod["start_tick"] else 0
                        c = next((c for c in sp["chords"] if c["start_tick"] <= q * s16 < c["end_tick"]), None)
                        per[q // 16] += 1
                        f["бас: ритм"][q % 16] += 1
                        if c:
                            f["бас: ноти"][(p - up - c["root"]) % 12] += 1
                    for v in per.values():
                        f["бас: щільність"][v] += 1
                if t["role"] == "lead":
                    bars, prev, pd = defaultdict(set), None, None
                    for a, p in ns:
                        q = round(a / s16)
                        if q % 16 in bars[q // 16]:
                            continue
                        bars[q // 16].add(q % 16)
                        up = mod.get("semitones", 0) if mod and a >= mod["start_tick"] else 0
                        o, r = divmod(p - up - ton, 12)
                        deg = o * 7 + SC[mode].index(r) if r in SC[mode] else None
                        if deg is None:
                            prev = pd = None
                            continue
                        if prev is not None and q - prev[0] <= 16:
                            d = max(-7, min(7, deg - prev[1]))
                            f["мелодія: крок"][d] += 1
                            if pd is not None:
                                f["мелодія: пара кроків"][(max(-4, min(4, pd)), max(-4, min(4, d)))] += 1
                            pd = d
                        else:
                            pd = None
                        prev = (q, deg)
                    for v in bars.values():
                        st = sorted(v)
                        f["мелодія: щільність"][min(14, len(st))] += 1
                        for i, x in enumerate(st):
                            f["мелодія: ритм"][x] += 1
                            f["мелодія: довжина"][min(12, (st[i + 1] if i + 1 < len(st) else 16) - x)] += 1
    return f


d = json.loads(Path(A.held).read_text(encoding="utf-8"))
res = {}
for name, (form, prog, bass, genres) in GROUPS.items():
    h, m = held(d, form, prog, bass, name), made(genres, A.n)
    row = {k: round(js(m[k], h[k]), 3) for k in h if sum(h[k].values()) >= 30}
    row["разом"] = round(sum(row.values()) / len(row), 3)
    res[name] = row
    print(f"{name:7s}", row)
print("середнє", round(sum(r["разом"] for r in res.values()) / len(res), 3))
if A.out:
    Path(A.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
