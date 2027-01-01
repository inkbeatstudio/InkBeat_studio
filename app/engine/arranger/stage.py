from __future__ import annotations

import random

from . import beatbook as BB

LIFT = ("chorus", "drop", "postchorus")
HITS = (38, 39, 40, 41, 43, 45, 47, 48, 50)
SOFT = {"ballad", "folk", "cine", "rock", "lofi", "rnb"}
KIT_LOUD = -18.0
PICKUP = ([(14, 82), (15, 100)], [(13, 70), (14, 84), (15, 102)], [(12, 64), (13, 76), (14, 90), (15, 106)])
LEVEL = {"soft": 0.0, "full": -5.0}


def is_kit(inst: dict | None) -> bool:
    return bool(inst) and list(inst.get("pack") or [])[:1] == ["fxkit"]


def level(arch: str) -> float:
    return LEVEL["soft" if arch in SOFT else "full"]


def edges(spec: dict) -> list:
    return [(a, b) for a, b in zip(spec["sections"], spec["sections"][1:]) if b["kind"] in LIFT and a["kind"] not in LIFT and a["bars"] >= 2]


def _fill(style: str, rng: random.Random) -> list:
    for _ in range(12):
        at, hits = BB.fill(style, rng, True)
        if len(hits) >= 3:
            return hits
    return [(12, 38, 76), (13, 38, 84), (14, 38, 94), (15, 38, 104)]


def fills(spec: dict, notes: list, style: str) -> list:
    num, den = spec["meter"]["numerator"], spec["meter"]["denominator"]
    if (num, den) != (4, 4) or not notes:
        return notes
    ppq = spec["ppq"]
    s16, bar = ppq // 4, 4 * ppq
    out = [list(n) for n in notes]
    for a, b in edges(spec):
        end = b["start_tick"]
        last = [n for n in out if end - bar <= n[0] + s16 // 3 < end]
        tail = [n for n in last if n[0] + s16 // 3 >= end - ppq]
        rng = random.Random(f"{spec['seed']}:stage:{a['start_bar']}")
        if len(last) >= 4 and not tail:
            if a["kind"] not in ("build", "prechorus") and rng.random() < 0.55:
                out += [[end - bar + at * s16, s16 - 6, 38, vel] for at, vel in rng.choice(PICKUP)]
            continue
        if len(last) < 4 or sum(n[2] in HITS and n[0] + s16 // 3 >= end - 2 * ppq for n in last) >= 3:
            continue
        hits = _fill(style, rng)
        cut = end - bar + min(h[0] for h in hits) * s16
        out = [n for n in out if not (cut <= n[0] + s16 // 3 < end and n[2] in HITS + (42, 44, 46))]
        have = {(round(n[0] / s16), n[2]) for n in out if n[0] + s16 // 3 >= cut}
        force = 0.86 + 0.14 * float(a.get("energy") or 0.5)
        for at, pitch, vel in hits:
            t = end - bar + at * s16
            if (round(t / s16), pitch) not in have:
                out.append([t, s16 - 6, pitch, max(1, min(127, int(vel * force)))])
    return sorted(out)


def holes(spec: dict, notes: list) -> list:
    ppq = spec["ppq"]
    out = notes
    for a, b in edges(spec):
        end = b["start_tick"]
        gap = ppq // 2
        if not any(n[0] < end - ppq // 12 and n[0] + n[1] > end - gap * 0.75 for n in out):
            continue
        cut = end - gap
        rows = []
        for n in out:
            if cut - ppq // 12 <= n[0] < end - ppq // 12:
                continue
            if n[0] < cut < n[0] + n[1]:
                n = [n[0], max(ppq // 8, cut - n[0]), *n[2:]]
            rows.append(n)
        out = rows
    return out


def polish(spec: dict, parts: list, style: str) -> None:
    for p in parts:
        if p["role"] == "drums":
            p["notes"] = fills(spec, p["notes"], style)
        elif p["role"] == "bass":
            p["notes"] = holes(spec, p["notes"])
