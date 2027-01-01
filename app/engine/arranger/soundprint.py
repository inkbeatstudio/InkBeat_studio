from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from .tone import THIRD

FILE = Path(__file__).parent / "soundprints.json"
GROUPS = {"drums": ("drums", "perc"), "bass": ("bass",), "music": ("chords", "pad", "arp", "lead", "counter")}
SPAN = {"drums": (40, 12500), "bass": (35, 900), "music": (160, 10000)}
BANDS = {"drums": (("lowshelf", 55, 0.7), ("peaking", 105, 1.2), ("peaking", 260, 1.0), ("peaking", 700, 0.9), ("peaking", 2000, 0.9), ("peaking", 4500, 1.0), ("highshelf", 9000, 0.7)),
         "bass": (("lowshelf", 45, 0.7), ("peaking", 90, 1.2), ("peaking", 180, 1.1), ("peaking", 380, 1.0), ("highshelf", 800, 0.7)),
         "music": (("lowshelf", 150, 0.7), ("peaking", 280, 1.0), ("peaking", 560, 1.0), ("peaking", 1150, 1.0), ("peaking", 2300, 1.0), ("peaking", 4200, 1.1), ("highshelf", 8000, 0.7))}
RAP = ("hiphop", "hiphop_old", "boombap", "ua_rap", "lounge_rap")
MARK = "Звук як у записі"
GRIT = {"type": "tube", "drive": 14, "tone": 2600, "output": -3, "mix": 0.4}
AMOUNT = 0.75
MOST = 7.0


@lru_cache(maxsize=1)
def load() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def of(name: str) -> dict | None:
    return (load().get("arch") or {}).get(name)


def name(spec: dict) -> str:
    return "hiphop" if spec.get("genre") in RAP and of("hiphop") else str(spec.get("arch") or "")


def power(y: np.ndarray, sr: int) -> np.ndarray | None:
    m = np.atleast_2d(y).mean(axis=0)
    n = 8192
    if m.size < n * 2:
        return None
    win = np.hanning(n)
    acc = np.zeros(n // 2 + 1)
    for s in range(0, m.size - n, max(n // 2, m.size // 160)):
        acc += np.abs(np.fft.rfft(m[s:s + n] * win)) ** 2
    if acc.sum() <= 0:
        return None
    f = np.fft.rfftfreq(n, 1 / sr)
    out = []
    for c in THIRD:
        a, b = c / 2 ** (1 / 6), c * 2 ** (1 / 6)
        sel = (f >= a) & (f < b)
        v = acc[sel].mean() if sel.any() else np.interp(c, f, acc)
        out.append(10 * np.log10(v * (b - a) + 1e-20))
    return np.array(out)


def center(db: np.ndarray, group: str) -> np.ndarray:
    lo, hi = SPAN[group]
    sel = np.array([lo <= f <= hi for f in THIRD])
    return db - float(np.mean(db[sel & (db > db[sel].max() - 40)]))


def air(y: np.ndarray, sr: int) -> float:
    x = np.atleast_2d(y).mean(0)
    hop = max(1, int(sr * 0.02))
    n = x.size // hop
    if n < 50:
        return 0.0
    e = 10 * np.log10((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-12)
    e = np.maximum(e, e.max() - 50)
    return float(np.percentile(e, 95) - np.percentile(e, 20))


def response(kind: str, f0: float, g: float, q: float, f: np.ndarray, sr: int = 44100) -> np.ndarray:
    A, w = 10 ** (g / 40), 2 * np.pi * f0 / sr
    c, s = np.cos(w), np.sin(w)
    if kind == "peaking":
        al = s / (2 * q)
        b, a = (1 + al * A, -2 * c, 1 - al * A), (1 + al / A, -2 * c, 1 - al / A)
    else:
        al = s / 2 * np.sqrt(2.0)
        r = 2 * np.sqrt(A) * al
        k = -1 if kind == "highshelf" else 1
        b = (A * ((A + 1) - k * (A - 1) * c + r), 2 * k * A * ((A - 1) - k * (A + 1) * c), A * ((A + 1) - k * (A - 1) * c - r))
        a = ((A + 1) + k * (A - 1) * c + r, -2 * k * ((A - 1) + k * (A + 1) * c), (A + 1) + k * (A - 1) * c - r)
    z = np.exp(-2j * np.pi * f / sr)
    return 20 * np.log10(np.abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z)) + 1e-9)


def fit(want: np.ndarray, group: str) -> list[float]:
    f = np.array(THIRD)
    lo, hi = SPAN[group]
    sel = (f >= lo) & (f <= hi)
    rows = BANDS[group]
    M = np.stack([response(k, c, 1.0, q, f) for k, c, q in rows], 1)[sel]
    y = want[sel]
    g = np.linalg.solve(M.T @ M + 0.25 * np.eye(len(rows)), M.T @ y)
    return [round(float(np.clip(x, -14.0 if group == "bass" and c >= 380 else -MOST, MOST)), 1) for x, (_, c, _) in zip(g, rows)]


def smooth(d: np.ndarray) -> np.ndarray:
    return np.convolve(np.pad(d, 2, mode="edge"), [0.1, 0.2, 0.4, 0.2, 0.1], "valid")


def plan(groups: dict, arch: str, sr: int) -> dict:
    goal = of(arch)
    out: dict = {}
    if not goal:
        return out
    for g, y in groups.items():
        aim = (goal.get("groups") or {}).get(g)
        mine = power(y, sr)
        if not aim or mine is None:
            continue
        d = np.array(aim["curve"]) - center(mine, g)
        quiet = center(mine, g) < -38
        d[quiet & (d > 0)] = 0
        out[g] = fit(np.clip(smooth(d), -16 if g == "bass" else -12, 12) * AMOUNT, g)
        if g == "bass" and float(np.mean([v for v, f in zip(d, THIRD) if 220 <= f <= 900])) > 7:
            out["grit"] = True
    return out


def bands(group: str, gains: list[float]) -> dict:
    rows = [{"type": k, "f": f, "g": g, "q": q, "on": True} for (k, f, q), g in zip(BANDS[group], gains)]
    return {"bands": rows, "out": 0}


def wanted(spec: dict) -> bool:
    return spec.get("soundprint", True) is not False and of(name(spec)) is not None


def strip(spec: dict) -> None:
    for t in spec["tracks"]:
        t["fx"] = [x for x in t["fx"] if not (len(x) > 1 and x[1] == MARK)]


def through(y: np.ndarray, sr: int, group: str, gains: list[float]) -> np.ndarray:
    n = y.shape[-1]
    size = 1 << int(np.ceil(np.log2(n + sr // 4)))
    f = np.fft.rfftfreq(size, 1 / sr)
    db = sum(response(k, c, g, q, f, sr) for (k, c, q), g in zip(BANDS[group], gains) if c < sr * 0.45)
    return np.fft.irfft(np.fft.rfft(y, size) * 10 ** (db / 20), size)[..., :n].astype(np.float32)


def dress(spec: dict, stems: dict, sr: int) -> dict:
    role = {str(t["id"]): t["role"] for t in spec["tracks"]}
    groups = {}
    for g, names in GROUPS.items():
        ys = [np.atleast_2d(y) for k, y in stems.items() if role.get(k) in names]
        if ys:
            n = max(y.shape[-1] for y in ys)
            groups[g] = sum(np.pad(y if y.shape[0] == 2 else np.vstack([y[0], y[0]]), ((0, 0), (0, n - y.shape[-1]))) for y in ys)
    got = plan(groups, name(spec), sr)
    strip(spec)
    done = dict(stems)
    for t in spec["tracks"]:
        g = next((k for k, names in GROUPS.items() if t["role"] in names), None)
        if g in got and any(abs(x) >= 0.5 for x in got[g]) and str(t["id"]) in stems:
            if g == "bass" and got.get("grit"):
                t["fx"].append(["drive", MARK, dict(GRIT)])
            t["fx"].append(["eq", MARK, bands(g, got[g])])
            done[str(t["id"])] = through(stems[str(t["id"])], sr, g, got[g])
    return done


def levels(arch: str, loud: dict, roles: dict) -> dict:
    goal = of(arch)
    if not goal:
        return {}
    total = lambda names: 10 * np.log10(sum(10 ** (v / 10) for k, v in loud.items() if roles.get(k) in names) + 1e-12)
    base = total(GROUPS["drums"])
    if base < -60:
        return {}
    out = {}
    for g in ("bass", "music"):
        aim = (goal["groups"].get(g) or {}).get("level")
        mine = total(GROUPS[g])
        if aim is not None and mine > -60:
            out[g] = float(np.clip(aim - (mine - base), -6, 6))
    return out


def share(air_db: float, role: str) -> float:
    if role == "bass":
        return float(np.interp(air_db, [14, 26, 40], [0.92, 0.84, 0.6]))
    top = {"chords": 0.0, "arp": 0.0, "counter": 0.05, "pad": 0.12}.get(role, 0.1)
    return float(np.interp(air_db, [10, 20, 30], [0.95, 0.72, 0.56])) + top


def sounding(rows: list[tuple[int, int]], bar: int) -> float:
    if not rows:
        return 0.0
    rows = sorted(rows)
    used = len({b for a, d in rows for b in range(a // bar, (a + max(1, d) - 1) // bar + 1)}) * bar
    total, end = 0, 0
    for a, d in rows:
        total += max(0, a + d - max(a, end))
        end = max(end, a + d)
    return total / max(1, used)


def breathe(spec: dict) -> None:
    if not wanted(spec) or spec["meter"].get("denominator") != 4:
        return
    groups = of(name(spec))["groups"]
    ppq = spec["ppq"]
    bar = ppq * spec["meter"]["numerator"]
    for t in spec["tracks"]:
        role = t["role"]
        g = "bass" if role == "bass" else "music" if role in ("chords", "pad", "arp", "counter") else None
        if not g or g not in groups or not t["notes"]:
            continue
        air_db = groups[g]["air"]
        most = share(air_db, role)
        cap = 4 * bar
        least = ppq // 2 if role in ("bass", "chords", "arp") else ppq
        long = [(n, n["duration_tick"]) for n in t["notes"]]
        while cap > least and sounding([(n["start_tick"], min(d, cap)) for n, d in long], bar) > most:
            cap = int(cap * 0.85)
        cap = max(least, cap)
        for n, d in long:
            if d > cap:
                n["duration_tick"] = cap
