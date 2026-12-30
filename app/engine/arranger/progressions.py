from __future__ import annotations

import random

MINOR = {
    "song": ["i VI III VII", "VI VII i III", "i VII VI VII", "i iv VI VII", "i III VII VI", "VI III VII i", "i VI iv VII", "iv VI i VII", "i v VI VII", "VI VII v i", "i VII iv VI", "iv VII III VI", "i VI VII III", "VI iv i VII", "i III iv VI"],
    "sad": ["i VI iv V", "i iv VI V", "i v VI iv", "i VI III VII", "VI VII i i", "iv i VI V", "i iv VII III", "i VII VI V", "VI iv i V", "i III VI iv"],
    "club": ["i VI III VII", "VI VII i i", "i i VI VII", "i VII VI VI", "VI i VII VII", "i III VII VI", "VI VI VII i", "i v VI VII", "iv VI i VII", "i i III VII"],
    "dark": ["i i VI V", "i VI i V", "i i iv VI", "VI VI i i", "i iv i V", "i VII VI V", "VI V i i", "i i VI VII", "iv iv i i", "i VI iv iv", "i v VI V", "VI VII i i"],
    "soul": ["iv VII III VI", "VI v iv i", "iv v i i", "VI VII i v", "i iv VII III", "iv v VI VII", "VI v i VII", "i v iv VII", "iv i v VI", "VI iv v i"],
    "rock": ["i VI III VII", "i VII VI VII", "i III VII iv", "VI VII i i", "i VI VII i", "i iv VI VII", "i VII iv i", "VI III VII i", "i III VI VII"],
}
MAJOR = {
    "song": ["I V vi IV", "vi IV I V", "I vi IV V", "IV I V vi", "I IV vi V", "IV V iii vi", "I iii IV V", "vi V IV V", "I iii vi IV", "IV vi I V", "I ii IV V", "vi IV V I", "IV I ii V", "I V IV IV"],
    "sad": ["vi IV I V", "I iii IV iv", "IV iv I I", "vi iii IV I", "I V vi iii", "IV V vi iii", "ii IV I V", "I vi ii V", "vi V IV iii", "IV I vi V"],
    "club": ["vi IV I V", "IV V vi vi", "I V vi IV", "IV I V vi", "vi vi IV V", "IV IV V vi", "I I vi IV", "IV V iii vi", "vi I IV V"],
    "dark": ["vi vi IV iii", "vi IV vi iii", "vi ii IV iii", "IV iii vi vi", "vi V IV iii", "vi vi ii iii"],
    "soul": ["ii V I vi", "IV iii vi I", "IV iii ii V", "I iii IV iv", "ii iii IV V", "IV V iii vi", "I vi ii V", "IV iii vi V", "vi ii V I", "IV iv iii vi"],
    "rock": ["I V vi IV", "I IV V IV", "I bVII IV I", "vi IV I V", "I vi IV V", "I iii IV V", "IV I V V", "I V IV V", "I IV vi V"],
}
KIND = {"pop": "song", "ballad": "sad", "cine": "sad", "folk": "song", "house": "club", "techno": "club", "trance": "club", "dnb": "club", "dubstep": "dark", "trap": "dark", "rnb": "soul", "lofi": "soul", "rock": "rock", "latin": "song", "afro": "soul"}
NEXT = {"song": "sad", "sad": "song", "club": "song", "dark": "sad", "soul": "song", "rock": "song"}
LEAN = {"VI": 1.4, "IV": 1.4, "iv": 1.1, "vi": 1.2, "i": 1.0, "I": 1.0}


SPLIT = {"club": 0.0, "dark": 0.15, "sad": 0.6, "soul": 0.55}
TURN = {"minor": {"VI": ("VII",), "iv": ("v", "VII"), "i": ("VII", "v"), "III": ("VII",), "VII": ("v",)}, "major": {"IV": ("V",), "I": ("V", "iii"), "vi": ("V", "iii"), "ii": ("V",), "V": ("IV",)}}


def _split(prog: list, mode: str, rng: random.Random) -> list:
    end = prog[-1]
    ways = [t for t in TURN[mode].get(end, ()) if t != prog[0]]
    return prog[:-1] + [f"{end}/{rng.choice(ways)}"] if ways else prog


def loops(arch: str, mode: str, seed: int) -> dict | None:
    if mode not in ("minor", "major"):
        return None
    bank = MINOR if mode == "minor" else MAJOR
    kind = KIND.get(arch, "song")
    rng = random.Random(f"{seed}:{arch}:{mode}:progressions")
    pool = [p.split() for p in bank[kind]]
    more = [p.split() for p in bank[NEXT[kind]]]
    home = "i" if mode == "minor" else "I"
    main = rng.choices(pool, weights=[1.5 if p[0] == home else 0.8 for p in pool])[0]

    def far(a, b):
        return sum(x != y for x, y in zip(a, b))

    ws = [(LEAN.get(p[0], 0.7) * (1.6 if p[0] != main[0] else 0.5)) if far(p, main) >= 2 else 0.0 for p in pool]
    hook = main if arch in ("house", "techno", "trap") and rng.random() < 0.3 or not any(ws) else rng.choices(pool, weights=ws)[0]
    rest = [p for p in pool + more if far(p, hook) >= 2 and far(p, main) >= 1]
    alt = rng.choice(rest)
    bridge = rng.choice([p for p in rest if p != alt and p[0] not in (home, alt[0])] or rest)
    if rng.random() < SPLIT.get(kind, 0.35):
        hook = _split(hook, mode, rng)
    if rng.random() < 0.5 * SPLIT.get(kind, 0.35):
        main = _split(main, mode, rng)
    return {"main": main, "hook": hook, "alt": alt, "bridge": bridge}
