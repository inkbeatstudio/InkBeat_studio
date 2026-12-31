from __future__ import annotations

import copy
import re

from . import mood as MD
from . import profiles as PR

MOST = 3
JOIN = re.compile(r"[+/&×]|(?<!\w)(і|й|та|з|із|зі|плюс|and|with|x|meets|в стилі|елемент\w*)(?!\w)")
MIX = re.compile(r"суміш|мікс|зміша|поєдна|об.?єдна|fusion|crossover|blend")
VAGUE = {"фортепіан", "піаніно", "piano", "епічн", "epic", "акустич", "гімн", "оркестр", "orchestra", "народн", "емо"}
HATS = ("h", "o", "p", "z", "l")
CHORDS = ("chords", "riff", "chop", "prog", "modes")


def named(text: str | None) -> list[str]:
    low = (text or "").lower()
    seen, left = [], low
    for words, pid in PR.KEYWORDS:
        for w in sorted(words, key=len, reverse=True):
            if w in VAGUE:
                continue
            m = re.search(r"(?<!\w)" + re.escape(w) + (r"(?!\w)" if w in PR.WHOLE else r"\w*"), left)
            if m:
                seen.append((m.start(), m.end(), pid))
                left = left[:m.start()] + "\x00" * (m.end() - m.start()) + left[m.end():]
                break
    seen.sort()
    if len(seen) < 2:
        return []
    out = [seen[0][2]]
    free = bool(MIX.search(low))
    for a, b in zip(seen, seen[1:]):
        gap = low[a[1]:b[0]]
        if b[2] in out:
            continue
        if free or len(gap) <= 28 and JOIN.search(gap):
            out.append(b[2])
        else:
            break
    return out[:MOST] if len(out) > 1 else []


def wanted(req: dict) -> list[str]:
    given = req.get("genres")
    if isinstance(given, (list, tuple)):
        ids = []
        for g in given:
            pid = PR.PRESET_MAP.get(str(g)) or (str(g) if str(g) in PR.PROFILES else None)
            if pid and pid not in ids:
                ids.append(pid)
        if len(ids) > 1:
            return ids[:MOST]
    if req.get("preset") or req.get("profile"):
        return []
    return named(req.get("prompt"))


def tempo(a: tuple, b: tuple) -> tuple[int, int]:
    lo, hi = a
    mid = (lo + hi) / 2
    near = min(((b[0] * k, b[1] * k) for k in (0.5, 1, 2)), key=lambda r: abs((r[0] + r[1]) / 2 - mid))
    x, y = max(lo, near[0]), min(hi, near[1])
    if x <= y:
        return int(round(x)), int(round(y))
    part = max(2, round((hi - lo) * 0.35))
    return (hi - part, hi + 2) if near[0] > hi else (lo - 2, lo + part)


def _join(*rows: list) -> list:
    out = []
    for i in range(max(len(r) for r in rows)):
        for r in rows:
            if i < len(r) and r[i] not in out:
                out.append(r[i])
    return copy.deepcopy(out)


def _voices(p: dict, role: str) -> list:
    return (p.get("alts") or {}).get(role) or [p["inst"][role]]


def fuse(pid: str, others: list[str]) -> dict:
    a = PR.get(pid)
    rest = [PR.get(x) for x in others if x in PR.PROFILES and x != pid][: MOST - 1]
    if not rest:
        return a
    b, c = rest[0], rest[-1]
    out = a
    first = {k: copy.deepcopy(a.get(k)) for k in ("inst", "alts", "drums")}
    for k in CHORDS:
        if k in b:
            out[k] = copy.deepcopy(b[k])
        else:
            out.pop(k, None)
    out["bass"] = b["bass"]
    out["lead"] = c["lead"]
    for role in ("bass", "chords", "pad"):
        out["alts"][role] = copy.deepcopy(_voices(b, role))
    old = {"alts": first["alts"], "inst": first["inst"]}
    out["alts"]["lead"] = _join(_voices(c, "lead"), _voices(old, "lead")) if len(rest) == 1 else copy.deepcopy(_voices(c, "lead"))
    out["alts"]["counter"] = _join(_voices(old, "counter"), _voices(b, "counter"))
    for role in ("bass", "chords", "pad", "lead", "counter"):
        out["inst"][role] = copy.deepcopy(out["alts"][role][0])
    for role in ("pad", "arp", "counter"):
        if out.get(role) in (None, "none") and b.get(role) not in (None, "none"):
            out[role] = b[role]
            out["alts"][role] = copy.deepcopy(_voices(b, role))
            out["inst"][role] = copy.deepcopy(b["inst"][role])
    out["keys"] = [k for k in _join(a["keys"], b["keys"]) if k.split()[-1] in out["modes"]] or list(b["keys"])
    out["bpm"] = tempo(tuple(a["bpm"]), tuple(b["bpm"]))
    out["hats"] = b["drums"]
    out["name"] = " + ".join(p["name"] for p in [PR.get(pid)] + rest)
    out["mix"] = [pid] + [x for x in others if x in PR.PROFILES and x != pid][: MOST - 1]
    return out


def profile(genre: str, others: list | None, mood: str | None) -> dict:
    return MD.tint(fuse(genre, list(others)), mood, genre) if others else MD.profile(genre, mood)


def of(spec: dict) -> dict:
    return profile(spec["genre"], spec.get("fusion"), spec.get("mood"))


def harmony(pid: str, others: list | None) -> str:
    return others[0] if others else pid


def groove(own: dict, other: dict) -> dict:
    pats = []
    for i, p in enumerate(own["pats"]):
        q = other["pats"][i % len(other["pats"])]
        new = {k: v for k, v in p.items() if k not in HATS or k not in q and k != "p"}
        new.update({k: v for k, v in q.items() if k in HATS and len(v) == len(next(iter(p.values())))})
        pats.append(new if "h" in new or "o" in new else p)
    return dict(own, pats=pats, perc=other.get("perc"), perc_note=other.get("perc_note", own.get("perc_note")))


def parts(ids: list[str]) -> list[dict]:
    if len(ids) < 2:
        return []
    say = ["Ритм і будова", "Акорди, бас і хети" if len(ids) == 2 else "Акорди й бас", "Мелодія"]
    rows = [{"id": g, "name": PR.PROFILES[g]["name"], "part": say[i]} for i, g in enumerate(ids)]
    if len(ids) == 2:
        rows[1]["part"] = "Акорди, бас, хети й мелодія"
    return rows
