from __future__ import annotations

import json
import os
import random
import threading
import time
import uuid
from pathlib import Path

import numpy as np

LIMIT = 1500
START = 8
CAP = 1.6
RIDGE = 14.0
HELD: dict = {}
PAIRS: dict = {}
_LOCK = threading.RLock()


def path() -> Path:
    return Path.home() / ".inkbeat" / "liking.json"


def load() -> dict:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except Exception:
        d = {}
    return {"on": d.get("on") is not False, "rows": list(d.get("rows") or []), "w": d.get("w"), "hit": d.get("hit"), "n": int(d.get("n") or 0), "engine": d.get("engine")}


def _save(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def size() -> int:
    from . import tunecritic as TK

    m = TK.load()
    return len(m["mean"]) if m else 0


def scaled(o: list, chords: list, major: bool) -> np.ndarray:
    from . import tunecritic as TK

    m = TK.load()
    return np.clip((np.array(TK.feats(o, chords, major), np.float32) - m["mean"]) / m["std"], -3, 3)


def of_spec(spec: dict) -> list | None:
    from . import novelty as NV
    from . import tunes as TU

    if spec["meter"] != {"numerator": 4, "denominator": 4} or not size():
        return None
    s = next((s for s in spec["sections"] if s["kind"] in ("chorus", "drop")), None)
    if s is None:
        return None
    k = TU.stretch_of(spec)
    q = spec["ppq"] * k / 4
    best: dict = {}
    for n in NV.main_line(spec):
        a = round((n["start_tick"] - s["start_tick"]) / q)
        if 0 <= a < 128 and n["start_tick"] < s["end_tick"] and (a not in best or n["pitch"] > best[a][2]):
            best[a] = [a, max(1, min(16, round(n["duration_tick"] / q))), n["pitch"] - spec["key"]["tonic"] - 36]
    o = [best[a] for a in sorted(best)]
    if len(o) < 6:
        return None
    ch = TU.half_bars(spec["chords"], spec["key"]["tonic"], s["start_tick"], int(spec["ppq"] * 2 * k), spec["total_ticks"])
    return [round(float(x), 2) for x in scaled(o, ch, spec["key"]["mode"] == "major")]


def solve(D: np.ndarray, y: np.ndarray, wt: np.ndarray, prior: np.ndarray, steps: int = 12) -> np.ndarray:
    w = prior.copy()
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(D @ w, -20, 20)))
        g = D.T @ (wt * (p - y)) + RIDGE * (w - prior)
        H = (D * (wt * np.maximum(1e-3, p * (1 - p)))[:, None]).T @ D + RIDGE * np.eye(len(w))
        d = np.linalg.solve(H, g)
        w = w - d
        if abs(d).max() < 1e-4:
            break
    return w


def _fit(d: dict) -> None:
    n = size()
    rows = [r for r in d["rows"] if len(r["d"]) == n]
    base = shared()
    prior = base if base is not None else np.zeros(n)
    d["n"] = sum(r.get("w", 1) >= 1 for r in rows)
    if len(rows) < START:
        d.update(w=None, hit=None)
        return
    D = np.array([r["d"] for r in rows], np.float64)
    wt = np.array([float(r.get("w", 1)) for r in rows])
    y = np.ones(len(D))
    d["w"] = [round(float(x), 4) for x in solve(D, y, wt, prior)]
    d["hit"] = None
    if len(rows) >= 24:
        order = np.random.default_rng(0).permutation(len(rows))
        ok = tot = 0.0
        for part in np.array_split(order, 6):
            keep = np.setdiff1d(order, part)
            w = solve(D[keep], y[keep], wt[keep], prior)
            ok += float((wt[part] * (D[part] @ w > 0)).sum())
            tot += float(wt[part].sum())
        d["hit"] = round(100 * ok / tot)


def shared() -> np.ndarray | None:
    from . import commons as CO

    d = CO.load()
    w = d.get("liking") if d["on"] else None
    return np.array(w, np.float64) if isinstance(w, list) and len(w) == size() else None


def weights() -> list | None:
    d = load()
    if not d["on"]:
        return None
    if d["w"] and len(d["w"]) == size():
        return d["w"]
    w = shared()
    return [round(float(x), 4) for x in w] if w is not None else None


def score(w: list, o: list, chords: list, major: bool) -> float:
    if len(o) < 6 or len(w) != size():
        return 0.0
    return float(np.clip(scaled(o, chords, major) @ np.array(w, np.float32), -CAP, CAP))


def vote(better: list, worse: list, genre: str, w: float = 1.0) -> dict:
    with _LOCK:
        d = load()
        d["rows"].append({"d": [round(a - b, 2) for a, b in zip(better, worse)], "g": genre, "w": w, "t": int(time.time())})
        d["rows"] = d["rows"][-LIMIT:]
        _fit(d)
        _save(d)
    from . import commons as CO

    CO.sync_soon(True) if d["n"] % 10 == 0 else None
    return status()


def status() -> dict:
    d = load()
    genres: dict = {}
    for r in d["rows"]:
        if r.get("w", 1) >= 1:
            genres[r["g"]] = genres.get(r["g"], 0) + 1
    return {"on": d["on"], "n": d["n"], "hit": d["hit"], "active": bool(d["on"] and weights()), "need": max(0, START - len(d["rows"])), "genres": genres}


def set_on(on: bool) -> dict:
    with _LOCK:
        d = load()
        d["on"] = bool(on)
        _save(d)
    return status()


def reset() -> dict:
    with _LOCK:
        _save({"on": load()["on"], "rows": []})
    return status()


def hold(seed: int, w: list | None) -> None:
    HELD[int(seed)] = w
    while len(HELD) > 80:
        HELD.pop(next(iter(HELD)))


def genre(given: str | None, seed: int) -> str:
    from . import learn as LN
    from . import profiles as PR
    from . import taste as TS

    if given in PR.PROFILES:
        return given
    rng = random.Random(seed)
    own = [g for g, songs in LN.load()["genres"].items() if g in PR.PROFILES and songs]
    liked = [x["genre"] for x in TS.load()["items"].values() if x.get("r", 0) > 0 and x.get("genre") in PR.PROFILES]
    if (own or liked) and rng.random() < 0.7:
        return rng.choice(own + liked)
    return rng.choice(sorted(PR.PROFILES))


def make(given: str | None, seed: int, prepare, folder: Path, progress=None, cancel=None) -> dict:
    from . import adapter as AD
    from . import engine as E
    from . import ideas as ID
    from . import profiles as PR

    say = progress or (lambda f, m=None: None)
    rng = random.Random(seed)
    g = genre(given, seed)
    alone = rng.random() < 0.65
    msg = "Готую два приспіви…"
    say(0.02, msg)
    first = E.generate(prepare({"preset": PR.get(g)["name"], "seconds": 75, "seed": seed, "liking": None if rng.random() < 0.3 else weights(), "taste": False}))
    fa = of_spec(first)
    best = None
    for i in range(4):
        s = (seed + (i + 1) * 104729) & 0x7FFFFFFF
        if alone:
            riffy = bool(PR.get(first["genre"]).get("riff"))
            other = dict(first, tracks=[dict(t, notes=list(t["notes"])) for t in first["tracks"]], seed=first["seed"])
            role = "chords" if riffy else "lead"
            part = E.compose(other, roles=[role], seed=s)[0]["notes"]
            t = next((t for t in other["tracks"] if t["role"] == role), None)
            if t is None or not part:
                alone = False
                continue
            t["notes"] = [{"id": f"{t['id']}_{j}", "start_tick": n[0], "duration_tick": n[1], "pitch": n[2], "velocity": n[3]} for j, n in enumerate(part)]
            from . import perform as PF

            PF.apply(other, {role})
        else:
            other = E.generate(prepare({"preset": PR.get(g)["name"], "seconds": 75, "seed": s, "taste": False}))
        fb = of_spec(other)
        if fa is None or fb is None:
            continue
        far = float(np.abs(np.array(fa) - np.array(fb)).mean())
        if best is None or far > best[0]:
            best = (far, other, fb)
        if far > 0.45:
            break
    if best is None:
        raise RuntimeError("Не вдалося підготувати пару. Спробуйте інший жанр.")
    out = []
    for i, sp in enumerate((first, best[1])):
        a, w = 0.15 + 0.42 * i, 0.42
        AD.ensure_sounds(sp, lambda f, m=None, a=a: say(a + w * 0.4 * f, msg))
        try:
            if i and alone:
                for x, y in zip(sp["tracks"], first["tracks"]):
                    x["mix"] = dict(y["mix"])
            else:
                ID.level(sp, cancel)
        except Exception:
            pass
        say(a + w * 0.5, msg)
        f = folder / f"idea_{uuid.uuid4().hex[:10]}.wav"
        out.append({"file": f.name, "seconds": ID.preview(sp, f, cancel)})
    flip = rng.random() < 0.5
    pid = uuid.uuid4().hex[:12]
    from . import taste as TS

    marks = [None if alone else TS.features(x) for x in (first, best[1])]
    rows = [(fa, marks[0]), (best[2], marks[1])]
    if flip:
        out.reverse()
        rows.reverse()
    PAIRS[pid] = {"rows": rows, "genre": first["genre"]}
    while len(PAIRS) > 20:
        PAIRS.pop(next(iter(PAIRS)))
    say(1.0, "Готово")
    return {"id": pid, "genre": first["genre_name"], "same": alone, "bpm": round(first["bpm"]), "pair": out}


def choose(pid: str, win: int | None) -> dict:
    p = PAIRS.pop(str(pid), None)
    if p is None:
        raise ValueError("Ця пара вже застаріла. Послухайте наступну.")
    if win not in (0, 1):
        return status()
    a, b = p["rows"][win], p["rows"][1 - win]
    if a[1] and b[1]:
        from . import taste as TS

        if TS.load().get("on"):
            TS.chosen(a[1], [b[1]])
    return vote(a[0], b[0], p["genre"])
