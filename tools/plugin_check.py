import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from app.engine import content as CT
from app.engine import plugstore as PS
from app.engine import vst as VST


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    CT.library_root = lambda: tmp
    for k in PS.CATALOG:
        PS.install(k)
        print(k, "OK")
    rows = VST.config()["plugins"]
    for x in rows:
        print(x.get("name"), x.get("instrument"), x.get("error") or "")
    if any(x.get("error") for x in rows) or len(rows) < 6:
        return 1
    groups = PS.patches()
    print("звуків:", sum(map(len, groups.values())))
    for g in ("Basses", "Leads", "Pads"):
        r = PS.sample("", None, None, "", f"{g}/{groups[g][0]}")
        print(r["name"], len(r["zones"]), r["zones"][0]["root"])
        if len(r["zones"]) < 20:
            return 1
    hall = next(x for x in rows if "Hall" in x["name"])
    click = np.zeros((2, 44100), np.float32)
    click[:, 100] = 0.9
    tail = VST.process_array(click, 44100, hall["path"], hall["name"], None, keep_tail=True)
    print("хвіст ревербератора:", float(np.abs(tail[:, 4000:]).max()))
    return 0 if np.abs(tail[:, 4000:]).max() > 1e-4 else 1


if __name__ == "__main__":
    sys.exit(main())
