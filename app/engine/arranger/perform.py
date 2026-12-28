from __future__ import annotations

import random

RANGE = 2
VIB = 60.0
GUITAR, DRIVE, BOW, WIND, BRASS, VOICE, SYN, BASS = "guitar", "drive", "bow", "wind", "brass", "voice", "syn", "bass"
SYNTHS = {"Суперсо-лід": SYN, "Синк-лід": SYN, "Транс-лід": SYN, "Синтвейв-лід": SYN, "Фонк-лід": SYN, "Гувер": None, "Вокальний синт": VOICE, "Дудук (синт)": WIND, "Дрилл-стрінги": BOW, "Трап-флейта": WIND}
PHRASE = {WIND: 5.0, BRASS: 4.0, VOICE: 4.5}
DEPTH = {GUITAR: 7.0, DRIVE: 16.0, BOW: 16.0, WIND: 11.0, BRASS: 9.0, VOICE: 17.0, SYN: 9.0, BASS: 0.0}


def family(ref: dict, role: str) -> str | None:
    if ref.get("engine") == "synth":
        return SYNTHS.get(str(ref.get("preset"))) if role == "lead" else None
    if ref.get("engine") != "gm":
        return None
    p = int(ref.get("program", -1))
    if role == "bass":
        return BASS if p in (32, 33, 34, 35) else None
    if role not in ("lead", "counter"):
        return None
    if 24 <= p <= 28:
        return GUITAR
    if p in (29, 30):
        return DRIVE
    if p in (40, 41, 42, 43, 110):
        return BOW
    if 56 <= p <= 63:
        return BRASS
    if 64 <= p <= 79:
        return WIND
    return None


def _mono(notes: list) -> bool:
    ns = sorted(notes)
    return sum(b[0] < a[0] + a[1] * 0.6 for a, b in zip(ns, ns[1:])) <= 0.06 * len(ns)


def breathe(notes: list, fam: str, sec: float) -> list:
    limit = PHRASE.get(fam)
    if not limit:
        return notes
    out = [list(n) for n in sorted(notes)]
    since = out[0][0] if out else 0
    for a, b in zip(out, out[1:]):
        gap = (b[0] - a[0] - a[1]) * sec
        if gap >= 0.2:
            since = b[0]
        elif (b[0] - since) * sec > limit and (b[0] - a[0]) * sec >= 0.34:
            a[1] = max(a[1] * 0.4, b[0] - a[0] - 0.22 / sec)
            since = b[0]
    return out


def swell(notes: list) -> list:
    out, run = [], []

    def flush():
        n = len(run)
        ps = [x[2] for x in run]
        top = max(ps)
        for i, x in enumerate(run):
            f = i / max(1, n - 1)
            arc = 5.0 * (1 - abs(2 * f - 1.1)) - 2.0 if n >= 4 else 0.0
            out.append([x[0], x[1], x[2], int(max(1, min(127, round(x[3] + arc + (3 if x[2] == top and n >= 4 else 0)))))])

    for x in sorted(notes):
        if run and x[0] - run[-1][0] - run[-1][1] > 0.45:
            flush()
            run = []
        run.append(x)
    if run:
        flush()
    return out


def play(notes: list, ref: dict, role: str, bpm: float, seed: int, human: float = 0.5) -> tuple[list, dict]:
    fam = family(ref, role)
    if not fam or len(notes) < 2:
        return notes, {}
    sec = 60.0 / bpm
    ns = swell(breathe(notes, fam, sec)) if role != "bass" else [list(n) for n in sorted(notes)]
    if not _mono(ns):
        return ns, {}
    rng = random.Random(f"{seed}:{role}:hands")
    want = 0.5 + 0.5 * min(1.0, max(0.0, human))
    pb, vib = [], []
    prev = None
    for i, (a, d, p, v) in enumerate(ns):
        nxt = ns[i + 1] if i + 1 < len(ns) else None
        long = d * sec
        free = a - (prev[0] + prev[1]) if prev else 9.0
        jump = p - prev[2] if prev else 0
        ease = 0.0
        if fam == BASS:
            if long >= 0.35 and free * sec >= 0.12 and rng.random() < 0.3 * want:
                ease = -2.0 if rng.random() < 0.7 else -1.0
                t = 0.07
        elif fam in (GUITAR, DRIVE):
            if long >= 0.32 and (free * sec >= 0.1 or jump) and rng.random() < (0.5 if fam == DRIVE else 0.3) * want:
                ease = -2.0 if jump >= 2 else -1.0
                t = 0.11 if long > 0.6 else 0.07
        elif fam in (WIND, BRASS, VOICE, BOW):
            if free * sec >= 0.16 and long >= 0.25 and rng.random() < 0.55 * want:
                ease = -rng.choice([0.5, 0.8, 1.0])
                t = 0.08
            elif fam != BRASS and free * sec < 0.05 and 1 <= abs(jump) <= 4 and long >= 0.25 and rng.random() < 0.35 * want:
                ease = max(-2.0, min(2.0, -float(jump))) * 0.8
                t = 0.06
        elif fam == SYN and free * sec < 0.06 and 1 <= abs(jump) <= 5 and rng.random() < 0.4 * want:
            ease = max(-2.0, min(2.0, -float(jump)))
            t = 0.05
        if ease:
            tb = min(t / sec, d * 0.4)
            pb += [[a, ease / RANGE], [a + tb * 0.55, ease * 0.3 / RANGE], [a + tb, 0.0]]
        elif pb and pb[-1][0] >= a:
            pb.append([a, 0.0])
        if fam in (WIND, BRASS, VOICE) and nxt and long >= 0.7 and (nxt[0] - a - d) * sec >= 0.3 and rng.random() < 0.3 * want:
            pb += [[a + d - 0.12 / sec, 0.0], [a + d, -0.6 / RANGE], [a + d + 0.08 / sec, 0.0]]
        deep = DEPTH[fam] * (0.75 + 0.5 * rng.random())
        if deep and long >= 0.42:
            wait = min(0.32, long * 0.4) / sec
            grow = min(0.35, long * 0.35) / sec
            vib += [[a, 0.0], [a + wait, 0.0], [a + wait + grow, deep / VIB], [a + d, deep * 0.8 / VIB], [a + d + 0.02, 0.0]]
        elif vib and vib[-1][1] > 0:
            vib.append([a, 0.0])
        prev = (a, d, p)
    cc = {}
    for k, ev in (("pb", pb), ("1", vib)):
        rows: list = []
        for t, x in sorted(ev, key=lambda e: e[0]):
            t, x = round(max(0.0, t), 4), round(x, 4)
            if rows and t - rows[-1][0] < 1e-4:
                rows[-1][1] = x
            else:
                rows.append([t, x])
        if any(abs(x) > 0.005 for _, x in rows):
            cc[k] = rows
    return ns, cc


def _at(ev: list, b: float) -> float:
    v = 0.0
    for t, x in ev:
        if t > b:
            break
        v = x
    return v


def mods(cc: dict, note: list, period: float) -> dict | None:
    a, b = note[0], note[0] + note[1] + 2
    out = {}
    for key, name, scale, floor in (("pb", "bend", RANGE * 100.0, None), ("1", "vib", VIB, 0.5)):
        ev = cc.get(key)
        if not ev:
            continue
        pts = [[a * period, _at(ev, a) * scale]] + [[t * period, x * scale] for t, x in ev if a < t < b]
        if name == "bend" and (len(pts) > 1 or abs(pts[0][1]) > 0.5) or name == "vib" and any(x > floor for _, x in pts):
            out[name] = pts
    return out or None


def apply(spec: dict, only: set | None = None) -> None:
    ppq = spec["ppq"]
    bpm = float(spec["bpm"])
    for t in spec["tracks"]:
        if only is not None and t["role"] not in only or t["role"] in ("drums", "perc", "fx"):
            continue
        ns = [[n["start_tick"] / ppq, n["duration_tick"] / ppq, n["pitch"], n["velocity"]] for n in t["notes"]]
        got, cc = play(ns, t["instrument_ref"], t["role"], bpm, int(spec["seed"]), float(spec.get("humanize", 0.5)))
        if got is not ns:
            t["notes"] = [dict(o, start_tick=int(round(a * ppq)), duration_tick=max(10, int(round(d * ppq))), pitch=int(p), velocity=int(v)) for o, (a, d, p, v) in zip(sorted(t["notes"], key=lambda n: (n["start_tick"], n["duration_tick"], n["pitch"], n["velocity"])), got)]
        if cc:
            t["cc"] = cc
        else:
            t.pop("cc", None)
