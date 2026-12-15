import sys, os, statistics
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.engine import arranger as A
PRE = ["Світовий поп-хіт", "Трап", "Ліричний R&B", "Дрилл"]
res = {}
for pre in PRE:
    weak, ratios, intro, first = 0, [], [], []
    n = 0
    for seed in range(1, 31):
        sp = A.generate({"preset": pre, "seed": seed, "seconds": 180})
        bar = sp["ppq"] * 4 * sp["meter"]["numerator"] // sp["meter"]["denominator"]
        def dens(s):
            a, b = s["start_tick"], s["end_tick"]; parts = 0; notes = 0
            for t in sp["tracks"]:
                k = sum(1 for x in t["notes"] if a <= x["start_tick"] < b)
                if k: parts += 1
                notes += k
            return parts, notes / max(1, s["bars"])
        v = [dens(s) for s in sp["sections"] if s["kind"] == "verse"]
        c = [dens(s) for s in sp["sections"] if s["kind"] in ("chorus", "drop")]
        if not v or not c: continue
        n += 1
        pv = statistics.mean(x[0] for x in v); pc = statistics.mean(x[0] for x in c)
        nv = statistics.mean(x[1] for x in v); nc = statistics.mean(x[1] for x in c)
        ratios.append(nc / max(0.1, nv))
        if pc - pv < 1 and nc / max(0.1, nv) < 1.2: weak += 1
        secs = sp["sections"]; ch = next(s for s in secs if s["kind"] in ("chorus", "drop"))
        first.append(ch["start_tick"] / sp["ppq"] * 60 / sp["bpm"])
        it = next((s for s in secs if s["kind"] == "intro"), None)
        intro.append((it["bars"] if it else 0))
    print(pre, "songs", n, "weak_chorus", weak, "dens_ratio", round(statistics.mean(ratios), 2), "first_chorus_s", round(statistics.mean(first)), "max", round(max(first)), "intro_bars", round(statistics.mean(intro), 1))
