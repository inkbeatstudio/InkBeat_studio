from __future__ import annotations

import re

NOTE_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
ALIASES = {"DB": 1, "D#": 3, "GB": 6, "G#": 8, "A#": 10, "CB": 11, "FB": 4, "E#": 5, "B#": 0}
MODES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "harmonic": [0, 2, 3, 5, 7, 8, 11],
}
QUALITY = {
    "": [0, 4, 7], "m": [0, 3, 7], "7": [0, 4, 7, 10], "maj7": [0, 4, 7, 11], "m7": [0, 3, 7, 10],
    "sus4": [0, 5, 7], "sus2": [0, 2, 7], "dim": [0, 3, 6], "add9": [0, 4, 7, 14], "madd9": [0, 3, 7, 14],
    "m9": [0, 3, 7, 10, 14], "maj9": [0, 4, 7, 11, 14], "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9],
}
LABEL_KIND = {"": "", "m": "m", "7": "7", "maj7": "maj7", "m7": "m7", "sus4": "sus4", "sus2": "sus2", "dim": "dim",
              "add9": "", "madd9": "m", "m9": "m7", "maj9": "maj7", "6": "", "m6": "m"}
ROMAN = {"i": 0, "ii": 1, "iii": 2, "iv": 3, "v": 4, "vi": 5, "vii": 6}


def parse_key(text: str | None, default=(9, "minor")) -> tuple[int, str]:
    if not text:
        return default
    m = re.match(r"\s*([A-Ga-g])([#b]?)\s*(major|minor|maj|min|m|dur|moll)?", str(text))
    if not m:
        return default
    name = (m.group(1).upper() + m.group(2)).upper()
    pc = ALIASES.get(name)
    if pc is None:
        pc = NOTE_NAMES.index(m.group(1).upper() + m.group(2)) if (m.group(1).upper() + m.group(2)) in NOTE_NAMES else NOTE_NAMES.index(m.group(1).upper())
    q = (m.group(3) or "").lower()
    mode = "minor" if q in ("minor", "min", "m", "moll") else "major" if q else default[1]
    return pc % 12, mode


def key_name(tonic: int, mode: str) -> str:
    return f"{NOTE_NAMES[tonic % 12]} {'minor' if mode == 'minor' else 'major'}"


def scale_pcs(tonic: int, mode: str) -> list[int]:
    return [(tonic + s) % 12 for s in MODES.get(mode, MODES["minor"])]


def degree_chord(tonic: int, mode: str, token: str) -> tuple[int, str]:
    t = token.strip()
    m = re.match(r"^(b|#)?([ivIV]+)(.*)$", t)
    if not m:
        raise ValueError(f"bad chord token {token}")
    acc, num, ext = m.groups()
    deg = ROMAN[num.lower()]
    sc = MODES["minor" if mode == "minor" else "major"]
    root = (tonic + sc[deg] + (-1 if acc == "b" else 1 if acc == "#" else 0)) % 12
    upper = num[0].isupper()
    ext = ext or ""
    if ext in ("o", "dim"):
        kind = "dim"
    elif upper:
        kind = {"": "", "7": "7", "maj7": "maj7", "sus4": "sus4", "sus2": "sus2", "add9": "add9", "maj9": "maj9", "6": "6"}.get(ext, "")
    else:
        kind = {"": "m", "7": "m7", "9": "m9", "add9": "madd9", "6": "m6"}.get(ext, "m")
    return root, kind


def chord_pcs(root: int, kind: str) -> list[int]:
    return [(root + i) % 12 for i in QUALITY.get(kind, QUALITY[""])]


def chord_label(root: int, kind: str) -> tuple[str, str]:
    k = LABEL_KIND.get(kind, "")
    return NOTE_NAMES[root % 12] + k, k


def voice(root: int, kind: str, prev: list[int] | None, lo: int = 52, hi: int = 76, size: int = 4) -> list[int]:
    ivs = QUALITY.get(kind, QUALITY[""])
    if len(ivs) > size > 3:
        ivs = [i for i in ivs if i != 7]
    pcs = [(root + i) % 12 for i in ivs]
    if len(pcs) < size:
        pcs = pcs + [pcs[0]]
    pcs = pcs[:size]
    cands = []
    for inv in range(len(pcs)):
        order = pcs[inv:] + pcs[:inv]
        for base in range(lo - 12, hi):
            if base % 12 != order[0]:
                continue
            notes = [base]
            for pc in order[1:]:
                n = notes[-1] + 1
                while n % 12 != pc:
                    n += 1
                notes.append(n)
            if notes[0] >= lo and notes[-1] <= hi:
                cands.append(notes)
    if not cands:
        base = lo + ((root - lo) % 12)
        return sorted(base + i for i in ivs[:size])
    if not prev:
        mid = (lo + hi) / 2
        return min(cands, key=lambda v: abs(sum(v) / len(v) - mid) + 0.3 * (v[-1] - v[0]))

    def cost(v):
        pv = sorted(prev)
        a = sorted(v)
        moves = sum(min(abs(x - y) for y in pv) for x in a)
        top = abs(a[-1] - pv[-1])
        return moves + 0.6 * top + 0.15 * (a[-1] - a[0])
    return min(cands, key=cost)


def nearest(pitch: float, pcs: list[int], lo: int = 0, hi: int = 127) -> int:
    best, bd = None, 1e9
    for n in range(max(0, lo), min(127, hi) + 1):
        if n % 12 in pcs:
            d = abs(n - pitch)
            if d < bd:
                best, bd = n, d
    return int(best if best is not None else max(lo, min(hi, round(pitch))))
