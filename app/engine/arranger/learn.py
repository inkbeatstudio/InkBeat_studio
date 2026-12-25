from __future__ import annotations

import json
import os
import random
import statistics
import threading
import time
from collections import Counter
from pathlib import Path

from . import contracts as K
from . import profiles as PR

VERSION = 1
MIN_SONGS = 3
MAX_SONGS = 60
_LOCK = threading.RLock()


def path() -> Path:
    return Path.home() / ".inkbeat" / "learned.json"


def load() -> dict:
    data = None
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except Exception:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("genres"), dict):
        data = {"v": VERSION, "on": True, "genres": {}}
    data.setdefault("on", True)
    if not isinstance(data.get("pending"), list):
        data["pending"] = []
    return data


def _save(data: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _compact(ref: dict) -> dict:
    keep = ("title", "bpm", "bpb", "sections", "roles", "kinds", "beat", "bass", "groove", "levels", "seconds")
    return dict({k: ref.get(k) for k in keep}, t=int(time.time()))


def add(genre: str, pid: str, ref: dict | None = None) -> dict:
    if genre not in PR.PROFILES:
        raise ValueError("Невідомий жанр.")
    if ref is None:
        from . import reference as REF

        ref = REF.analyse(pid)
    with _LOCK:
        data = load()
        songs = data["genres"].setdefault(genre, {})
        songs[pid] = _compact(ref)
        while len(songs) > MAX_SONGS:
            songs.pop(min(songs, key=lambda k: songs[k].get("t", 0)))
        _save(data)
    return status()


def remove(genre: str, pid: str | None = None) -> dict:
    with _LOCK:
        data = load()
        if pid is None:
            data["genres"].pop(genre, None)
        elif genre in data["genres"]:
            data["genres"][genre].pop(pid, None)
            if not data["genres"][genre]:
                data["genres"].pop(genre)
        _save(data)
    return status()


def set_on(on: bool) -> dict:
    with _LOCK:
        data = load()
        data["on"] = bool(on)
        _save(data)
    return status()


def pend(genre: str, file: str) -> None:
    with _LOCK:
        data = load()
        if not any(x.get("file") == file for x in data["pending"]):
            data["pending"].append({"genre": genre, "file": file})
            _save(data)


def unpend(file: str) -> None:
    with _LOCK:
        data = load()
        left = [x for x in data["pending"] if x.get("file") != file]
        if len(left) != len(data["pending"]):
            data["pending"] = left
            _save(data)


def pending() -> list[dict]:
    return [x for x in load()["pending"] if isinstance(x, dict) and x.get("genre") in PR.PROFILES and Path(str(x.get("file"))).is_file()]


def status() -> dict:
    data = load()
    out = []
    for g, songs in data["genres"].items():
        if g not in PR.PROFILES or not songs:
            continue
        out.append({"id": g, "name": PR.PROFILES[g]["name"], "count": len(songs), "active": bool(data["on"]) and len(songs) >= MIN_SONGS,
                    "bpm": round(statistics.median(float(s["bpm"]) for s in songs.values())),
                    "songs": [{"pid": k, "title": s.get("title") or k, "bpm": round(float(s["bpm"]))} for k, s in songs.items()]})
    return {"on": bool(data["on"]), "need": MIN_SONGS, "genres": sorted(out, key=lambda x: x["name"])}


def songs(genre: str) -> list[dict]:
    data = load()
    if not data["on"]:
        return []
    s = data["genres"].get(genre) or {}
    return [s[k] for k in sorted(s)] if len(s) >= MIN_SONGS else []


def _fit_bpm(bpm: float, lo: float, hi: float) -> tuple[float, int]:
    for m in (1, 2, 0.5):
        if lo - 6 <= bpm * m <= hi + 6:
            return bpm * m, int(m == 1)
    return min(hi, max(lo, bpm)), 0


def _by_kind(song: dict, key: str) -> dict:
    out = {}
    for s, pat in zip(song.get("sections") or [], song.get(key) or []):
        if pat and len(pat) > len(out.get(s["kind"]) or []):
            out[s["kind"]] = pat
    return out


def _form(song: dict, seconds: float, bpm: float, bpb: int) -> list | None:
    secs = [{"kind": s["kind"], "bars": max(4, int(round(s["bars"] / 4)) * 4), "energy": s["energy"]} for s in song.get("sections") or []]
    kinds = {s["kind"] for s in secs}
    if len(secs) < 4 or statistics.median(s["bars"] for s in secs) < 8 or not kinds & {"chorus", "drop"} or len(kinds) < 3 or len(secs) > 16:
        return None
    total = sum(s["bars"] for s in secs) * bpb * 60.0 / bpm
    return secs if abs(total - seconds) <= 0.25 * seconds else None


def enrich(req: dict, genre: str, seed: int) -> dict:
    pool = songs(genre)
    if not pool:
        return req
    rng = random.Random(int(seed) ^ 0x1EA27)
    prof = PR.get(genre)
    lo, hi = prof["bpm"]
    meter = req.get("meter")
    bpb = int(meter[0]) if isinstance(meter, (list, tuple)) and meter else 4
    same = [s for s in pool if int(s.get("bpb") or 4) == bpb and (not meter or int(meter[1]) == 4)]
    if len(same) < MIN_SONGS:
        return req
    out = dict(req)
    fits = [_fit_bpm(float(s["bpm"]), lo, hi) for s in same]
    if not out.get("bpm"):
        out["bpm"] = round(max(K.LIMITS["bpm"][0], min(K.LIMITS["bpm"][1], rng.choice(fits)[0])), 1)
    donors = [s for s, (_, direct) in zip(same, fits) if direct]
    if not out.get("sections_exact") and not out.get("form_variant"):
        forms = [f for f in (_form(s, float(out.get("seconds") or 120), float(out["bpm"]), bpb) for s in same) if f]
        if forms and rng.random() < 0.7:
            out["sections_exact"] = rng.choice(forms)
    known = [r for r in K.ROLES if sum(r in (s.get("roles") or []) for s in same) >= max(2, 0.5 * len(same))]
    seen, act = Counter(), {}
    for s in same:
        for sec in s.get("sections") or []:
            seen[sec["kind"]] += 1
            act.setdefault(sec["kind"], Counter()).update(set(sec.get("roles") or []))
    roles = {k: sorted(r for r, n in c.items() if n >= 0.5 * seen[k]) for k, c in act.items() if seen[k] >= 2}
    for k in ("verse", "chorus", "drop", "postchorus"):
        if k in roles:
            roles[k] = sorted(set(roles[k]) | ({"bass", "chords"} & set(known)))
    pairs = [(d, b) for d, b in ((_by_kind(s, "beat"), _by_kind(s, "bass")) for s in donors) if d and b]
    drums, bass = rng.choice(pairs) if pairs else ({}, {})
    if bass:
        rest = max(bass.values(), key=len)
        bass = {**{k: rest for k in drums}, **bass}
    grooves = [s["groove"] for s in same if s.get("groove")]
    groove = {}
    for st in {k for g in grooves for k in g}:
        v = [float(g[st]) for g in grooves if st in g]
        if len(v) >= 2:
            groove[st] = round(statistics.median(v), 4)
    levels = {}
    for r in {k for s in same for k in (s.get("levels") or {})}:
        v = [float(s["levels"][r]) for s in same if r in (s.get("levels") or {})]
        if len(v) >= 2:
            levels[r] = round(statistics.median(v), 1)
    out["reference"] = {"title": "", "learned": len(same), "roles": sorted(known), "by_kind": {"roles": roles, "drums": drums, "bass": bass},
                        "core": "beat", "pat_bars": 2, "groove": groove, "levels": levels, "melody": True, "keep_lead": True}
    return out
