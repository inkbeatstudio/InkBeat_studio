from __future__ import annotations

import copy
import re

from . import profiles as PR

DARK_WORDS = ("темн", "похмур", "зловіс", "моторош", "містич", "готич", "нічн", "тривожн", "депресив", "dark", "gloomy", "sinister", "ominous", "moody", "evil", "haunting", "midnight")
LOW_WORDS = ("низьк", "низько", "глибок", "low register", "deep and low")
BRIGHT_WORDS = ("світл", "радісн", "весел", "сонячн", "щаслив", "яскрав", "bright", "happy", "sunny", "joyful", "uplifting")
RAP = {"trap"}
CLUB = {"house", "techno", "trance", "dnb", "dubstep"}
gm, syn = PR.gm, PR.syn
CELLO, PIANO, HORN, LOWSTR = PR.CELLO, PR.PIANO, PR.HORN, gm(49, 0, "Slow Strings")
DARK = {
    "rap": {"lead": [CELLO, syn("Касетний хор"), PR.VIOLIN, syn("Дрилл-стрінги"), PIANO], "chords": [PIANO, gm(4, 0, "Tine Electric Piano"), PR.CLEAN, PIANO], "pad": [syn("Темний пад"), LOWSTR, gm(52, 0, "Concert Choir")],
            "counter": [CELLO, LOWSTR]},
    "club": {"lead": [syn("Синк-лід"), PR.VOX, syn("Синтвейв-лід")], "pad": [syn("Темний пад"), syn("Темний дрон")], "arp": [syn("Плак-бас"), syn("Теплі клавіші"), syn("Полісинт 80-х")]},
    "live": {"lead": [CELLO, PIANO, HORN, PR.CLEAN], "pad": [LOWSTR, syn("Темний пад")], "counter": [CELLO], "arp": [PR.NYLON, PIANO]},
}
CAP = {"dark": {"chords": 67, "pad": 62, "arp": 69, "counter": 60}, "low": {"chords": 69, "pad": 64, "arp": 71, "counter": 64}}
for _bank in DARK.values():
    for _role in _bank:
        _bank[_role] = PR.analog(_bank[_role])
FLOOR = {"chords": 43, "pad": 45, "arp": 48, "counter": 43}
SHIFT = {"dark": -8, "low": -7, "bright": 2}


def parse(text: str) -> str | None:
    low = re.sub(r"deep\s+house|діп[\s-]*хаус|глибок\w*\s+хаус", " ", (text or "").lower())
    hit = lambda ws: any(re.search(r"(?<!\w)(?<!не )" + re.escape(w), low) for w in ws)
    if hit(DARK_WORDS):
        return "dark"
    if hit(LOW_WORDS) and not re.search(r"низьк\w*\s+(?:темп|якіст|гучн)", low):
        return "low"
    if hit(BRIGHT_WORDS):
        return "bright"
    return None


def group(arch: str) -> str:
    return "rap" if arch in RAP else "club" if arch in CLUB else "live"


KEEP = {"phonk": ("lead", "chords")}


def tint(prof: dict, mood: str | None, genre: str = "") -> dict:
    if mood != "dark":
        return prof
    g = group(prof["arch"])
    alts = dict(prof.get("alts") or {})
    for role, bank in DARK[g].items():
        if role in KEEP.get(genre, ()):
            continue
        if role not in prof["inst"] or role == "lead" and prof["arch"] in ("rock",) or role == "chords" and prof["arch"] == "rock":
            continue
        if g == "live" and role == "pad" and prof["arch"] == "rock":
            continue
        alts[role] = copy.deepcopy(bank)
        prof["inst"][role] = copy.deepcopy(bank[0])
    prof["alts"] = alts
    if g == "rap" or prof["arch"] in ("pop", "rnb", "latin", "ballad", "cine"):
        prof["prog"] = {"minor": "dark_minor", "major": "dark_minor"}
    prof["modes"] = ("minor",)
    prof["keys"] = [k for k in prof["keys"] if k.endswith("minor")] or ["C minor", "D minor", "F minor"]
    return prof


def profile(genre: str, mood: str | None) -> dict:
    return tint(PR.get(genre), mood, genre)


def span(lo: int, hi: int, mood: str | None) -> tuple[int, int]:
    d = SHIFT.get(mood or "", 0)
    return max(48, lo + d), max(60, hi + d)


def fold(notes: list, role: str, mood: str | None) -> list:
    cap = (CAP.get(mood or "") or {}).get(role)
    if not cap:
        return notes
    low = FLOOR[role]
    if role in ("arp", "counter"):
        tops = [n[2] for n in notes]
        d = 0
        while tops and max(tops) - d > cap and min(tops) - d - 12 >= low:
            d += 12
        return [[a, b, p - d, v] for a, b, p, v in notes]
    out = []
    for a, b, p, v in notes:
        while p > cap and p - 12 >= low:
            p -= 12
        out.append([a, b, p, v])
    return out
