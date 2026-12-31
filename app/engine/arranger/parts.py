from __future__ import annotations

import bisect
import math
import random

from . import beatbook as BB
from . import hands as HA
from . import edmmodel as EM
from . import genremodel as GM
from . import popmodel as PM
from . import theory as T
from .grooves import NOTE, lanes
from .harmony import chord_at


class Ctx:
    def __init__(self, spec: dict, profile: dict, rng: random.Random):
        self.spec = spec
        self.p = profile
        self.rng = rng
        self.ppq = spec["ppq"]
        self.bpb = spec["meter"]["numerator"]
        self.bar = self.bpb * self.ppq
        self.s16 = self.ppq // 4
        self.sections = spec["sections"]
        self.chords = spec["chords"]
        self.tonic = spec["key"]["tonic"]
        self.mode = spec["key"]["mode"]
        self.scale = T.scale_pcs(self.tonic, "harmonic" if profile.get("lead") == "oriental" and self.mode == "minor" else self.mode)
        self.complexity = float(spec.get("complexity", 0.5))
        self.human = float(spec.get("humanize", 0.5))
        self.swing = 0.0 if spec.get("no_swing") else float(profile.get("swing") or 0.0)
        self.kicks: dict[int, list[int]] = {}
        self.genre = str(spec.get("genre") or "")
        self.mel = spec.get("manner") or GM.melody_table(self.genre)

    def steps(self) -> int:
        return self.bpb * 4

    def sec_bars(self, s):
        for b in range(s["bars"]):
            yield b, (s["start_bar"] + b) * self.bar

    def chord(self, tick):
        return chord_at(self.chords, tick)


def _n(out, st, du, p, v):
    if du <= 0:
        return
    out.append([int(st), int(du), int(max(0, min(127, p))), int(max(1, min(127, v)))])


def _lane_steps(s: str) -> list[int]:
    return [i for i, ch in enumerate(s) if ch in "xX"]


def drums(C: Ctx, s: dict, nxt: dict | None, groove: dict, pick: int) -> list:
    out = []
    e = s["energy"]
    kind = s["kind"]
    pats = groove["pats"]
    human = bool(groove.get("human"))
    if groove.get("book"):
        base = 2 if kind in ("chorus", "drop", "postchorus") and e >= 0.66 else 0
        pat, alt = pats[base], pats[base + 1]
    elif human:
        n = len(pats)
        lo_i = max(0, int((min(0.999, e) - 0.3) * n))
        hi_i = max(lo_i, min(n - 1, int((min(0.999, e) + 0.3) * n)))
        idx = lo_i + ((C.spec["seed"] * 2654435761 + pick * 40503) & 0xFFFFFFFF) % (hi_i - lo_i + 1)
        pat, alt = pats[idx], pats[min(n - 1, idx + 1) if idx + 1 < n else max(0, idx - 1)]
    else:
        pat = pats[pick % len(pats)]
        alt = pats[(pick + 1) % len(pats)]
    st16 = C.s16
    steps = C.steps()
    style = C.p.get("drums")
    soft = groove.get("soft")
    sparse = kind in ("intro", "outro", "breakdown") or e < 0.42
    for b, t0 in C.sec_bars(s):
        lastbar = b == s["bars"] - 1
        p = alt if (b // 4) % 2 == 1 and C.complexity > 0.35 else pat
        half = b % 2
        kicks = []
        for lane, strs in p.items():
            if lane.startswith("_"):
                continue
            bar_s = strs[half]
            if steps != 16:
                bar_s = (bar_s * 2)[:steps] if steps > 16 else bar_s[:steps]
            note = NOTE.get(lane) or (groove["perc_note"] if lane in ("p", "z", "l") else None)
            if note is None:
                continue
            if sparse and soft and lane not in soft:
                continue
            if kind == "intro" and style in ("house", "techno", "techhouse", "afrohouse", "garage", "synthwave") and lane not in ("k", "h", "o") and b < s["bars"] // 2:
                continue
            if sparse and not soft:
                if kind == "breakdown" and lane in ("k", "s", "c"):
                    continue
                if kind == "intro" and lane in ("s", "c") and e < 0.4:
                    continue
                if lane in ("o", "p", "z", "l") and e < 0.5:
                    continue
            if kind in ("build", "prechorus") and lane in ("k",) and s["bars"] > 4 and b < s["bars"] // 2 and style in ("house", "techno", "dnb", "halftime"):
                continue
            for i in _lane_steps(bar_s):
                if lastbar and nxt and lane in ("s", "c", "h", "o") and i >= steps - 4 and kind not in ("outro",):
                    continue
                at = t0 + i * st16
                v = 104 if lane == "k" else 100 if lane in ("s", "c") else 74
                if lane in ("h",):
                    v = 84 if i % 4 == 0 else 64 if i % 2 == 0 else 56
                if lane == "o":
                    v = 78
                if lane in ("p", "z", "l"):
                    v = 70 if i % 4 else 82
                if lane == "g":
                    if sparse or e < 0.45:
                        continue
                    v = 34 + (i % 3) * 4
                if sparse:
                    v = int(v * 0.85)
                v = int(v * (0.86 + 0.18 * e))
                if human and lane in p.get("_vel", {}) and i < 16:
                    v = max(14, int(p["_vel"][lane][half][i] * (0.82 + 0.22 * e) * (0.85 if sparse else 1.0)))
                    at += int(round(p["_off"][lane][half][i] * st16 * (0.5 + 0.5 * C.human)))
                ln = st16 if lane != "o" else st16 * 2
                _n(out, at, ln, note, v)
                if lane == "k":
                    kicks.append(at)
        if groove.get("book") and style in BB.ROLLS and steps == 16 and e >= 0.5 and not lastbar and C.complexity > 0.25 and not sparse:
            if C.rng.random() < (0.8 if b % 2 else 0.25):
                hits = BB.roll(style, C.rng, st16, steps)
                a, z = t0 + hits[0][0], t0 + hits[-1][0] + hits[-1][1]
                out[:] = [x for x in out if not (x[2] in (42, 46) and a <= x[0] < z)]
                for d, ln, v in hits:
                    _n(out, t0 + d, ln, 42, int(v * (0.86 + 0.18 * e)))
        elif style in ("trap", "trap_slow", "drill", "phonk") and not groove.get("book") and e >= 0.6 and b % 2 == 1 and C.complexity > 0.25:
            r = C.rng.random()
            start = t0 + (steps - 4) * st16 if r < 0.5 else t0 + (steps - 8) * st16
            div = 3 if r < 0.3 else 2
            n = 4 * div if r < 0.5 else 2 * div
            stp = st16 // div if div > 1 else st16 // 2
            out[:] = [x for x in out if not (x[2] == 42 and start <= x[0] < start + n * stp)]
            for k in range(n):
                _n(out, start + k * stp, stp, 42, 52 + int(30 * k / max(1, n - 1)))
        if style in ("ballad", "folk", "rock", "pop", "synthwave", "hardrock", "indierock", "punk", "metal") and e >= 0.5 and not lastbar and (b + 1) % 8 == 0:
            _n(out, t0 + (steps - 2) * st16, st16, 38, 70)
            _n(out, t0 + (steps - 1) * st16, st16, 38, 84)
        C.kicks.setdefault(s["start_bar"] + b, kicks)
        if lastbar and nxt:
            if groove.get("book") and steps == 16 and kind not in ("build", "prechorus", "outro"):
                a, hits = BB.fill(style, C.rng, nxt["kind"] in ("chorus", "drop"))
                if not sparse:
                    out[:] = [x for x in out if x[0] < t0 + a * st16 or x[0] >= t0 + C.bar]
                    for i, note, v in hits:
                        _n(out, t0 + i * st16, st16, note, int(v * (0.86 + 0.18 * e)))
            else:
                out.extend(_fill(C, t0, s, nxt, style))
    if kind not in ("intro",) or e > 0.45:
        _n(out, s["start_bar"] * C.bar, C.ppq * 2, 49, 96 if e > 0.7 else 78)
    if nxt is None and kind == "outro":
        _n(out, (s["start_bar"] + s["bars"]) * C.bar - C.bar, C.ppq * 3, 49, 70)
    return out


def _fill(C: Ctx, t0: int, s: dict, nxt: dict, style: str) -> list:
    out = []
    st16 = C.s16
    steps = C.steps()
    if s["kind"] in ("build", "prechorus"):
        total = min(s["bars"], 2) * C.bar
        start = (s["start_bar"] + s["bars"]) * C.bar - total
        t = start
        k = 0
        while t < start + total:
            frac = (t - start) / total
            div = 2 if frac < 0.5 else 4 if frac < 0.85 else 8
            stp = C.ppq // div
            _n(out, t, stp, 38 if style not in ("house", "techno") else 39, 52 + int(70 * frac))
            t += stp
            k += 1
        return out
    if style in ("house", "techno", "dnb", "halftime", "trap", "drill", "phonk", "trap_slow"):
        if C.rng.random() < 0.6:
            for i in range(steps - 4, steps):
                _n(out, t0 + i * st16, st16, 38, 70 + 8 * (i - steps + 4))
        return out
    toms = [50, 47, 45, 43]
    seq = C.rng.choice([[38, 38, 50, 47, 45, 45, 43, 43], [50, 50, 47, 47, 45, 45, 43, 36], [38, 50, 38, 47, 38, 45, 43, 43]])
    for i, note in enumerate(seq):
        _n(out, t0 + (steps - 8 + i) * st16, st16, note, 76 + i * 5)
    return out


PERC_PATS = {
    "shaker": ["x.x.x.x.x.x.x.x.", "x.x.x.x.x.x.xxx."],
    "tamb": ["....x.......x...", "....x.......x.x."],
    "cowbell": ["x.....x.....x...", "x.....x...x.x..."],
    "conga": ["...x..x....x.x..", "x..x..x...x.x..."],
    "bongo": ["x.x...x.x.x...x.", "x.x...x.x.xx..x."],
    "click": ["......x.......x.", "..x.......x...x."],
    "sparse": ["..............x.", "......x.........", "..........x....."],
}
PERC_KIND = {70: "shaker", 54: "tamb", 56: "cowbell", 63: "conga", 64: "conga", 60: "bongo", 37: "click", 39: "click", 75: "click", 76: "click", 77: "click",
             81: "sparse", 41: "sparse"}
PERC_SPARSE_STYLES = ("trap", "trap_slow", "drill", "phonk", "boombap", "hiphop", "halftime", "cine", "newschool", "trapdnb", "drumstep")


def perc(C: Ctx, s: dict, groove: dict) -> list:
    out = []
    note = groove["perc_note"]
    e = s["energy"]
    style = C.p.get("drums")
    sparse_style = style in PERC_SPARSE_STYLES
    if e < (0.72 if sparse_style else 0.55) and s["kind"] != "intro":
        return out
    kind = "sparse" if sparse_style else PERC_KIND.get(note, "click")
    pats = PERC_PATS[kind]
    for b, t0 in C.sec_bars(s):
        if s["kind"] == "intro" and b < s["bars"] // 2:
            continue
        if sparse_style and b % 2 == 0 and e < 0.9:
            continue
        bar_s = pats[(b + (s.get("index") or 0)) % len(pats)]
        if C.steps() != 16:
            bar_s = (bar_s * 2)[:C.steps()] if C.steps() > 16 else bar_s[:C.steps()]
        for i, ch in enumerate(bar_s):
            if ch != "x":
                continue
            v = 62 if i % 4 else 76
            _n(out, t0 + i * C.s16, C.s16, note, int(v * (0.8 + 0.2 * e)))
    return out


BASS_PATS = {
    "pop": [(0, 3), (3, 1), (6, 2), (8, 3), (11, 1), (14, 2)],
    "disco": [(0, 1), (2, 1), (4, 1), (6, 1), (8, 1), (10, 1), (12, 1), (14, 1)],
    "eighths_drive": [(i, 2) for i in range(0, 16, 2)],
    "rock8": [(i, 2) for i in range(0, 16, 2)],
    "offbeat": [(2, 2), (6, 2), (10, 2), (14, 2)],
    "garage": [(0, 3), (6, 2), (10, 3), (14, 2)],
    "techhouse": [(0, 1), (3, 1), (6, 2), (10, 1), (11, 1), (14, 2)],
    "rolling": [(1, 1), (2, 1), (3, 1), (5, 1), (6, 1), (7, 1), (9, 1), (10, 1), (11, 1), (13, 1), (14, 1), (15, 1)],
    "rolling_soft": [(2, 1), (3, 1), (6, 1), (7, 1), (10, 1), (11, 1), (14, 1), (15, 1)],
    "trance": [(2, 1), (3, 1), (6, 1), (7, 1), (10, 1), (11, 1), (14, 1), (15, 1)],
    "rnb": [(0, 5), (7, 1), (8, 4), (13, 3)],
    "boombap": [(0, 4), (6, 2), (8, 3), (11, 1), (14, 2)],
    "latin": [(0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)],
    "afro": [(0, 3), (3, 2), (7, 1), (8, 3), (12, 2), (15, 1)],
    "ballad": [(0, 8), (8, 8)],
    "cine": [(0, 16)],
    "acid": [(0, 1), (2, 1), (3, 1), (6, 1), (8, 1), (10, 1), (11, 1), (14, 1)],
    "edm": [(0, 2), (2, 2), (4, 2), (6, 2), (8, 2), (10, 2), (12, 2), (14, 2)],
}


def bass_learned(C: Ctx, s: dict, style: str) -> list | None:
    if C.steps() != 16 or s["energy"] < 0.42:
        return None
    a = s["start_bar"]
    hits = sorted({round((h - (a + i) * C.bar) / C.s16) + 16 * i for i in range(min(2, s["bars"])) for h in C.kicks.get(a + i) or []})
    main = GM.bass_pattern(style, C.genre, hits, s["energy"], s["kind"], C.spec["seed"], False)
    if not main:
        return None
    turn = GM.bass_pattern(style, C.genre, hits, s["energy"], s["kind"], C.spec["seed"], True)
    out, low = [], 33
    for b, t0 in C.sec_bars(s):
        pat = turn if (b // 2) % 4 == 3 else main
        half = [x for x in pat if x[0] // 16 == b % 2]
        for i, (q, ln, iv, up) in enumerate(half):
            st = q % 16
            at = t0 + st * C.s16
            c = C.chord(at)
            r = low + (c["root"] - low) % 12
            tones = T.chord_pcs(c["root"], c["quality"])
            nxt = C.chord(t0 + C.bar)["root"]
            p = r + iv
            if iv in (3, 4) and len(tones) > 1:
                p = r + (tones[1] - c["root"]) % 12
            elif iv and p % 12 not in tones and p % 12 not in C.scale and not (i == len(half) - 1 and (p - nxt) % 12 in (1, 2, 10, 11)):
                p = T.nearest(p, C.scale, 24, 60)
            if st == 0 or at == c["start_tick"]:
                p = r
            p += 12 if up and p + 12 <= 55 else 0
            end = half[i + 1][0] % 16 if i + 1 < len(half) else 16
            v = 106 if st == 0 else 96 if st % 4 == 0 else 88 if st % 2 == 0 else 80
            _n(out, at, max(1, min(ln, end - st)) * C.s16 - 12, p, int(v * (0.85 + 0.15 * s["energy"])))
    return out


def follow_chords(C: Ctx, s: dict, notes: list) -> list:
    cuts = [(a, b) for a, b in zip(C.chords, C.chords[1:]) if b["start_tick"] % C.bar and s["start_tick"] <= b["start_tick"] < s["end_tick"]]
    if not cuts:
        return notes
    out = []
    for n in notes:
        hit = next(((a, b) for a, b in cuts if n[0] < b["end_tick"] and n[0] + n[1] > b["start_tick"] + C.s16 // 2 and n[0] // C.bar == b["start_tick"] // C.bar), None)
        if hit is None:
            out.append(n)
            continue
        old, new = hit
        tones = T.chord_pcs(new["root"], new["quality"])
        p = n[2] if n[2] % 12 in tones else T.nearest(n[2] + 0.1, tones, max(0, n[2] - 6), min(127, n[2] + 6))
        t1 = new["start_tick"]
        if n[0] >= t1:
            out.append([n[0], n[1], p, n[3]])
            continue
        out.append([n[0], max(30, t1 - n[0] - 12), n[2], n[3]])
        if n[0] + n[1] - t1 >= C.s16:
            out.append([t1, n[0] + n[1] - t1, p, max(1, n[3] - 4)])
    return out


def bass(C: Ctx, s: dict, style: str) -> list:
    if style in EM.BASS:
        got = bass_edm(C, s, style)
        if got:
            return got
    if style in GM.BASS:
        got = bass_learned(C, s, style)
        if got:
            return got
    out = []
    e = s["energy"]
    st16 = C.s16
    steps = C.steps()
    low = 28 if style.startswith("808") or style in ("reese", "reese_half", "sub_roll", "sub_half", "neuro", "wobble") else 33
    for b, t0 in C.sec_bars(s):
        c = C.chord(t0)
        root = low + (c["root"] - low) % 12
        fifth = root + 7
        kicks = C.kicks.get(s["start_bar"] + b) or []
        nxt_c = C.chord(t0 + C.bar)
        if style.startswith("808"):
            hits = sorted(h for h in set(kicks) if t0 <= h < t0 + C.bar) if kicks else []
            hits = hits or [t0, t0 + 10 * st16]
            if style == "808_sparse":
                hits = hits[:2]
            for i, h in enumerate(hits):
                end = hits[i + 1] if i + 1 < len(hits) else t0 + C.bar
                ln = max(min(st16 * 2, end - h), end - h - st16 // 2)
                p = root
                ch = C.chord(h)
                p = low + (ch["root"] - low) % 12
                if style in ("808", "808_drill", "808_pop") and i == len(hits) - 1 and C.rng.random() < 0.35 + 0.3 * C.complexity and b % 2 == 1 and ln >= st16 * 2:
                    _n(out, h, ln // 2, p, 108)
                    _n(out, h + ln // 2, ln - ln // 2, p + (12 if C.rng.random() < 0.6 else 7), 100)
                    continue
                if style == "808_drill" and i % 2 == 1:
                    p = p + (3 if C.mode == "minor" else 4) if C.rng.random() < 0.3 else p
                _n(out, h, ln, p, 112 if i == 0 else 102)
            continue
        if style in ("reese", "reese_half", "sub_half", "sub_roll", "neuro", "wobble"):
            if style in ("reese", "neuro") and e > 0.8:
                pat = [(0, 6), (6, 2), (8, 6), (14, 2)] if style == "reese" else [(0, 3), (3, 3), (6, 2), (8, 4), (12, 2), (14, 2)]
            elif style in ("sub_roll",):
                pat = [(0, 6), (6, 4), (10, 6)]
            elif style in ("wobble", "reese_half", "sub_half"):
                pat = [(0, 8), (8, 6), (14, 2)] if e > 0.8 else [(0, 16)]
            else:
                pat = [(0, 16)]
            for i, (st, ln) in enumerate(pat):
                p = root + (12 if style == "neuro" and i % 3 == 2 else 0)
                if style == "reese" and i == len(pat) - 1 and len(pat) > 2:
                    p = low + (nxt_c["root"] - low) % 12
                _n(out, t0 + st * st16, ln * st16 - 8, p, 104 if i == 0 else 96)
            continue
        pat = BASS_PATS.get(style) or BASS_PATS["pop"]
        if steps != 16:
            pat = [(round(st * steps / 16), max(1, round(ln * steps / 16))) for st, ln in pat]
        if e < 0.5 and style not in ("ballad", "cine"):
            pat = [x for x in pat if x[0] % 8 == 0] or pat[:1]
        for i, (st, ln) in enumerate(pat):
            at = t0 + st * st16
            ch = C.chord(at)
            r = low + (ch["root"] - low) % 12
            p = r
            if style in ("disco", "edm") and i % 2 == 1:
                p = r + 12
            elif style in ("pop", "rnb", "latin", "afro", "boombap") and i in (2, 4) and C.complexity > 0.3:
                p = r + 7 if C.rng.random() < 0.5 else r + 12
            elif style == "acid":
                p = r + C.rng.choice([0, 0, 12, 7, 3 if C.mode == "minor" else 4])
            elif style in ("ballad",) and i == len(pat) - 1 and C.complexity > 0.3:
                nr = low + (nxt_c["root"] - low) % 12
                if nr != r:
                    step = 1 if nr > r else -1
                    cand = nr - step * (2 if (nr - step * 2) % 12 in C.scale else 1)
                    _n(out, at, ln * st16 // 2, r, 92)
                    _n(out, at + ln * st16 // 2, ln * st16 // 2, cand, 84)
                    continue
            v = 110 if st == 0 else 96 if st % 4 == 0 else 88
            _n(out, at, ln * st16 - 10, p, int(v * (0.85 + 0.15 * e)))
    return out


BELLS_FULL = [(0, 3, 6, 8, 11, 14), (0, 4, 6, 10, 12, 14), (0, 3, 6, 10, 13), (0, 2, 6, 8, 12, 15)]
HOLD_FULL = [((0, 16),), ((0, 10), (10, 6)), ((0, 6), (6, 10)), ((0, 11), (11, 5))]
HOLD_SOFT = [((0, 16),), ((0, 16),), ((0, 12), (12, 4))]
BELLS_SOFT = [(0, 6, 8, 14), (0, 6, 12), (0, 4, 10), (0, 8, 11)]
WALKS = [(0, 1, 2, 3, 2, 1), (0, 2, 1, 2, 3, 2), (3, 2, 1, 0, 1, 2), (0, 2, 3, 1, 2, 0)]
STRUMS = [[(0, "D"), (2, "D"), (3, "U"), (5, "U"), (6, "D"), (7, "U")], [(0, "D"), (2, "D"), (3, "U"), (4, "D"), (5, "U"), (7, "U")],
          [(0, "D"), (1, "U"), (2, "D"), (3, "U"), (5, "U"), (6, "D"), (7, "U")], [(0, "D"), (3, "U"), (4, "D"), (6, "D"), (7, "U")]]
STRUM_SOFT = [(0, "D"), (4, "D"), (7, "U")]
PICKS = [(0, 2, 3, 4, 3, 2, 3, 4), (0, 1, 2, 3, 4, 3, 2, 3), (0, 3, 2, 4, 1, 3, 2, 4), (0, 2, 4, 3, 5, 3, 4, 2)]


def comp_learned(C: Ctx, s: dict, style: str) -> list:
    out = []
    e = s["energy"]
    bpm = float(C.spec.get("bpm") or 100)
    bass = "bass" not in C.spec.get("exclude", ()) and s["kind"] not in ("intro", "outro", "breakdown")
    rng = random.Random(f"{C.spec['seed']}:comp:{s['id']}")
    for b, t0 in C.sec_bars(s):
        turn = 1 if (b // 2) % 4 == 3 else 0
        pat = PM.comp_pick(style, bpm, s["kind"], e, C.spec["seed"], turn)
        c = C.chord(t0)
        low = max(36, min(52, pat["lo"]))
        last = b == s["bars"] - 1 and s["kind"] == "outro"
        for q, d, p, dv, off in PM.comp_notes(pat, b % 2, c["root"], c["quality"], low, rng, bass):
            if last and q > 0:
                continue
            at = max(0, t0 + int(round((q + off * (0.4 + 0.6 * C.human)) * C.s16)))
            _n(out, at, (C.bar if last else d * C.s16) - 12, p, max(36, min(116, int(round((74 + dv) * (0.82 + 0.24 * e))))))
    return out


def chords_edm(C: Ctx, s: dict, style: str, lo: int, hi: int) -> list | None:
    if C.steps() != 16 or s["energy"] < 0.5:
        return None
    main = EM.pattern("c", style, s["kind"], s["energy"], C.spec["seed"], False)
    if not main:
        return None
    turn = EM.pattern("c", style, s["kind"], s["energy"], C.spec["seed"], True)
    out, prev = [], None
    for b, t0 in C.sec_bars(s):
        for k, (st, ln) in enumerate(EM.bar_of(turn if (b // 2) % 4 == 3 else main, b % 2)):
            at = t0 + st * C.s16
            c = C.chord(at)
            vo = T.voice(c["root"], c["quality"], prev, lo, hi, 4)
            prev = vo
            if style in ("supersaw", "futurebass"):
                vo = vo + [vo[0] + 12]
            v = 92 if st == 0 else 86 if st % 4 == 0 else 78 if st % 2 == 0 else 72
            for j, p in enumerate(sorted(vo)):
                _n(out, at, ln * C.s16 - 14, p, int((v - (3 if 0 < j < len(vo) - 1 else 0)) * (0.84 + 0.16 * s["energy"])))
    return out


def bass_edm(C: Ctx, s: dict, style: str) -> list | None:
    if C.steps() != 16 or s["energy"] < 0.5:
        return None
    main = EM.pattern("b", style, s["kind"], s["energy"], C.spec["seed"], False)
    if not main:
        return None
    turn = EM.pattern("b", style, s["kind"], s["energy"], C.spec["seed"], True)
    out, low = [], 33
    for b, t0 in C.sec_bars(s):
        for st, ln, iv, up in EM.bar_of(turn if (b // 2) % 4 == 3 else main, b % 2):
            at = t0 + st * C.s16
            r = low + (C.chord(at)["root"] - low) % 12
            v = 108 if st == 0 else 98 if st % 4 == 0 else 92 if st % 2 == 0 else 84
            _n(out, at, ln * C.s16 - 10, r + (iv if r + iv <= 48 else 0) + (12 if up else 0), int(v * (0.85 + 0.15 * s["energy"])))
    return out


def chords_strum(C: Ctx, s: dict, style: str) -> list | None:
    if C.steps() != 16:
        return None
    bpm = float(C.spec.get("bpm") or 100)
    main = GM.strum_pattern(style, bpm, s["energy"], s["kind"], C.spec["seed"], False)
    if not main:
        return None
    turn = GM.strum_pattern(style, bpm, s["energy"], s["kind"], C.spec["seed"], True)
    out = []
    for b, t0 in C.sec_bars(s):
        for q, d, n, low, dirn, off, spread in turn if (b // 2) % 4 == 3 else main:
            if q // 16 != b % 2:
                continue
            st = q % 16
            at = t0 + int(round((st + off * (0.35 + 0.5 * C.human)) * C.s16))
            at = max(t0, at)
            c = C.chord(t0 + st * C.s16)
            r = 40 + (c["root"] - 40) % 12
            iv = T.QUALITY.get(c["quality"], T.QUALITY[""])
            strings = [r, r + iv[2], r + 12, r + 12 + iv[1], r + 12 + (iv[3] if len(iv) > 3 and iv[3] < 12 else iv[2]), r + 24]
            i0 = min(low, 6 - n)
            grab = strings[i0:i0 + n]
            order = grab if dirn > 0 else grab[::-1]
            gap = C.ppq * bpm / 60 * spread / 1000 / max(1, len(order) - 1)
            v = (94 if st == 0 else 86 if st % 8 == 0 else 80 if st % 4 == 0 else 72 if st % 2 == 0 else 64) + (0 if dirn > 0 else -6)
            for k, p in enumerate(order):
                _n(out, at + int(k * gap), min(d, 16 - st + 1) * C.s16 - 10, p, int((v - 2 * k) * (0.82 + 0.2 * s["energy"])))
    return out


def chords(C: Ctx, s: dict, style: str, voicing_lo: int = 53, voicing_hi: int = 77) -> list:
    if style == "bells_sparse" and random.Random(f"{C.spec['seed']}:keys").random() < 0.6:
        style, voicing_lo, voicing_hi = "keys_hold", 50, 72
    if style in GM.STRUM:
        got = chords_strum(C, s, style)
        if got:
            return got
    if style in EM.CHORDS:
        got = chords_edm(C, s, style, voicing_lo, voicing_hi)
        if got:
            return got
    if style in PM.COMP and C.steps() == 16 and PM.model():
        return comp_learned(C, s, style)
    out = []
    e = s["energy"]
    st16 = C.s16
    steps = C.steps()
    prev = None
    for b, t0 in C.sec_bars(s):
        c = C.chord(t0)
        vo = T.voice(c["root"], c["quality"], prev, voicing_lo, voicing_hi, 4 if style not in ("power", "bells_sparse") else 3)
        prev = vo
        lowroot = 36 + (c["root"] - 36) % 12
        span = min(C.bar, c["end_tick"] - t0) if c["end_tick"] > t0 else C.bar
        sub = e < 0.5
        if style in ("hold", "pad_stabs") and (style == "hold" or sub):
            if t0 == max(c["start_tick"], s["start_bar"] * C.bar) or b == 0:
                ln = min(c["end_tick"], (s["start_bar"] + s["bars"]) * C.bar) - t0
                for p in vo:
                    _n(out, t0, ln - 20, p, 78)
            continue
        if style == "pad_stabs":
            for st in (0, 6, 10):
                for p in vo[:3]:
                    _n(out, t0 + st * st16, st16 * 2 - 10, p, 88 if st == 0 else 80)
            continue
        if style == "piano_pop":
            hits = [(0, 6), (6, 4), (10, 6)] if not sub else [(0, 16)]
            _n(out, t0, min(span, C.bar) - 20, lowroot, 84)
            for st, ln in hits:
                for p in vo:
                    _n(out, t0 + st * st16, ln * st16 - 10, p, 86 if st == 0 else 76)
            continue
        if style == "piano_ballad":
            lh = [lowroot, lowroot + 7, lowroot + 12]
            seq = lh + sorted(vo)[-2:] + [lh[2]]
            n8 = steps // 2
            if sub:
                _n(out, t0, C.bar - 20, lowroot, 80)
                for p in vo:
                    _n(out, t0 + 2 * st16 if C.complexity > 0.4 else t0, C.bar - 2 * st16 - 20, p, 70)
            else:
                for i in range(n8):
                    p = seq[i % len(seq)]
                    _n(out, t0 + i * 2 * st16, (6 if i == 0 else 3) * st16, p, 82 if i == 0 else 66)
                for p in vo:
                    _n(out, t0 + 8 * st16, 8 * st16 - 20, p, 70)
            continue
        if style in ("stab_offbeat", "stab_disco"):
            offs = [2, 6, 10, 14] if style == "stab_offbeat" else [0, 3, 6, 10, 12]
            if b % 4 == 3 and not sub:
                offs = offs[:-1] + ([13, 15] if style == "stab_offbeat" else [11, 14])
            for st in offs:
                for p in vo:
                    _n(out, t0 + st * st16, st16 + st16 // 2, p, 92 if st in (2, 10) else 84)
            continue
        if style == "stab_sparse":
            if b % 2 == 0:
                for st in (0, 6) if e > 0.6 else (0,):
                    for p in vo[:3]:
                        _n(out, t0 + st * st16, st16 * 2, p, 86)
            continue
        if style in ("supersaw", "futurebass"):
            if sub:
                for p in vo:
                    _n(out, t0, C.bar - 20, p, 74)
            else:
                pat = [(0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)] if style == "supersaw" else [(0, 2), (3, 3), (6, 4), (10, 2), (12, 4)]
                for st, ln in pat:
                    for p in vo + [vo[0] + 12]:
                        _n(out, t0 + st * st16, ln * st16 - 12, p, 90 if st == 0 else 82)
            continue
        if style == "bells_sparse":
            arp = sorted(vo)
            sets = BELLS_FULL if e > 0.6 else BELLS_SOFT
            cell = sets[(C.spec["seed"] + (1 if b % 4 == 3 else 0)) % len(sets)]
            walk = WALKS[(C.spec["seed"] // 7 + (b // 2) % 2) % len(WALKS)]
            for i, st in enumerate(cell):
                _n(out, t0 + st * st16, st16 * 4, arp[walk[i % len(walk)] % len(arp)], 80 if st == 0 else 72 if st % 4 == 0 else 64)
            continue
        if style == "keys_hold":
            cell = HOLD_FULL if e > 0.6 else HOLD_SOFT
            cell = cell[(C.spec["seed"] // 3 + (1 if b % 4 == 3 else 0)) % len(cell)]
            _n(out, t0, C.bar - 30, lowroot, 72)
            for st, ln in cell:
                for j, p in enumerate(vo):
                    _n(out, t0 + st * st16 + j * 8, ln * st16 - 15, p, 80 if st == 0 else 68)
            continue
        if style in ("rhodes", "rhodes_house", "piano_house"):
            hits = [(0, 7), (7, 3), (10, 6)] if style == "rhodes" else [(0, 2), (3, 2), (6, 2), (10, 2), (12, 3)] if style == "piano_house" else [(0, 3), (6, 2), (10, 4)]
            if sub:
                hits = [(0, 16)]
            if style != "piano_house":
                _n(out, t0, C.bar - 30, lowroot + 12 if style == "rhodes" else lowroot, 70)
            for st, ln in hits:
                for j, p in enumerate(vo):
                    _n(out, t0 + st * st16 + j * 6, ln * st16 - 15, p, 80 if st == 0 else 70)
            continue
        if style == "power":
            r = 40 + (c["root"] - 40) % 12
            for i in range(0, steps, 2 if not sub else 8):
                for p in (r, r + 7, r + 12):
                    _n(out, t0 + i * st16, (2 if not sub else 8) * st16 - 10, p, 96 if i % 8 == 0 else 84)
            continue
        if style in ("strum", "guitar_latin", "guitar_highlife"):
            r = 40 + (c["root"] - 40) % 12
            iv = T.QUALITY.get(c["quality"], T.QUALITY[""])
            strings = sorted({r, r + 7, r + 12, r + 12 + iv[1], r + 19, r + 24})
            pat = {"strum": [(0, "D"), (2, "D"), (3, "U"), (5, "U"), (6, "D"), (7, "U")], "guitar_latin": [(0, "D"), (1.5, "U"), (2, "D"), (3, "U"), (3.5, "D")],
                   "guitar_highlife": [(0.5, "C"), (1, "C"), (1.75, "C"), (2.5, "C"), (3, "C"), (3.5, "C")]}[style]
            if style == "strum":
                pat = STRUMS[(C.spec["seed"] + (1 if b % 4 == 3 else 0)) % len(STRUMS)] if not sub else STRUM_SOFT
            for pos, kd in pat:
                at = t0 + int(pos * (C.ppq if style != "strum" else C.ppq // 2))
                order = strings if kd == "D" else list(reversed(strings))[:4] if kd == "U" else strings[2:]
                for k, p in enumerate(order):
                    _n(out, at + k * 14, (C.ppq if kd != "C" else C.ppq // 3), p, (88 if kd == "D" else 70) - 2 * k)
            continue
        if style == "gtr_arp":
            r = 40 + (c["root"] - 40) % 12
            iv = T.QUALITY.get(c["quality"], T.QUALITY[""])
            notes = [r, r + 7, r + 12, r + 12 + iv[1], r + 19, r + 24]
            pick = PICKS[(C.spec["seed"] + (1 if b % 4 == 3 else 0)) % len(PICKS)]
            for i in range(steps // 2):
                _n(out, t0 + i * 2 * st16, st16 * 5, notes[pick[i % len(pick)]], 80 if i == 0 else 72 if i % 4 == 0 else 62 + (i * 5) % 7)
            continue
        if style == "strings_ost":
            for p in vo:
                _n(out, t0, C.bar - 20, p, 70 + int(20 * e))
            if not sub:
                r = 48 + (c["root"] - 48) % 12
                for i in range(steps // 2):
                    _n(out, t0 + i * 2 * st16, 2 * st16 - 20, r if i % 2 == 0 else r + 12, 78)
            continue
        for p in vo:
            _n(out, t0, C.bar - 20, p, 78)
    return out


def pad(C: Ctx, s: dict) -> list:
    out = []
    prev = None
    a, z = s["start_bar"] * C.bar, (s["start_bar"] + s["bars"]) * C.bar
    for c in C.chords:
        if c["end_tick"] <= a or c["start_tick"] >= z:
            continue
        t0 = max(a, c["start_tick"])
        vo = T.voice(c["root"], c["quality"], prev, 50, 74, 4)
        prev = vo
        end = min(c["end_tick"], (s["start_bar"] + s["bars"]) * C.bar)
        v = 64 + int(18 * s["energy"])
        for p in vo:
            _n(out, t0, end - t0 - 15, p, v)
        low = 40 + (c["root"] - 40) % 12
        if low < min(vo) - 2:
            _n(out, t0, end - t0 - 15, low, v - 4)
        if s["kind"] in ("chorus", "drop", "postchorus") and s["energy"] >= 0.8:
            _n(out, t0, end - t0 - 15, sorted(vo)[1] + 12, v - 10)
    return out


def arp(C: Ctx, s: dict, style: str) -> list:
    out = []
    if style in ("none", "twin"):
        return out
    e = s["energy"]
    calm = random.Random(f"{C.spec['seed']}:arp").random()
    if style == "pluck16" and (calm < 0.2 or e < 0.75 and calm > 0.7):
        return out
    st16 = C.s16
    rate = 2 if style in ("ostinato",) or e < 0.5 or style == "pluck16" and calm < 0.45 else 1
    for b, t0 in C.sec_bars(s):
        c = C.chord(t0)
        vo = sorted(T.voice(c["root"], c["quality"], None, 53, 72, 3))
        if style in ("trance", "pluck16"):
            seq = vo + [vo[0] + 12] + list(reversed(vo[1:]))
        elif style in ("hypno", "melodic_seq"):
            seq = [vo[0], vo[2], vo[1] + 12, vo[2], vo[0] + 12, vo[1]] if style == "melodic_seq" else [vo[0], vo[0] + 12, vo[2]]
        elif style == "up16":
            seq = vo + [vo[0] + 12]
        elif style == "ostinato":
            r = 48 + (c["root"] - 48) % 12
            seq = [r, r + 12, r + 7, r + 12]
        else:
            seq = vo
        k = 0
        for i in range(0, C.steps(), rate):
            v = 86 if i % 4 == 0 else 70
            if style == "trance" and i % 4 == 3:
                continue
            _n(out, t0 + i * st16, rate * st16 - 20, seq[k % len(seq)], int(v * (0.8 + 0.2 * e)))
            k += 1
    return out


RHYTHMS = {
    "pop": [[(0, 2), (2, 2), (4, 3), (8, 2), (10, 2), (12, 4)], [(0, 3), (3, 3), (6, 2), (10, 2), (12, 2), (14, 2)], [(2, 2), (4, 2), (6, 4), (12, 4)], [(0, 2), (3, 1), (4, 2), (6, 2), (8, 6)]],
    "hook": [[(0, 3), (3, 3), (6, 2), (10, 2), (12, 4)], [(0, 2), (2, 2), (4, 2), (6, 2), (8, 4), (14, 2)], [(0, 3), (3, 3), (6, 4), (12, 2), (14, 2)]],
    "anthem": [[(0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)], [(0, 4), (4, 2), (6, 2), (8, 8)], [(0, 2), (2, 2), (4, 4), (8, 2), (10, 2), (12, 4)]],
    "ballad": [[(0, 4), (4, 4), (8, 8)], [(0, 6), (6, 2), (8, 8)], [(2, 2), (4, 4), (8, 4), (12, 4)], [(0, 8), (8, 4), (12, 4)]],
    "theme": [[(0, 8), (8, 8)], [(0, 6), (6, 2), (8, 8)], [(0, 4), (4, 4), (8, 8)]],
    "trap": [[(0, 2), (3, 1), (6, 2), (8, 2), (11, 1), (14, 2)], [(0, 3), (6, 2), (8, 3), (12, 2)], [(2, 2), (4, 2), (8, 2), (10, 2), (12, 4)]],
    "oriental": [[(0, 3), (3, 1), (4, 2), (6, 2), (8, 6), (14, 2)], [(0, 2), (2, 1), (3, 1), (4, 4), (8, 8)], [(0, 6), (6, 2), (8, 2), (10, 2), (12, 4)]],
    "soul": [[(0, 3), (3, 3), (6, 4), (12, 4)], [(2, 2), (4, 4), (10, 2), (12, 4)], [(0, 6), (6, 2), (8, 6)]],
    "folk": [[(0, 2), (2, 2), (4, 4), (8, 2), (10, 2), (12, 4)], [(0, 4), (4, 2), (6, 2), (8, 8)], [(0, 3), (3, 1), (4, 4), (8, 4), (12, 4)]],
    "latin": [[(0, 3), (3, 3), (6, 2), (8, 2), (10, 2), (12, 4)], [(0, 2), (3, 2), (6, 2), (9, 2), (12, 4)]],
    "rock": [[(0, 4), (4, 2), (6, 2), (8, 4), (12, 4)], [(0, 2), (2, 2), (4, 4), (8, 8)]],
    "phonk": [[(0, 1), (3, 1), (6, 1), (8, 1), (10, 1), (13, 1)], [(0, 1), (2, 1), (4, 1), (6, 1), (10, 1), (12, 1), (14, 1)]],
    "hypno": [[(0, 2), (3, 2), (6, 2), (8, 2), (11, 2), (14, 2)], [(0, 1), (2, 1), (3, 2), (6, 2), (10, 2), (12, 2)]],
}


def fit_rhythm(rhythm, steps: int):
    if steps == 16:
        return rhythm
    if steps < 16:
        out = [(st, max(1, min(ln, steps - st))) for st, ln in rhythm if st < steps]
        return out or [(0, steps)]
    extra = steps - 16
    tail = [(st + 16, max(1, min(ln, extra - st))) for st, ln in rhythm if st < extra]
    return list(rhythm) + tail


def _melody_bar(C: Ctx, t0: int, rhythm, prev: int, center: int, lo: int, hi: int, contour: int, cadence: bool, energy: float):
    rhythm = fit_rhythm(rhythm, C.steps())
    notes = []
    st16 = C.s16
    scale = C.scale
    for idx, (st, ln) in enumerate(rhythm):
        at = t0 + st * st16
        c = C.chord(at)
        tones = T.chord_pcs(c["root"], c["quality"])
        strong = st % 4 == 0
        if cadence and idx == len(rhythm) - 1:
            tgt_pcs = [c["root"] % 12, tones[1] if len(tones) > 1 else c["root"]]
            p = T.nearest(prev, tgt_pcs, lo, hi)
        elif strong:
            target = prev + contour * C.rng.choice([1, 2, 3, 4]) * (1 if C.rng.random() < 0.7 else -1)
            target = target * 0.7 + center * 0.3
            p = T.nearest(target, tones, lo, hi)
        else:
            step = C.rng.choice([-2, -1, -1, 1, 1, 2]) + (1 if contour > 0 else -1 if contour < 0 else 0)
            p = T.nearest(prev + step, scale, lo, hi)
            if p == prev and C.rng.random() < 0.6:
                p = T.nearest(prev + (2 if contour >= 0 else -2), scale, lo, hi)
        if abs(p - prev) > 9:
            p = T.nearest(prev + (7 if p > prev else -7), tones if strong else scale, lo, hi)
        v = 96 if strong else 82
        notes.append([at, ln * st16 - 18, p, int(v * (0.82 + 0.18 * energy))])
        prev = p
    return notes, prev


def _score(notes, lo, hi) -> float:
    if not notes:
        return -1e9
    ps = [n[2] for n in notes]
    leaps = sum(1 for a, b in zip(ps, ps[1:]) if abs(a - b) > 7)
    same = sum(1 for a, b in zip(ps, ps[1:]) if a == b)
    rng_ = max(ps) - min(ps)
    uniq = len(set(ps))
    sc = uniq * 1.5 - leaps * 3 - max(0, same - len(ps) * 0.25) * 2
    sc -= abs(rng_ - 10) * 0.6
    sc -= sum(1 for p in ps if p < lo or p > hi) * 5
    return sc


CELLS = {
    "sparse": [[(0, 4)], [(0, 2), (2, 2)], [(0, 3)], [(2, 2)], [(0, 4)], [(0, 2)]],
    "mid": [[(0, 2), (2, 2)], [(0, 3), (3, 1)], [(0, 1), (1, 1), (2, 2)], [(2, 2)], [(0, 2), (3, 1)], [(1, 1), (2, 2)], [(0, 4)], [(0, 2), (2, 1), (3, 1)]],
    "busy": [[(0, 1), (1, 1), (2, 1), (3, 1)], [(0, 2), (2, 1), (3, 1)], [(0, 1), (1, 1), (2, 2)], [(1, 1), (2, 1), (3, 1)], [(0, 2), (2, 2)], [(0, 1), (2, 1), (3, 1)]],
}
STRUCTS = [("A", "A2", "A", "B"), ("A", "B", "A", "B2"), ("A", "A2", "B", "C"), ("A", "B", "A", "C"), ("A", "A", "B", "B2")]
STRUCT_W = [0.3, 0.2, 0.2, 0.2, 0.1]
SHAPE_D = [-3, -2, -1, 0, 1, 2, 3]
SHAPE_W = [0.04, 0.1, 0.25, 0.22, 0.25, 0.1, 0.04]


def _gen_rhythm(C: Ctx, steps: int, density: str) -> list:
    beats = max(1, steps // 4)
    out = []
    for b in range(beats):
        cells = CELLS[density]
        cell = C.rng.choice(cells)
        if b == 0 and cell and cell[0][0] > 1 and C.rng.random() < 0.6:
            cell = [(0, 2), (2, 2)]
        out += [(b * 4 + st, ln) for st, ln in cell]
    if len(out) > 2 and C.rng.random() < 0.35:
        out = [x for x in out if x[0] < steps - 4] or out
    fixed = []
    for i, (st, ln) in enumerate(out):
        nxt = out[i + 1][0] if i + 1 < len(out) else steps
        fixed.append((st, max(1, min(4 if density != "sparse" else 8, max(ln, nxt - st if nxt - st <= 3 else ln)))))
    return fixed or [(0, 4)]


def _shape(C: Ctx, n: int, contour: int) -> list:
    out, cum = [0], 0
    if PM.model():
        prev = "s"
        for _ in range(1, n):
            d = PM.next_step(C.rng, prev, cum, contour, C.mel)
            if not -4 <= cum + d <= 5:
                d = -d if -4 <= cum - d <= 5 else 0
            cum, prev = cum + d, d
            out.append(cum)
        return out
    for _ in range(1, n):
        w = list(SHAPE_W)
        if contour > 0:
            w = [x * (1.35 if d > 0 else 0.8 if d < 0 else 1) for x, d in zip(w, SHAPE_D)]
        elif contour < 0:
            w = [x * (1.35 if d < 0 else 0.8 if d > 0 else 1) for x, d in zip(w, SHAPE_D)]
        d = C.rng.choices(SHAPE_D, weights=w)[0]
        if not -4 <= cum + d <= 5:
            d = -d
        cum += d
        out.append(cum)
    return out


def _vary(C: Ctx, shape: list) -> list:
    out = list(shape)
    k = max(1, len(out) // 3)
    for i in range(len(out) - k, len(out)):
        out[i] = max(-4, min(5, out[i] + C.rng.choice([-2, -1, 1, 2])))
    return out


def _scale_line(C: Ctx, lo: int, hi: int) -> list:
    return [n for n in range(max(0, lo - 12), min(127, hi + 12) + 1) if n % 12 in C.scale]


def _realize(C: Ctx, t0: int, rhythm, shape, anchor: int, lo: int, hi: int, energy: float, cadence: str | None, pull: float = 1.0) -> list:
    line = _scale_line(C, lo, hi)
    i0 = min(range(len(line)), key=lambda i: abs(line[i] - anchor))
    if shape:
        top, bot = max(shape), min(shape)
        while i0 + top < len(line) and line[i0 + top] > hi and i0 + bot - 1 >= 0 and line[i0 + bot - 1] >= lo:
            i0 -= 1
        while i0 + bot >= 0 and line[max(0, i0 + bot)] < lo and i0 + top + 1 < len(line) and line[i0 + top + 1] <= hi:
            i0 += 1
    notes = []
    for k, ((st, ln), d) in enumerate(zip(rhythm, shape)):
        at = t0 + st * C.s16
        c = C.chord(at)
        tones = T.chord_pcs(c["root"], c["quality"])
        p = line[max(0, min(len(line) - 1, i0 + d))]
        strong = st % 4 == 0
        last = k == len(rhythm) - 1
        if last and cadence == "full":
            p = T.nearest(p, [C.tonic, (C.tonic + (3 if C.mode == "minor" else 4)) % 12], lo, hi)
        elif last and cadence == "half":
            p = T.nearest(p, [(C.tonic + 7) % 12, (C.tonic + 2) % 12], lo, hi)
        elif st % 8 == 0 and p % 12 not in tones and (pull >= 1.0 or ln >= 4 or C.rng.random() < pull):
            prev = notes[-1][2] if notes else None
            dirn = 0 if prev is None or k == 0 else (1 if d > shape[k - 1] else -1 if d < shape[k - 1] else 0)
            cands = [q for q in range(p - 2, p + 3) if q % 12 in tones and lo <= q <= hi]
            if dirn and prev is not None:
                keep = [q for q in cands if (q - prev) * dirn > 0]
                cands = keep or cands
            if cands:
                p = min(cands, key=lambda q: abs(q - p))
        if p % 12 not in tones:
            alien = [q for q in (p - 1, p + 1) if q % 12 in tones and q % 12 not in C.scale and lo <= q <= hi]
            if alien:
                p = alien[0]
            elif ln >= 3 and (p - 1) % 12 in tones:
                p = p - 1 if (p - 1) % 12 in C.scale and p - 1 >= lo else p
        while p > hi and p - 12 >= lo:
            p -= 12
        while p < lo and p + 12 <= hi:
            p += 12
        p = max(lo, min(hi, p))
        v = 96 if strong else 84
        du = ln * C.s16 - 18
        if last and cadence:
            du = max(du, 4 * C.s16 - 18)
        notes.append([at, du, p, int(v * (0.82 + 0.18 * energy))])
    return notes


def melody_learned(C: Ctx, s: dict, style: str, lo: int, hi: int, memory: dict, register: int = 0) -> list:
    key, e = s["kind"], s["energy"]
    center = (lo + hi) // 2 + register + (-3 if key in ("verse", "intro", "breakdown", "bridge") and e < 0.7 else 1 if key in ("chorus", "postchorus", "drop") else 0)
    plan = memory.get(("learned", key))
    if plan is None:
        dens = "sparse" if key in ("intro", "breakdown", "outro") or e < 0.45 else "busy" if key in ("chorus", "drop", "postchorus") and e > 0.8 and C.complexity > 0.5 and style != "ballad" else "mid"
        plan = PM.phrase_plan(random.Random(C.rng.getrandbits(31) ^ sum(ord(ch) * (i + 1) for i, ch in enumerate(key)) * 7919), dens, C.mel)
        memory[("learned", key)] = plan
    anchor = T.nearest(center, [C.tonic, (C.tonic + 7) % 12, (C.tonic + (3 if C.mode == "minor" else 4)) % 12], lo, hi)
    pull = PM.chord_tone_pull()
    out, bars = [], s["bars"]
    for b, t0 in C.sec_bars(s):
        i, pos = (b // 4) % 2, b % 4
        rh = fit_rhythm(plan["bars"][i][pos], C.steps())
        shape = plan["shape"][i][pos]
        end = b == bars - 1
        cad = "full" if end else "half" if pos == 3 and i == 0 else None
        if end:
            rh = [x for x in rh if x[0] < C.steps() * 3 // 4] or rh[:1]
        out.extend(_realize(C, t0, rh, (shape + [shape[-1]] * len(rh))[: len(rh)], anchor, lo, hi, e, cad, pull))
    return out


def melody(C: Ctx, s: dict, style: str, lo: int, hi: int, memory: dict, register: int = 0) -> list:
    if style == "oriental":
        return melody_classic(C, s, style, lo, hi, memory, register)
    from . import tunes as TU

    if TU.use(C, style, C.spec["seed"]):
        return TU.melody(C, s, style, lo, hi, memory)
    if "way" not in memory:
        memory["way"] = bool(PM.model()) and random.Random(C.spec["seed"] ^ 0x4C6F).random() < PM.MELODY.get(style, 0.0)
    if memory["way"]:
        return melody_learned(C, s, style, lo, hi, memory, register)
    key = s["kind"]
    e = s["energy"]
    steps = C.steps()
    center = (lo + hi) // 2 + register
    if key in ("verse", "intro", "breakdown", "bridge") and e < 0.7:
        center -= 4
    if key in ("chorus", "postchorus", "drop"):
        center += 1
    plan = memory.get(key)
    if plan is None:
        main_rng = C.rng
        C.rng = random.Random(main_rng.getrandbits(31) ^ (sum(ord(ch) * (i + 1) for i, ch in enumerate(key)) * 7919))
        for _ in range(12):
            main_rng.random()
        bank = RHYTHMS.get(style) or RHYTHMS["pop"]
        if key == "postchorus" and style not in ("ballad", "theme"):
            bank = RHYTHMS["hook"]
        dens = "busy" if (e > 0.75 and C.complexity > 0.55) else "sparse" if (e < 0.5 or key in ("intro", "breakdown")) else "mid"
        if key == "verse" and dens == "busy":
            dens = "mid"
        if style in ("ballad", "theme"):
            dens = "mid" if key in ("chorus", "drop") and (style == "theme" or e >= 0.8) else "sparse"

        def rh():
            return fit_rhythm(C.rng.choice(bank), steps) if C.rng.random() < (0.85 if style == "ballad" else 0.6 if style == "theme" else 0.45) else _gen_rhythm(C, steps, dens)

        ra, rb = rh(), rh()
        tries = 0
        while rb == ra and tries < 4:
            rb, tries = rh(), tries + 1
        rc = [x for x in rb if x[0] < steps // 2] or rb[:1]
        struct = C.rng.choices(STRUCTS, weights=STRUCT_W)[0]
        ca = C.rng.choice([1, -1, 1])
        sa = _shape(C, len(ra), ca)
        sb = _shape(C, len(rb), -ca)
        plan = {"ra": ra, "rb": rb, "rc": rc, "struct": struct, "sa": sa, "sa2": _vary(C, sa), "sb": sb, "sb2": _vary(C, sb),
                "sc": [min(x, 1) for x in _shape(C, len(rc), -1)], "lift": C.rng.choice([2, 3, 4])}
        memory[key] = plan
        C.rng = main_rng
    out = []
    bars = s["bars"]
    anchor = T.nearest(center, [C.tonic, (C.tonic + 7) % 12, (C.tonic + (3 if C.mode == "minor" else 4)) % 12], lo, hi)
    for b, t0 in C.sec_bars(s):
        pos = b % 4
        letter = plan["struct"][pos]
        end_full = b == bars - 1
        end_half = pos == 3 and not end_full and (b // 4) % 2 == 0
        if (pos == 3 and end_full) or (letter == "C"):
            rhythm, shape = plan["rc"], plan["sc"]
        elif letter in ("A", "A2"):
            rhythm, shape = plan["ra"], plan["sa2" if letter == "A2" else "sa"]
        else:
            rhythm, shape = plan["rb"], plan["sb2" if letter == "B2" else "sb"]
        c = C.chord(t0)
        tones = T.chord_pcs(c["root"], c["quality"])
        base = anchor + (plan["lift"] if letter in ("B", "B2") else 0)
        bar_anchor = T.nearest(base, tones, lo, hi) if abs(T.nearest(base, tones, lo, hi) - base) <= 2 else base
        cad = "full" if end_full else "half" if end_half else None
        out.extend(_realize(C, t0, rhythm, shape[: len(rhythm)] + [shape[-1]] * max(0, len(rhythm) - len(shape)), bar_anchor, lo, hi, e, cad))
    return out


def melody_classic(C: Ctx, s: dict, style: str, lo: int, hi: int, memory: dict, register: int = 0) -> list:
    rh_bank = RHYTHMS.get(style) or RHYTHMS["pop"]
    key = s["kind"]
    e = s["energy"]
    center = (lo + hi) // 2 + register
    if key in ("verse", "intro", "breakdown", "bridge") and e < 0.7:
        center -= 4
    if key == "verse":
        rh_bank = [[x for x in r if x[1] >= 2] or r for r in rh_bank]
    if key == "postchorus":
        rh_bank = RHYTHMS["hook"] if style not in ("ballad", "theme") else rh_bank
        center += 2
    best = None
    cached = memory.get(key)
    for attempt in range(3 if cached is None else 1):
        out = []
        if cached is None:
            ra = C.rng.choice(rh_bank)
            rb = C.rng.choice(rh_bank)
            if e < 0.5 and style not in ("ballad", "theme"):
                ra = [x for x in ra if x[0] % 4 == 0] or ra[:2]
                rb = ra
            contours = [1, -1, 1, -1] if C.rng.random() < 0.5 else [1, 1, -1, -1]
            phrase = None
        else:
            ra, rb, contours, phrase = cached["ra"], cached["rb"], cached["contours"], cached.get("phrase")
        prev = center
        bars = s["bars"]
        first_phrase = []
        for b, t0 in C.sec_bars(s):
            pos = b % 4
            if phrase and (b >= 4 or cached is not None) and pos < len(phrase) and not (b >= 8 and pos == 3):
                rel = phrase[pos]
                for (dt, du, p, v) in rel:
                    at = t0 + dt
                    ch = C.chord(at)
                    tones = T.chord_pcs(ch["root"], ch["quality"])
                    strong = (dt // C.s16) % 4 == 0
                    q = T.nearest(p + register, tones if strong else C.scale, lo, hi)
                    out.append([at, du, q, v])
                    prev = q
                continue
            rhythm = rb if pos == 3 else ra
            if pos == 1 and C.complexity > 0.45 and C.rng.random() < 0.5:
                rhythm = ra[:-1] + [(ra[-1][0], max(1, ra[-1][1] - 2))]
            notes, prev = _melody_bar(C, t0, rhythm, prev, center, lo, hi, contours[pos], pos == 3 or b == bars - 1, e)
            if pos == 1 and prev % 12 == C.tonic:
                notes[-1][2] = T.nearest(prev + 2, [p for p in C.scale if p != C.tonic], lo, hi)
                prev = notes[-1][2]
            out.extend(notes)
            if b < 4:
                first_phrase.append([[n[0] - t0, n[1], n[2], n[3]] for n in notes])
        sc = _score(out, lo, hi)
        if best is None or sc > best[0]:
            best = (sc, out, {"ra": ra, "rb": rb, "contours": contours, "phrase": phrase or first_phrase})
    if cached is None:
        memory[key] = best[2]
    return best[1]


def counter(C: Ctx, s: dict, style: str, lead_notes: list) -> list:
    out = []
    if style == "none":
        return out
    if style in ("pad_top", "strings_line", "brass"):
        prev = None
        for b, t0 in C.sec_bars(s):
            c = C.chord(t0)
            if b % 2 and style != "brass":
                continue
            vo = T.voice(c["root"], c["quality"], prev, 55, 74 if style != "brass" else 67, 3)
            prev = vo
            ln = (2 if style != "brass" else 1) * C.bar
            ln = min(ln, (s["start_bar"] + s["bars"]) * C.bar - t0)
            if style == "pad_top":
                _n(out, t0, ln - 20, vo[-1], 70)
            elif style == "strings_line":
                top = vo[-1]
                _n(out, t0, ln // 2 - 20, top, 72)
                nxt = T.nearest(top - 2, C.scale, 50, 76)
                _n(out, t0 + ln // 2, ln // 2 - 20, nxt, 68)
            else:
                for p in vo[:2]:
                    _n(out, t0, ln - 40, p, 80)
        return out
    if style == "gtr_lead":
        for n in lead_notes:
            if C.rng.random() < 0.5:
                _n(out, n[0], n[1], n[2] - 12, max(40, n[3] - 20))
        return out
    return out


FX_KIND = {"Удар (імпакт)": "impact", "Вітер": "swell", "Космос": "swell", "Падіння (даунліфтер)": "down"}


def fx_kind(inst: dict | None) -> str:
    return FX_KIND.get(str((inst or {}).get("preset") or ""), "riser")


def fx(C: Ctx, s: dict, nxt: dict | None, prev: dict | None = None, kind: str = "riser") -> list:
    out = []
    start = s["start_bar"] * C.bar
    end = (s["start_bar"] + s["bars"]) * C.bar
    lift = s["kind"] in ("chorus", "drop") and (prev is None or prev["kind"] in ("build", "prechorus", "breakdown", "bridge", "intro") or s["energy"] - prev["energy"] >= 0.1)
    if kind in ("impact", "down"):
        if lift and prev is not None:
            low = 40 + (C.tonic - 40) % 12
            _n(out, start, 2 * C.bar if kind == "impact" else C.bar, low if kind == "impact" else low + 24, 104 if s["energy"] >= 0.7 else 92)
        return out
    if nxt is None:
        return out
    if kind == "swell" and s["kind"] in ("verse", "bridge") and nxt["kind"] == "chorus" and s["bars"] >= 4:
        _n(out, end - 2 * C.bar, 2 * C.bar - 10, 60, 72)
        return out
    if s["kind"] in ("build", "prechorus", "intro") and nxt["kind"] in ("drop", "chorus", "verse") and s["bars"] >= 2:
        if kind == "swell":
            ln = min(2, s["bars"]) * C.bar
            _n(out, end - ln, ln - 10, 60, 78)
        else:
            ln = min(4, s["bars"]) * C.bar if s["kind"] != "intro" else 2 * C.bar
            _n(out, end - ln, ln - 10, 60, 96)
    return out


def choke(notes: list, ppq: int) -> list:
    hats = sorted(n[0] for n in notes if n[2] in (42, 44, 46))
    out = []
    for st, du, p, v in notes:
        if p == 46:
            i = bisect.bisect_right(hats, st)
            nxt = hats[i] if i < len(hats) else None
            du = max(ppq // 4, min(2 * ppq, (nxt - st) if nxt is not None else 2 * ppq))
        out.append([st, du, p, v])
    return out


POCKET = {"rnb": 14, "lofi": 18, "afro": 8, "latin": 4}
LAID = ("chords", "pad", "counter", "arp")
ACCENT = ("chords", "arp", "bass")


def humanize(C: Ctx, notes: list, role: str) -> list:
    h = C.human
    if h <= 0 and C.swing <= 0:
        return notes
    rnd = random.Random(C.spec["seed"] * 7919 + sum(map(ord, role)))
    st16 = C.s16
    out = []
    live = role == "drums" and getattr(C, "human_drums", False)
    laid = int(round(POCKET.get(str(C.p.get("arch") or ""), 0) * C.ppq / 960 * (0.5 + 0.5 * h))) if role in LAID else 0
    kicks = (getattr(C, "kick_times", None) or sorted(k for v in C.kicks.values() for k in v)) if role == "bass" else []
    top = {}
    if role == "chords" and h > 0:
        groups = {}
        for st, du, p, v in notes:
            groups.setdefault(st, []).append(p)
        for st, ps in groups.items():
            if len(ps) >= 3:
                top[st] = (max(ps), min(ps))
    ref = (getattr(C, "refs", None) or {}).get(role)
    felt = HA.feel(C, notes, role, ref) if h > 0 and role in ("chords", "pad", "arp", "counter") else {}
    for i, (st, du, p, v) in enumerate(notes):
        if st in top and not felt:
            v += int(round((5 if p == top[st][0] else 0 if p == top[st][1] else -3) * h))
        pos = (st // st16) % 2 if st % st16 == 0 else 0
        sw = int(C.swing * st16) if pos == 1 and not live else 0
        jitter = 0 if role in ("fx",) or live else int(rnd.uniform(-1, 1) * h * (6 if role == "drums" else 10))
        vel = v + int(rnd.uniform(-1, 1) * h * (8 if role != "drums" else 10) * (0.3 if live else 1.0))
        if role in ACCENT and h > 0:
            vel += int(round((4 if st % C.ppq == 0 else -3 if st % (2 * st16) else 0) * h))
        if felt:
            jitter = felt[i][0]
            vel += felt[i][1]
        ns = max(0, st + sw + jitter + laid)
        if kicks:
            i = bisect.bisect_left(kicks, st - st16 // 2)
            if i < len(kicks) and abs(kicks[i] - st) <= st16 // 2:
                ns = kicks[i]
        out.append([ns, max(10, du - (ns - st if ns > st else 0)), p, max(1, min(127, vel))])
    return out
