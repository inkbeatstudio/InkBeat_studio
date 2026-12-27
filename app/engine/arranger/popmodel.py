from __future__ import annotations

import json
import math
import random
from pathlib import Path

from . import theory as T

FILE = Path(__file__).resolve().parent.parent / "data" / "pop_model.json"
_CACHE: dict = {}
RANGE = {"sparse": (1, 5), "mid": (2, 9), "busy": (4, 13)}
LEARNED_PROGS = {"pop_minor", "pop_major", "ballad_minor", "ballad_major", "folk_minor", "folk_major", "rock_minor", "rock_major", "latin_minor", "edm_minor", "trance_minor"}
STARTS = {"major": ("I", "vi", "IV"), "minor": ("i", "VI", "iv", "III")}
MELODY = {"pop": 1.0, "ballad": 1.0, "soul": 1.0, "folk": 1.0, "rock": 1.0, "latin": 0.8, "anthem": 0.7, "hook": 0.5, "trap": 0.5}
COMP = {"piano_pop": (10, 30), "piano_ballad": (8, 26), "rhodes": (8, 22)}
SPREAD = 4.2


def model() -> dict | None:
    if "m" not in _CACHE:
        try:
            _CACHE["m"] = json.loads(FILE.read_text(encoding="utf-8"))
        except Exception:
            _CACHE["m"] = None
    return _CACHE["m"]


def progressions(mode: str) -> list:
    m = model()
    key = "minor" if mode == "minor" else "major"
    if not m:
        return []
    if key not in _CACHE:
        out = []
        for n, p in m["prog"].get(key) or []:
            if p[0] not in STARTS[key] or p[0] == p[-1] or p[0] == p[1] and p[2] == p[3]:
                continue
            try:
                [T.degree_chord(0, key, t) for t in p]
            except Exception:
                continue
            out.append((n, p))
        _CACHE[key] = out
    return _CACHE[key]


def pick_progression(mode: str, rng: random.Random, seen: list) -> list | None:
    pool = [(n, p) for n, p in progressions(mode) if p not in seen]
    return list(rng.choices([p for _, p in pool], weights=[n ** 0.8 for n, _ in pool])[0]) if pool else None


def rhythm(rng: random.Random, dens: str, m: dict | None = None) -> list:
    m = m or model()
    lo, hi = RANGE[dens]
    draw = lambda row: int(rng.choices(list(row), weights=list(row.values()))[0])
    on = [0, 4, 8]
    for _ in range(40):
        a = draw(m["half"]["s"])
        b = draw(m["half"].get(str(a)) or m["half"]["s"])
        x = [i for i in range(16) if (a | b << 8) >> i & 1]
        if lo <= len(x) <= hi:
            on = x
            break
    out = []
    for i, st in enumerate(on):
        gap = (on[i + 1] if i + 1 < len(on) else 16) - st
        row = m["ioi"].get(str(gap))
        out.append((st, max(1, min(gap, draw(row) if row else gap))))
    return out


def form(rng: random.Random, m: dict | None = None) -> str:
    f = (m or {}).get("form") or model()["form"]
    return rng.choices(list(f), weights=list(f.values()))[0]


def _step(rng: random.Random, prev, cum: float, lift: float, m: dict | None = None) -> int:
    t = (m or model())["step"]
    row = t.get(str(prev)) or t["s"]
    ds = [int(d) for d in row]
    w = [row[str(d)] * math.exp(-((cum + d - lift) ** 2) / (2 * SPREAD ** 2)) for d in ds]
    return rng.choices(ds, weights=w)[0] if sum(w) > 0 else 0


def vary_rhythm(rng: random.Random, r: list) -> list:
    r = [list(x) for x in r]
    if len(r) > 3 and rng.random() < 0.55:
        k = rng.randrange(1, len(r))
        r[k - 1][1] = min(r[k - 1][1] + r[k][1], 8)
        r.pop(k)
    else:
        k = max(range(len(r)), key=lambda i: r[i][1])
        st, ln = r[k]
        if ln >= 2:
            cut = 2 if ln >= 4 or st % 2 == 0 and ln == 3 else 1
            r[k][1] = cut
            r.insert(k + 1, [st + cut, ln - cut])
    return [tuple(x) for x in r]


def breath(rng: random.Random, r: list) -> list:
    k = rng.randint(1, 3)
    return r[:k] if len(r) > k + 1 else r


def bars_of(rng: random.Random, letters: str, rh: dict) -> list:
    out, seen = [], set()
    for i, ch in enumerate(letters):
        r = rh[ch]
        if ch in seen and rng.random() < 0.45:
            r = vary_rhythm(rng, r)
        seen.add(ch)
        if i % 2 == 1 and rng.random() < (0.35 if i == 3 else 0.15):
            r = breath(rng, r)
        out.append(r)
    return out


def next_step(rng: random.Random, prev, cum: float, lean: float, m: dict | None = None) -> int:
    return _step(rng, prev, cum, lean, m)


def contour(rng: random.Random, letters: str, bars: list, lift: list, m: dict | None = None) -> list:
    out, cum, prev, inner = [], 0, "s", {}
    for i, ch in enumerate(letters):
        r = bars[i]
        old = inner.get(ch)
        reuse = old is not None and rng.random() < 0.7
        bar = []
        steps = []
        for k in range(len(r)):
            if not out and not bar:
                d = 0
            elif reuse and 0 < k < len(old) and rng.random() < 0.85:
                d = old[k]
                if abs(cum + d - lift[i]) > 7:
                    d = -d
            else:
                d = _step(rng, prev, cum, lift[i], m)
            cum += d
            prev = max(-7, min(7, d))
            steps.append(d)
            bar.append(cum)
        inner.setdefault(ch, steps)
        out.append(bar)
    return out


def phrase_plan(rng: random.Random, dens: str, m: dict | None = None) -> dict:
    letters = form(rng, m)
    second = letters[:2] + "".join(rng.choice([c, "E"]) for c in letters[2:])
    rh = {}
    for c in "ABCDE":
        for _ in range(4):
            rh[c] = rhythm(rng, dens, m)
            if all(rh[c] != v for k, v in rh.items() if k != c):
                break
    lift = rng.choice([[0, 0, 1, 0], [0, 1, 2, 0], [1, 0, 2, -1], [0, 2, 1, -1]])
    one, two = bars_of(rng, letters, rh), bars_of(rng, second, rh)
    same = rng.random() < 0.7
    if same:
        two[:2] = one[:2]
    first = contour(rng, letters, one, lift, m)
    other = contour(rng, second, two, [x + 1 for x in lift], m)
    if same:
        other[:2] = [list(x) for x in first[:2]]
    return {"letters": [letters, second], "bars": [one, two], "shape": [first, other]}


def chord_tone_pull() -> float:
    p = float((model().get("chord_tone") or {}).get("on", 0.74))
    return max(0.0, min(1.0, (p - 0.43) / 0.57))


def naturalness(intervals: list, m: dict | None = None) -> float:
    m = m or model()
    if not m or len(intervals) < 6 or not m.get("nll"):
        return 0.5
    t, prev, s = m["step"], "s", 0.0
    for d in intervals:
        d = max(-7, min(7, d))
        row = t.get(str(prev)) or t["s"]
        tot = sum(row.values())
        s -= math.log((row.get(str(d), 0) + 0.5) / (tot + 7.5))
        prev = d
    mean, sd = m["nll"]
    return max(0.0, 1.0 - abs(s / len(intervals) - mean) / (4 * sd))


def rhythm_naturalness(bars: list, m: dict | None = None) -> float:
    m = m or model()
    if not m or len(bars) < 4:
        return 0.5
    s = 0.0
    top = m["half"]["s"]
    tot = sum(top.values())
    for on in bars:
        x = sum(1 << i for i in set(on) if 0 <= i < 16)
        a, z = str(x & 255), str(x >> 8)
        row = m["half"].get(a) or top
        s -= math.log((top.get(a, 0) + 0.5) / (tot + 20)) + math.log((row.get(z, 0) + 0.5) / (sum(row.values()) + 20))
    mean = s / len(bars) / 2
    return max(0.0, min(1.0, 1.0 - (mean - 2.2) / 2.6))


def comp_pool(style: str, bpm: float) -> list:
    m = model()
    lo, hi = COMP[style]
    pool = [c for c in m["comp"] if lo <= c["n"] <= hi and 0.62 <= bpm / c["bpm"] <= 1.5]
    if len(pool) < 24:
        pool = sorted((c for c in m["comp"] if lo <= c["n"] <= hi), key=lambda c: abs(math.log(bpm / c["bpm"])))[:40]
    return sorted(pool, key=lambda c: (c["n"], c["on"]))


def comp_pick(style: str, bpm: float, kind: str, energy: float, seed: int, turn: int) -> dict:
    pool = comp_pool(style, bpm)
    n = len(pool)
    same = {"postchorus": "chorus", "drop": "chorus", "outro": "intro", "breakdown": "bridge"}.get(kind, kind)
    rng = random.Random(f"{seed}:{style}:{same}")
    c = max(0.0, min(1.0, energy + rng.uniform(-0.12, 0.12)))
    i = int(c * (n - 1))
    main = pool[i]
    if turn == 0:
        return main
    on = set(main["on"])
    near = sorted((p for p in pool if p is not main), key=lambda p: -len(on & set(p["on"])) / len(on | set(p["on"])))[:6]
    return near[rng.randrange(len(near))] if near else main


def comp_notes(pat: dict, half: int, root: int, quality: str, low: int, rng: random.Random, bass: bool) -> list:
    iv = T.QUALITY.get(quality, T.QUALITY[""])
    third, fifth = iv[1] % 12, iv[2] % 12 if len(iv) > 2 else 7
    colour = [x for x in iv[3:]]
    out, used = [], {}
    for q, d, deg, h, dv, off in pat["notes"]:
        if q // 16 != half:
            continue
        want = low + h
        if want < 50 and deg == 1:
            deg = 0
        pc = (root + (0, third, fifth)[deg]) % 12
        if colour and deg == 0 and h >= 14:
            pc = (root + colour[0]) % 12
        p = want + ((pc - want + 6) % 12) - 6
        while p < (43 if bass else 34):
            p += 12
        while p > 86:
            p -= 12
        k = (q % 16, p)
        if k in used:
            continue
        used[k] = 1
        out.append((q % 16, min(d, 16 - q % 16 + 2), p, dv, off))
    return out
