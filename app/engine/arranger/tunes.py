from __future__ import annotations

import random

import numpy as np

from . import hooks as HK
from . import midilearn as ML
from . import originality as OR
from . import story as ST
from . import theory as T
from . import tunecritic as TK
from . import tunemodel as TM
from .harmony import chord_at

HALF_ARCH = ("trap", "dnb", "dubstep")
SAME = {"postchorus": "chorus", "build": "prechorus"}
THEME = ("intro", "outro", "breakdown")
SHARE = {"hypno": 0.5, "phonk": 0.8}
TRIES = 12
LIKE = 0.8
PULL = 2.0
TIED = 0.8
TURN = 0.6
REPS = {"chorus": (2, 3), "drop": (2, 3), "riff": (3, 3), "verse": (1, 2), "prechorus": (1, 2), "bridge": (0, 2), "reply": (2, 3)}


def on(C, style: str) -> bool:
    return TM.ready() and bool(TM.styles()) and C.steps() == 16 and style != "oriental" and not C.spec.get("virtual_meter")


def use(C, style: str, seed: int) -> bool:
    return on(C, style) and random.Random(seed ^ 0x7E57).random() < SHARE.get(style, 1.0)


def stretch_of(spec: dict) -> int:
    from . import mood as MD

    class V:
        p = MD.profile(spec["genre"], spec.get("mood"))

    V.spec = spec
    return stretch(V)


def stretch(C) -> int:
    if C.p.get("arch") in HALF_ARCH or C.p.get("drums") in ("trap", "drill", "dnb", "dubstep", "phonk"):
        return 2 if C.spec["bpm"] >= 116 else 1
    return 2 if C.spec["bpm"] >= 150 and C.p.get("arch") != "rock" else 1


def pace(C) -> int:
    return 1 if HK.on(C) and C.p.get("drums") in ("trap", "drill", "phonk") and C.spec["bpm"] <= 168 else stretch(C)


def _qual(q: str) -> int:
    if q in TM.QUAL:
        return TM.QUAL[q]
    iv = {x % 12 for x in T.QUALITY.get(q, (0, 4, 7))}
    return max(range(7), key=lambda i: len(iv & {x for x in range(12) if TM.CHROMA[i][x]}) - 0.4 * abs(len(iv) - TM.CHROMA[i].sum()))


def harmony(C, t0: int, k: int) -> list:
    return half_bars(C.chords, C.tonic, t0, C.bar * k // 2, C.spec["total_ticks"])


def half_bars(chords: list, tonic: int, t0: int, half: int, total: int) -> list:
    out = []
    for i in range(TM.BARS * 2):
        c = chord_at(chords, min(total - 1, t0 + i * half + half // 8))
        out.append(((c["root"] - tonic) % 12, _qual(c["quality"])))
    return out


def bank(C, rng: random.Random) -> list:
    own = C.spec.get("ctrls")
    g = TM.group(C.genre, rng)
    rows = (TM.styles().get(g) or {}).get("ctrl") or [[1, [4, 2, 2, 3, 2, 2]]]
    if own and rng.random() < 0.75:
        rows = own
    return rows


def density(C, kind: str, energy: float) -> float:
    want = {"verse": 3.2, "prechorus": 3.4, "chorus": 3.9, "drop": 4.0, "bridge": 2.6, "riff": 3.8, "reply": 2.7}.get(kind, 2.4) + 1.2 * (energy - 0.6) + 0.8 * (C.complexity - 0.5) + 0.5 * max(-1.0, min(1.0, (105 - C.spec["bpm"] / stretch(C)) / 25))
    style = C.p.get("lead")
    if style in ("ballad", "theme"):
        want -= 0.9
    return want


def goal(C, want: float, bars: int = 8):
    if (C.spec.get("midi") or {}).get("aims"):
        return ML.aim(C.spec["midi"], want), C.spec["midi"]["share"], ML.PULL
    if bars < 8 or not PULL:
        return None
    if "aims" not in C.__dict__:
        C.aims = TM.aims(C.genre, C.spec["seed"], C.spec.get("ctrls"))
    return (ML.aim({"aims": C.aims}, want), TIED, PULL) if C.aims else None


def controls(C, kind: str, energy: float, rng: random.Random, n: int) -> np.ndarray:
    lo, hi = REPS.get(kind, (1, 2))
    rows = bank(C, rng)
    want = density(C, kind, energy)
    ws = []
    for w, c in rows:
        fit = 0.45 ** abs(c[0] - want)
        rep = 1.0 if lo <= c[5] <= hi else 0.15
        wide = {0: 0.1, 1: 0.6, 4: 0.6}.get(c[3], 1.0)
        ws.append(w ** 0.8 * fit * rep * wide)
    out = []
    dom = 0 if C.genre in ("ua_pop", "kpop", "ua_poprap", "ua_pophouse", "ballad", "rnb", "emorap", "dance_pop", "future_bass") else 1
    own = goal(C, want)
    picks = rng.choices([c for _, c in rows], weights=ws, k=max(1, n // 4 + 1))
    for i in range(n):
        c = picks[i % len(picks)]
        c = [*c[:3], min(4, c[3] + (rng.random() < 0.65)), *c[4:6]]
        if own and rng.random() < own[1]:
            c = own[0][0]
        out.append([x + 1 for x in c[:6]] + [int(C.mode != "major") + 1, (dom if rng.random() < 0.7 else 1) + 1])
    return np.array(out, np.int64)


def judge(o: list, chords: list, kind: str, bars: int, lp: float, major: bool) -> float:
    if len(o) < max(4, bars):
        return -9.0
    ps = [p for _, _, p in o]
    d = [b - a for a, b in zip(ps, ps[1:])]
    at: dict = {}
    for a, du, p in o:
        at.setdefault(a // 16, []).append((a % 16, p))
    s = 0.0
    bad = tot = 0.0
    for a, du, p in o:
        w = (1.0 if a % 8 == 0 else 0.5 if a % 4 == 0 else 0.15) + 0.12 * min(8, du)
        r, q = chords[min(len(chords) - 1, a // 8)]
        ok = TM.CHROMA[q][(p - r) % 12]
        near = any(TM.CHROMA[q][(p - r + x) % 12] for x in (-1,))
        tot += w
        bad += 0 if ok else w * (1.0 if near and du >= 3 else 0.55)
    s -= 2.6 * max(0.0, bad / tot - 0.16)
    mass = sum(min(8, x[1]) for x in o)
    for q in range(12):
        part = sum(min(8, x[1]) for x in o if x[2] % 12 == q) / mass
        s -= 2.2 * max(0.0, part - 0.4)
    span = max(ps) - min(ps)
    s -= 0.12 * max(0, 5 - span) + 0.07 * max(0, span - 14)
    same = sum(x == 0 for x in d) / max(1, len(d))
    s -= 1.8 * max(0.0, same - (0.42 if kind != "riff" else 0.25))
    s -= 0.36 * max(0, 5 - len(set(ps)))
    run = best = 1
    for x in d:
        run = run + 1 if x == 0 else 1
        best = max(best, run)
    s -= 0.22 * max(0, best - 4)
    s -= 0.35 * sum(abs(x) > 9 for x in d)
    s -= 0.25 * sum(abs(x) > 4 and abs(y) > 4 and x * y > 0 for x, y in zip(d, d[1:]))
    full = [b for b in range(bars) if b in at]
    s -= 0.5 * max(0, bars - len(full) - bars // 4)
    sig = {b: frozenset(v) for b, v in at.items()}
    rhy = {b: frozenset(x for x, _ in v) for b, v in at.items()}
    like = [max((len(sig[b] & sig[b - k]) / len(sig[b] | sig[b - k]) for k in (1, 2, 4) if b - k in sig), default=0.0) for b in full if b]
    beat = [max((len(rhy[b] & rhy[b - k]) / len(rhy[b] | rhy[b - k]) for k in (1, 2, 4) if b - k in rhy), default=0.0) for b in full if b]
    if like:
        m, r = sum(like) / len(like), sum(beat) / len(beat)
        goal = {"chorus": 0.55, "drop": 0.6, "riff": 0.62}.get(kind, 0.4)
        s -= 1.1 * max(0.0, abs(m - goal) - 0.18)
        s += 0.7 * min(0.75, r)
        s -= 0.9 * max(0.0, sum(sig[b] == sig[b - 1] for b in full if b - 1 in sig) / max(1, len(full) - 1) - 0.35)
    top = max(ps)
    where = [a for a, _, p in o if p == top]
    s -= 0.12 * max(0, len(where) - 4)
    if kind in ("chorus", "drop", "bridge") and min(where) >= 16:
        s += 0.15
    a, du, p = o[-1]
    r, q = chords[min(len(chords) - 1, a // 8)]
    if kind != "riff":
        s += 0.3 if TM.CHROMA[q][(p - r) % 12] else -0.5
        s += 0.2 if p % 12 in (0, 7, 4 if major else 3) else 0.0
        s += 0.2 if du >= 3 else -0.1
    gap = max((b[0] - x[0] - x[1] for x, b in zip(o, o[1:])), default=0)
    s -= 0.06 * max(0, gap - 12)
    if kind == "riff":
        s += 0.2 * max(-4.0, min(3.0, TK.score(o, chords, major)))
    else:
        s = 0.6 * s + 0.45 * max(-4.0, min(3.0, TK.score(o, chords, major)))
    return s


def tidy(o: list, chords: list, bars: int, lo: int, hi: int, major: bool, end: bool = True) -> list:
    o = [list(n) for n in o if n[0] < bars * 16]
    if not o or not end:
        return o
    a, d, p = o[-1]
    r, q = chords[min(len(chords) - 1, a // 8)]
    if not TM.CHROMA[q][(p - r) % 12]:
        c = [x for x in range(max(0, lo), min(47, hi) + 1) if TM.CHROMA[q][(x - r) % 12]]
        if c:
            o[-1][2] = min(c, key=lambda x: (abs(x - p), x))
    o[-1][1] = max(d, min(6, bars * 16 - a))
    return o


def shift_of(C, lo: int, hi: int, center: float) -> int:
    k = round((center - C.tonic - 24) / 12)
    return C.tonic + 12 * k


def phrase(C, kind: str, chords: list, lo: int, hi: int, center: float, seed, bars: int = 8, prefix: list | None = None, rhythm: list | None = None, energy: float = 0.7, end: bool = True, unlike: list | None = None) -> list:
    base = shift_of(C, lo, hi, center)
    key = (kind, tuple(chords), lo - base, hi - base, str(seed), bars, tuple(map(tuple, prefix or [])), tuple(map(tuple, rhythm or [])), C.genre)
    memo = C.__dict__.setdefault("tune_memo", {})
    if key not in memo:
        rng = random.Random(f"{seed}:{kind}:{C.genre}:tune")
        npr = np.random.default_rng(rng.getrandbits(63))
        n = TRIES if prefix is None and rhythm is None else 5
        if C.spec.get("midi"):
            n = n * 3 // 2
        rel = {(p - C.tonic) % 12 for p in C.scale}
        if HK.on(C):
            memo[key] = _hook(C, kind, chords, max(0, lo - base), min(47, hi - base), center - base, rng, bars, prefix, rhythm, energy, rel, unlike, base)
            return [[a, d, p + base] for a, d, p in memo[key]]
        pull = 0.14 if C.spec.get("mood") in ("dark", "low") else 0.05
        a, b = max(0, lo - base), min(47, hi - base)
        got = TM.sample(chords, controls(C, kind, energy, rng, n), npr, a, b, rel, prefix, rhythm=rhythm, stop=bars * 16, guide=C.spec.get("midi"))
        rows = [(judge(o, chords, kind, bars, lp, C.mode == "major") - pull * abs(sum(p for _, _, p in o) / max(1, len(o)) + base - center) - _twin(o, unlike, base) if o else -99, i, o) for i, (o, lp) in enumerate(got)]
        rows = [(v - 1.6 * min(4, OR.matches([[a / 4, p] for a, _, p in o])) if v > -90 else v, i, o) for v, i, o in rows]
        own = C.spec.get("liking")
        if own:
            from . import liking as LK

            rows = [(v + LIKE * LK.score(own, o, chords, C.mode == "major") if v > -90 else v, i, o) for v, i, o in rows]
        own = goal(C, density(C, kind, energy), bars)
        if own:
            rows = [(v + ML.score(own[0], o, chords, C.mode == "major", own[2]) if v > -90 else v, i, o) for v, i, o in rows]
        rows.sort(key=lambda x: (-x[0], x[1]))
        memo[key] = tidy(rows[0][2], chords, bars, a, b, C.mode == "major", end)
    return [[a, d, p + base] for a, d, p in memo[key]]


def _manner(C, kind: str) -> list | None:
    own = C.spec.get("ctrls")
    rng = random.Random(f"{C.spec['seed']}:{kind}:manner")
    if not own or rng.random() > 0.85:
        return None
    rows = sorted(own, key=lambda r: tuple(r[1]))
    c = list(rng.choices([k for _, k in rows], weights=[w for w, _ in rows])[0])
    if kind in ("chorus", "drop"):
        c[0] = max(c[0], max((k[0] for w, k in rows if w >= 0.2 * max(x for x, _ in rows)), default=c[0]) - 1)
    return c


def _hook(C, kind, chords, lo, hi, center, rng, bars, prefix, src, energy, scale, unlike, base) -> list:
    if src is not None:
        return HK.fit(src, chords, scale, lo, hi, bars * 16)
    if prefix:
        whole = [[a, d, p - base] for a, d, p in unlike] if unlike else prefix
        cut = max(x[0] for x in prefix) // 16 * 16 + 16
        return HK.vary(whole, min(96, cut), chords, scale, lo, hi, center, kind, rng)
    own = C.spec.get("liking")
    extra = None
    if own:
        from . import liking as LK

        def extra(o):
            return LIKE * LK.score(own, o, chords, C.mode == "major")
    return [x for x in HK.compose(chords, scale, lo, hi, center, kind, str(C.p.get("arch")), rng, energy, extra=extra, manner=_manner(C, kind)) if x[0] < bars * 16]


def _twin(o: list, unlike: list | None, base: int) -> float:
    if not unlike:
        return 0.0
    a, b = {(x[0], x[2] + base) for x in o if x[0] >= 64}, {(x[0], x[2]) for x in unlike if x[0] >= 64}
    return 1.5 * max(0.0, len(a & b) / max(1, len(a | b)) - 0.55)


def _seed(C, memory: dict):
    if "tune" not in memory:
        memory["tune"] = random.Random(C.rng.getrandbits(31) ^ 0x5EED).getrandbits(31)
    return memory["tune"]


def melody(C, s: dict, style: str, lo: int, hi: int, memory: dict) -> list:
    k = pace(C)
    deep = C.spec.get("mood") in ("dark", "low")
    lo, hi = lo - 3, hi + (0 if deep else 3)
    seed = _seed(C, memory)
    kind = SAME.get(s["kind"], s["kind"])
    theme = kind in THEME
    src = ("drop" if any(x["kind"] == "drop" for x in C.sections) else "chorus") if theme else kind
    e = s["energy"]
    lift = {"verse": -3, "prechorus": -1, "chorus": 1, "drop": 1, "bridge": 0}.get(src, 0)
    center = (lo + hi) / 2 + lift
    top = hi if src in ("chorus", "drop", "bridge") else hi - 2
    size = TM.BARS * k
    out = []
    first = None
    again = s["kind"] == "verse" and s.get("index", 1) >= 2
    final = s["id"] == ST.last(C.sections) and src in ("chorus", "drop")
    for j, b0 in enumerate(range(0, s["bars"], size)):
        n = min(size, s["bars"] - b0)
        bars = max(1, n // k)
        t0 = (s["start_bar"] + b0) * C.bar
        ch = harmony(C, t0, k)
        home = memory.setdefault(("tune", src), {"chords": ch, "bars": TM.BARS})
        main = phrase(C, src, home["chords"], lo, top, center, seed, energy=0.8 if theme else e)
        base = shift_of(C, lo, top, center)
        rel = [[a, d, p - base] for a, d, p in main]
        if ch[: bars * 2] != home["chords"][: bars * 2]:
            rh = [x[: 3 if HK.on(C) else 2] for x in rel if x[0] < bars * 16]
            got = phrase(C, src, ch, lo, top, center, f"{seed}:r", bars, rhythm=rh, energy=e)
        elif bars == TM.BARS and not theme and (again or final and b0 + n >= s["bars"] and s["bars"] > size):
            cut = 64 if again and j == 0 else 32 if again else 64
            up = 0 if again else 3
            got = phrase(C, src, ch, lo, top, center + up, f"{seed}:{'v' if again else 'z'}{s.get('index', 1)}:{j}", bars, prefix=[x for x in rel if x[0] < cut], energy=min(1.0, e + 0.1), unlike=main)
        elif j % 2 and bars == TM.BARS and not theme:
            cut = 80 if src == "verse" else 96
            got = phrase(C, src, ch, lo, top, center, f"{seed}:t", bars, prefix=[x for x in rel if x[0] < cut], energy=e, unlike=main)
        elif bars < TM.BARS:
            got = [[a, d, p + base] for a, d, p in tidy([x for x in rel if x[0] < bars * 16], ch, bars, lo - base, top - base, C.mode == "major")]
        else:
            got = main
        if theme:
            got = [x for x in got if x[0] // 16 % 4 < 2] if s["kind"] != "breakdown" or e < 0.5 else got
        first = first or got
        for a, d, p in got:
            at = t0 + a * C.s16 * k
            if at >= (s["start_bar"] + s["bars"]) * C.bar:
                break
            strong = a % 4 == 0
            v = (98 if a % 16 == 0 else 93 if strong else 84) * (0.82 + 0.18 * e)
            out.append([at, d * C.s16 * k - 18, p, int(v)])
    lim = (s["start_bar"] + s["bars"]) * C.bar
    return [[a, min(d, lim - a - 6), p, v] for a, d, p, v in out if lim - a > 40]


def reply(C, s: dict, lo: int, hi: int, line: list) -> list:
    k = pace(C)
    size = TM.BARS * k
    seed = getattr(C, "reply_seed", C.spec["seed"]) ^ 0x3A17
    center = (lo + hi) / 2 + 1
    home = C.__dict__.setdefault("reply_home", {})
    first = s.get("index", 1) == 1
    busy = sorted(line)
    out = []
    for b0 in range(0, s["bars"], size):
        t0 = (s["start_bar"] + b0) * C.bar
        ch = harmony(C, t0, k)
        base = home.setdefault("chords", ch)
        got = phrase(C, "reply", base, lo, hi, center, seed, energy=0.7)
        if ch != base:
            got = phrase(C, "reply", ch, lo, hi, center, f"{seed}:r", rhythm=[[a, d, p - shift_of(C, lo, hi, center)][: 3 if HK.on(C) else 2] for a, d, p in got], energy=0.7)
        for a, d, p in got:
            at = t0 + a * C.s16 * k
            if at >= (s["start_bar"] + s["bars"]) * C.bar or (first and a // 16 % 4 < 2):
                continue
            near = {q % 12 for x, l, q, *_ in busy if x < at + C.s16 * 2 and x + l > at + C.s16 // 2}
            if any((p - q) % 12 in (1, 11) for q in near):
                pcs = [x for x in {q % 12 for q in C.scale} if all((x - q) % 12 not in (1, 11) for q in near)]
                p = T.nearest(p, pcs, lo, hi) if pcs else p
            out.append([at, d * C.s16 * k - 14, p, 86 if a % 16 == 0 else 78 if a % 4 == 0 else 70])
    lim = (s["start_bar"] + s["bars"]) * C.bar
    return [[a, min(d, lim - a - 6), p, v] for a, d, p, v in out if lim - a > 40]


def riff(C, s: dict, lo: int, hi: int, center: float, seed) -> list:
    k = pace(C)
    size = TM.BARS * k
    t0 = s["start_bar"] * C.bar
    ch = harmony(C, t0, k)
    memo = C.__dict__.setdefault("riff_home", {"chords": ch})
    got = phrase(C, "riff", memo["chords"], lo, hi, center, seed, energy=0.75, end=False)
    if HK.on(C):
        if ch != memo["chords"]:
            b = shift_of(C, lo, hi, center)
            got = phrase(C, "riff", ch, lo, hi, center, f"{seed}:c", rhythm=[[a, d, p - b] for a, d, p in got], energy=0.75, end=False)
        return [[at, p, 88 if a % 16 == 0 else 80 if a % 4 == 0 else 72, d * C.s16 * k] for b0 in range(0, s["bars"], size) for a, d, p in got
                for at in [(s["start_bar"] + b0) * C.bar + a * C.s16 * k] if at < (s["start_bar"] + s["bars"]) * C.bar]
    unit = 32 if k == 2 else 64
    marks = range(0, TM.TOP, unit)
    cells = [[[a - x, min(d, x + unit - a)] for a, d, _ in got if x <= a < x + unit] for x in marks]
    best = max(cells, key=lambda c: (min(len(c), 14 * unit // 32), bool(c) and c[0][0] == 0))
    beat = [[a + x, d] for x in marks for a, d in best]
    if random.Random(f"{seed}:turn").random() < TURN:
        own = [[a, min(d, TM.TOP - a)] for a, d, _ in got if a >= TM.TOP - 32]
        if len(own) >= 2 and [[a - TM.TOP + 32, d] for a, d in own] != [[a - unit + 32, d] for a, d in best if a >= unit - 32]:
            beat = [[a, min(d, max(1, TM.TOP - 32 - a))] for a, d in beat if a < TM.TOP - 32] + own
    got = phrase(C, "riff", ch, lo, hi, center, f"{seed}:c", rhythm=beat, energy=0.75, end=False)
    out = []
    for b0 in range(0, s["bars"], size):
        for a, d, p in got:
            at = (s["start_bar"] + b0) * C.bar + a * C.s16 * k
            if at < (s["start_bar"] + s["bars"]) * C.bar:
                out.append([at, p, 88 if a % 16 == 0 else 80 if a % 4 == 0 else 72, d * C.s16 * k])
    return out
