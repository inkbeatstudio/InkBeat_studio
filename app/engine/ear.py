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


STYLE_KEY = "ear_style"
CLASSES = {
    "Hip hop music": (0.05, ("hiphop", "hiphop_old", "hiphop_new", "boombap", "trap", "drill", "phonk", "ua_rap", "emorap", "lounge_rap", "ua_poprap", "lofi")),
    "Drum and bass": (0.18, ("dnb", "dnb_rave", "dnb_trap", "drumstep", "neuro", "liquid", "breakbeat")), "Dubstep": (0.3, ("dubstep", "drumstep", "melodic_bass")),
    "Rock music": (0.09, ("rock", "poprock", "hardrock", "indierock", "poppunk", "metal")), "Heavy metal": (0.15, ("metal", "hardrock")), "Punk rock": (0.06, ("poppunk",)),
    "Techno": (0.2, ("techno", "melodic_techno", "techhouse")), "House music": (0.08, ("house", "techhouse", "deephouse", "afrohouse", "ukgarage", "ua_pophouse", "ua_slap")),
    "Trance music": (0.18, ("trance", "edm", "melodic_techno")), "Electronic dance music": (0.12, ("edm", "future_bass", "dance_pop")), "Pop music": (0.03, ("ua_pop", "dance_pop", "kpop")),
    "Rhythm and blues": (0.05, ("rnb",)), "Reggae": (0.05, ("reggaeton", "afrobeats")), "Ambient music": (0.1, ("chillout",)), "Orchestra": (0.1, ("cinematic",)), "Folk music": (0.06, ("indie_folk", "ethno")),
}
TOY = ("Video game music", "Jingle (music)")


def styles_ready() -> bool:
    try:
        from . import extra_models as XM
        from . import sidecar

        return XM.path(STYLE_KEY) is not None and sidecar.ready(STYLE_KEY)
    except Exception:
        return False


def styles(files: list) -> list[dict] | None:
    if not files or not styles_ready():
        return None
    from . import extra_models as XM
    from . import sidecar

    try:
        got = sidecar.run(STYLE_KEY, "styles", {"model": str(XM.path(STYLE_KEY)), "files": [str(f) for f in files], "labels": list(CLASSES) + list(TOY)}, timeout=1800)["scores"]
    except Exception:
        return None
    rows = [got.get(str(f)) for f in files]
    return rows if all(rows) else None


def likeness(row: dict, genres: list) -> float | None:
    vals = []
    for g in genres:
        hits = [min(1.0, row.get(c, 0.0) / ref) for c, (ref, gs) in CLASSES.items() if g in gs]
        if hits:
            vals.append(max(hits))
    return round(sum(vals) / len(vals), 3) if vals else None


def hear(files: list, genres: list | None = None) -> list[dict] | None:
    base = judge(files)
    if not base:
        return None
    looks = styles(files) if genres else None
    out = []
    for i, r in enumerate(base):
        s = 0.75 * r["joy"] + 0.25 * r["clean"]
        x = {**r, "score": round(s, 4)}
        if looks:
            like = likeness(looks[i], genres)
            toy = max(looks[i].get(t, 0.0) for t in TOY)
            if like is not None:
                x["like"] = like
                x["score"] = round(s + 0.6 * like, 4)
            x["score"] = round(x["score"] - 2.0 * min(0.15, toy), 4)
        out.append(x)
    return out


def points(rows: list[dict]) -> list[float]:
    vals = [r.get("score", 0.75 * r["joy"] + 0.25 * r["clean"]) for r in rows]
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
        return hear(files, [specs[0]["genre"]] + list(specs[0].get("fusion") or []))
