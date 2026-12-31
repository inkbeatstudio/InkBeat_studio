from __future__ import annotations

import random

CUTS = [
    [(0, 0, 3), (3, 0, 3), (6, 6, 2), (8, 8, 4), (12, 10, 4)],
    [(0, 0, 6), (6, 4, 2), (8, 8, 3), (11, 8, 3), (14, 14, 2)],
    [(0, 0, 4), (4, 2, 2), (6, 6, 4), (10, 8, 2), (12, 12, 4)],
    [(0, 0, 7), (7, 6, 3), (10, 10, 6)],
    [(0, 0, 2), (2, 0, 4), (6, 4, 2), (8, 8, 6), (14, 12, 2)],
    [(0, 0, 6), (6, 6, 4), (10, 6, 2), (12, 12, 4)],
    [(0, 0, 4), (4, 4, 3), (7, 0, 3), (10, 10, 3), (13, 12, 3)],
    [(0, 0, 8), (8, 8, 3), (11, 10, 5)],
]
TURNS = [
    [(0, 0, 3), (3, 0, 3), (6, 0, 2), (8, 8, 2), (10, 8, 2), (12, 8, 2)],
    [(0, 0, 6), (6, 6, 4), (10, 10, 2)],
    [(0, 0, 4), (4, 4, 4), (8, 8, 2), (10, 8, 2), (12, 8, 1), (13, 8, 1), (14, 8, 2)],
    [(0, 0, 8), (8, 8, 4)],
]
WHOLE = [(0, 0, 16)]
BIG = ("chorus", "drop", "postchorus")
CLOSED, OPEN = 4200.0, 20000.0


def on(C) -> bool:
    return bool(C.p.get("chop")) and C.steps() == 16 and not C.spec.get("virtual_meter") and not C.spec.get("no_chop")


def plan(seed, big: bool, calm: bool) -> list:
    rng = random.Random(f"{seed}:chop")
    a, b, c = rng.sample(CUTS, 3)
    t = rng.choice(TURNS)
    if calm:
        return [WHOLE, WHOLE, a, WHOLE]
    if big:
        return [WHOLE, c, WHOLE, t]
    return [a, b, a, t]


def _take(C, notes: list, t0: int, at: int, src: int, n: int) -> list:
    s16 = C.s16
    x, y, z = t0 + at * s16, t0 + src * s16, n * s16
    if C.chord(x) is not C.chord(y) or C.chord(x)["end_tick"] < x + z and at != src:
        y = x
    out, held = [], []
    for a, d, p, v in notes:
        if y <= a < y + z:
            out.append([a - y + x, min(d, y + z - a), p, v])
        elif a < y < a + d - s16 // 2:
            held.append([x, min(d - (y - a), z), p, max(1, v - 6)])
    now = {q[2] for q in out if q[0] < x + s16}
    return out + [h for h in held if h[2] not in now]


def cut(C, s: dict, notes: list) -> list:
    if not on(C) or not notes:
        return notes
    big, calm = s["kind"] in BIG, s["kind"] in ("intro", "outro", "bridge", "breakdown")
    rows = plan(getattr(C, "riff_seed", C.spec["seed"]), big, calm)
    a = s["start_bar"] * C.bar
    ns = sorted([list(n[:4]) for n in notes])
    out = []
    for b in range(s["bars"]):
        t0 = a + b * C.bar
        near = [n for n in ns if n[0] < t0 + C.bar and n[0] + n[1] > t0]
        row = rows[b % 4]
        for at, src, n in row:
            got = _take(C, near, t0, at, src, n)
            stop = t0 + (at + n) * C.s16 - (0 if row is WHOLE else C.s16 // 5)
            hard = 5 if row is not WHOLE and at % 4 == 0 else 0
            for x, d, p, v in got:
                d = min(d, stop - x)
                if d > C.s16 // 4:
                    out.append([int(x), int(d), p, min(122, v + hard)])
    return out


def muffle(spec: dict, role: str) -> list:
    from . import profiles as PR

    if role != "chords" or not (PR.PROFILES.get((spec.get("fusion") or [spec.get("genre")])[0]) or {}).get("chop") or spec.get("no_chop"):
        return []
    if random.Random(f"{spec['seed']}:muffle").random() > 0.7:
        return []
    bpb = spec["meter"]["numerator"]
    pts, shut = [], None
    for s in spec["sections"]:
        now = s["kind"] in ("intro", "verse", "outro") and s.get("index", 1) <= 1
        t = s["start_bar"] * bpb
        if now != shut:
            if t > 0:
                pts.append([t - 0.02, CLOSED if shut else OPEN])
            pts.append([t, CLOSED if now else OPEN])
        shut = now
    if shut:
        pts.append([(spec["sections"][-1]["start_bar"] + spec["sections"][-1]["bars"]) * bpb, OPEN])
    return pts
