import argparse
import pickle
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import build_tune_styles as BS

OUT = ROOT / "app" / "engine" / "data" / "tune_aims.npz"


def main():
    from app.engine.arranger import liking as LK, midilearn as ML, tunecritic as TK, tunemodel as TM

    ap = argparse.ArgumentParser()
    ap.add_argument("genres")
    ap.add_argument("songs")
    ap.add_argument("--count", type=int, default=140)
    ap.add_argument("--keep", type=float, default=0.75)
    ap.add_argument("--out", default=str(OUT))
    A = ap.parse_args()
    every = [s for s in pickle.load(open(A.genres, "rb")) if not BS.held(s)]
    groups = {g: [s for s in every if g in s["tags"]] for g in BS.TG.GROUPS}
    groups["pop909"] = [s for i, s in enumerate(pickle.load(open(A.songs, "rb"))) if s["dom"] == 0 and i % 7]
    out = {}
    for g, songs in groups.items():
        random.Random(g).shuffle(songs)
        rows = []
        for s in songs:
            ws = [w for w in ML.windows(s) if len(w[0]) >= 10]
            if len(ws) < 2:
                continue
            ws.sort(key=lambda w: len(w[0]))
            pair, major = (ws[0], ws[-1]), not s["mode"]
            rows.append((sum(TK.score(o, ch, major) for o, ch in pair), [LK.scaled(o, ch, major) for o, ch in pair], [TM.bins([tuple(x) for x in o]) for o, _ in pair]))
            if len(rows) >= A.count / A.keep:
                break
        if len(rows) < 12:
            continue
        rows.sort(key=lambda r: -r[0])
        rows = rows[:max(12, int(len(rows) * A.keep))]
        out[f"{g}.m"] = np.round(np.array([r[1] for r in rows]) * 40).astype(np.int8)
        out[f"{g}.c"] = np.array([r[2] for r in rows], np.uint8)
        print(g, len(songs), len(rows))
    np.savez_compressed(A.out, **out)


if __name__ == "__main__":
    main()
