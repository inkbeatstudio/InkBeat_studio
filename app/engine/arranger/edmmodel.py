from __future__ import annotations

import json
import random
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "data" / "edm_model.json"
_CACHE: dict = {}
CHORDS = {"stab_sparse": (0, 6), "stab_offbeat": (2, 6, 10, 14), "stab_disco": (0, 3, 6, 10, 12), "supersaw": (0, 3, 6, 8, 11, 14), "futurebass": (0, 3, 6, 10, 12), "piano_house": (0, 3, 6, 10, 12), "rhodes_house": (0, 6, 10)}
BASS = {"offbeat": (2, 6, 10, 14), "edm": (0, 2, 4, 6, 8, 10, 12, 14), "techhouse": (0, 3, 6, 10, 11, 14), "garage": (0, 6, 10, 14), "disco": (0, 2, 4, 6, 8, 10, 12, 14)}
SHARE = 0.75


def cells() -> list:
    if "c" not in _CACHE:
        try:
            _CACHE["c"] = json.loads(FILE.read_text(encoding="utf-8"))["cells"]
        except Exception:
            _CACHE["c"] = []
    return _CACHE["c"]


def ranked(part: str, canon: tuple) -> list:
    k = (part, canon)
    if k not in _CACHE:
        want = set(canon) | {x + 16 for x in canon}
        out, seen = [], set()
        for c in cells():
            on = frozenset(x[0] for x in c[part])
            if on in seen or not {i for i in on if i < 16} or not {i for i in on if i >= 16}:
                continue
            seen.add(on)
            j = len(want & on) / len(want | on)
            if 0.34 <= j < 1.0:
                out.append((j, len(on), c[part]))
        out.sort(key=lambda x: (-x[0], x[1], x[2]))
        _CACHE[k] = out[:24]
    return _CACHE[k]


def pattern(part: str, style: str, kind: str, energy: float, seed: int, turn: bool) -> list | None:
    canon = (CHORDS if part == "c" else BASS).get(style)
    if canon is None:
        return None
    pool = ranked(part, canon)
    if len(pool) < 4 or random.Random(f"{seed}:edm:{part}").random() > SHARE:
        return None
    same = {"postchorus": "drop", "chorus": "drop", "outro": "intro"}.get(kind, kind)
    rng = random.Random(f"{seed}:{part}:{same}")
    by = sorted(pool, key=lambda x: x[1])
    lo = int(max(0.0, energy - 0.45) * (len(by) - 1))
    part_pool = by[lo:max(lo + 4, int(min(1.0, energy + 0.25) * len(by)))]
    main = rng.choices(part_pool, weights=[x[0] ** 2 for x in part_pool])[0]
    if not turn:
        return main[2]
    on = {x[0] for x in main[2]}
    near = sorted((x for x in pool if x is not main), key=lambda x: -len(on & {q[0] for q in x[2]}) / len(on | {q[0] for q in x[2]}))[:4]
    return near[rng.randrange(len(near))][2] if near else main[2]


def bar_of(pat: list, half: int) -> list:
    out = []
    for i, x in enumerate(pat):
        if x[0] // 16 != half:
            continue
        nxt = pat[i + 1][0] if i + 1 < len(pat) else 32
        out.append((x[0] % 16, max(1, min(x[1], nxt - x[0], 16 - x[0] % 16)), *x[2:]))
    return out
