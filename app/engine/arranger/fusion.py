from __future__ import annotations

import copy
import math
import re

from . import mood as MD
from . import profiles as PR

MOST = 3
JOIN = re.compile(r"[+/&×]|(?<!\w)(і|й|та|з|із|зі|плюс|and|with|x|meets|в стилі|елемент\w*)(?!\w)")
MIX = re.compile(r"суміш|мікс|зміша|поєдна|об.?єдна|fusion|crossover|blend")
VAGUE = {"фортепіан", "піаніно", "piano", "епічн", "epic", "акустич", "гімн", "оркестр", "orchestra", "народн", "емо"}
HATS = ("h", "o", "p", "z", "l")
SAY = {"drums": "ритм", "hats": "хети", "chords": "акорди", "bass": "бас", "lead": "мелодія"}
WAYS = ("blend", "turns")
TURNS = re.compile(r"по черзі|по-черзі|куплет.{0,40}приспів|in turns|verse.{0,40}chorus")
BIG = ("chorus", "drop", "postchorus")
SIDE = ("bridge", "breakdown", "intro", "outro")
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


def meet(ids: list[str]) -> tuple[int, int]:
    a, b = (tuple(PR.PROFILES[x]["bpm"]) for x in ids[:2])
    mid = sum(a) / 2
    near = min((sum(b) / 2 * k for k in (0.5, 1, 2)), key=lambda x: abs(math.log(x / mid)))
    if max(a[0], b[0] * near * 2 / sum(b)) <= min(a[1], b[1] * near * 2 / sum(b)):
        return tempo(a, b)
    at = math.sqrt(mid * near)
    return int(round(at * 0.98)), int(round(at * 1.02))


def _join(*rows: list) -> list:
    out = []
    for i in range(max(len(r) for r in rows)):
        for r in rows:
            if i < len(r) and r[i] not in out:
                out.append(r[i])
    return copy.deepcopy(out)


def _voices(p: dict, role: str) -> list:
    return (p.get("alts") or {}).get(role) or [p["inst"][role]]


def _cast(pid: str, others: list[str], roles: dict | None = None) -> dict:
    ids = [pid] + others
    cast = {"drums": pid, "hats": ids[1], "chords": ids[1], "bass": ids[1], "lead": ids[-1]}
    for k, v in (roles or {}).items():
        if k in cast and v in ids:
            cast[k] = v
    return cast


def fuse(pid: str, others: list[str], roles: dict | None = None) -> dict:
    a = PR.get(pid)
    names = [x for x in dict.fromkeys(others or []) if x in PR.PROFILES and x != pid][: MOST - 1]
    if not names:
        return a
    by = {x: PR.get(x) for x in [pid] + names}
    cast = _cast(pid, names, roles)
    d, h, b, c = by[cast["chords"]], by[cast["hats"]], by[cast["bass"]], by[cast["lead"]]
    out = a
    first = {k: copy.deepcopy(a.get(k)) for k in ("inst", "alts")}
    drums = by[cast["drums"]]
    out["drums"] = drums["drums"]
    out["alts"]["drums"] = copy.deepcopy(_voices(drums, "drums"))
    out["inst"]["drums"] = copy.deepcopy(drums["inst"]["drums"])
    for k in CHORDS:
        if k in d:
            out[k] = copy.deepcopy(d[k])
        else:
            out.pop(k, None)
    out["bass"], out["lead"] = b["bass"], c["lead"]
    out["alts"]["bass"] = copy.deepcopy(_voices(b, "bass"))
    for role in ("chords", "pad"):
        out["alts"][role] = copy.deepcopy(_voices(d, role))
    out["alts"]["lead"] = _join(_voices(c, "lead"), _voices(first, "lead")) if len(names) == 1 and not (roles or {}).get("lead") else copy.deepcopy(_voices(c, "lead"))
    out["alts"]["counter"] = _join(_voices(first, "counter"), _voices(d, "counter"))
    for role in ("bass", "chords", "pad", "lead", "counter"):
        out["inst"][role] = copy.deepcopy(out["alts"][role][0])
    for role in ("pad", "arp", "counter"):
        if out.get(role) in (None, "none") and d.get(role) not in (None, "none"):
            out[role] = d[role]
            out["alts"][role] = copy.deepcopy(_voices(d, role))
            out["inst"][role] = copy.deepcopy(d["inst"][role])
    out["keys"] = [k for k in _join(first_keys(pid), d["keys"]) if k.split()[-1] in out["modes"]] or list(d["keys"])
    near = by[names[0]]
    out["bpm"] = tempo(tuple(a["bpm"]), tuple(near["bpm"]))
    if h["drums"] != out["drums"]:
        out["hats"] = h["drums"]
    out["name"] = " + ".join(x["name"] for x in by.values())
    out["mix"] = list(by)
    return out


def first_keys(pid: str) -> list:
    return list(PR.PROFILES[pid]["keys"])


def profile(genre: str, others: list | None, mood: str | None, roles: dict | None = None) -> dict:
    return MD.tint(fuse(genre, list(others), roles), mood, genre) if others else MD.profile(genre, mood)


def of(spec: dict) -> dict:
    return profile(spec["genre"], spec.get("fusion"), spec.get("mood"), spec.get("fusion_roles"))


def way(req: dict) -> str:
    if req.get("mix_way") in WAYS:
        return req["mix_way"]
    return "turns" if TURNS.search(str(req.get("prompt") or "").lower()) else "blend"


def roles(req: dict, ids: list[str]) -> dict:
    given = req.get("mix_roles")
    out = {}
    if isinstance(given, dict):
        for k, v in given.items():
            pid = PR.PRESET_MAP.get(str(v)) or str(v)
            if k in ("drums", "hats", "chords", "bass", "lead") and pid in ids:
                out[k] = pid
    return out


def owner(kind: str, ids: list[str]) -> str:
    if kind in BIG:
        return ids[1]
    return ids[2] if len(ids) > 2 and kind in SIDE else ids[0]


def fold(g: dict, natural: tuple, bpm: float) -> dict:
    rate = (natural[0] + natural[1]) / 2 / bpm
    if 0.7 <= rate <= 1.42:
        return g
    out = []
    for i, p in enumerate(g["pats"]):
        new = {}
        for k, v in p.items():
            if k.startswith("_") or k in HATS or not isinstance(v, list) or len(v) != 2 or any(len(x) != 16 for x in v):
                new[k] = v
                continue
            if rate > 1.42:
                q = (g["pats"][(i + 1) % len(g["pats"])].get(k) or v)
                long = [v[0] + v[1], q[0] + q[1]]
                new[k] = ["".join(x if x != "." else y for x, y in zip(t[::2], t[1::2])) for t in long]
            else:
                new[k] = ["".join(x + "." for x in v[0][:8]), "".join(x + "." for x in v[0][8:])]
            for side, none in (("_vel", 0), ("_off", 0.0)):
                if side in p and k in p[side]:
                    base = 100 if side == "_vel" else 0.0
                    new[side] = dict(new.get(side) or p[side])
                    new[side][k] = [[none if x == "." else (base if x != "-" else 60) if side == "_vel" else 0.0 for x in bar] for bar in new[k]]
        for side in ("_vel", "_off"):
            if side in p:
                new[side] = {**p[side], **(new.get(side) or {})}
        out.append(new)
    return dict(g, pats=out)


def split(spec: dict) -> dict:
    if spec.get("fusion_way") != "turns" or not spec.get("fusion") or spec["meter"]["numerator"] != 4 or spec["meter"].get("denominator") != 4:
        return {}
    ids = [spec["genre"]] + list(spec["fusion"])
    out: dict = {}
    for s in spec["sections"]:
        out.setdefault(owner(s["kind"], ids), []).append((s["start_tick"], s["end_tick"]))
    return {g: out[g] for g in ids if g in out} if len(out) > 1 else {}


def turns(spec: dict, prof: dict, make) -> dict:
    if spec.get("fusion_way") != "turns" or not spec.get("fusion"):
        return {}
    ids = [spec["genre"]] + list(spec["fusion"])
    out = {}
    for pid in ids:
        own = MD.profile(pid, spec.get("mood"))
        cur = dict(prof)
        for k in ("drums", "bass", "lead", "chords", "riff", "chop", "swing", "arp", "pad", "counter", "inst", "alts", "arch"):
            if k in own:
                cur[k] = own[k]
            else:
                cur.pop(k, None)
        cur.pop("hats", None)
        out[pid] = (cur, fold(make(own["drums"]), tuple(PR.PROFILES[pid]["bpm"]), spec["bpm"]))
    return {s["id"]: out[owner(s["kind"], ids)] for s in spec["sections"]}


def harmony(pid: str, others: list | None, roles: dict | None = None) -> str:
    return _cast(pid, list(others), roles)["chords"] if others else pid


def groove(own: dict, other: dict) -> dict:
    pats = []
    for i, p in enumerate(own["pats"]):
        q = other["pats"][i % len(other["pats"])]
        bars = len(next(v for k, v in p.items() if not k.startswith("_")))
        take = [k for k, v in q.items() if k in HATS and len(v) == bars]
        new = {k: v for k, v in p.items() if not k.startswith("_") and (k not in HATS or k not in q and k != "p")}
        new.update({k: q[k] for k in take})
        for side in ("_vel", "_off"):
            if side in p or side in q:
                new[side] = {**{k: v for k, v in (p.get(side) or {}).items() if k in new and k not in take}, **{k: v for k, v in (q.get(side) or {}).items() if k in take}}
        pats.append(new if "h" in new or "o" in new else p)
    return dict(own, pats=pats, perc=other.get("perc"), perc_note=other.get("perc_note", own.get("perc_note")))


def parts(ids: list[str], how: str = "blend", cast: dict | None = None) -> list[dict]:
    if len(ids) < 2:
        return []
    if how == "turns":
        say = [["Куплети"], ["Приспіви"], ["Вступ, бридж і фінал"]]
    else:
        who = _cast(ids[0], ids[1:], cast)
        say = [(["Будова"] if i == 0 else []) + [SAY[k] for k in SAY if who[k] == g] for i, g in enumerate(ids)]
    return [{"id": g, "name": PR.PROFILES[g]["name"], "parts": say[i]} for i, g in enumerate(ids)]
