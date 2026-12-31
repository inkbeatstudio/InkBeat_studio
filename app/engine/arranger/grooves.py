from __future__ import annotations

NOTE = {"k": 36, "s": 38, "c": 39, "h": 42, "o": 46, "y": 51, "r": 37, "x": 49, "t1": 50, "t2": 47, "t3": 45, "t4": 43, "g": 38}
PERC = {"shaker": 70, "tamb": 54, "cowbell": 56, "conga_hi": 63, "conga_lo": 64, "conga": 63, "rim": 37, "snap": 39, "clave": 75,
        "woodblock": 76, "triangle": 81, "thump": 41, "log": 77, "bongo": 60}

OWN = {
    "ballad": {"gb": None, "perc": "tamb", "pats": [
        {"k": "x.......x.x.....|x.......x.......", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
        {"k": "x.......x.......|x.....x.x.......", "s": "....x.......x...|....x.......x..x", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
               "soft": {"k": "x.......x.......", "r": "....x.......x..."}},
    "folk": {"gb": None, "perc": "tamb", "pats": [
        {"k": "x.......x.......|x.......x.x.....", "s": "....x.......x...|....x.......x...", "h": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx", "p": "....x.......x...|....x.......x..."}],
             "soft": {"k": "x.......x.......", "p": "x.x.x.x.x.x.x.x."}},
    "techhouse": {"gb": "house", "perc": "rim", "extra": {"p": "...x..x....x..x.|.x....x..x....x."}},
    "afrohouse": {"gb": "house", "perc": "conga_hi", "extra": {"p": "x..x..x...x.x...|x..x..x.x...x..."}},
    "garage": {"gb": None, "perc": "shaker", "pats": [
        {"k": "x.........x.....|x......x..x.....", "s": "....x.......x...|....x.......x...", "h": "..x...x...x...x.|..x...x...x.x.x.", "p": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
        {"k": "x.........x..x..|x.........x.....", "c": "....x.......x...|....x.......x...", "h": "..x...x...x...x.|..x..xx...x...x.", "p": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}]},
    "halftime": {"gb": None, "perc": "shaker", "pats": [
        {"k": "x.........x.....|x.x.......x.....", "s": "........x.......|........x.......", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.xxx.", "o": "..............x.|................"},
        {"k": "x..x......x.....|x.........x..x..", "c": "........x.......|........x.....x.", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.xxx.x."}]},
    "breaks": {"gb": None, "perc": "shaker", "pats": [
        {"k": "x.........x.....|..x.......x.....", "s": "....x.......x...|....x..x....x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.", "o": "..............x.|..............x."},
        {"k": "x.x.......x.....|..x...x...x.....", "s": "....x.......x..x|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.xxx."}]},
    "hardrock": {"gb": None, "perc": "tamb", "pats": [
        {"k": "x.......x.x.....|x.......x.x.....", "s": "....x.......x...|....x.......x...", "o": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
        {"k": "x.x.....x.x.....|x.x.....x...x.x.", "s": "....x.......x...|....x.......x...", "y": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
                 "soft": {"k": "x.......x.......", "h": "x.x.x.x.x.x.x.x."}},
    "indierock": {"gb": None, "perc": "tamb", "pats": [
        {"k": "x...x...x...x...|x...x...x...x...", "s": "....x.......x...|....x.......x...", "h": "..x...x...x...x.|..x...x...x...x."},
        {"k": "x.....x.x.......|x.....x.x...x...", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
                  "soft": {"k": "x.......x.......", "r": "....x.......x..."}},
    "punk": {"gb": None, "perc": "tamb", "pats": [
        {"k": "x.......x.......|x.......x.x.....", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
        {"k": "x...x...x...x...|x...x...x...x...", "s": "..x...x...x...x.|..x...x...x...x.", "y": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
             "soft": {"k": "x.......x.......", "h": "x.x.x.x.x.x.x.x."}},
    "metal": {"gb": None, "perc": "tamb", "pats": [
        {"k": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.", "s": "....x.......x...|....x.......x...", "y": "x...x...x...x...|x...x...x...x..."},
        {"k": "xxxxxxxxxxxxxxxx|xxxxxxxxxxxxxxxx", "s": "....x.......x...|....x.......x...", "o": "x...x...x...x...|x...x...x...x..."}],
              "soft": {"k": "x.......x.......", "y": "x...x...x...x..."}},
    "trap_slow": {"gb": "trap", "perc": "snap"},
    "chill": {"gb": "lofi", "perc": "shaker"},
    "oldschool": {"gb": "boombap", "perc": "tamb"},
    "newschool": {"gb": "trap", "perc": "rim"},
    "rave": {"gb": "dnb", "perc": "shaker"},
    "trapdnb": {"gb": "dnb", "perc": "rim"},
    "drumstep": {"gb": "dnb", "perc": "shaker"},
    "cine": {"gb": "cinematic", "perc": "thump"},
}

STYLE_GB = {"pop": "pop", "house": "house", "techno": "techno", "trap": "trap", "drill": "drill", "phonk": "phonk", "boombap": "boombap", "hiphop": "boombap", "lofi": "lofi",
            "rnb": "rnb", "dnb": "dnb", "dembow": "reggaeton", "afro": "afrobeat", "synthwave": "synthwave", "rock": "rock", "jazz": "jazz"}


HUMAN = {"rock": ("rock",), "hardrock": ("rock", "halftime"), "indierock": ("indie", "rock"), "punk": ("punk",), "ballad": ("pop", "soul"),
         "folk": ("country", "pop"), "boombap": ("hiphop",), "hiphop": ("hiphop",), "lofi": ("hiphop",), "rnb": ("soul", "hiphop"), "breaks": ("funk",), "oldschool": ("funk",), "chill": ("pop", "soul")}
HUMAN_HALF = {"pop": ("pop", "funk"), "dnb": ("break",), "metal": ("metal",)}
LOOPS = {"trap": ("trap",), "trap_slow": ("trap_slow",), "house": ("house", "edm", "trance"), "techhouse": ("house",), "techno": ("techno",), "synthwave": ("synthwave",),
         "dnb": ("dnb",), "halftime": ("halftime",), "breaks": ("breaks",), "garage": ("garage", "breaks"), "dembow": ("dembow",), "afro": ("afro",), "drill": ("drill",),
         "phonk": ("phonk",), "boombap": ("boombap", "lofi"), "hiphop": ("boombap", "trap_slow"), "lofi": ("lofi",), "chill": ("lofi",), "pop": ("pop",),
         "afrohouse": ("house",), "cine": ("cine",)}
LOOP_FIRST = {"breaks": 0.6, "boombap": 0.5, "lofi": 0.6, "chill": 0.4}
LOOP_SHARE = 0.75
SHARE = {"cine": 0.45, "drill": 0.55}
HUMAN_SOFT = {"h": [], "y": [], "r": []}


def _breaks(lib: dict) -> list:
    out = []
    for w in lib.get("funk", []) + lib.get("soul", []):
        k, s = {int(h[0]) for h in w["lanes"].get("k", [])}, {int(h[0]) for h in w["lanes"].get("s", []) if h[1] >= 60}
        if 0 in k and {4, 12, 20} <= s and len(s) <= 9 and 3 <= len(k) <= 8 and not {4, 12} & k and any(x % 4 for x in k):
            out.append({**w, "bpm": 172})
    return out


def _gmd() -> dict:
    import json
    from pathlib import Path

    if "gmd" not in _CACHE:
        try:
            _CACHE["gmd"] = json.loads((Path(__file__).resolve().parent.parent / "data" / "gmd_grooves.json").read_text(encoding="utf-8"))["families"]
        except Exception:
            _CACHE["gmd"] = {}
        from . import genremodel as GM

        _CACHE["gmd"] = {**_CACHE["gmd"], **{k: v for k, v in (GM.model().get("drums") or {}).items() if len(v) >= 12}, "break": _breaks(_CACHE["gmd"])}
    return _CACHE["gmd"]


_CACHE: dict = {}


def _as_pats(cand: list, bpm: float) -> list:
    import math

    near = [w for w in cand if 0.72 <= bpm / w["bpm"] <= 1.4]
    if len(near) < 8:
        near = sorted(cand, key=lambda w: abs(math.log(bpm / w["bpm"])))[:12]
    out = []
    for w in near:
        q, vel, off = {}, {}, {}
        for lane, hs in w["lanes"].items():
            st = [["."] * 16, ["."] * 16]
            vv = [[0] * 16, [0] * 16]
            oo = [[0.0] * 16, [0.0] * 16]
            for step, v, o in hs:
                bi, i = divmod(int(step), 16)
                st[bi][i] = "x"
                vv[bi][i] = int(v)
                oo[bi][i] = float(o)
            q[lane] = ["".join(x) for x in st]
            vel[lane] = vv
            off[lane] = oo
        q["_vel"], q["_off"] = vel, off
        out.append((sum(len(h) for h in w["lanes"].values()), q))
    out.sort(key=lambda x: x[0])
    return [q for _, q in out]


def _loops() -> dict:
    import json
    from pathlib import Path

    if "loops" not in _CACHE:
        try:
            _CACHE["loops"] = json.loads((Path(__file__).resolve().parent.parent / "data" / "loop_grooves.json").read_text(encoding="utf-8"))["families"]
        except Exception:
            _CACHE["loops"] = {}
    return _CACHE["loops"]


def _layer(style: str) -> list:
    from .. import genrebank

    if style not in ("phonk", "afro", "dembow"):
        return []
    g = next((x for x in genrebank.GENRES if x["id"] == STYLE_GB[style]), None)
    return [p["p"].split("|") for p in (g or {}).get("pats") or [] if p.get("p")]


def loop_pats(style: str, bpm: float, num: int, seed: int | None) -> list:
    import random

    cand = [w for f in LOOPS.get(style, ()) for w in _loops().get(f, [])]
    if len(cand) < 7 or num != 4 or not bpm or seed is None or random.Random(f"{seed}:loops").random() > SHARE.get(style, LOOP_SHARE):
        return []
    pats = _as_pats(cand, bpm)
    extra = (OWN.get(style) or {}).get("extra") or {}
    layer = _layer(style)
    for k, p in enumerate(pats):
        if layer and "p" not in p:
            p["p"] = list(layer[k % len(layer)])
    for p in pats:
        for lane, v in extra.items():
            p[lane] = v.split("|")
    return pats


def human_pats(style: str, bpm: float, num: int = 4, seed: int | None = None) -> list:
    fams = HUMAN.get(style) or (HUMAN_HALF.get(style) if seed is not None and (int(seed) * 2654435761 >> 7) & 1 else None)
    if not fams or num != 4 or not bpm:
        return []
    lib = _gmd()
    cand = [w for f in fams for w in lib.get(f, [])]
    if not cand:
        return []
    return _as_pats(cand, bpm)


def lanes(style: str, bpm: float | None = None, num: int = 4, seed: int | None = None) -> dict:
    from .. import genrebank

    import random

    from . import beatbook as BB

    book = BB.pats(style, seed) if num == 4 and seed is not None else None
    if book:
        own = OWN.get(style) or {}
        g = next((x for x in genrebank.GENRES if x["id"] == (STYLE_GB.get(style) or own.get("gb"))), None) or {}
        kind = own.get("perc") or (g.get("perc") or ["shaker"])[0]
        return {"pats": book, "perc": kind, "perc_note": PERC.get(kind, 70), "soft": HUMAN_SOFT if style in HUMAN else None, "human": True, "book": True}
    first = LOOP_FIRST.get(style, 0) > random.Random(f"{seed}:first").random() if seed is not None else False
    hp = [] if first and loop_pats(style, bpm or 0, num, seed) else human_pats(style, bpm or 0, num, seed)
    if hp:
        own = OWN.get(style) or {}
        return {"pats": hp, "perc": own.get("perc", "tamb"), "perc_note": PERC.get(own.get("perc", "tamb"), 54), "soft": HUMAN_SOFT, "human": True}

    lp = loop_pats(style, bpm or 0, num, seed)
    own = OWN.get(style)
    gid = STYLE_GB.get(style) or (own or {}).get("gb")
    pats, perc = [], (own or {}).get("perc", "shaker")
    if own and own.get("pats"):
        pats = own["pats"]
    elif gid:
        g = next((x for x in genrebank.GENRES if x["id"] == gid), None)
        if g:
            pats = [dict(p) for p in g["pats"]]
            perc = (own or {}).get("perc") or (g.get("perc") or ["shaker"])[0]
    if not pats:
        g = next(x for x in genrebank.GENRES if x["id"] == "pop")
        pats = [dict(p) for p in g["pats"]]
    if own and own.get("extra"):
        pats = [{**p, **own["extra"]} for p in pats]
    clean = []
    for p in pats:
        q = {}
        for lane, s in p.items():
            bars = s.split("|")
            if len(bars) == 1:
                bars = bars * 2
            q[lane] = [b.ljust(16, ".")[:16] for b in bars[:2]]
        clean.append(q)
    if lp:
        return {"pats": lp, "perc": perc, "perc_note": PERC.get(perc, 70), "soft": None, "human": True, "loops": True}
    soft = (own or {}).get("soft")
    return {"pats": clean, "perc": perc, "perc_note": PERC.get(perc, 70), "soft": soft}


GHOST_STYLES = ("pop", "rock", "hardrock", "indierock", "punk", "folk", "ballad", "rnb", "boombap", "hiphop", "lofi", "breaks", "garage", "dnb", "liquid", "afro", "afrohouse", "latin", "chill", "halftime")
STRAIGHT = ("house", "techno", "techhouse", "trance", "edm", "synthwave")


def _put(bar: str, i: int, ch: str = "x") -> str:
    return bar[:i] + ch + bar[i + 1:]


def _mutate_human(p: dict, rng, style: str | None) -> dict:
    q = {k: (list(v) if not k.startswith("_") else {ln: [list(a) for a in arr] for ln, arr in v.items()}) for k, v in p.items()}
    vel, off = q["_vel"], q["_off"]
    k = q.get("k")
    sn = q.get("s") or ["." * 16, "." * 16]
    if k and rng.random() < 0.55:
        bi = 1 if rng.random() < 0.7 else 0
        free = [i for i in (3, 6, 7, 10, 11, 14, 15) if k[bi][i] == "." and sn[bi][i] == "." and k[bi][i - 1] == "."]
        if free:
            i = rng.choice(free)
            k[bi] = _put(k[bi], i)
            hv = [v for arr in vel["k"] for v in arr if v]
            vel["k"][bi][i] = int(sorted(hv)[len(hv) // 2] * 0.85) if hv else 80
            off["k"][bi][i] = 0.0
    if style in GHOST_STYLES and "s" in q and rng.random() < 0.5:
        g = ["." * 16, "." * 16]
        vel["g"] = [[0] * 16, [0] * 16]
        off["g"] = [[0.0] * 16, [0.0] * 16]
        for bi in range(2):
            cand = [i for i in (3, 6, 7, 9, 11, 14, 15) if q["s"][bi][i] == "." and (not k or k[bi][i] == ".")]
            for i in rng.sample(cand, min(len(cand), rng.choice((1, 1, 2)))):
                g[bi] = _put(g[bi], i)
                vel["g"][bi][i] = rng.randint(26, 40)
                off["g"][bi][i] = round(rng.uniform(-0.12, 0.12), 2)
        q["g"] = g
    return q


def mutate(groove: dict, rng, style: str | None) -> dict:
    if groove.get("book") or groove.get("human") and style in STRAIGHT:
        return groove
    if groove.get("human"):
        return {**groove, "pats": [_mutate_human(p, rng, style) for p in groove["pats"]]}
    pats = []
    for p in groove["pats"]:
        q = {k: list(v) for k, v in p.items()}
        k = q.get("k")
        sn = q.get("s") or q.get("c") or ["." * 16, "." * 16]
        if k and style not in STRAIGHT:
            if rng.random() < 0.55:
                bi = 1 if rng.random() < 0.7 else 0
                free = [i for i in (3, 6, 7, 10, 11, 14, 15) if k[bi][i] == "." and sn[bi][i] == "." and (i == 0 or k[bi][i - 1] == ".")]
                if free:
                    k[bi] = _put(k[bi], rng.choice(free))
            if rng.random() < 0.25:
                bi = rng.randrange(2)
                hits = [i for i, c in enumerate(k[bi]) if c != "." and i not in (0, 8)]
                if len([c for c in k[bi] if c != "."]) > 2 and hits:
                    k[bi] = _put(k[bi], rng.choice(hits), ".")
        if style in GHOST_STYLES and "s" in q and rng.random() < 0.5:
            g = ["." * 16, "." * 16]
            for bi in range(2):
                cand = [i for i in (3, 6, 7, 9, 11, 14, 15) if q["s"][bi][i] == "." and (not k or k[bi][i] == ".")]
                for i in rng.sample(cand, min(len(cand), rng.choice((1, 1, 2)))):
                    g[bi] = _put(g[bi], i)
            q["g"] = g
        h = q.get("h")
        if h and style not in ("trap", "trap_slow", "drill", "phonk") and rng.random() < 0.3:
            dense = sum(c != "." for c in h[0]) >= 12
            if dense:
                q["h"] = [_put(_put(x, 6, "."), 14, ".") for x in h]
            elif sum(c != "." for c in h[0]) <= 8:
                q["h"] = [_put(x, 15) for x in h]
        pats.append(q)
    return {**groove, "pats": pats}
