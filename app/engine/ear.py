from __future__ import annotations

import copy
import tempfile
from pathlib import Path

KEY = "ear"
MODEL = "facebook/audiobox-aesthetics"
WEIGHT = 0.4
SPAN = 0.45


def ready() -> bool:
    try:
        from . import extra_models as XM
        from . import sidecar

        return XM.path(KEY) is not None and sidecar.ready(KEY)
    except Exception:
        return False


def judge(files: list, progress=None) -> list[dict] | None:
    if not files or not ready():
        return None
    from . import extra_models as XM
    from . import sidecar

    try:
        got = sidecar.run(KEY, "ear", {"model": str(XM.path(KEY)), "files": [str(f) for f in files]}, progress, timeout=1800)["scores"]
    except Exception:
        return None
    rows = [got.get(str(f)) for f in files]
    return rows if all(rows) else None


def points(rows: list[dict]) -> list[float]:
    vals = [0.75 * r["joy"] + 0.25 * r["clean"] for r in rows]
    mid = sum(vals) / len(vals)
    return [round(WEIGHT * max(-SPAN, min(SPAN, v - mid)), 4) for v in vals]


def compare(specs: list, cancel=None, step=None) -> list[dict] | None:
    if len(specs) < 2 or not ready():
        return None
    from .arranger import ideas as ID

    if not ID.ready():
        return None
    with tempfile.TemporaryDirectory(prefix="inkbeat_ear_") as tmp:
        files = []
        for i, spec in enumerate(specs):
            if step:
                step(i / (len(specs) + 1))
            sp = copy.deepcopy(spec)
            try:
                ID.level(sp, cancel)
                ID.preview(sp, Path(tmp) / f"{i}.wav", cancel)
            except Exception:
                return None
            files.append(Path(tmp) / f"{i}.wav")
        if step:
            step(len(specs) / (len(specs) + 1))
        return judge(files)
