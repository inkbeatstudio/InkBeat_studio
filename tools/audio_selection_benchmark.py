import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--out", default=str(ROOT / "docs" / "benchmark" / "audio_selection.json"))
    args = ap.parse_args()
    from app.engine import arranger as AR
    from app.engine import native_render as NR
    from app.engine.arranger import audio_score as AS

    if not NR.binary():
        print("native renderer is not available")
        return 1
    rows = []
    t0 = time.time()
    for genre in ["Трап", "Поп", "Лоу-фай", "Рок", "Хаус"]:
        for sd in range(1, args.seeds + 1):
            req = {"preset": genre, "seconds": args.seconds, "seed": sd * 1009, "quality": "studio"}
            sym = AR.generate_best(req, [], 4, audio=False)
            aud = AR.generate_best(req, [], 4)
            heard = {h["seed"]: h for h in aud["selection"].get("audio") or []}
            s_sym = heard.get(sym["seed"]) or AS.score_spec(sym)
            s_aud = heard[aud["seed"]]
            rows.append({"genre": genre, "seed": req["seed"], "changed": sym["seed"] != aud["seed"], "symbolic_pick": {k: float(s_sym[k]) for k in ("score", "clarity", "low_end", "contrast", "peak")},
                         "audio_pick": {k: float(s_aud[k]) for k in ("score", "clarity", "low_end", "contrast", "peak")}, "master_vol": aud.get("master_vol", 0)})
            print(genre, req["seed"], rows[-1]["changed"], rows[-1]["symbolic_pick"]["score"], rows[-1]["audio_pick"]["score"], flush=True)
    n = len(rows)
    mean = lambda key, pick: round(sum(r[pick][key] for r in rows) / n, 4)
    summary = {"requests": n, "changed": sum(r["changed"] for r in rows), "seconds": round(time.time() - t0, 1),
               "symbolic_pick": {k: mean(k, "symbolic_pick") for k in ("score", "clarity", "low_end", "contrast")},
               "audio_pick": {k: mean(k, "audio_pick") for k in ("score", "clarity", "low_end", "contrast")},
               "over_full_scale": sum(r["audio_pick"]["peak"] > 0.98 for r in rows), "master_lowered": sum(r["master_vol"] < 0 for r in rows)}
    Path(args.out).write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
