from __future__ import annotations

import json
import os
import statistics
import threading
import time
from pathlib import Path

MIN_RATINGS = 3
WEIGHT = 0.15
LIMIT = 400
_LOCK = threading.Lock()


def path() -> Path:
    return Path.home() / ".inkbeat" / "taste.json"


def load() -> dict:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), dict):
            data.setdefault("on", True)
            return data
    except Exception:
        pass
    return {"on": True, "items": {}}


def _save(data: dict):
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def features(spec: dict) -> dict:
    from . import manner as MN
    from . import novelty as NV

    sig = NV.signature(spec)
    return {"genre": spec["genre"], "genre_name": spec.get("genre_name", ""), "arch": spec.get("arch", ""), "bpm": float(spec["bpm"]),
            "mode": spec["key"]["mode"], "energy": float(spec.get("energy", 0.7)), "complexity": float(spec.get("complexity", 0.5)),
            "inst": _inst(spec), "mel": MN.of_spec(spec), "form": sig["form"], "degrees": sig["degrees"], "groove": sig["groove"], "prog": sig["prog"][:4]}


def _inst(spec: dict) -> list:
    name = lambda r: str(r.get("pack") or r.get("name") or r.get("preset") or "")
    return [f"{t['role']}:{name(t['instrument_ref'])}" for t in spec["tracks"] if t["role"] in ("chords", "lead", "bass", "pad")]


def _jac(a, b) -> float:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def _grams(seq, k=2):
    return {tuple(seq[i:i + k]) for i in range(max(0, len(seq) - k + 1))}


def similarity(a: dict, b: dict) -> float:
    from . import manner as MN

    s = 0.25 if a["genre"] == b["genre"] else 0.12 if a.get("arch") and a.get("arch") == b.get("arch") else 0.0
    s += 0.2 * max(0.0, 1.0 - abs(a["bpm"] - b["bpm"]) / 20.0)
    s += 0.1 if a["mode"] == b["mode"] else 0.0
    s += 0.1 * max(0.0, 1.0 - abs(a["energy"] - b["energy"]) * 2)
    s += 0.15 * (1.0 if a["degrees"] and a["degrees"] == b["degrees"] else _jac(_grams(a["degrees"]), _grams(b["degrees"])))
    s += 0.12 * _jac([tuple(x) for x in a["groove"]], [tuple(x) for x in b["groove"]])
    s += 0.08 * (1.0 if a["form"] == b["form"] else 0.0)
    if a.get("inst") and b.get("inst"):
        s += 0.12 * _jac(a["inst"], b["inst"])
    x, y = a.get("mel"), b.get("mel")
    if x and y:
        near = [max(0.0, 1.0 - abs(x[k] - y[k]) / (2 * MN.FEATS[k])) for k in MN.FEATS if x.get(k) is not None and y.get(k) is not None]
        s += 0.16 * sum(near) / len(near) if near else 0.0
    return round(s, 4)


def chosen(best: dict, others: list) -> dict:
    now = int(time.time())
    with _LOCK:
        data = load()
        key = f"pick:{time.time_ns()}"
        data["items"][key] = dict(best, r=1, t=now)
        for i, f in enumerate(others[:3]):
            data["items"][f"{key}:{i}"] = dict(f, r=-1, w=0.35, t=now)
        if len(data["items"]) > LIMIT:
            data["items"] = dict(sorted(data["items"].items(), key=lambda kv: -kv[1].get("t", 0))[:LIMIT])
        _save(data)
    return summary()


def _count(d: dict) -> int:
    return sum(1 for x in d["items"].values() if x.get("w", 1) >= 1)


def _mean(rows: list) -> float:
    w = sum(x[1] for x in rows)
    return sum(a * b for a, b in rows) / w if w else 0.0


def rate(key: str, spec: dict, rating: int) -> dict:
    with _LOCK:
        data = load()
        if rating == 0:
            data["items"].pop(key, None)
        else:
            data["items"][key] = dict(features(spec), r=1 if rating > 0 else -1, t=int(time.time()))
        if len(data["items"]) > LIMIT:
            keep = sorted(data["items"].items(), key=lambda kv: -kv[1].get("t", 0))[:LIMIT]
            data["items"] = dict(keep)
        _save(data)
    return summary()


def active() -> bool:
    d = load()
    return bool(d.get("on")) and _count(d) >= MIN_RATINGS


def score(spec: dict, data: dict | None = None) -> float | None:
    d = data or load()
    if not d.get("on") or _count(d) < MIN_RATINGS:
        return None
    f = features(spec)
    near = lambda r: _mean([(similarity(f, x), float(x.get("w", 1))) for x in d["items"].values() if x.get("r", 0) * r > 0])
    v = near(1) - near(-1)
    return round(max(-1.0, min(1.0, v)), 4)


def summary() -> dict:
    d = load()
    items = [x for x in d["items"].values() if x.get("w", 1) >= 1]
    likes = [x for x in items if x.get("r", 0) > 0]
    dis = [x for x in items if x.get("r", 0) < 0]
    genres: dict = {}
    for x in likes:
        g = genres.setdefault(x.get("genre_name") or x["genre"], {"n": 0, "bpm": []})
        g["n"] += 1
        g["bpm"].append(x["bpm"])
    top = sorted(genres.items(), key=lambda kv: -kv[1]["n"])[:4]
    minor = sum(1 for x in likes if x["mode"] == "minor")
    return {"on": bool(d.get("on")), "ratings": len(items), "likes": len(likes), "dislikes": len(dis), "active": bool(d.get("on")) and len(items) >= MIN_RATINGS,
            "need": max(0, MIN_RATINGS - len(items)), "minor_share": round(minor / len(likes), 2) if likes else None,
            "genres": [{"name": k, "likes": v["n"], "bpm": round(statistics.median(v["bpm"]))} for k, v in top]}


def set_on(on: bool) -> dict:
    with _LOCK:
        d = load()
        d["on"] = bool(on)
        _save(d)
    return summary()


def reset() -> dict:
    with _LOCK:
        d = load()
        d["items"] = {}
        _save(d)
    return summary()
