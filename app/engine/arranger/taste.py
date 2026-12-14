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
    from . import novelty as NV

    sig = NV.signature(spec)
    return {"genre": spec["genre"], "genre_name": spec.get("genre_name", ""), "arch": spec.get("arch", ""), "bpm": float(spec["bpm"]),
            "mode": spec["key"]["mode"], "energy": float(spec.get("energy", 0.7)), "complexity": float(spec.get("complexity", 0.5)),
            "form": sig["form"], "degrees": sig["degrees"], "groove": sig["groove"], "prog": sig["prog"][:4]}


def _jac(a, b) -> float:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 0.0


def _grams(seq, k=2):
    return {tuple(seq[i:i + k]) for i in range(max(0, len(seq) - k + 1))}


def similarity(a: dict, b: dict) -> float:
    s = 0.25 if a["genre"] == b["genre"] else 0.12 if a.get("arch") and a.get("arch") == b.get("arch") else 0.0
    s += 0.2 * max(0.0, 1.0 - abs(a["bpm"] - b["bpm"]) / 20.0)
    s += 0.1 if a["mode"] == b["mode"] else 0.0
    s += 0.1 * max(0.0, 1.0 - abs(a["energy"] - b["energy"]) * 2)
    s += 0.15 * (1.0 if a["degrees"] and a["degrees"] == b["degrees"] else _jac(_grams(a["degrees"]), _grams(b["degrees"])))
    s += 0.12 * _jac([tuple(x) for x in a["groove"]], [tuple(x) for x in b["groove"]])
    s += 0.08 * (1.0 if a["form"] == b["form"] else 0.0)
    return round(s, 4)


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
    return bool(d.get("on")) and len(d["items"]) >= MIN_RATINGS


def score(spec: dict, data: dict | None = None) -> float | None:
    d = data or load()
    if not d.get("on") or len(d["items"]) < MIN_RATINGS:
        return None
    f = features(spec)
    likes = [similarity(f, x) for x in d["items"].values() if x.get("r", 0) > 0]
    dis = [similarity(f, x) for x in d["items"].values() if x.get("r", 0) < 0]
    v = (statistics.mean(likes) if likes else 0.0) - (statistics.mean(dis) if dis else 0.0)
    return round(max(-1.0, min(1.0, v)), 4)


def summary() -> dict:
    d = load()
    items = list(d["items"].values())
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
