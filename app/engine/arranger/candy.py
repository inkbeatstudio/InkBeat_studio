from __future__ import annotations

import random

RISER4, RISER2, SWEEP, REVCYM, IMPACT, DOWN, SUBDROP, VINYL, RAIN, AIR = 60, 62, 64, 65, 67, 69, 71, 72, 74, 76
SECONDS = {RISER4: 6.8, RISER2: 3.4, SWEEP: 3.4, REVCYM: 1.75}
BIG = ("chorus", "drop", "postchorus")
SOFT = {"ballad", "folk", "cine", "rock", "lofi", "rnb"}
SUB = {"trap", "house", "techno", "trance", "dnb", "dubstep"}


def is_kit(inst: dict | None) -> bool:
    return bool(inst) and list(inst.get("pack") or [])[:1] == ["fxkit"]


def _bed(spec: dict, prof: dict) -> int | None:
    arch = prof["arch"]
    rng = random.Random(f"{spec['seed']}:bed")
    if arch == "lofi" or spec["genre"] in ("boombap", "hiphop", "hiphop_old"):
        return VINYL if rng.random() < 0.8 else RAIN
    if arch in ("ballad", "folk", "rock"):
        return None
    return AIR if rng.random() < 0.7 else None


def section(C, s: dict, nxt: dict | None, prev: dict | None, prof: dict) -> list:
    spec = C.spec
    rng = random.Random(f"{spec['seed']}:candy:{s['start_bar']}")
    a, b = s["start_bar"] * C.bar, (s["start_bar"] + s["bars"]) * C.bar
    tick = lambda sec: int(round(sec * spec["bpm"] / 60.0 * C.ppq))
    arch, big = prof["arch"], s["kind"] in BIG
    rich = C.complexity >= 0.35
    out = []

    def back(note: int, vel: int) -> None:
        n = tick(SECONDS[note])
        if b - n >= a:
            out.append([b - n, n - 6, note, vel])

    if nxt is not None and nxt["kind"] in BIG and not big:
        if arch not in SOFT and rich:
            calm = arch == "trap" or s["kind"] == "intro"
            fits = [n for n in ((SWEEP, RISER2) if calm else (RISER4, RISER4, RISER2)) if tick(SECONDS[n]) <= 0.75 * (b - a)]
            if fits:
                back(rng.choice(fits), 74 if calm else 92)
        back(REVCYM, 124)
    elif nxt is not None and rich and rng.random() < 0.45:
        back(REVCYM, 84)
    if big and (prev is None or prev["kind"] not in BIG):
        out.append([a, tick(2.4), IMPACT, 66 if arch in SOFT else 100])
        if arch in SUB and rich and rng.random() < 0.7:
            out.append([a, tick(1.8), SUBDROP, 84])
    if prev is not None and prev["kind"] in BIG and not big and rich and arch not in ("ballad", "folk"):
        out.append([a, tick(2.8), DOWN, 50 if arch in SOFT else 84])
    bed = _bed(spec, prof) if rich else None
    if bed is not None and (bed == VINYL or arch == "lofi" or s["kind"] in ("intro", "breakdown", "bridge", "outro")):
        out.append([a, b - a - 6, bed, 40 if arch in SOFT else 62])
    return out


def dives(spec: dict, role: str, arch: str) -> list:
    if role not in ("chords", "pad", "arp") or arch in ("rock", "folk", "ballad", "cine"):
        return []
    bpb = spec["meter"]["numerator"]
    secs = spec["sections"]
    pts = []
    for s, n in zip(secs, secs[1:]):
        if s["kind"] != "verse" or n["kind"] not in BIG or s["bars"] < 6:
            continue
        if random.Random(f"{spec['seed']}:dive:{s['start_bar']}").random() > 0.6:
            continue
        b = (s["start_bar"] + s["bars"]) * bpb
        pts += [[b - 2 * bpb, 18000.0], [b - 0.12, 900.0], [b, 20000.0]]
    return pts
