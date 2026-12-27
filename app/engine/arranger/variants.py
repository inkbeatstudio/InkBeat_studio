from __future__ import annotations

import random

from . import engine as E
from . import novelty as NV
from . import profiles as PR

EXTRA = {"strings": [PR.gm(48, 0, "Strings")], "choir": [PR.gm(52, 0, "Choir")], "brass": [PR.gm(61, 0, "Brass")], "organ": [PR.gm(16, 0, "Organ")]}


def voice_ref(voice: str, genre: str = "", seed: int = 0) -> dict | None:
    if voice in PR.VOICES:
        return E._voice(PR.get(genre), voice, seed)
    bank = EXTRA.get(voice)
    return dict(bank[seed % len(bank)]) if bank else None


def _grid(notes, ppq: int) -> set:
    return {(round(n[0] * 4 / ppq), n[2]) for n in notes}


def _same(a: set, b: set) -> float:
    return len(a & b) / max(1, len(a | b)) if a or b else 0.0


def rate(spec: dict, parts: list, secs: list | None, avoid: list) -> float:
    ppq = spec["ppq"]
    lead = next((p["notes"] for p in parts if p["role"] == "lead"), None)
    total = 0.0
    if lead:
        view = dict(spec, sections=[s for s in spec["sections"] if not secs or s["id"] in secs],
                    tracks=[{"role": "lead", "notes": [{"start_tick": n[0], "duration_tick": n[1], "pitch": n[2], "velocity": n[3]} for n in lead]}])
        total += 0.45 * NV.natural_score(view) + 0.35 * NV.hook_score(view)
    main = {p["role"]: _grid(p["notes"], ppq) for p in parts}
    near = 0.0
    for old in avoid:
        by = {}
        for role, notes in old:
            by[role] = {(round(float(n[0]) * 4), int(n[1])) for n in notes}
        rs = [r for r in main if r in by and (main[r] or by[r])]
        if rs:
            near = max(near, sum(_same(main[r], by[r]) for r in rs) / len(rs))
    return total + 0.4 * (1.0 - near)


def best(spec: dict, roles: list, secs: list | None, seed: int, kicks: list | None, tries: int, avoid: list) -> list:
    rng = random.Random(seed)
    out, top = None, -1.0
    for _ in range(tries):
        parts = E.compose(spec, roles=roles, section_ids=secs, seed=rng.randrange(1, 2 ** 31 - 1), kicks=kicks)
        v = rate(spec, parts, secs, avoid)
        if v > top:
            out, top = parts, v
    return out or []
