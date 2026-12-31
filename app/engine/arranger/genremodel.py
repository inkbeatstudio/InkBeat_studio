from __future__ import annotations

import json
import random
from pathlib import Path

from . import theory as T

FILE = Path(__file__).resolve().parent.parent / "data" / "genre_model.json"
_CACHE: dict = {}

FORM = {"ua_poprap": "hiphop", "ua_pophouse": "pop", "ua_wave": "pop", "ua_pop": "pop", "kpop": "pop", "dance_pop": "pop", "synthwave": None, "rock": "rock", "poprock": "rock", "hardrock": "rock", "indierock": "rock", "poppunk": "rock", "metal": "metal", "indie_folk": "country",
        "ballad": "pop", "rnb": "rnb", "lofi": None, "trap": "hiphop", "boombap": "hiphop", "hiphop": "hiphop", "drill": "hiphop", "ua_rap": "hiphop", "emorap": "hiphop", "lounge_rap": "hiphop", "phonk": "hiphop", "reggaeton": "latin", "afrobeats": "latin",
        "edm": "dance", "house": "dance", "deephouse": "dance", "ukgarage": "dance"}
PROG = {"ua_pop": "pop", "kpop": "pop", "dance_pop": "pop", "synthwave": "pop", "ballad": "ballad", "rock": "rock", "poprock": "rock", "indierock": "rock", "poppunk": "rock", "hardrock": "rock", "metal": "rock", "indie_folk": "folk", "ethno": "folk",
        "rnb": "soul", "lofi": "jazz", "chillout": "bossa", "boombap": "jazz", "hiphop": "soul", "liquid": "bossa", "deephouse": "soul", "house": "disco", "reggaeton": "pop", "afrobeats": "reggae", "cinematic": "ballad", "emorap": "pop"}
MEL = {"ua_poprap": "hiphop", "ua_slap": "edm", "rock": "rock", "poprock": "rock", "hardrock": "rock", "indierock": "rock", "poppunk": "rock", "metal": "rock", "indie_folk": "folk", "ethno": "folk", "afrohouse": "world", "rnb": "soul", "boombap": "soul", "hiphop": "soul", "deephouse": "soul", "liquid": "soul",
       "lofi": "jazz", "chillout": "jazz", "trap": "hiphop", "drill": "hiphop", "ua_rap": "hiphop", "emorap": "hiphop", "phonk": "hiphop", "reggaeton": "world", "afrobeats": "world", "edm": "edm", "house": "edm", "trance": "edm", "dubstep": "edm",
       "future_bass": "edm", "melodic_bass": "edm", "dnb": "edm", "neuro": "edm", "breakbeat": "edm", "techhouse": "edm", "ukgarage": "edm", "synthwave": "edm"}
BASS = {"pop": "pop", "rock8": "rock", "eighths_drive": "rock", "rnb": "soul", "boombap": "soul", "latin": "latin", "disco": "soul"}
STRUM = {"strum": ("folk", "rock"), "gtr_arp": ("folk", "bossa"), "guitar_latin": ("bossa",)}
SHARE = {"form": 0.6, "prog": 0.62, "bass": 0.7, "strum": 0.75}
COLOUR = {"lofi", "chillout", "boombap", "hiphop", "rnb", "liquid", "deephouse"}
from .profiles import adopt as _adopt

for _t in (FORM, PROG, MEL):
    _adopt(_t)
COLOUR = _adopt(COLOUR)
MINOR_ONLY = {"hardrock", "metal", "emorap"}
SPLIT_BASS = {"pop", "disco", "rnb", "ballad", "latin", "rock8", "boombap", "afro"}
ENERGY = {"intro": 0.32, "verse": 0.52, "prechorus": 0.67, "chorus": 0.93, "postchorus": 0.86, "build": 0.66, "drop": 0.97, "breakdown": 0.38, "bridge": 0.55, "outro": 0.3}


def model() -> dict:
    if "m" not in _CACHE:
        try:
            _CACHE["m"] = json.loads(FILE.read_text(encoding="utf-8"))
        except Exception:
            _CACHE["m"] = {}
    return _CACHE["m"]


def roll(seed: int, part: str) -> bool:
    return random.Random(f"{seed}:genre:{part}").random() < SHARE[part]


def melody_table(genre: str) -> dict | None:
    return (model().get("melody") or {}).get(MEL.get(genre) or "")


def _walk(rng: random.Random, fam: dict, total: int) -> list | None:
    a, b, out, left = "S", "S", [], total
    while len(out) < 16:
        row = fam["chain"].get(f"{a} {b}") or {}
        if not row:
            return None
        k = rng.choices(list(row), weights=list(row.values()))[0]
        if k == "E":
            return out if left == 0 else None
        ln = fam["len"][k]
        n = int(rng.choices(list(ln), weights=list(ln.values()))[0])
        if n > left or k == "intro" and out:
            return None
        out.append((k, n))
        left -= n
        a, b = b, k
    return None


def _fair(seq: list, total: int) -> bool:
    ks = [k for k, _ in seq]
    peak = [i for i, k in enumerate(ks) if k in ("chorus", "drop")]
    calm = [k for k in ks if k in ("verse", "breakdown", "bridge", "build")]
    if not peak or not calm or len(ks) > 3 + total // 6:
        return False
    if total >= 44 and len(peak) < 2 or total >= 44 and ks[0] == "bridge":
        return False
    if sum(n for k, n in seq if k in ("chorus", "drop", "postchorus")) > 0.62 * total:
        return False
    if any(n < 4 for k, n in seq if k not in ("intro", "outro", "prechorus")) or any(k in ("prechorus", "build") and i + 1 < len(ks) and ks[i + 1] not in ("chorus", "drop") for i, k in enumerate(ks)):
        return False
    return max(n for _, n in seq) <= max(16, total // 3) and seq[0][1] <= max(8, total // 6)


def form(genre: str, total: int, energy: float, seed: int) -> list | None:
    fam = (model().get("forms") or {}).get(FORM.get(genre) or "")
    if not fam or total < 24 or total > 160 or not roll(seed, "form"):
        return None
    rng = random.Random(f"{seed}:form")
    want = total - total % 2
    for _ in range(6000):
        seq = _walk(rng, fam, want)
        if seq and seq[0][0] not in ("outro", "bridge") and all(k != "outro" for k, _ in seq[:-1]) and all(k != "intro" for k, _ in seq[1:]) and _fair(seq, want):
            break
    else:
        return None
    if total != want:
        seq[-1] = (seq[-1][0], seq[-1][1] + total - want)
    out, seen = [], {}
    for i, (k, n) in enumerate(seq):
        seen[k] = seen.get(k, 0) + 1
        e = ENERGY[k] + (0.05 * min(2, seen[k] - 1) if k in ("verse", "prechorus", "build", "chorus", "drop") else 0)
        e = min(1.0, e)
        out.append({"kind": k, "bars": n, "energy": e if k in ("intro", "outro") else max(0.1, min(1.0, e * (0.75 + 0.5 * energy)))})
    return out


def _parse(p: list, mode: str) -> list | None:
    try:
        return [[T.degree_chord(0, mode, x) for x in bar.split("/")] for bar in p]
    except Exception:
        return None


def _pool(genre: str, mode: str, sec: str, split: bool) -> list:
    key = ("pool", genre, mode, sec, split)
    if key in _CACHE:
        return _CACHE[key]
    src = ((model().get("prog") or {}).get(PROG.get(genre) or "") or {}).get(mode) or {}
    rows = list(src.get(sec) or [])
    if len(rows) < 12:
        rows += list(src.get("any") or [])
    diat = set(T.scale_pcs(0, mode))
    out, seen = [], set()
    for n, p in rows:
        if tuple(p) in seen:
            continue
        seen.add(tuple(p))
        cs = _parse(p, mode)
        if cs is None or not split and any(len(b) > 1 for b in cs):
            continue
        flat = [c for b in cs for c in b]
        kinds = {c[0] for c in flat}
        if len(kinds) < 2 or len(flat) > 6:
            continue
        alien = sum(any(x not in diat for x in T.chord_pcs(*c)) for c in flat)
        if alien > (2 if genre in COLOUR else 1) or sum(c[1] == "dim" for c in flat) > 1:
            continue
        if genre in COLOUR and sum(c[1] in ("7", "maj7", "m7", "m9", "maj9", "6", "m6") for c in flat) < 0.6 * len(flat):
            continue
        out.append((n ** 0.6 * {2: 0.45, 3: 1.0}.get(len(kinds), 1.3), p))
    _CACHE[key] = out
    return out


def _follow(genre: str, mode: str) -> dict:
    key = ("follow", genre, mode)
    if key not in _CACHE:
        big: dict = {}
        for rows in (((model().get("prog") or {}).get(PROG.get(genre) or "") or {}).get(mode) or {}).values():
            for n, p in rows:
                flat = [y for b in p for y in b.split("/")]
                for a, b in zip(flat, flat[1:]):
                    if a != b:
                        big[(a, b)] = big.get((a, b), 0) + n
        _CACHE[key] = big
    return _CACHE[key]


def progressions(genre: str, mode: str, seed: int, bass: str, whole: bool) -> dict | None:
    mode = "minor" if mode == "minor" else "major"
    if genre in MINOR_ONLY and mode != "minor" or not PROG.get(genre) or not roll(seed, "prog"):
        return None
    split = whole and bass in SPLIT_BASS
    rng = random.Random(f"{seed}:prog")
    big = _follow(genre, mode)
    used: list = []

    def pick(sec: str, after: str | None = None) -> list | None:
        rows = [(w, p) for w, p in _pool(genre, mode, sec, split) if p not in used]
        if len(rows) < 3:
            return None
        ws = [w * (1.0 if after is None else 0.15 + big.get((after, p[0].split("/")[0]), 0) ** 0.5) for w, p in rows]
        p = rng.choices([p for _, p in rows], weights=ws)[0]
        used.append(p)
        return p

    out = {}
    for name, sec in (("main", "verse"), ("hook", "chorus"), ("alt", "any"), ("bridge", "bridge")):
        a = pick(sec)
        if a is None:
            return None
        if genre not in ("reggaeton", "emorap", "house", "deephouse", "dance_pop") and rng.random() < 0.45:
            b = pick(sec, a[-1].split("/")[-1])
            if b:
                a = a + b
        out[name] = list(a)
    return out


def bass_pattern(style: str, genre: str, kicks: list, energy: float, kind: str, seed: int, turn: bool) -> list | None:
    fam = BASS.get(style)
    pool = (model().get("bass") or {}).get(fam or "") or []
    if len(pool) < 20 or not roll(seed, "bass"):
        return None
    same = {"postchorus": "chorus", "outro": "intro", "breakdown": "bridge"}.get(kind, kind)
    rng = random.Random(f"{seed}:bass:{same}")
    n = len(pool)
    lo = int(max(0.0, energy - 0.55) * (n - 1))
    hi = max(lo + 12, int(min(1.0, energy + 0.1) * n))
    ks = set(kicks)

    def lock(p):
        on = {x[0] for x in p}
        return (len(on & ks) + 0.5) / (len(ks) + 0.5) - 0.25 * len([x for x in on - ks if x % 2]) / max(1, len(on))

    part = sorted(pool[lo:hi], key=lambda p: -lock(p))[:9]
    main = part[rng.randrange(len(part))]
    if not turn:
        return main
    on = {(x[0], x[2]) for x in main}
    near = sorted((p for p in pool if p is not main), key=lambda p: -len(on & {(x[0], x[2]) for x in p}) / len(on | {(x[0], x[2]) for x in p}))[:4]
    return near[rng.randrange(len(near))]


def strum_pattern(style: str, bpm: float, energy: float, kind: str, seed: int, turn: bool) -> list | None:
    fams = STRUM.get(style)
    if not fams or not roll(seed, "strum"):
        return None
    rng = random.Random(f"{seed}:strum")
    fam = fams[rng.randrange(len(fams))]
    pool = [p for p in (model().get("strum") or {}).get(fam) or [] if 0.66 <= bpm / p["bpm"] <= 1.5]
    thick = lambda p: sum(h[2] for h in p["hits"]) / len(p["hits"])
    pool = [p for p in pool if (thick(p) >= 2.4 if style != "gtr_arp" else thick(p) <= 2.1) and p["hits"][0][0] == 0]
    if len(pool) < 6:
        return None
    pool.sort(key=lambda p: (p["n"], p["hits"]))
    same = {"postchorus": "chorus", "outro": "intro", "breakdown": "bridge", "drop": "chorus"}.get(kind, kind)
    r2 = random.Random(f"{seed}:strum:{same}")
    i = int(max(0.0, min(1.0, energy - 0.1 + r2.uniform(-0.15, 0.15))) * (len(pool) - 1))
    main = pool[i]
    if turn:
        on = {h[0] for h in main["hits"]}
        near = sorted((p for p in pool if p is not main), key=lambda p: -len(on & {h[0] for h in p["hits"]}) / len(on | {h[0] for h in p["hits"]}))[:4]
        main = near[r2.randrange(len(near))]
    return main["hits"]
