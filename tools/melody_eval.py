import sys, os, statistics, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.engine import arranger as A
from app.engine.arranger import theory as T, contracts as K
PRESETS = ["Світовий поп-хіт", "Трап", "Ліричний R&B", "Український поп-хіт", "Денс-поп", "Рок", "Фортепіанна балада", "Кіно і трейлер"]
def stats(spec):
    lead = next((t for t in spec["tracks"] if t["role"] == "lead"), None)
    if not lead: return None
    ppq = spec["ppq"]; bpb = spec["meter"]["numerator"]; bar = ppq * 4 * bpb // spec["meter"]["denominator"]
    ch = [s for s in spec["sections"] if s["kind"] == "chorus"]
    if not ch: return None
    s = ch[0]; a = s["start_bar"] * bar; b = a + s["bars"] * bar
    s16 = ppq // 4
    ns = sorted([dict(n, start_tick=a + round((n["start_tick"] - a) / s16) * s16) for n in lead["notes"] if a - s16 // 2 <= n["start_tick"] < b - s16 // 2], key=lambda n: n["start_tick"])
    if len(ns) < 8: return None
    ps = [n["pitch"] for n in ns]; iv = [y - x for x, y in zip(ps, ps[1:])]
    chords = spec["chords"]
    def chord_at(t):
        for c in chords:
            if c["start_tick"] <= t < c["end_tick"]: return c
    strong = [n for n in ns if (n["start_tick"] - a) % (ppq) == 0]
    ct = sum(1 for n in strong if (c := chord_at(n["start_tick"])) and n["pitch"] % 12 in T.chord_pcs(c["root"], c["quality"])) / max(1, len(strong))
    bars = {}
    for n in ns: bars.setdefault((n["start_tick"] - a) // bar, []).append(n)
    pat = []
    for k in sorted(bars):
        bn = bars[k]
        pat.append((tuple((n["start_tick"] - a) % bar for n in bn), tuple(y["pitch"] - x["pitch"] for x, y in zip(bn, bn[1:]))))
    rep = sum(1 for i, p in enumerate(pat) if any(p[1] == q[1] and len(p[1]) > 1 for j, q in enumerate(pat) if j != i)) / len(pat)
    rrep = sum(1 for i, p in enumerate(pat) if any(p[0] == q[0] for j, q in enumerate(pat) if j != i)) / len(pat)
    tonic = spec["key"]["tonic"]; mode = spec["key"]["mode"]
    last = ps[-1] % 12; stable = {tonic % 12, (tonic + (3 if mode == "minor" else 4)) % 12}
    sync = sum(1 for n in ns if ((n["start_tick"] - a) % ppq) not in (0,)) / len(ns)
    return dict(ct=ct, step=sum(1 for x in iv if abs(x) <= 2) / len(iv), leap=sum(1 for x in iv if abs(x) > 7) / len(iv), same=sum(1 for x in iv if x == 0) / len(iv),
                rng=max(ps) - min(ps), motif=rep, rhythm_rep=rrep, cad=1.0 if last in stable else 0.0, sync=sync, npb=len(ns) / s["bars"])
agg = {}
for pre in PRESETS:
    for seed in range(int(sys.argv[1]) if len(sys.argv) > 1 else 40):
        st = stats(A.generate({"preset": pre, "seed": seed + 1, "seconds": 120}))
        if st:
            for k, v in st.items(): agg.setdefault(k, []).append(v)
print({k: round(statistics.mean(v), 3) for k, v in agg.items()}, len(agg["ct"]))
