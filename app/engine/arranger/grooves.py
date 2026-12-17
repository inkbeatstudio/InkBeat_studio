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
    "cine": {"gb": "cinematic", "perc": "thump"},
}

STYLE_GB = {"pop": "pop", "house": "house", "techno": "techno", "trap": "trap", "drill": "drill", "phonk": "phonk", "boombap": "boombap", "lofi": "lofi",
            "rnb": "rnb", "dnb": "dnb", "dembow": "reggaeton", "afro": "afrobeat", "synthwave": "synthwave", "rock": "rock", "jazz": "jazz"}


def lanes(style: str) -> dict:
    from .. import genrebank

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
    soft = (own or {}).get("soft")
    return {"pats": clean, "perc": perc, "perc_note": PERC.get(perc, 70), "soft": soft}


GHOST_STYLES = ("pop", "rock", "hardrock", "indierock", "folk", "ballad", "rnb", "boombap", "lofi", "breaks", "garage", "dnb", "liquid", "afro", "afrohouse", "latin", "chill", "halftime")
STRAIGHT = ("house", "techno", "techhouse", "trance", "edm", "synthwave")


def _put(bar: str, i: int, ch: str = "x") -> str:
    return bar[:i] + ch + bar[i + 1:]


def mutate(groove: dict, rng, style: str | None) -> dict:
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
