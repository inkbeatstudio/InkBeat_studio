from __future__ import annotations

import math

from . import contracts as K
from . import engine as E
from . import theory as T

MAJOR_PROFILE = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
MINOR_PROFILE = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)

CHORDS = {
    "major": ["I", "ii", "iii", "IV", "V", "vi", "V7", "bVII"],
    "minor": ["i", "iv", "v", "bIII", "bVI", "bVII", "V", "ii"],
}
PRIMARY = {"major": {"I", "IV", "V", "vi", "V7"}, "minor": {"i", "iv", "bVI", "bVII", "V"}}
TONIC = {"major": "I", "minor": "i"}
GOOD = {
    ("V", "I"), ("V7", "I"), ("IV", "V"), ("ii", "V"), ("vi", "IV"), ("I", "IV"), ("I", "V"), ("IV", "I"), ("vi", "ii"), ("iii", "vi"), ("I", "vi"),
    ("V", "vi"), ("IV", "V7"), ("ii", "V7"), ("bVII", "I"), ("V", "i"), ("iv", "V"), ("bVI", "bVII"), ("bVII", "i"), ("i", "bVI"), ("i", "iv"),
    ("iv", "i"), ("bIII", "bVII"), ("bVI", "bIII"), ("i", "bVII"), ("iv", "bVII"), ("v", "i"), ("i", "v"), ("bVI", "V"), ("ii", "V"),
}

VARIANTS = [
    {"id": "A", "name": "Легко", "about": "Бас і м'які акорди без барабанів — щоб почути, як мелодія лягає на гармонію.",
     "kind": "verse", "energy": 0.45, "complexity": 0.3, "roles": ["bass", "chords", "pad"]},
    {"id": "B", "name": "Пісня", "about": "Барабани, бас і акорди в ритмі стилю — звичайний куплет.",
     "kind": "verse", "energy": 0.72, "complexity": 0.55, "roles": ["drums", "perc", "bass", "chords"]},
    {"id": "C", "name": "Повно", "about": "Усі партії стилю, як у приспіві: барабани, бас, акорди, пад і арпеджіо.",
     "kind": "chorus", "energy": 0.95, "complexity": 0.8, "roles": ["drums", "perc", "bass", "chords", "pad", "arp"]},
]
PART = {"drums": ("Барабани", "drums", True, 0), "perc": ("Барабани", "drums", True, 0), "bass": ("Бас", "bass", False, 38),
        "chords": ("Акорди", "piano", False, 0), "pad": ("Пад", "pad", False, 89), "arp": ("Арпеджіо", "synth", False, 81)}


def detect_key(notes: list, hint: tuple[int, str] | None = None) -> tuple[int, str]:
    hist = [0.0] * 12
    for n in notes:
        hist[int(n[2]) % 12] += max(0.05, float(n[1]))
    if notes:
        tot = sum(hist)
        order = sorted(notes, key=lambda n: float(n[0]))
        hist[int(order[-1][2]) % 12] += 0.12 * tot
        hist[int(order[0][2]) % 12] += 0.05 * tot
    if not any(hist):
        return 0, "major"
    mh = sum(hist) / 12
    best, key, scores = -2.0, (0, "major"), {}
    for tonic in range(12):
        for mode, prof in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
            p = [prof[(i - tonic) % 12] for i in range(12)]
            mp = sum(p) / 12
            num = sum((h - mh) * (q - mp) for h, q in zip(hist, p))
            den = math.sqrt(sum((h - mh) ** 2 for h in hist) * sum((q - mp) ** 2 for q in p)) or 1.0
            r = num / den
            scores[(tonic, mode)] = r
            if r > best:
                best, key = r, (tonic, mode)
    if hint is not None and scores.get((int(hint[0]) % 12, "minor" if hint[1] == "minor" else "major"), -2.0) >= best - 0.08:
        return int(hint[0]) % 12, "minor" if hint[1] == "minor" else "major"
    return key


def _weight(pos: float, bpb: int) -> float:
    if abs(pos) < 1e-3:
        return 2.0
    if abs(pos - round(pos)) < 1e-3:
        return 1.4 if bpb == 4 and abs(pos - 2) < 1e-3 else 1.15
    return 0.8


def _emission(notes: list, a: float, b: float, pcs: set, scale: set, bpb: int) -> float:
    sc = 0.0
    for st, du, p, _ in notes:
        lo, hi = max(a, st), min(b, st + du)
        if hi <= lo:
            continue
        w = (hi - lo) * (_weight((st - a) % bpb, bpb) if st >= a else 1.0)
        pc = int(p) % 12
        sc += w * (1.0 if pc in pcs else -0.25 if pc in scale else -0.9)
    return sc


def harmonize(notes: list, bars: int, bpb: int, tonic: int, mode: str, per_bar: int = 1) -> list[dict]:
    mode = "minor" if mode == "minor" else "major"
    toks = CHORDS[mode]
    scale = set(T.scale_pcs(tonic, mode))
    cands = []
    for tok in toks:
        root, kind = T.degree_chord(tonic, mode, tok)
        cands.append((tok, root, kind, set(T.chord_pcs(root, kind))))
    slot = bpb / per_bar
    n = bars * per_bar
    em = [[_emission(notes, i * slot, (i + 1) * slot, c[3], scale, bpb) for c in cands] for i in range(n)]
    for i in range(n):
        for j, c in enumerate(cands):
            if c[0] not in PRIMARY[mode]:
                em[i][j] -= 0.35 * slot / bpb
            if c[0] == "V7":
                em[i][j] -= 0.1
    ton = toks.index(TONIC[mode])

    def trans(x, y):
        a, b = cands[x][0], cands[y][0]
        if x == y:
            return 0.05
        return 0.45 if (a, b) in GOOD else -0.1

    score = [em[0][j] + (0.6 if j == ton else 0.0) for j in range(len(cands))]
    back = []
    run = [1] * len(cands)
    for i in range(1, n):
        new, bk, nrun = [], [], []
        for j in range(len(cands)):
            best, arg = -1e9, 0
            for k in range(len(cands)):
                v = score[k] + trans(k, j) - (0.5 if k == j and run[k] >= 2 * per_bar else 0.0)
                if v > best:
                    best, arg = v, k
            new.append(best + em[i][j] + (0.5 if i == n - 1 and j == ton else 0.0))
            bk.append(arg)
            nrun.append(run[arg] + 1 if arg == j else 1)
        score, run = new, nrun
        back.append(bk)
    j = max(range(len(cands)), key=lambda k: score[k])
    path = [j]
    for bk in reversed(back):
        j = bk[j]
        path.append(j)
    path.reverse()
    out = []
    for i, j in enumerate(path):
        tok, root, kind, _ = cands[j]
        if out and out[-1]["token"] == tok:
            out[-1]["len"] += slot
            continue
        out.append({"beat": i * slot, "len": slot, "token": tok, "root": root, "quality": kind})
    prev = None
    for c in out:
        c["voicing"] = T.voice(c["root"], c["quality"], prev, 53, 77, 4)
        prev = c["voicing"]
        c["label"] = T.chord_label(c["root"], c["quality"])[0]
    return out


def _bounds(notes: list, bpb: int) -> tuple[float, int]:
    first = min(float(n[0]) for n in notes)
    last = max(float(n[0]) + float(n[1]) for n in notes)
    origin = math.floor(first / bpb + 1e-6) * bpb
    bars = max(1, math.ceil((last - origin) / bpb - 1e-3))
    return origin, min(bars, 64)


def accompany(notes: list, bpm: float, bpb: int, preset: str | None = None, seed: int = 1, key: str | None = None, per_bar: int | None = None,
              hint: tuple[int, str] | None = None) -> dict:
    notes = [[float(n[0]), max(0.05, float(n[1])), int(n[2]), int(n[3] if len(n) > 3 and n[3] else 90)] for n in notes if len(n) >= 3]
    if not notes:
        raise K.SpecError("У мелодії немає нот.")
    if bpb not in K.METERS:
        bpb = 4
    origin, bars = _bounds(notes, bpb)
    rel = [[n[0] - origin, n[1], n[2], n[3]] for n in notes]
    tonic, mode = T.parse_key(key, (0, "major")) if key and key != "auto" else detect_key(rel, hint)
    if per_bar is None:
        dens = len(rel) / (bars * bpb)
        per_bar = 2 if dens >= 1.6 and bpb == 4 else 1
    chords = harmonize(rel, bars, bpb, tonic, mode, per_bar)
    ppq = K.PPQ
    locked = []
    for c in chords:
        st = int(round(c["beat"] * ppq))
        locked.append({"start_tick": st, "end_tick": int(round((c["beat"] + c["len"]) * ppq)), "root": c["root"], "quality": c["quality"], "section": "s0",
                       "voicing": c["voicing"], "label": c["label"], "kind": T.chord_label(c["root"], c["quality"])[1]})
    out = []
    for v in VARIANTS:
        req = {"preset": preset or "", "seed": int(seed), "bpm": float(bpm), "meter": [bpb, 4], "key": T.key_name(tonic, mode),
               "sections_exact": [{"kind": v["kind"], "bars": bars, "energy": v["energy"]}], "locked_chords": locked,
               "energy": v["energy"], "complexity": v["complexity"], "modulate": False, "postchorus": False}
        spec = E.plan(req)
        parts = E.compose(spec, roles=v["roles"])
        merged = {}
        for p in parts:
            if not p["notes"] or p["role"] not in PART:
                continue
            name, kind, drums, prog = PART[p["role"]]
            g = merged.setdefault(name, {"role": p["role"], "name": name, "kind": kind, "drums": drums, "program": prog, "notes": []})
            g["notes"] += [[round(a / ppq + origin, 5), round(b / ppq, 5), c, d] for a, b, c, d in p["notes"]]
        for g in merged.values():
            g["notes"].sort(key=lambda n: (n[0], n[2]))
        out.append({"id": v["id"], "name": v["name"], "about": v["about"], "genre": spec["genre_name"], "parts": list(merged.values())})
    return {"key": T.key_name(tonic, mode), "tonic": tonic, "mode": mode, "origin": origin, "bars": bars, "per_bar": per_bar,
            "chords": [{"beat": round(c["beat"] + origin, 4), "len": c["len"], "label": c["label"], "token": c["token"]} for c in chords], "variants": out}
