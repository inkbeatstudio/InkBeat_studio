from __future__ import annotations

import random
import statistics
from pathlib import Path

from . import contracts as K
from . import genremodel as GM
from . import theory as T

ROLE_PROGRAM = {"bass": 38, "chords": 0, "pad": 89, "arp": 81, "lead": 81, "counter": 48}
SAME = {"postchorus": "chorus", "drop": "chorus", "chorus": "chorus", "verse": "verse", "breakdown": "verse", "bridge": "bridge", "prechorus": "build", "build": "build"}
ORDER = ("chorus", "verse", "bridge")
RANGE = {"lead": (57, 81), "counter": (52, 79), "bass": (28, 52)}
LEAST = 0.5


def _program(t: dict) -> int:
    ref = t["instrument_ref"]
    return int(ref["program"]) if ref.get("engine") == "gm" and "program" in ref else ROLE_PROGRAM.get(t["role"], 0)


def _tracks(spec: dict) -> list:
    beat = K.beat_ticks(spec)
    out = []
    for t in spec["tracks"]:
        if t["role"] == "fx":
            continue
        out.append({"id": t["role"], "program": _program(t), "drums": t["role"] in ("drums", "perc"),
                    "notes": [[n["start_tick"] / beat, n["duration_tick"] / beat, n["pitch"], n["velocity"]] for n in t["notes"]]})
    return out


def _semi(spec: dict, tick: int) -> int:
    m = spec.get("modulation") or {}
    return int(m.get("semitones") or 0) if m and tick >= m["start_tick"] else 0


def groups(spec: dict) -> dict:
    out: dict = {}
    for s in spec["sections"]:
        k = SAME.get(s["kind"])
        if k in ORDER:
            out.setdefault(k, []).append(s)
    return {k: out[k] for k in ORDER if k in out}


def _mono(ns: list) -> list:
    out: list = []
    for n in sorted(ns, key=lambda x: (x[0], -x[2])):
        if out and n[0] - out[-1][0] < 0.06:
            continue
        if out and out[-1][0] + out[-1][1] > n[0]:
            out[-1][1] = n[0] - out[-1][0]
        out.append(list(n))
    return out


def fit(spec: dict, role: str, ns: list, at: int, rng: random.Random) -> list:
    from .engine import shifted_chords

    beat = K.beat_ticks(spec)
    chords = shifted_chords(spec)
    lo, hi = RANGE[role]
    base = _mono(ns) if role in ("lead", "bass") else [list(n) for n in ns]
    if not base:
        return []
    mid = statistics.median(n[2] for n in base)
    move = 12 * round(((lo + hi) / 2 - mid) / 12)
    out = []
    for st, du, p, v in base:
        t0 = at + int(round(st * beat))
        d = max(beat // 8, int(round(du * beat)))
        up = _semi(spec, t0)
        p = int(p) + move + up
        while p < lo + up:
            p += 12
        while p > hi + up:
            p -= 12
        c = next((c for c in chords if c["start_tick"] <= t0 < c["end_tick"]), None)
        scale = {(spec["key"]["tonic"] + up + x) % 12 for x in ((0, 2, 3, 5, 7, 8, 10) if spec["key"]["mode"] == "minor" else (0, 2, 4, 5, 7, 9, 11))}
        if c:
            tones = T.chord_pcs(c["root"], c["quality"])
            pcs = {x % 12 for x in tones}
            strong = (t0 - at) % beat < beat // 8
            if role == "bass" and strong and t0 - c["start_tick"] < beat // 2 and p % 12 not in pcs:
                p = T.nearest(p, [c["root"] % 12], lo, hi + 6)
            elif p % 12 not in pcs and (d >= beat * 0.75 and any((p - x) % 12 in (1, 11) for x in pcs) or p % 12 not in scale):
                p = T.nearest(p, sorted(pcs), lo, hi + 6)
        out.append([max(0, t0 + (rng.randint(-6, 6) if t0 > at else 0)), d, p, max(35, min(124, int(v) + rng.randint(-5, 5)))])
    return out


def judge(spec: dict, ns: list, bars: int) -> float:
    from .. import coauthor as CO
    from . import popmodel as PM

    bpb = spec["meter"]["numerator"] * 4 / spec["meter"]["denominator"]
    line = _mono(ns)
    if len(line) < max(4, bars):
        return 0.0
    tonic, mode = spec["key"]["tonic"], spec["key"]["mode"]
    tab = GM.melody_table(spec["genre"])
    sc = (0, 2, 3, 5, 7, 8, 10) if mode == "minor" else (0, 2, 4, 5, 7, 9, 11)
    deg, per = [], {}
    for st, _, p, _ in line:
        o, r = divmod(int(p) - tonic, 12)
        if r in sc:
            deg.append(o * 7 + sc.index(r))
        per.setdefault(int(st // bpb), []).append(round((st % bpb) * 4))
    nat = PM.naturalness([b - a for a, b in zip(deg, deg[1:])], tab) if len(deg) > 4 else 0.3
    rhy = PM.rhythm_naturalness(list(per.values()), tab) if bpb == 4 and len(per) > 3 else 0.5
    full = len(per) / max(1, bars)
    return round((0.5 * CO.melody_score(line, bpb, bars, tonic, mode) + 0.3 * nat + 0.2 * rhy) * min(1.0, 0.4 + 0.75 * full), 4)


def write(spec: dict, module: Path, progress=None, tries: int = 2, infill=None, better: bool = False) -> dict:
    from .. import coauthor as CO

    infill = infill or CO.infill
    beat, bar = K.beat_ticks(spec), K.bar_ticks(spec)
    bpb = bar / beat
    rng = random.Random(f"{spec['seed']}:cowrite")
    by = {t["role"]: t for t in spec["tracks"]}
    if "lead" not in by:
        return {"parts": []}
    todo = []
    for name, secs in groups(spec).items():
        a = max(secs, key=lambda s: (min(8, s["bars"]), -s["start_bar"]))
        bars = min(8, a["bars"])
        end = a["start_tick"] + bars * bar
        inside = [r for r in ("lead", "bass", "counter") if r in by and any(a["start_tick"] <= n["start_tick"] < end for n in by[r]["notes"])]
        if "lead" in inside and bars >= 2:
            todo.append((name, secs, a, bars, inside))
    done = []
    for i, (name, secs, a, bars, roles) in enumerate(todo):
        best = None
        for k in range(max(1, tries)):
            say = (lambda f, i=i, k=k: progress((i + (k + f) / max(1, tries)) / len(todo))) if progress else None
            got = infill(module, _tracks(spec), bpb, a["start_bar"], a["start_bar"] + bars, roles, seed=rng.randrange(1 << 30), temperature=0.92 + 0.08 * k, progress=say)
            got = {r: [[n[0] - a["start_bar"] * bpb, n[1], n[2] - _semi(spec, a["start_tick"]), n[3]] for n in ns] for r, ns in got.items()}
            sc = judge(spec, got.get("lead") or [], bars)
            if best is None or sc > best[0]:
                best = (sc, got)
            if sc >= 0.78:
                break
        own = judge(spec, [[(n["start_tick"] - a["start_tick"]) / beat, n["duration_tick"] / beat, n["pitch"] - _semi(spec, n["start_tick"]), n["velocity"]]
                           for n in by["lead"]["notes"] if a["start_tick"] <= n["start_tick"] < a["start_tick"] + bars * bar], bars)
        if best is None or best[0] < LEAST or better and best[0] <= own:
            done.append({"section": name, "roles": [], "score": best[0] if best else 0.0, "own": own})
            continue
        put = [r for r in roles if len(best[1].get(r) or []) >= (bars if r != "counter" else 2)]
        for r in put:
            old = by[r]["notes"]
            new = []
            for s in secs:
                if not any(s["start_tick"] <= n["start_tick"] < s["end_tick"] for n in old):
                    continue
                for b in range(0, s["bars"], bars):
                    left = min(bars, s["bars"] - b)
                    at = s["start_tick"] + b * bar
                    new += [n for n in fit(spec, r, [x for x in best[1][r] if x[0] < left * bpb], at, rng) if n[0] < s["end_tick"]]
            spans = [(s["start_tick"], s["end_tick"]) for s in secs]
            keep = [[n["start_tick"], n["duration_tick"], n["pitch"], n["velocity"]] for n in old if not any(x <= n["start_tick"] < y for x, y in spans)]
            rows = sorted(keep + [[x, min(d, spec["total_ticks"] - x), p, v] for x, d, p, v in new if x < spec["total_ticks"]])
            if r in ("lead", "bass"):
                for x, y in zip(rows, rows[1:]):
                    if x[0] + x[1] > y[0] > x[0]:
                        x[1] = y[0] - x[0]
            by[r]["notes"] = [{"id": f"{by[r]['id']}_{j}", "start_tick": n[0], "duration_tick": max(1, n[1]), "pitch": n[2], "velocity": n[3]} for j, n in enumerate(rows)]
        done.append({"section": name, "roles": put, "score": best[0], "own": own})
    if any(d["roles"] for d in done):
        from . import novelty as NV
        from .engine import quality_report

        spec["warnings"] = K.validate(spec)
        spec["report"] = quality_report(spec)
        spec["signature"] = NV.signature(spec)
        spec.pop("audio_probe", None)
    return {"parts": done}
