import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import build_tune_critic as B

GENRES = "ua_pop,ua_poprap,rnb,house,rock,ballad,lofi,kpop,synthwave,indie_folk,emorap,dance_pop"


def made(genres: list, seeds: int) -> list:
    from app.engine import arranger as AR

    out = []
    for g in genres:
        for s in range(seeds):
            sp = AR.generate({"preset": g, "seconds": 120, "seed": 500 + s})
            lead = next((t for t in sp["tracks"] if t["role"] == "lead"), None)
            q = sp["ppq"] // 4
            for x in sp["sections"] if lead else []:
                if x["kind"] in ("verse", "chorus", "drop") and x["bars"] >= 8:
                    a = x["start_bar"] * q * 16
                    o = sorted([round((n["start_tick"] - a) / q), min(16, max(1, round(n["duration_tick"] / q))), n["pitch"] - sp["key"]["tonic"]] for n in lead["notes"] if a - q // 2 <= n["start_tick"] < a + 128 * q - q // 2)
                    if len(o) >= 10:
                        out.append((f"{g}{s}", o))
    return out


def main():
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict

    from app.engine.arranger import tunecritic as K

    ap = argparse.ArgumentParser()
    ap.add_argument("songs", type=Path)
    ap.add_argument("--genres", default=GENRES)
    ap.add_argument("--seeds", type=int, default=16)
    ap.add_argument("--out", type=Path)
    A = ap.parse_args()
    f = lambda o: K.feats(o, [(0, 0)] * 16, True)
    mine = made(A.genres.split(","), A.seeds)
    Y, gy = np.array([f(o) for _, o in mine]), np.array([g for g, _ in mine])
    res = {}
    for name, ok in (("поп", lambda d: d == 0), ("інші", lambda d: d != 0)):
        rows = [f(o) for o, _, _, d in B.real(A.songs, True) if ok(d)]
        X = np.array(rows)
        n, rng = min(len(X), len(Y), 500), np.random.default_rng(0)
        a, b = rng.permutation(len(X))[:n], rng.permutation(len(Y))[:n]
        z, y = np.r_[X[a], Y[b]], np.r_[np.zeros(n), np.ones(n)]
        p = cross_val_predict(HistGradientBoostingClassifier(max_iter=150, learning_rate=0.06, max_leaf_nodes=8), z, y, groups=np.r_[[f"r{i // 4}" for i in a], gy[b]], cv=StratifiedGroupKFold(5), method="predict_proba")[:, 1]
        res[name] = {"фраз": n, "розпізнавання": round(float(roc_auc_score(y, p)), 3)}
    print(json.dumps(res, ensure_ascii=False))
    if A.out:
        A.out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
