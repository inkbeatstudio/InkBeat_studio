from __future__ import annotations

import random

from . import theory as T

KEYS, GUITAR, SYNTH = "keys", "guitar", "synth"
SOUNDS = {"spacekies": KEYS, "epiano4": KEYS, "grand": KEYS, "upright": KEYS}
RING = {"piano_pop", "piano_ballad", "rhodes", "gtr_arp", "bells_sparse", "keys_hold", "rhodes_house"}
FULL = {"piano_pop", "piano_ballad", "rhodes", "gtr_arp"}
GROW = {"piano_pop", "piano_ballad", "rhodes", "gtr_arp", "rhodes_house", "keys_hold"}
BIG = ("chorus", "drop", "postchorus")
GRID = ("house", "techno", "trance", "dnb", "dubstep")
SPAN = {"ballad": 1.7, "lofi": 1.4, "rnb": 1.3, "cine": 1.4, "folk": 1.2}


def hand(ref: dict | None) -> str:
    ref = ref or {}
    pack = [str(x) for x in ref.get("pack") or []]
    for x in pack:
        if x in SOUNDS:
            return SOUNDS[x]
    if ref.get("engine") == "gm":
        p = int(ref.get("program", -1))
        return KEYS if 0 <= p <= 11 else GUITAR if 24 <= p <= 31 or p in (15, 46, 104, 105, 106, 107) else SYNTH
    if any(w in str(ref.get("preset") or "").lower() for w in ("піан", "родес", "клавіш")):
        return KEYS
    return SYNTH


def ring(C, notes: list, ref: dict | None, end: int) -> list:
    if hand(ref) == SYNTH:
        return notes
    limit = int(2.6 * float(C.spec["bpm"]) / 60 * C.ppq)
    ns = [list(n) for n in sorted(notes)]
    after: dict = {}
    for n in reversed(ns):
        c = C.chord(n[0])
        stop = min(end, c["end_tick"], n[0] + limit, after.get(n[2], end))
        if stop - n[0] - 10 > n[1]:
            n[1] = stop - n[0] - 10
        after[n[2]] = n[0]
    return ns


def _grip(C, at: int, near: list, n: int = 3) -> list:
    c = C.chord(at)
    ref = sorted(near)[-4:] if len(near) >= 3 else None
    return sorted(T.voice(c["root"], c["quality"], ref, 55, 76, n))


def phrase(C, s: dict, notes: list, style: str, ref: dict | None, last: bool) -> list:
    if C.steps() != 16 or style not in GROW or s["bars"] < 4 or s["kind"] in ("intro", "outro", "build") or not notes:
        return notes
    rng = random.Random(f"{C.spec['seed']}:hands:{s['kind']}:{s.get('index', 1)}")
    a, s16 = s["start_bar"] * C.bar, C.s16
    end = a + s["bars"] * C.bar
    big = s["kind"] in BIG
    bars = [[] for _ in range(s["bars"])]
    for n in sorted(notes):
        bars[max(0, min(s["bars"] - 1, (n[0] - a) // C.bar))].append(list(n))
    level = sorted(n[3] for b in bars for n in b)[len(notes) // 2]
    near = [n[2] for b in bars for n in b if 53 <= n[2] <= 79][:4]
    if big and style in FULL and s["energy"] >= 0.7:
        for i, b in enumerate(bars):
            t0 = a + i * C.bar
            for at in (t0, t0 + 8 * s16):
                here = [n for n in b if at <= n[0] < at + s16]
                c = C.chord(at)
                if len({n[2] for n in here}) >= 4 or at != t0 and C.chord(at - 1) is c:
                    continue
                have = {n[2] for n in here}
                stop = min(end, c["end_tick"], t0 + C.bar)
                for p in _grip(C, at, near):
                    if p not in have and not {p - 1, p + 1} & have:
                        b.append([at, max(s16, stop - at - 12), p, level - 6])
                        have.add(p)
    small = rng.choice(("push", "hold", "rest"))
    large = rng.choice(("lick", "hold", "push")) if not last else rng.choice(("lick", "lick", "rest"))
    for i, b in enumerate(bars):
        way = large if (i + 1) % 8 == 0 or i == s["bars"] - 1 else small if (i + 1) % 4 == 0 else None
        if way is None or not b:
            continue
        t0 = a + i * C.bar
        t1 = t0 + C.bar
        if way == "push" and i + 1 < s["bars"] and C.chord(t1) is not C.chord(t1 - 1):
            at = t1 - 2 * s16
            bars[i] = [[x, min(d, at - x - 6), p, v] for x, d, p, v in b if x < at - s16 // 2]
            c = C.chord(t1)
            hold = min(end, c["end_tick"], t1 + 6 * s16)
            tops = [n for n in bars[i + 1] if n[0] < t1 + s16 // 2]
            grip = sorted({n[2] for n in tops if n[2] >= 50} | set(_grip(C, t1, near)))[-4:]
            bars[i] += [[at, hold - at - 12, p, level + 4] for p in grip]
            bars[i + 1] = [n for n in bars[i + 1] if n not in tops or n[2] < 50]
        elif way == "hold":
            c = C.chord(t0)
            first = [n for n in b if n[0] < t0 + s16 // 2]
            have = {n[2] for n in first}
            first += [[t0, C.bar, p, level - 3] for p in _grip(C, t0, near) if p not in have and not {p - 1, p + 1} & have]
            cut = max(t0, min(t1, c["end_tick"]))
            bars[i] = [[x, max(s16, cut - x - 12), p, v] for x, _, p, v in first] + [n for n in b if n[0] >= cut]
        elif way == "rest":
            at = t1 - 4 * s16
            bars[i] = [[x, min(d, max(s16, at - x)), p, v] for x, d, p, v in b if x < at]
        elif way == "lick":
            at = t1 - 4 * s16
            c = C.chord(at)
            pcs = {(c["root"] + x) % 12 for x in T.QUALITY.get(c["quality"], T.QUALITY[""])}
            tones = [p for p in range(60, 82) if p % 12 in pcs]
            j = rng.randrange(0, max(1, len(tones) - 4))
            run = tones[j:j + 4]
            if rng.random() < 0.35:
                run = run[::-1]
            elif rng.random() < 0.4 and len(run) == 4:
                run = [run[0], run[2], run[1], run[3]]
            bars[i] = [[x, min(d, max(s16, at - x)), p, v] for x, d, p, v in b if x < at]
            bars[i] += [[at + k * s16, (3 if k == len(run) - 1 else 2) * s16 - 12, p, level - 8 + 4 * k] for k, p in enumerate(run)]
    return [[int(x), int(max(30, min(d, end - x))), int(p), int(max(20, min(120, v)))] for b in bars for x, d, p, v in b if a <= x < end]


def feel(C, notes: list, role: str, ref: dict | None) -> dict:
    kind = hand(ref)
    ms = C.ppq * float(C.spec.get("bpm") or 120) / 60000.0
    how = min(1.6, 0.4 + 1.2 * C.human) * (0.35 if C.p.get("arch") in GRID else 1.0)
    wide = SPAN.get(str(C.p.get("arch") or ""), 1.0)
    drift = {KEYS: 5.0, GUITAR: 5.0, SYNTH: 1.6}[kind] * how * (0.6 if role == "pad" else 1.0)
    rng = random.Random(f"{C.spec['seed']}:{role}:feel")
    groups: dict = {}
    for i, n in enumerate(notes):
        groups.setdefault(n[0], []).append((n[2], i))
    starts = {s["start_bar"] * getattr(C, "bar", C.ppq * 4) for s in getattr(C, "sections", ())}
    x, out = 0.0, {}
    for at in sorted(groups):
        ps = sorted(groups[at])
        x = 0.72 * x + rng.gauss(0, drift * 0.7)
        base = max(-14.0, min(16.0, x))
        if at in starts:
            base = max(0.0, base)
        roll = 0.0
        if kind != SYNTH and len(ps) >= 3 and role == "chords":
            roll = rng.uniform(5, 15) * how * wide * (1.4 if at in starts else 1.0)
        bar = at // getattr(C, "bar", C.ppq * 4)
        arc = (0, 2, 5, 1)[bar % 4] - 2
        for k, (p, i) in enumerate(ps):
            lag = roll * (k / (len(ps) - 1)) if roll else 0.0
            touch = (4 if p == ps[-1][0] else 0 if p == ps[0][0] else -4) if len(ps) >= 3 else 0
            soft = (arc + touch + rng.gauss(0, 2.6)) * how if kind != SYNTH else ((touch if role == "chords" else 0) + rng.gauss(0, 1.5)) * how
            out[i] = (int(round((base + lag) * ms)), int(round(soft)))
    return out
