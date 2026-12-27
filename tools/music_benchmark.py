import argparse
import itertools
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="inkbeat_bench_"))

from app.engine import arranger as A

TASKS = {
    "modern_pop": {"preset": "Світовий поп-хіт", "seconds": 150},
    "ukrainian_pop": {"preset": "Український поп-хіт", "seconds": 180},
    "pop_ballad": {"prompt": "емоційна фортепіанна балада", "seconds": 150},
    "trap": {"preset": "Трап", "seconds": 150},
    "drill": {"preset": "Дрилл", "seconds": 150},
    "rnb": {"preset": "Ліричний R&B", "seconds": 150},
    "edm": {"preset": "Фестивальний EDM", "seconds": 180},
    "dnb": {"preset": "Драм-енд-бейс", "seconds": 180},
    "neurofunk": {"preset": "Нейрофанк", "seconds": 180},
    "cinematic": {"preset": "Кіно і трейлер", "seconds": 150},
}


def _notes(spec, role):
    t = next((t for t in spec["tracks"] if t["role"] == role), None)
    return sorted(((n["start_tick"], n["pitch"], n["duration_tick"]) for n in t["notes"]), key=lambda x: (x[0], -x[1])) if t else []


def _main(spec):
    from app.engine.arranger import novelty as NV

    return sorted(((n["start_tick"], n["pitch"], n["duration_tick"]) for n in NV.main_line(spec)), key=lambda x: (x[0], -x[1]))


def _hook(spec):
    sec = next((s for s in spec["sections"] if s["kind"] in ("chorus", "drop")), None)
    if sec is None:
        return None
    lead = [n for n in _main(spec) if sec["start_tick"] <= n[0] < sec["start_tick"] + 4 * spec["meter"]["numerator"] * spec["ppq"]]
    mono, last = [], -1
    for n in lead:
        if n[0] != last:
            mono.append(n)
            last = n[0]
    if len(mono) < 4:
        return None
    s16 = spec["ppq"] // 4
    ints = tuple(b[1] - a[1] for a, b in zip(mono, mono[1:]))
    rhy = tuple(round((n[0] - sec["start_tick"]) / s16) for n in mono)
    return ints, rhy


def _grams(seq, k=4):
    return {tuple(seq[i:i + k]) for i in range(len(seq) - k + 1)}


def _jac(a, b):
    return len(a & b) / max(1, len(a | b))


def _drum_sig(spec):
    sec = next((s for s in spec["sections"] if s["kind"] in ("chorus", "drop")), None)
    if sec is None:
        return None
    bar = spec["meter"]["numerator"] * spec["ppq"]
    s16 = spec["ppq"] // 4
    hits = {(n[1], round(((n[0] - sec["start_tick"]) % (2 * bar)) / s16) % (2 * bar // s16)) for n in _notes(spec, "drums") if sec["start_tick"] <= n[0] < sec["start_tick"] + 2 * bar}
    return frozenset(hits)


def measure(name, req, seeds):
    hooks, drums, progs, forms, keys, bpms, times, issues, lens, energy_span, roles_n = [], [], [], [], [], [], [], 0, [], [], []
    for sd in seeds:
        t0 = time.perf_counter()
        s = A.generate({**req, "seed": sd})
        times.append(time.perf_counter() - t0)
        issues += len(s["report"]["issues"])
        hooks.append(_hook(s))
        drums.append(_drum_sig(s))
        progs.append(tuple(((c["root"] - s["key"]["tonic"]) % 12, c.get("quality", c.get("kind"))) for c in s["chords"][:8]))
        forms.append(tuple(x["kind"] for x in s["sections"]))
        keys.append(s["key"]["name"])
        bpms.append(s["bpm"])
        lens.append(s["actual_seconds"])
        en = [x["energy"] for x in s["sections"]]
        energy_span.append(max(en) - min(en))
        roles_n.append(len(s["tracks"]))
    hk = [h for h in hooks if h]
    exact = sum(1 for a, b in itertools.combinations(hk, 2) if a == b)
    pairs = max(1, len(hk) * (len(hk) - 1) // 2)
    sims = [_jac(_grams(a[0]) | {("r",) + tuple(a[1][:6])}, _grams(b[0]) | {("r",) + tuple(b[1][:6])}) for a, b in itertools.combinations(hk, 2)]
    near = sum(1 for x in sims if x >= 0.6)
    dr = [d for d in drums if d]
    return {
        "task": name, "seeds": len(seeds),
        "gen_ms_median": round(1000 * statistics.median(times), 1), "gen_ms_max": round(1000 * max(times), 1),
        "validation_issues": issues,
        "hook_found": len(hk),
        "hook_exact_duplicate_pairs": exact, "hook_near_duplicate_rate": round(near / pairs, 4),
        "hook_mean_similarity": round(statistics.mean(sims), 4) if sims else None,
        "unique_hook_contours": len({h[0] for h in hk}),
        "unique_drum_patterns": len(set(dr)),
        "unique_progressions_by_degree": len(set(progs)),
        "unique_forms": len(set(forms)),
        "unique_keys": len(set(keys)),
        "bpm_range": [min(bpms), max(bpms)],
        "duration_error_s_max": round(max(abs(a - req["seconds"]) for a in lens), 2),
        "energy_span_mean": round(statistics.mean(energy_span), 3),
        "tracks_mean": round(statistics.mean(roles_n), 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=100)
    ap.add_argument("--out", default=str(ROOT / "docs" / "benchmark"))
    ap.add_argument("--tasks", default=",".join(TASKS))
    a = ap.parse_args()
    seeds = list(range(1, a.seeds + 1))
    A.generate({"preset": "Трап", "seconds": 20, "seed": 0})
    res = [measure(k, TASKS[k], seeds) for k in a.tasks.split(",")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    from app.engine.arranger.contracts import ENGINE_VERSION

    doc = {"engine": ENGINE_VERSION, "date": time.strftime("%Y-%m-%d"), "results": res}
    (out / f"arranger_{ENGINE_VERSION}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    cols = ["task", "gen_ms_median", "validation_issues", "hook_found", "hook_exact_duplicate_pairs", "hook_near_duplicate_rate", "unique_hook_contours", "unique_drum_patterns", "unique_progressions_by_degree", "unique_forms", "unique_keys", "energy_span_mean", "tracks_mean"]
    print("| " + " | ".join(cols) + " |")
    print("|" + "---|" * len(cols))
    for r in res:
        print("| " + " | ".join(str(r[c]) for c in cols) + " |")


if __name__ == "__main__":
    main()
