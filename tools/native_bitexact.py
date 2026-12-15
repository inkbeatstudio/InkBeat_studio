import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf


def render(binary, plan, out, library, extra=()):
    args = [binary, "--plan", str(plan), "--out", str(out), "--sr", "44100", *extra]
    if library:
        args += ["--library", library]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return sf.read(str(out), dtype="float32", always_2d=True)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--plans", required=True)
    ap.add_argument("--library", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--strip-reverb", action="store_true")
    ap.add_argument("--new-args", default="")
    ap.add_argument("--exact", action="store_true")
    a = ap.parse_args()
    rows = []
    with tempfile.TemporaryDirectory(prefix="ib_bitexact_") as tmp:
        for pf in sorted(Path(a.plans).glob("*.json")):
            plan = json.loads(pf.read_text(encoding="utf-8"))
            if a.strip_reverb:
                for holder in plan.get("tracks", []) + plan.get("buses", []) + [plan.get("master") or {}]:
                    holder["fx"] = [f for f in holder.get("fx") or [] if f.get("type") != "reverb"]
                pf = Path(tmp) / pf.name
                pf.write_text(json.dumps(plan), encoding="utf-8")
            fx = sorted({f.get("type") for t in plan.get("tracks", []) for f in t.get("fx") or []} | {f.get("type") for b in plan.get("buses", []) for f in b.get("fx") or []} | {f.get("type") for f in (plan.get("master") or {}).get("fx") or []})
            x = render(a.old, pf, Path(tmp) / "old.wav", a.library)
            y = render(a.new, pf, Path(tmp) / "new.wav", a.library, a.new_args.split())
            n = min(len(x), len(y))
            d = np.abs(x[:n] - y[:n])
            peak = float(np.abs(x).max()) or 1.0
            rows.append({"plan": pf.name, "frames": n, "same_length": len(x) == len(y), "identical": bool(len(x) == len(y) and not d.any()), "max_abs_diff": float(d.max()), "rel_db": float(20 * np.log10(max(1e-12, d.max()) / peak)), "reverb": "reverb" in fx})
            r = rows[-1]
            print(f"{pf.name}: identical={r['identical']} max_diff={r['max_abs_diff']:.3g} ({r['rel_db']:.1f} dB to peak) reverb={r['reverb']}", flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    bad = [r for r in rows if not r["same_length"] or (not r["identical"] and (a.exact or not r["reverb"])) or r["rel_db"] > -100]
    print(f"identical {sum(r['identical'] for r in rows)} / {len(rows)}, unexpected {len(bad)}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
