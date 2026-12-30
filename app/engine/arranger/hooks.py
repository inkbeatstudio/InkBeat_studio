from __future__ import annotations

import random

from . import originality as OR
from . import tunemodel as TM

UNIT, TOP = 32, 128
RHYTHMS = {
    "pop": ["x--x--x-x---x---x-------........", "..x-x-x-x--x--------............", "x---x-x-x--x--------..x-x-x-....", "x--x--x---x-x-----------....x-x-", "x-x-x---x-x-x---x-----------....", "....x-x-x--x-x--x-------........",
            "x------x--x-----x------x--x-----", "x--x----x--x----x-----------....", "x-----x-x-----x-x-----------....", "..x-x---x-x-x---..x-x---x-------", "x---x---x-x---x---------........", "x--x--x---------x--x--x-x-------"],
    "edm": ["x--x--x--x--x-x-x--x--x--x--x---", "x--x--x---x--x--x-------....x-x-", "x-----x-----x---x-----x-----x---", "x--x--x-x--x--x-x--x--x---------", "x---x--x--x--x--x---x--x--x-----", "..x--x..x--x--x-..x--x..x-------",
            "x-x---x-x---x---x-------........", "x-------x--x--x-x-------x-------", "x--x--x---------x--x--x--x--x---", "x-----x--x--x---x-----------...."],
    "rnb": ["..x-x--x--------....x-x--x------", "x--x-x--x-------....x--x-x--....", "x-----x-x--x--------......x-x---", "....x--x--x-x---x-------........", "x--x--x---------..x--x--x-------", "x-x--x----x-----x-x--x----------",
            "......x-x--x----x-----x---------", "x-------x--x-x--x-----------....", "x--x----..x-x---x--x------------", "..x--x--x-------..x--x--x--x----"],
    "ballad": ["x-------x---x---x-----------....", "x---x---x-------x---x---x-------", "....x---x---x---x-----------....", "x-----x-x-------x-----x-x-------", "x---x-x-x---------------x---x---", "x-------x-------x---x---x-------",
               "x-----x-x---x---x---------------", "x---x---x---x---x---------------", "..x-x---x-------..x-x---x-------"],
    "rock": ["x---x-x-x---x---x-------x---x---", "x-x-x---x-x-x---x-----------....", "x--x--x---x-x---x--x--x---------", "x-----x-x---x---x-----x-x-------", "x---x---x-x-x---x-----------....", "x--x--x-x-------x--x--x-x---x---",
             "....x-x-x---x---x---x---x-------"],
    "latin": ["x--x--x-x--x--x-x--x--x---------", "..x--x--x--x--x-x-------........", "x--x----x--x----x--x----x-------", "x-x--x--x-------x-x--x--x-------", "x--x--x---x-x---x--x--x---------", "..x-x--x--x-----..x-x--x--------",
              "x-----x--x--x---x-----x---------"],
    "rap": ["x-----x---x-----x-----x---x-----", "x--x--x-----x---x--x--x---------", "x---x---x--x----x---x---x-------", "....x-x-x-------....x-x-x--x----", "x-------x-------x-------x--x----", "x--x--x--x--x---x-----------....",
            "x-x-x-------x---x-x-x-----------", "x-----x-x-------x-----x-x---x---", "x--x----x--x----x--x----x-------", "x---x-----x-x---x---x-----------"],
}
FEEL = {"pop": "pop", "house": "edm", "techno": "edm", "trance": "edm", "dnb": "rnb", "dubstep": "rap", "rnb": "rnb", "lofi": "rnb", "ballad": "ballad", "cine": "ballad", "folk": "ballad", "rock": "rock", "latin": "latin", "afro": "latin", "trap": "rap"}
SECOND = {"pop": "edm", "edm": "pop", "rnb": "pop", "ballad": "pop", "rock": "pop", "latin": "pop", "rap": "rnb"}
CLOSE = ["x---x---x-----------------------", "x--x--x---------x---------------", "x-x-x---x-----------------------", "x-----x-x---x---x---------------", "..x-x-x-x---x---x---------------", "x---x-x-x---------------........"]
FORMS = {"chorus": (("A", "a", "A", "C"), ("A", "a", "B", "C"), ("A", "B", "A", "C")), "drop": (("A", "a", "A", "C"), ("A", "A", "a", "C")), "verse": (("A", "a", "B", "C"), ("A", "B", "a", "C")),
         "prechorus": (("A", "a", "A", "B"),), "bridge": (("A", "a", "B", "C"),), "reply": (("A", "a", "A", "C"),), "riff": (("A", "a", "A", "a"), ("A", "a", "A", "C"))}
SHAPES = {"arch": (0.0, 0.7, 1.0, 0.5, 0.0), "fall": (1.0, 0.8, 0.5, 0.2, 0.0), "rise": (0.0, 0.2, 0.5, 0.8, 1.0), "dip": (0.7, 0.2, 0.0, 0.4, 0.9), "crest": (0.3, 1.0, 0.7, 0.4, 0.1), "wave": (0.2, 0.9, 0.3, 0.8, 0.2)}
WANT = {"chorus": (14, 27), "drop": (14, 28), "verse": (12, 25), "prechorus": (12, 26), "bridge": (9, 20), "reply": (10, 22), "riff": (14, 30)}
TRIES = 110
DENS = (1.4, 1.8, 2.3, 2.8, 3.4, 4.2, 5.0, 5.6)
OFF = (0.04, 0.16, 0.33, 0.5, 0.7)
WIDE = (4.0, 6.5, 9.5, 13.0, 16.0)
LEAP = (0.05, 0.18, 0.32, 0.5)


def on(C) -> bool:
    return C.steps() == 16 and not C.spec.get("virtual_meter") and not (C.spec.get("midi") or {}).get("aims") and C.p.get("lead") != "oriental"


def _parse(s: str) -> list:
    out = []
    for i, c in enumerate(s):
        if c == "x":
            out.append([i, 1])
        elif c == "-" and out:
            out[-1][1] += 1
    return out


def _shape(name: str, x: float) -> float:
    v = SHAPES[name]
    k = min(3, int(x * 4))
    return v[k] + (v[k + 1] - v[k]) * (x * 4 - k)


class Pen:
    def __init__(self, chords, scale, lo, hi, center, rng):
        self.ch, self.rng = chords, rng
        self.S = [p for p in range(max(0, lo), min(47, hi) + 1) if p % 12 in scale]
        self.center = center
        self.mid = min(range(len(self.S)), key=lambda i: abs(self.S[i] - center))

    def tone(self, at: int, p: int) -> bool:
        r, q = self.ch[min(len(self.ch) - 1, at // 8)]
        return bool(TM.CHROMA[q][(p - r) % 12])

    def avoid(self, at: int, p: int) -> bool:
        r, q = self.ch[min(len(self.ch) - 1, at // 8)]
        return not TM.CHROMA[q][(p - r) % 12] and bool(TM.CHROMA[q][(p - r - 1) % 12])

    def heavy(self, a: int, d: int) -> bool:
        return d >= 5 or a % 16 == 0 or d >= 3 and a % 8 == 0

    def line(self, rhythm: list, t0: int, start: int, shape: str, amp: int) -> list:
        out, prev, back = [], None, 0
        n = len(rhythm)
        base = start - _shape(shape, 0.0) * amp
        for k, (a, d) in enumerate(rhythm):
            want = base + _shape(shape, k / max(1, n - 1)) * amp
            ws, cs = [], []
            for j in range(len(self.S)) if prev is None else range(max(0, prev - 5), min(len(self.S), prev + 6)):
                step = 0 if prev is None else j - prev
                w = 0.55 ** abs(j - want)
                if prev is not None:
                    w *= {0: 0.3, 1: 1.6, 2: 0.42, 3: 0.24, 4: 0.24, 5: 0.1}[abs(step)]
                    if abs(back) >= 3:
                        w *= 1.6 if step * back < 0 and abs(step) <= 2 else 0.25
                p = self.S[j]
                if self.tone(t0 + a, p):
                    w *= 2.6 if self.heavy(a, d) else 1.1
                elif self.heavy(a, d):
                    w *= 0.03 if self.avoid(t0 + a, p) else 0.4 if d < 6 else 0.16
                ws.append(w)
                cs.append(j)
            j = self.rng.choices(cs, weights=ws)[0]
            back = 0 if prev is None else j - prev
            prev = j
            out.append([t0 + a, d, j])
        return out

    def move(self, src: list, t0: int, shift: int) -> list | None:
        first = src[0][0] // UNIT * UNIT
        out = []
        for a, d, j in src:
            j2 = j + shift
            if not 0 <= j2 < len(self.S):
                return None
            at = a - first + t0
            if self.heavy(at % UNIT, d) and not self.tone(at, self.S[j2]):
                near = [x for x in (j2 - 1, j2 + 1) if 0 <= x < len(self.S) and self.tone(at, self.S[x])]
                if near:
                    j2 = near[0] if len(near) == 1 else self.rng.choice(near)
            out.append([at, d, j2])
        return out

    def like(self, src: list, t0: int, change: bool) -> list:
        best, low = None, 1e9
        for sh in (0, -1, 1, -2, 2, -3):
            got = self.move(src, t0, sh)
            if not got:
                continue
            cost = 0.35 * abs(sh) + sum((d if d < 8 else 8) * (0 if self.tone(a, self.S[j]) else 0.35 if not self.heavy(a % UNIT, d) else 1.0) for a, d, j in got) / 6
            cost += sum((y[2] - x[2] > 0) != (q[2] - p[2] > 0) for x, y, p, q in zip(got, got[1:], src, src[1:])) * 0.3 + self.rng.random() * 0.5
            if cost < low:
                best, low = got, cost
        if best is None:
            best = [[a - src[0][0] // UNIT * UNIT + t0, d, j] for a, d, j in src]
        if change and len(best) >= 3:
            a, d, j = best[-1]
            ts = [x for x in range(max(0, j - 3), min(len(self.S), j + 4)) if x != j and self.tone(a, self.S[x])]
            if ts:
                best[-1][2] = min(ts, key=lambda x: (abs(x - best[-2][2]) + self.rng.random() * 2))
        return best

    def close(self, src: list, t0: int, rhythm: list) -> list:
        cut = self.rng.choice((8, 16, 16)) if src else 0
        first = src[0][0] // UNIT * UNIT if src else 0
        head = [n for n in src if n[0] - first < cut]
        got = self.like(head, t0, False) if len(head) >= 2 else []
        tail = [r for r in rhythm if r[0] >= (cut if got else 0)] or [[16, 12]]
        if got:
            a, d, j = got[-1]
            got[-1][1] = min(d, max(1, t0 + tail[0][0] - a))
        a, d = tail[-1]
        end = t0 + a
        ref = got[-1][2] if got else self.mid
        home = [j for j in range(len(self.S)) if self.tone(end, self.S[j]) and abs(j - ref) <= 5] or [ref]
        goal = min(home, key=lambda j: ({0: 0.0, 7: 1.0, 3: 0.8, 4: 0.8}.get(self.S[j] % 12, 1.8)) + 0.35 * abs(j - ref + 1) + self.rng.random() * 0.8)
        m = len(tail)
        prev = ref
        for k, (x, q) in enumerate(tail):
            left = m - 1 - k
            if left == 0:
                j = goal
            else:
                j = round(prev + (goal - prev) / (left + 1) + self.rng.choice((-1, 0, 1)))
                j = max(0, min(len(self.S) - 1, max(prev - 3, min(prev + 3, j))))
                if self.heavy(x, q) and not self.tone(t0 + x, self.S[j]):
                    j = min((i for i in range(len(self.S)) if self.tone(t0 + x, self.S[i])), key=lambda i: abs(i - j), default=j)
            got.append([t0 + x, q, j])
            prev = j
        return got


def _twist(s: str, rng: random.Random) -> str:
    at = [i for i, c in enumerate(s) if c == "x"]
    way = rng.random()
    if way < 0.3 and len(at) >= 6:
        i = rng.choice(at[1:])
        return s[:i] + ("-" if s[i - 1] != "." else ".") + s[i + 1:]
    if way < 0.65 and len(at) <= 10:
        free = [i for i in range(2, 30) if s[i] == "-" and s[i - 1] == "-" and s[i + 1] == "-" and i % 2 == 0]
        if free:
            i = rng.choice(free)
            return s[:i] + "x" + s[i + 1:]
    return s


def _near(rows: list, manner: list) -> list:
    def cost(s):
        at = [i for i, c in enumerate(s) if c == "x"]
        return abs(len(at) / 2 - DENS[min(7, manner[0])]) + 1.5 * abs(sum(i % 4 != 0 for i in at) / len(at) - OFF[min(4, manner[1])])

    return sorted(dict.fromkeys(rows), key=lambda s: (cost(s), s))[:4]


def grade(o: list, pen: Pen, form: tuple, kind: str, manner: list | None = None) -> float:
    ps = [pen.S[j] for _, _, j in o]
    n = len(ps)
    lo, hi = WANT.get(kind, (12, 26))
    if manner:
        mid = 8 * DENS[min(7, manner[0])]
        lo, hi = mid - 4, mid + 4
    s = -0.25 * max(0, lo - n) - 0.2 * max(0, n - hi)
    d = [b - a for a, b in zip(ps, ps[1:])]
    run = best = 1
    for x in d:
        run = run + 1 if x == 0 else 1
        best = max(best, run)
    s -= 0.9 * max(0, best - 2)
    s -= 2.5 * max(0.0, sum(x == 0 for x in d) / max(1, len(d)) - 0.16)
    s -= 0.8 * sum(abs(x) > 9 for x in d) + 0.5 * sum(abs(x) > 4 and abs(y) > 4 and x * y > 0 for x, y in zip(d, d[1:]))
    mass = sum(min(8, q) for _, q, _ in o)
    s -= 4.0 * max(0.0, sum(min(8, q) for (a, q, j) in o if not pen.tone(a, pen.S[j])) / mass - 0.24)
    s -= 1.0 * sum(q >= 3 and pen.avoid(a, pen.S[j]) for a, q, j in o)
    s -= 3.0 * max(0.0, (0.56 if not manner else 0.95 - 1.2 * LEAP[min(3, manner[4])]) - sum(0 < abs(x) <= 2 for x in d) / max(1, len(d)))
    span = max(ps) - min(ps)
    s -= 0.35 * abs(span - WIDE[min(4, manner[3])]) if manner else 0.25 * max(0, 7 - span) + 0.2 * max(0, span - 15)
    first = [p for (a, _, _), p in zip(o, ps) if a < UNIT]
    s -= 0.7 * max(0, 3 - len(set(first))) + 0.3 * max(0, len(set(first)) - 6)
    s += 0.5 * min(1, sum(4 <= abs(x) <= 9 for x in d[: max(1, len(first) - 1)]))
    s -= 0.3 * max(0.0, abs(sum(ps) / n - pen.center) - 1.0)
    top = max(ps)
    where = [a for (a, _, _), p in zip(o, ps) if p == top]
    s -= 0.25 * max(0, len(where) - 3)
    s += 0.35 * (kind in ("chorus", "drop", "verse") and 32 <= where[0] < 112 or form.count("A") >= 2 and len(where) <= 3)
    for q in range(12):
        s -= 3.0 * max(0.0, sum(min(8, x[1]) for x, p in zip(o, ps) if p % 12 == q) / mass - 0.36)
    s += 0.4 * (ps[-1] % 12 in (0, 3, 4, 7)) + 0.3 * (o[-1][1] >= 6)
    s -= 0.35 * sum(b[0] - a[0] - a[1] > 14 for a, b in zip(o, o[1:]))
    return s


def compose(chords: list, scale: set, lo: int, hi: int, center: float, kind: str, arch: str, rng: random.Random, energy: float, head: list | None = None, feel: str | None = None, extra=None, manner: list | None = None) -> list:
    fam = feel or FEEL.get(arch, "pop")
    pool = RHYTHMS[fam]
    if kind in ("verse", "bridge"):
        pool = sorted(pool, key=lambda s: s.count("x"))[: max(5, int(len(pool) * (0.8 if kind == "verse" else 0.6)))]
    if manner:
        pool = _near(RHYTHMS[fam] + RHYTHMS[SECOND[fam]] + pool, manner)
    main = _twist(rng.choice(pool), rng)
    other = rng.choice([x for x in (pool if manner else RHYTHMS[SECOND[fam]] + pool) if x != main])
    form = rng.choice(FORMS.get(kind, FORMS["verse"]))
    rows = []
    for t in range(TRIES):
        pen = Pen(chords, scale, lo, hi, center, rng)
        A = [[a, d, min(range(len(pen.S)), key=lambda j: abs(pen.S[j] - p))] for a, d, p in head] if head else None
        out: list = []
        for u, letter in enumerate(form):
            t0 = u * UNIT
            if A is None:
                A = pen.line(_parse(main), 0, pen.mid + rng.randrange(-2, 3), rng.choice(list(SHAPES)), rng.choice((3, 4, 4, 5, 6)))
                got = A
            elif u == 0:
                got = A
            elif letter == "A":
                got = pen.like(A, t0, False)
            elif letter == "a":
                got = pen.like(A, t0, True)
            elif letter == "B":
                if rng.random() < 0.4:
                    cell = [r for r in _parse(main) if r[0] < 16]
                    cell = [[a, min(d, 16 - a)] for a, d in cell]
                    rh = cell + [[a + 16, d] for a, d in cell]
                else:
                    rh = _parse(other)
                got = pen.line(rh, t0, pen.mid + rng.randrange(-1, 4), rng.choice(("crest", "fall", "arch", "dip")), rng.choice((3, 4, 5)))
            else:
                got = pen.close(A, t0, _parse(rng.choice(CLOSE)))
            if out and got:
                a, d, _ = out[-1]
                out[-1][1] = max(1, min(d, got[0][0] - a))
            out += [list(x) for x in got]
        line = [[a, d, pen.S[j]] for a, d, j in out]
        v = grade(out, pen, form, kind, manner) + rng.random() * 0.3
        rows.append((v, t, line))
    rows.sort(key=lambda r: (-r[0], r[1]))
    best = []
    for v, t, line in rows[:12]:
        v -= 1.6 * min(4, OR.matches([[a / 4, p] for a, _, p in line]))
        if extra:
            v += extra(line)
        best.append((v, t, line))
    return max(best, key=lambda r: (r[0], -r[1]))[2]


def fit(line: list, chords: list, scale: set, lo: int, hi: int, stop: int = TOP) -> list:
    pen = Pen(chords, scale, lo, hi, (lo + hi) / 2, random.Random(1))
    out = []
    for a, d, p in line:
        if a >= stop:
            break
        if pen.heavy(a % UNIT, d) and not pen.tone(a, p):
            c = [x for x in pen.S if pen.tone(a, x)]
            p = min(c, key=lambda x: (abs(x - p), x)) if c else p
        out.append([a, min(d, stop - a), p])
    return out


def vary(line: list, cut: int, chords: list, scale: set, lo: int, hi: int, center: float, kind: str, rng: random.Random) -> list:
    pen = Pen(chords, scale, lo, hi, center, rng)
    idx = lambda p: min(range(len(pen.S)), key=lambda j: abs(pen.S[j] - p))
    head = [list(x) for x in line if x[0] < cut]
    A = [[a, d, idx(p)] for a, d, p in line if a < UNIT]
    rows = []
    old = {(a, p) for a, _, p in line if a >= cut}
    for t in range(40):
        out = [[a, d, idx(p)] for a, d, p in head]
        for t0 in range(cut // UNIT * UNIT, TOP, UNIT):
            got = pen.close(A, t0, _parse(rng.choice(CLOSE))) if t0 + UNIT >= TOP else pen.like(A, t0, True)
            got = [x for x in got if x[0] >= cut]
            if out and got:
                out[-1][1] = max(1, min(out[-1][1], got[0][0] - out[-1][0]))
            out += got
        v = grade(out, pen, ("A", "a", "A", "C"), kind)
        new = {(a, pen.S[j]) for a, _, j in out if a >= cut}
        rows.append((v - 1.5 * len(new & old) / max(1, len(new | old)), t, [[a, d, pen.S[j]] for a, d, j in out]))
    return max(rows, key=lambda r: (r[0], -r[1]))[2]
