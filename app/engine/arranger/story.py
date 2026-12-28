from __future__ import annotations

import random

BIG = ("chorus", "drop")
REST = ("bridge", "breakdown")
SOLID = ("fx",)


def last(sections: list) -> str | None:
    big = [s for s in sections if s["kind"] in BIG]
    return big[-1]["id"] if len(big) >= 2 else None


def plan(spec: dict, prof: dict) -> dict:
    secs = spec["sections"]
    out = {"last": last(secs), "twist": None, "at": None}
    if spec.get("virtual_meter") or spec["meter"]["numerator"] != 4 or out["last"] is None or float(spec.get("complexity") or 0.5) < 0.3:
        return out
    rng = random.Random(f"{spec['seed']}:story")
    i = next(k for k, s in enumerate(secs) if s["id"] == out["last"])
    prev = secs[i - 1] if i else None
    club = prof.get("form") in ("club", "bass")
    calm = prof.get("arch") in ("ballad", "cine", "lofi")
    ways = []
    if prev and prev["kind"] in REST and prev["bars"] >= 8 and not club:
        ways += [("solo", prev["id"], 3), ("half", prev["id"], 0 if calm else 2)]
    if secs[i]["bars"] >= 16 and not club and not calm:
        ways.append(("down", secs[i]["id"], 2 if prev and prev["kind"] in BIG + ("postchorus",) else 1))
    if prev and prev["bars"] >= 4 and not calm:
        ways.append(("stop", prev["id"], 2 if not club else 1))
    ways.append((None, None, 1))
    out["twist"], out["at"], _ = rng.choices(ways, weights=[w for *_, w in ways])[0]
    return out


def tell(C, notes: dict, want: list, st: dict, cut, section_ids) -> None:
    if not st.get("twist") or section_ids is not None and st["at"] not in section_ids:
        return
    s = next(x for x in C.sections if x["id"] == st["at"])
    a, end = s["start_bar"] * C.bar, (s["start_bar"] + s["bars"]) * C.bar
    way = st["twist"]
    if way in ("solo", "down"):
        mid = a + (min(4, s["bars"] // 2) if way == "down" else s["bars"] // 2) * C.bar
        for r in ("drums", "perc", "bass", "arp"):
            if r in want:
                notes[r] = cut(notes[r], a, mid)
        if "drums" in want:
            for k in range(4):
                notes["drums"].append([mid - C.ppq + k * C.s16, C.s16, 38, 66 + 12 * k])
            notes["drums"].append([mid, C.ppq * 2, 49, 100])
    elif way == "half" and "drums" in want:
        keep = []
        for n in notes["drums"]:
            if not a <= n[0] < end - C.bar:
                keep.append(n)
                continue
            q = (n[0] - a) % C.bar
            step = round(q / C.s16)
            if n[2] in (35, 36) and step in (0, 10) or n[2] in (42, 44, 46, 51) and step % 4 == 0:
                keep.append(n)
        for b in range(s["bars"] - 1):
            keep.append([a + b * C.bar + 8 * C.s16, C.s16 * 2, 38, 104])
        notes["drums"] = keep
    elif way == "stop":
        gap = 2 * C.ppq if s["bars"] >= 8 else C.ppq
        for r in want:
            if r not in SOLID + ("lead",):
                notes[r] = cut(notes[r], end - gap, end)


def thirds(C, s: dict, lead: list, lo: int = 55) -> list:
    out = []
    pcs = sorted({p % 12 for p in C.scale})
    for a, d, p, v in lead:
        if d < C.s16 * 1.5:
            continue
        c = C.chord(a)
        from . import theory as T

        tones = {x % 12 for x in T.chord_pcs(c["root"], c["quality"])}
        opts = [q for q in range(p - 9, p - 2) if q % 12 in pcs and q >= lo]
        if not opts:
            continue
        q = min(opts, key=lambda q: (0 if q % 12 in tones else 1, abs(p - q - 3.5)))
        out.append([a, d, q, max(40, v - 22)])
    return out
