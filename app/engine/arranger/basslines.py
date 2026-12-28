from __future__ import annotations

import random

import numpy as np

from . import bassmodel as BM
from . import genremodel as GM
from . import theory as T

TRIES = 10
SPAN = {"pop": (1, 2, 3), "rnb": (1, 2, 3), "boombap": (1, 2, 2), "latin": (1, 2, 3), "disco": (2, 3, 4), "rock8": (2, 4, 4), "eighths_drive": (3, 4, 5)}


def on(C, style: str) -> bool:
    return style in GM.BASS and C.steps() == 16 and not C.spec.get("virtual_meter") and BM.load() is not None


def _judge(seq: list, lp: float, chords: list, kicks: set, least: int = 2) -> float:
    ons = [t for t, x in enumerate(seq) if x >= BM.ON]
    if len(ons) < 6:
        return -9.0
    s = -2.0 * abs(max(-0.8, lp) + 0.3)
    tones = [(seq[t] - BM.ON) % 12 for t in ons]
    s += 1.2 * min(0.35, sum(x != 0 for x in tones) / len(tones)) - 1.2 * max(0.0, sum(x != 0 for x in tones) / len(tones) - 0.55)
    s -= 1.0 * max(0.0, max(sum(1 for t in ons if t // 16 == b) for b in range(8)) / 16 - 0.6)
    turns = [i * 8 for i in range(16) if i == 0 or chords[i] != chords[i - 1]]
    s += 1.5 * sum(seq[t] in (BM.ON, BM.ON + 12) for t in turns) / len(turns)
    few = sum(sum(1 for t in ons if t // 16 == b) < least for b in range(8)) / 8
    s -= 1.6 * max(0.0, few - 0.15)
    if kicks:
        s += 1.6 * len(kicks & set(ons)) / len(kicks)
    odd = [x - BM.ON for x in (seq[t] for t in ons)]
    bad = sum(not BM.CHROMA[chords[t // 8][1]][iv % 12] and iv % 12 not in (10, 2) for t, iv in zip(ons, odd)) / len(ons)
    s -= 2.0 * max(0.0, bad - 0.1)
    s -= 1.5 * max(0.0, seq.count(BM.REST) / len(seq) - 0.35)
    bars = [tuple(x >= BM.ON for x in seq[b * 16:b * 16 + 16]) for b in range(8)]
    same = sum(bars[b] in (bars[b - 1], bars[b - 2] if b > 1 else None) for b in range(1, 8)) / 7
    return s + 0.7 * min(0.7, same) - 0.8 * max(0.0, same - 0.85)


def line(C, s: dict, style: str, lead: list, drums: list) -> list | None:
    if not on(C, style) or s["energy"] < 0.42:
        return None
    from . import tunes as TU

    low = SPAN.get(style)
    if not low:
        return None
    pick = random.Random(f"{C.spec['seed']}:{style}:dens").random()
    dens = min(5, low[0 if s["energy"] < 0.6 else 1 if s["energy"] < 0.8 else 2] + (pick < 0.3) - (pick > 0.8 and low[0] > 1))
    memo = C.__dict__.setdefault("bass_memo", {})
    seed = getattr(C, "bass_seed", C.spec["seed"])
    out: list = []
    s16 = C.s16
    for j, b0 in enumerate(range(0, s["bars"], 8)):
        t0 = (s["start_bar"] + b0) * C.bar
        bars = min(8, s["bars"] - b0)
        ch = TU.half_bars(C.chords, C.tonic, t0, C.bar // 2, C.spec["total_ticks"])
        end = TU.half_bars(C.chords, C.tonic, t0 + 8 * C.bar, C.bar // 2, C.spec["total_ticks"])[:1]
        spot = lambda a: round((a - t0) / s16)
        mel = [(spot(a), max(1, round(d / s16)), p - C.tonic) for a, d, p, _ in lead if t0 - s16 // 2 <= a < t0 + bars * C.bar - s16 // 2]
        kick = sorted({spot(n[0]) for n in drums if n[2] in (35, 36) and t0 <= n[0] < t0 + bars * C.bar})
        snare = sorted({spot(n[0]) for n in drums if n[2] in (38, 40, 39) and t0 <= n[0] < t0 + bars * C.bar})
        key = (s["kind"], tuple(ch), dens)
        old = memo.get(key)
        rng = random.Random(f"{seed}:{s['kind']}:{s.get('index', 1) if old else 0}:{j}:{C.genre}:low")
        x = BM.features(ch + end, mel, kick, snare, dens, int(C.mode != "major"))
        rows = BM.sample(x, TRIES if old is None else 4, np.random.default_rng(rng.getrandbits(62)), prefix=old[:96] if old else None, pull=1.3)
        want = {t for t in kick if t < 128}
        best = max(range(len(rows)), key=lambda i: (_judge(rows[i][0], rows[i][1], ch, want, 1 + (dens > 1) + (dens > 2)), -i))
        seq = rows[best][0]
        memo.setdefault(key, seq)
        t = 0
        while t < bars * 16:
            if seq[t] < BM.ON:
                t += 1
                continue
            iv = seq[t] - BM.ON
            n = t + 1
            while n < bars * 16 and seq[n] == BM.HOLD:
                n += 1
            at = t0 + t * s16
            c = C.chord(at)
            root = 28 + (c["root"] - 28) % 12
            p = root + iv
            if t == 0 or at == c["start_tick"]:
                p = root + (12 if iv >= 12 and root < 33 else 0)
            tones = T.chord_pcs(c["root"], c["quality"])
            if p % 12 not in tones and p % 12 not in C.scale:
                nxt = C.chord(at + 2 * s16)["root"]
                if (p - nxt) % 12 not in (1, 11):
                    p = T.nearest(p, C.scale, 28, 55)
            while p > 55:
                p -= 12
            v = 106 if t % 16 == 0 else 98 if t in want else 94 if t % 4 == 0 else 86 if t % 2 == 0 else 78
            out.append([at, max(s16 // 2, (n - t) * s16 - 12), p, int(v * (0.85 + 0.15 * s["energy"]))])
            t = n
    return out if len(out) >= s["bars"] else None
