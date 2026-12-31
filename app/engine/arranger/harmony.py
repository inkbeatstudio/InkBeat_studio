from __future__ import annotations

import random

from . import genremodel as GM
from . import popmodel as PM
from . import progressions as PG
from . import theory as T
from . import tunemodel as TM
from .profiles import PROG

LOOPS, LOOPS_COLOUR = 0.8, 0.45
WRITTEN, WRITTEN_OWN = 0.9, 0.35
SOULFUL = ("hiphop", "boombap", "hiphop_old")
SECTION_PROG = {"intro": 0, "verse": 0, "prechorus": 2, "build": 2, "chorus": 1, "postchorus": 1, "drop": 1, "breakdown": 2, "bridge": 3, "outro": 0}


SUBS = {
    "minor": {"VI": ["iv"], "VII": ["v"], "III": ["VII"], "iv": ["VI"]},
    "major": {"IV": ["ii"], "vi": ["iii"], "V": ["iii"], "iii": ["V"]},
}
COLOURS = {
    "minor": {(0, "m"): ("m7", "madd9", "m9"), (5, "m"): ("m7", "m9", "madd9"), (7, "m"): ("m7",), (3, ""): ("maj7", "add9"), (8, ""): ("maj7", "add9", "maj9"), (10, ""): ("add9", "7")},
    "major": {(0, ""): ("add9", "maj7"), (2, "m"): ("m7", "m9"), (4, "m"): ("m7",), (5, ""): ("maj7", "add9", "maj9"), (7, ""): ("add9", "7"), (9, "m"): ("m7", "madd9", "m9")},
}
RICH = {"rnb": 0.95, "lofi": 0.95, "ballad": 0.65, "house": 0.75, "pop": 0.6, "trap": 0.55, "afro": 0.75, "latin": 0.45, "cine": 0.45, "dnb": 0.6, "dubstep": 0.5, "trance": 0.4, "techno": 0.35, "folk": 0.4}
PLAIN = {"power", "strum"}


def enrich(chords: list, tonic: int, mode: str, arch: str, style: str, seed: int) -> None:
    p = 0.0 if style == "power" else RICH.get(arch, 0.0) * (0.6 if style in PLAIN else 1.0)
    table = COLOURS.get(mode)
    if not p or not table:
        return
    rng = random.Random(f"{seed}:colour")
    pick = {k: rng.choice(v if arch in ("rnb", "lofi", "house", "afro") else v[:2]) if rng.random() < p else k[1] for k, v in table.items()}
    for c in chords:
        k = ((c["root"] - tonic) % 12, c["quality"])
        if k in pick:
            c["quality"] = pick[k]


BORROW = {"minor": ("V", 0.25), "major": ("iv", 0.18)}


def vary(prog: list, mode: str, rng: random.Random) -> list:
    out = list(prog)
    m = "minor" if mode == "minor" else "major"
    if len(out) >= 4 and rng.random() < 0.3:
        k = rng.randrange(1, len(out))
        if out[k] not in ("V", "ii°"):
            out = out[k:] + out[:k]
    if rng.random() < 0.4:
        idx = [i for i in range(1, len(out)) if out[i] in SUBS[m]]
        if idx:
            i = rng.choice(idx)
            out[i] = rng.choice(SUBS[m][out[i]])
    tok, p = BORROW[m]
    if rng.random() < p and tok not in out:
        if m == "minor":
            out[-1] = tok
        elif "IV" in out:
            j = max(i for i, x in enumerate(out) if x == "IV")
            if j == len(out) - 1 or len(out) >= 4:
                out[j] = tok
    return out


def choose_progressions(profile: dict, mode: str, rng: random.Random, learned: dict | None = None) -> dict:
    bank = [vary(p, mode, rng) for p in PROG[profile["prog"]["minor" if mode == "minor" else "major"]]]
    if profile["prog"]["minor" if mode == "minor" else "major"] in PM.LEARNED_PROGS and PM.model():
        for i in range(len(bank)):
            if rng.random() < 0.5:
                bank[i] = PM.pick_progression(mode, rng, bank) or bank[i]
    order = list(range(len(bank)))
    rng.shuffle(order)
    picks = {}
    main = bank[order[0]]
    hook = bank[order[1 % len(bank)]]
    alt = bank[order[2 % len(bank)]]
    br = bank[order[3 % len(bank)]] if len(bank) > 3 else list(reversed(alt))
    if learned:
        main, hook, alt, br = learned["main"], learned["hook"], learned["alt"], learned["bridge"]
    for kind, idx in SECTION_PROG.items():
        picks[kind] = [main, hook, alt, br][idx]
    if profile.get("form") in ("club", "bass"):
        picks["intro"] = picks["drop"]
        picks["outro"] = picks["drop"]
        picks["breakdown"] = picks["drop"] if rng.random() < 0.6 else picks["breakdown"]
        picks["build"] = picks["drop"]
    return picks


def build_chords(sections: list[dict], profile: dict, tonic: int, mode: str, bpb: int, ppq: int, rng: random.Random, locked: list | None = None, genre: str = "", seed: int = 0, bpm: float = 0, cycles: list | None = None) -> list[dict]:
    if locked:
        return [dict(c) for c in locked]
    learned = GM.progressions(genre, mode, seed, str(profile.get("bass")), bpb == 4) if genre else None
    if genre and bpb == 4 and random.Random(f"{seed}:loops").random() < (LOOPS_COLOUR if learned and genre in TM.COLOURED else LOOPS):
        learned = TM.loops(genre, mode, seed, cycles) or learned
    if genre and bpb == 4 and random.Random(f"{seed}:written").random() < (WRITTEN_OWN if cycles else WRITTEN):
        learned = PG.loops("rnb" if genre in SOULFUL else str(profile.get("arch")), mode, seed) or learned
    picks = choose_progressions(profile, mode, rng, learned)
    hr = max(1, int(profile.get("hr") or 1))
    if learned:
        hr = 2 if bpm >= 150 and profile.get("arch") != "rock" or bpm >= 116 and profile.get("drums") in ("trap", "drill", "dnb", "dubstep", "phonk") else 1
    bar = bpb * ppq
    out = []
    for s in sections:
        prog = picks.get(s["kind"]) or picks["verse"]
        n = s["bars"]
        span = hr if n >= len(prog) * hr else max(1, n // max(1, len(prog)))
        if n < len(prog):
            span = 1
        b = 0
        i = 0
        while b < n:
            tok = prog[i % len(prog)]
            pair = tok.split("/")
            root, kind = T.degree_chord(tonic, mode, pair[0])
            ln = min(span, n - b)
            if s["kind"] in ("prechorus", "build") and b + ln >= n and ln >= 1 and mode == "minor" and profile.get("form") not in ("club", "bass"):
                root, kind = T.degree_chord(tonic, mode, "V")
                pair = pair[:1]
            st = (s["start_bar"] + b) * bar
            end = st + ln * bar
            if len(pair) > 1:
                r2, k2 = T.degree_chord(tonic, mode, pair[1])
                out.append({"start_tick": st, "end_tick": end - bar // 2, "root": root, "quality": kind, "section": s["id"]})
                st, root, kind = end - bar // 2, r2, k2
            out.append({"start_tick": st, "end_tick": end, "root": root, "quality": kind, "section": s["id"]})
            b += ln
            i += 1
    merged = []
    for c in out:
        if merged and merged[-1]["root"] == c["root"] and merged[-1]["quality"] == c["quality"] and merged[-1]["section"] == c["section"] and (c["end_tick"] - merged[-1]["start_tick"]) <= 4 * bar:
            merged[-1]["end_tick"] = c["end_tick"]
        else:
            merged.append(c)
    enrich(merged, tonic, mode, str(profile.get("arch")), str(profile.get("chords")), seed)
    prev = None
    for c in merged:
        c["voicing"] = T.voice(c["root"], c["quality"], prev, 53, 77, 4)
        prev = c["voicing"]
        lab, kind = T.chord_label(c["root"], c["quality"])
        c["label"], c["kind"] = lab, kind
    return merged


def chord_at(chords: list[dict], tick: int) -> dict:
    lo, hi = 0, len(chords) - 1
    while lo <= hi:
        m = (lo + hi) // 2
        c = chords[m]
        if tick < c["start_tick"]:
            hi = m - 1
        elif tick >= c["end_tick"]:
            lo = m + 1
        else:
            return c
    return chords[max(0, min(len(chords) - 1, lo))]
