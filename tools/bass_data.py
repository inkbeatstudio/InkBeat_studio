import argparse
import io
import pickle
import statistics
import sys
import tarfile
from pathlib import Path

import mido
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tune_data as TD


def read(raw: bytes, sung: bool, dom: int):
    try:
        m = mido.MidiFile(file=io.BytesIO(raw))
        q = m.ticks_per_beat / 4
        rows, drums = [], []
        for tr in m.tracks:
            t, on, out, prog, words = 0, {}, [], 0, 0
            for x in tr:
                t += x.time
                if x.type == "time_signature" and (x.numerator, x.denominator) != (4, 4):
                    return None
                if x.type == "program_change" and x.channel != 9:
                    prog = x.program
                elif x.type == "lyrics":
                    words += 1
                elif x.type == "note_on" and x.velocity and x.channel == 9:
                    drums.append((int(round(t / q)), x.note))
                elif x.type == "note_on" and x.velocity:
                    on.setdefault(x.note, t)
                elif x.type in ("note_off", "note_on") and x.note in on:
                    a = on.pop(x.note)
                    s = int(round(a / q))
                    if abs(a / q - s) <= 0.2:
                        out.append((s, max(1, int(round((t - a) / q))), x.note))
            if len(out) >= 16:
                rows.append((prog, words, out))
        if len(rows) < 3 or sum(len(r[2]) for r in rows) > 12000:
            return None
        low = [i for i, (p, _, o) in enumerate(rows) if 32 <= p <= 39 and statistics.median(x[2] for x in o) < 52]
        if not low:
            return None
        b = max(low, key=lambda i: len(rows[i][2]))
        rest = [i for i in range(len(rows)) if i != b]
        k = max(rest, key=lambda i: (rows[i][1] > 10, -i))
        mel = TD.skyline(rows[k][2])
        if not 52 <= statistics.median(p for _, _, p in mel) <= 90:
            return None
        bass = {}
        for a, d, p in rows[b][2]:
            if a not in bass or p < bass[a][1]:
                bass[a] = (d, p)
        bass = sorted((a, d, p) for a, (d, p) in bass.items())
        bars = (max(a + d for a, d, _ in bass) + 15) // 16
        got = TD.finish(mel, [n for i in rest for n in rows[i][2] if i != k] + [list(x) for x in bass], bars, dom)
        if not got or bars > 400:
            return None
        got["bass"] = [(a, d, p) for a, d, p in bass]
        got["kick"] = sorted({a for a, p in drums if p in (35, 36)})
        got["snare"] = sorted({a for a, p in drums if p in (38, 40, 39, 37)})
        return got
    except Exception:
        return None


def main():
    import pandas as pd

    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("tar")
    ap.add_argument("out")
    A = ap.parse_args()
    t = pd.read_csv(A.csv, low_memory=False)
    t = t[t["subset:no_license_conflict"] & t["subset:deduplicated"] & t["subset:all_valid"]]
    t = t[(t["n_notes"] >= 100) & (t["n_notes"] < 12000) & (t["n_tracks"] >= 3)]
    info = {}
    for f, sung, g in zip(t["mid"], t["has_lyrics"], t["genres"].fillna("")):
        info[f[2:]] = (bool(sung), g)
    out = []
    with tarfile.open(A.tar) as tf:
        for m in tf:
            k = m.name[2:] if m.name.startswith("./") else m.name
            if m.isfile() and k in info and m.size < 600_000:
                r = read(tf.extractfile(m).read(), info[k][0], 1)
                if r:
                    r["genres"] = info[k][1]
                    out.append(r)
    print(len(out), "з барабанами", sum(len(x["kick"]) > 8 for x in out), "нот басу", sum(len(x["bass"]) for x in out), np.mean([x["mode"] for x in out]).round(2))
    pickle.dump(out, open(A.out, "wb"))


if __name__ == "__main__":
    main()
