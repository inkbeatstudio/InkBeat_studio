import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import mido

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "edm_model.json"
TRIADS = {(0, 4, 7): 0, (0, 3, 7): 1}


def notes(f: Path):
    m = mido.MidiFile(str(f))
    t, on, out = 0, {}, []
    for x in m.tracks[-1]:
        t += x.time
        if x.type == "note_on" and x.velocity > 0:
            on[x.note] = (t, x.velocity)
        elif x.type in ("note_off", "note_on") and x.note in on:
            a, v = on.pop(x.note)
            out.append((a, t - a, x.note, v))
    return m.ticks_per_beat, sorted(out)


def root_of(pcs: set):
    for r in range(12):
        s = {(p - r) % 12 for p in pcs}
        for tri, kind in TRIADS.items():
            if set(tri) <= s:
                return r, kind
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("midi")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--limit", type=int, default=260)
    a = ap.parse_args()
    cells, count = {}, Counter()
    files = sorted(Path(a.midi).rglob("*.mid"))
    used = 0
    for f in files:
        tpb, ns = notes(f)
        s16 = tpb // 4
        if any(n[0] % s16 for n in ns):
            continue
        low = [n for n in ns if n[2] < 48]
        top = [n for n in ns if n[2] >= 48]
        if not low or not top:
            continue
        used += 1
        for w in range(0, 8, 2):
            t0, t1 = w * 16 * s16, (w + 2) * 16 * s16
            hi = [n for n in top if t0 <= n[0] < t1]
            lo = [n for n in low if t0 <= n[0] < t1]
            on = sorted({(n[0] - t0) // s16 for n in hi})
            if not 2 <= len(on) <= 20 or not 1 <= len(lo) <= 24:
                continue
            ln, vel = {}, {}
            for n in hi:
                q = (n[0] - t0) // s16
                ln.setdefault(q, []).append(n[1] / s16)
                vel.setdefault(q, []).append(n[3])
            bass = []
            for n in lo:
                pcs = {x[2] % 12 for x in top if x[0] <= n[0] < x[0] + x[1] or x[0] == n[0]}
                r = root_of(pcs)
                iv = (n[2] - r[0]) % 12 if r else 0
                bass.append(((n[0] - t0) // s16, max(1, round(n[1] / s16)), iv if iv in (0, 7) else 0, n[2]))
            floor = min(b[3] for b in bass)
            bass = tuple((q, d, iv, int(p - floor >= 12)) for q, d, iv, p in bass)
            if len({b[0] for b in bass}) != len(bass):
                continue
            k = (tuple((q, max(1, round(statistics.median(ln[q])))) for q in on), bass)
            count[k] += 1
            cells.setdefault(k, vel)
    keep = []
    for k, n in count.most_common():
        x = {("c", q) for q, _ in k[0]} | {("b", q) for q, *_ in k[1]}
        if any(len(x & y) / len(x | y) > 0.72 for y, _, _ in keep):
            continue
        keep.append((x, k, n))
        if len(keep) >= a.limit:
            break
    out = [{"n": n, "c": [list(x) for x in k[0]], "b": [list(x) for x in k[1]]} for _, k, n in keep]
    Path(a.out).write_text(json.dumps({"v": 1, "files": used, "cells": out}, separators=(",", ":")), encoding="utf-8")
    print("файлів", used, "з", len(files), "різних клітинок", len(count), "залишено", len(out), "байт", Path(a.out).stat().st_size)
    for c in out[:12]:
        g = lambda xs: "".join("x" if i in {q[0] for q in xs} else "." for i in range(32))
        print(c["n"], "акорди", g(c["c"]), "бас", g(c["b"]))


if __name__ == "__main__":
    main()
