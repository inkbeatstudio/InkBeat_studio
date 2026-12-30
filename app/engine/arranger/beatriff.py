from __future__ import annotations

import random

from . import chops as CH
from . import theory as T

RHYTHMS = [
    (0, 3, 6, 8, 11, 14), (0, 3, 6, 10, 12), (0, 3, 6, 9, 12, 14), (0, 4, 6, 10, 12), (0, 2, 4, 6, 8, 10, 12, 14), (0, 6, 8, 14),
    (0, 3, 4, 6, 10, 12), (2, 4, 6, 8, 12, 14), (0, 2, 3, 6, 8, 11), (0, 4, 7, 8, 12), (0, 3, 8, 11, 12, 14), (0, 6, 10, 12, 14),
]
TAILS = [(0, 3, 6), (0, 4, 8), (0, 3, 6, 8), (0, 6, 8), (0, 4, 6, 12), (0, 2, 4, 6), (0, 6)]
TURNS = [(8, 10, 12, 14), (8, 11, 14), (10, 12, 14), (8, 12)]
TEXTURES = ("hold", "broken", "dyads")
ANCHORS = {"": [62, 64, 67, 68, 69, 71], "dark": [57, 59, 60, 62, 63], "low": [53, 55, 57, 59], "bright": [69, 71, 72, 74]}
BROKEN = [(0, 1, 2, 1), (0, 2, 1, 2), (0, 1, 2, 3), (2, 1, 0, 1)]


def _tones(c: dict) -> list[int]:
    return [(c["root"] + i) % 12 for i in T.QUALITY.get(c["quality"], T.QUALITY[""])[:3]]


def _walk(rng: random.Random, n: int) -> list[int]:
    out, x = [0], 0
    for _ in range(n - 1):
        x += rng.choices([-3, -2, -1, 0, 1, 2, 3, 4], [1, 2.4, 5, 2, 4.4, 2.2, 1, 0.5])[0]
        x = max(-5, min(6, x))
        out.append(x)
    return out


def _rate(m: list[int]) -> float:
    d = [b - a for a, b in zip(m, m[1:])]
    if not d:
        return -9.0
    span = max(m) - min(m)
    step = sum(1 for x in d if abs(x) == 1) / len(d)
    same = sum(1 for x in d if x == 0) / len(d)
    turns = sum(1 for a, b in zip(d, d[1:]) if a * b < 0) / max(1, len(d) - 1)
    peak = m.count(max(m))
    return -abs(span - 4.5) * 0.35 - abs(step - 0.55) * 1.6 - max(0.0, same - 0.25) * 3 - abs(turns - 0.4) - 0.25 * max(0, peak - 2) - 0.3 * abs(m[-1])


class Riff:
    def __init__(self, seed, plucked: bool, reply_seed=None, mood=None):
        rng = random.Random(f"{seed}:riff")
        self.r1 = rng.choice(RHYTHMS)
        self.r2 = rng.choice([self.r1, rng.choice(TAILS), rng.choice(TAILS)])
        self.turn = rng.choice(TURNS)
        n = len(self.r1) + len(self.r2)
        pool = sorted((_walk(rng, n) for _ in range(40)), key=_rate, reverse=True)
        self.walk = pool[rng.randrange(4)]
        self.texture = rng.choice(["broken", "broken", "dyads", "hold"] if plucked else ["hold", "hold", "broken", "dyads"])
        self.low = rng.choice(BROKEN)
        self.anchor = rng.choice(ANCHORS.get(mood or "", ANCHORS[""]))
        self.octave = mood in ("dark", "low") or rng.random() < 0.4
        rng = random.Random(f"{seed if reply_seed is None else reply_seed}:reply")
        self.answer = rng.choice([[(0, 6), (6, 4), (10, 12)], [(4, 4), (8, 8), (18, 10)], [(2, 4), (6, 6), (12, 4), (16, 12)], [(8, 6), (14, 4), (18, 12)]])
        self.reply = _walk(rng, 5)

    def line(self, C, t0: int, k: int, sparse: bool, stop: int) -> list:
        steps = [(st, i) for i, st in enumerate(self.r1)] + [(16 + st, len(self.r1) + i) for i, st in enumerate(self.r2)]
        top, floor = self.anchor + 13, self.anchor - 8
        if k % 4 == 3:
            steps = [x for x in steps if x[0] < 16 + self.turn[0]] + [(16 + st, len(self.walk) + i) for i, st in enumerate(self.turn)]
        c0 = C.chord(t0)
        base = T.nearest(self.anchor, _tones(c0), self.anchor - 6, top)
        pcs = C.scale
        ladder = [p for p in range(floor, top + 1) if p % 12 in pcs or p % 12 in _tones(c0)]
        at0 = min(range(len(ladder)), key=lambda i: abs(ladder[i] - base))
        at0 = max(-min(self.walk), min(len(ladder) - 1 - max(self.walk), at0))
        got = []
        for st, i in steps:
            at = t0 + st * C.s16
            if at >= stop:
                break
            d = self.walk[i] if i < len(self.walk) else self.walk[-1] + (i - len(self.walk) + 1) * (1 if self.walk[-1] <= 0 else -1)
            p = ladder[max(0, min(len(ladder) - 1, at0 + d))]
            strong = st % 8 == 0 or i == 0
            tones = _tones(C.chord(at))
            if strong or abs(d) > 4:
                p = T.nearest(p, tones, floor, top)
            elif min((p - x) % 12 for x in tones) == 1 and st % 4 == 0:
                p = T.nearest(p, tones, floor, top)
            if sparse and i and st % 4 and (i + k) % 3 == 0:
                continue
            got.append([at, p, 88 if st % 16 == 0 else 80 if st % 4 == 0 else 72])
        return got


def plucked(ref: dict | None) -> bool:
    r = ref or {}
    return int(r.get("program", -1)) in (24, 25, 26, 27, 46) or str(r.get("preset") or "") in ("Плак", "Фьюче-плак")


def get(C) -> Riff:
    r = getattr(C, "riff", None)
    if r is None:
        r = C.riff = Riff(getattr(C, "riff_seed", C.spec["seed"]), getattr(C, "riff_plucked", False), getattr(C, "reply_seed", None), C.spec.get("mood"))
    return r


def _cells(C, s: dict):
    a = s["start_bar"]
    for b in range(0, s["bars"], 2):
        yield b // 2, (a + b) * C.bar, min(a + b + 2, a + s["bars"]) * C.bar


def _low(C, out: list, R: Riff, t0: int, stop: int, tex: str, full: bool, prev):
    t = t0
    while t < stop:
        c = C.chord(t)
        end = min(stop, max(c["end_tick"], t + C.bar) if c["end_tick"] <= t else c["end_tick"])
        root = 48 + (c["root"] - 48) % 12
        roof = min(63, R.anchor - 7)
        if roof - 48 >= 9:
            vo = T.voice(c["root"], c["quality"], prev, 48 if roof > 58 else 45, roof, 3)
        else:
            root = 41 + (c["root"] - 41) % 12
            vo = [root, root + 7]
        prev = vo
        if tex == "hold":
            out.append([t, end - t - 30, root, 58])
            for j, p in enumerate(vo):
                if p != root:
                    out.append([t + j * 10, end - t - 40, p, 56])
        else:
            seq = [root] + [p for p in vo if p > root][:3]
            x = t
            i = 0
            stepn = 2 if tex == "broken" else 4
            while x < end:
                if i == 0 or full or i % 2 == 0:
                    p = seq[R.low[i % 4] % len(seq)] if i % 8 else root
                    out.append([x, min(C.s16 * (stepn + 2), end - x - 10), p, 62 if i % 8 == 0 else 52 + (i * 5) % 7])
                x += stepn * C.s16
                i += 1
        t = end
    return prev


def chords(C, s: dict) -> list:
    R = get(C)
    out: list = []
    prev = None
    kind = s["kind"]
    big = kind in ("chorus", "drop", "postchorus")
    calm = kind in ("intro", "outro", "breakdown", "bridge")
    from . import tunes as TU

    song = TU.riff(C, s, R.anchor - 8, R.anchor + 13, R.anchor + 2, getattr(C, "riff_seed", C.spec["seed"])) if TU.on(C, "riff") else None
    for k, t0, stop in _cells(C, s):
        rest = kind == "verse" and s["bars"] >= 8 and k % 4 == 3 and s.get("index", 1) % 2 == 0
        if not (kind == "intro" and k == 0 and s["bars"] >= 4):
            prev = _low(C, out, R, t0, stop, R.texture if not calm else "hold" if R.texture == "hold" else "broken", big, prev)
        line = R.line(C, t0, k, sparse=kind == "verse", stop=stop) if song is None else [n for n in song if t0 <= n[0] < stop]
        if rest:
            line = [n for n in line if n[0] < t0 + C.bar]
        for i, (at, p, v, *_) in enumerate(line):
            nx = line[i + 1][0] if i + 1 < len(line) else min(stop, at + C.s16 * 8)
            du = min(nx - at, C.s16 * 8) + (C.s16 if R.texture == "broken" else 0)
            out.append([at, max(C.s16, du - 12), p, v + (4 if big else 0)])
            if R.texture == "dyads" and (at - t0) % (4 * C.s16) == 0:
                q = T.nearest(p - 8, [x for x in _tones(C.chord(at))], p - 10, p - 3)
                if q < p - 2:
                    out.append([at, max(C.s16, du - 12), q, v - 14])
            if R.octave and (big or kind == "intro") and (at - t0) % (4 * C.s16) == 0 and p - 12 >= 43:
                out.append([at, max(C.s16, du - 12), p - 12, v - 24])
            if big and not R.octave and s.get("index", 1) >= 2 and (at - t0) % (8 * C.s16) == 0 and p + 12 <= 91:
                out.append([at + 6, max(C.s16, du - 12), p + 12, v - 20])
    lim = (s["start_bar"] + s["bars"]) * C.bar
    return CH.cut(C, s, [[int(a), int(min(d, lim - a)), int(p), int(v)] for a, d, p, v in out if a < lim and d > 0])


def answer(C, s: dict, lo: int, hi: int, line: list | None = None) -> list:
    from . import tunes as TU

    R = get(C)
    out = []
    full = s["kind"] in ("chorus", "drop", "postchorus")
    if full and TU.on(C, "reply"):
        return TU.reply(C, s, lo, hi, line or [])
    for k, t0, stop in _cells(C, s):
        if not full and k % 2 == 0:
            continue
        if full and s.get("index", 1) == 1 and k % 2 == 0 and s["bars"] >= 8:
            continue
        for i, (st, ln) in enumerate(R.answer):
            at = t0 + st * C.s16
            if at >= stop:
                break
            tones = _tones(C.chord(at))
            aim = R.anchor + 2 + R.reply[i % len(R.reply)] * 1.7 + (0 if k % 4 < 2 else -2)
            p = T.nearest(max(lo, min(hi, aim)), tones if st % 8 == 0 or ln >= 8 else C.scale, lo, hi)
            out.append([at, min(ln * C.s16, stop - at) - 14, p, 84 if i == 0 else 76])
    return out
