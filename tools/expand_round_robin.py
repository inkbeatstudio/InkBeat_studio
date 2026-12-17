import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "app" / "engine" / "data" / "content_packs.json"
PACKS = {"virtuosity": "virtuosity_drums", "bigrusty": "karoryfer.big-rusty-drums", "swirly": "karoryfer.swirly-drums",
         "gogodze": "karoryfer.gogodze-phu-vol-ii", "unruly": "karoryfer.unruly-drums"}
RR = re.compile(r"rr1(?!\d)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trees", required=True)
    ap.add_argument("--max", type=int, default=3)
    a = ap.parse_args()
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for p in man["packs"]:
        repo = PACKS.get(p["id"])
        if not repo:
            continue
        tree = set((Path(a.trees) / f"{repo}.tree").read_text(encoding="utf-8").split("\n"))
        for inst in p["instruments"]:
            base = [z for z in inst["zones"] if not z.get("seq") or z.get("seq") == 1]
            out = []
            paths0 = {z["path"] for z in base}
            for z in base:
                if not RR.search(z["path"]):
                    out.append({k: v for k, v in z.items() if k not in ("seq", "seqn")})
                    continue
                sib = [RR.sub(f"rr{k}", z["path"]) for k in range(1, a.max + 1)]
                sib = [s for s in sib if s in tree]
                n = len(sib)
                for k, s in enumerate(sib, 1):
                    zz = {kk: v for kk, v in z.items() if kk not in ("seq", "seqn")}
                    zz["path"] = s
                    if n > 1:
                        zz["seq"], zz["seqn"] = k, n
                    out.append(zz)
            paths1 = {z["path"] for z in out}
            inst["size"] = int(inst.get("size", 0) * len(paths1) / max(1, len(paths0)))
            inst["zones"] = out
        p["size"] = sum(i.get("size", 0) for i in p["instruments"])
        p["rev"] = max(int(p.get("rev", 1)), 2)
        print(p["id"], [(i["id"], len(i["zones"]), round(i["size"] / 1e6)) for i in p["instruments"]])
    MANIFEST.write_text(json.dumps(man, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
