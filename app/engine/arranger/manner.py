from __future__ import annotations

import statistics

SCALE = {"minor": (0, 2, 3, 5, 7, 8, 10), "major": (0, 2, 4, 5, 7, 9, 11)}
KEEP = {"half": 40, "ioi": 60, "step": 90}
FEATS = {"verse": 4.0, "chorus": 4.0, "range": 7.0, "off": 0.3, "long": 0.35, "rest": 0.35, "center": 6.0}
MIN_NOTES = 24


def degree(pitch: float, tonic: int, mode: str) -> int:
    sc = SCALE["minor" if mode == "minor" else "major"]
    o, r = divmod(int(round(pitch)) - tonic, 12)
    return o * 7 + min(range(7), key=lambda i: abs(sc[i] - r))


def _features(rows: list, spans: list) -> dict | None:
    if len(rows) < 8:
        return None
    dens = {}
    for kind in ("verse", "chorus"):
        bars = sum(n for k, a, n in spans if k == kind)
        got = sum(1 for r in rows for k, a, n in spans if k == kind and a * 16 <= r[0] < (a + n) * 16)
        if bars and got:
            dens[kind] = round(got / bars, 2)
    ps = sorted(r[2] for r in rows)
    cut = lambda q: ps[min(len(ps) - 1, int(q * len(ps)))]
    used = sorted({r[0] // 16 for r in rows})
    gap = sum(max(0, b[0] - a[0] - a[1]) for a, b in zip(rows, rows[1:]) if b[0] - a[0] <= 32)
    return dict(dens, range=round(cut(0.95) - cut(0.05), 1), off=round(sum(r[0] % 4 != 0 for r in rows) / len(rows), 3),
                long=round(sum(r[1] >= 4 for r in rows) / len(rows), 3), rest=round(gap / max(1, len(used) * 16), 3), center=round(statistics.median(ps), 1))


def _spans(sections: list) -> list:
    out, at = [], 0
    for s in sections:
        n = int(s["bars"])
        out.append(({"drop": "chorus", "postchorus": "chorus"}.get(s["kind"], s["kind"]), int(s.get("start_bar", at)), n))
        at += n
    return out


def of_lead(lead: list, sections: list, key: dict, bpb: int = 4) -> dict | None:
    if bpb != 4 or len(lead or []) < MIN_NOTES or "tonic" not in (key or {}):
        return None
    rows = []
    for n in sorted(lead, key=lambda n: (n[0], -n[2])):
        a = int(round(float(n[0]) * 4))
        if rows and rows[-1][0] == a:
            continue
        if rows:
            rows[-1][1] = min(rows[-1][1], a - rows[-1][0])
        rows.append([a, max(1, int(round(float(n[1]) * 4))), float(n[2])])
    half, ioi, step = {"s": {}}, {}, {}

    def add(t, a, b):
        row = t.setdefault(str(a), {})
        row[str(b)] = row.get(str(b), 0) + 1

    bars: dict = {}
    for a, d, p in rows:
        bars[a // 16] = bars.get(a // 16, 0) | 1 << (a % 16)
    for x in bars.values():
        add(half, "s", x & 255)
        add(half, x & 255, x >> 8)
    prev, last = "s", None
    for i, (a, d, p) in enumerate(rows):
        g = min(16, rows[i + 1][0] - a) if i + 1 < len(rows) else 16
        add(ioi, g, min(g, d))
        deg = degree(p, int(key["tonic"]), str(key.get("mode")))
        if last is None or a - rows[i - 1][0] > 32:
            prev = "s"
        else:
            k = max(-7, min(7, deg - last))
            add(step, prev, k)
            prev = k
        last = deg
    step.setdefault("s", {"0": 1})
    f = _features(rows, _spans(sections))
    return {"half": half, "ioi": ioi, "step": step, "n": len(rows), "feat": f, "ctrls": controls(rows, tonic=int(key["tonic"]))} if f else None


def controls(rows: list, tonic: int = 0, bars: int = 8) -> list:
    from . import tunemodel as TM

    got: dict = {}
    last = max(r[0] for r in rows) // 16
    for b0 in range(0, max(1, last - bars + 2), 4):
        w = [(r[0] - b0 * 16, r[1], int(r[2])) for r in rows if b0 * 16 <= r[0] < (b0 + bars) * 16]
        if len(w) >= 10 and len({x[0] // 16 for x in w}) >= bars * 3 // 4:
            k = tuple(TM.bins(w))
            got[k] = got.get(k, 0) + 1
    return [[n, list(k)] for k, n in sorted(got.items(), key=lambda kv: (-kv[1], kv[0]))]


def _norm(t: dict) -> dict:
    s = sum(sum(r.values()) for r in t.values()) or 1
    return {a: {b: v / s for b, v in r.items()} for a, r in t.items()}


def total(songs: list) -> dict | None:
    songs = [s for s in songs if s and s.get("step")]
    if not songs:
        return None
    out = {}
    for part in ("half", "ioi", "step"):
        acc: dict = {}
        for s in songs:
            for a, r in _norm(s[part]).items():
                row = acc.setdefault(a, {})
                for b, v in r.items():
                    row[b] = row.get(b, 0.0) + v / len(songs)
        out[part] = acc
    return out


def share(n: int) -> float:
    return round(0.7 * n / (n + 3.0), 3) if n > 0 else 0.0


def blend(base: dict, learned: dict, w: float) -> dict:
    out = dict(base)
    for part in ("half", "ioi", "step"):
        b, l, res = base.get(part) or {}, learned.get(part) or {}, {}
        for a in set(b) | set(l):
            br, lr = b.get(a) or {}, l.get(a) or {}
            bs, ls = sum(br.values()), sum(lr.values())
            if not br:
                res[a] = {k: round(100 * v / ls, 3) for k, v in lr.items()}
                continue
            k = w if ls else 0.0
            res[a] = {x: round(bs * ((1 - k) * br.get(x, 0) / bs + (k * lr.get(x, 0) / ls if ls else 0)), 3) for x in set(br) | set(lr)}
            res[a] = {x: v for x, v in sorted(res[a].items(), key=lambda kv: (-kv[1], kv[0]))[:KEEP[part]] if v > 0}
        out[part] = {a: res[a] for a in sorted(res, key=lambda k: (k != "s", len(k), k))}
    return out


def target(feats: list) -> dict | None:
    feats = [f for f in feats if f]
    out = {k: round(statistics.median(f[k] for f in feats if f.get(k) is not None), 3) for k in FEATS if any(f.get(k) is not None for f in feats)}
    return out or None


def of_spec(spec: dict) -> dict | None:
    from . import novelty as NV

    m = spec["meter"]
    if m["numerator"] != 4 or m["denominator"] != 4:
        return None
    q = spec["ppq"] / 4
    notes = NV._lead_mono(spec, 0, spec["total_ticks"])
    rows = [[int(round(n["start_tick"] / q)), max(1, int(round(n["duration_tick"] / q))), n["pitch"]] for n in notes]
    return _features(rows, _spans(spec["sections"]))


def fit(spec: dict) -> float | None:
    want = spec.get("fit")
    if not want:
        return None
    got = of_spec(spec)
    if not got:
        return 0.0
    vals = [max(0.0, 1.0 - abs(got[k] - want[k]) / (2 * FEATS[k])) for k in FEATS if k in want and k in got]
    return round(sum(vals) / len(vals), 4) if vals else None
