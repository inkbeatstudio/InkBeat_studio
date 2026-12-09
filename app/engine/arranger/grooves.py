from __future__ import annotations

NOTE = {"k": 36, "s": 38, "c": 39, "h": 42, "o": 46, "y": 51, "r": 37, "x": 49, "t1": 50, "t2": 47, "t3": 45, "t4": 43}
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
