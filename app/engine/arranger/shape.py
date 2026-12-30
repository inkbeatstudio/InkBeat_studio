from __future__ import annotations

import random

BIG = ("chorus", "drop", "postchorus")
HOOK = ("chorus", "drop")
CAP = {"intro": 8, "verse": 16, "prechorus": 8, "chorus": 16, "postchorus": 8, "build": 8, "drop": 16, "breakdown": 8, "bridge": 8}
LONG = {"intro": 15.0, "verse": 42.0, "prechorus": 16.0, "chorus": 46.0, "postchorus": 18.0, "build": 17.0, "drop": 62.0, "breakdown": 20.0, "bridge": 22.0}
TOP = {"drop": 32}
E = {"intro": 0.35, "verse": 0.66, "breakdown": 0.38, "build": 0.7, "drop": 1.0, "outro": 0.35, "chorus": 0.95, "bridge": 0.52, "postchorus": 0.88, "prechorus": 0.68}
GROOVE = ("house", "techno", "trance")
CLUB = {
    32: [[("intro", 4), ("verse", 8), ("breakdown", 4), ("build", 4), ("drop", 8)], [("verse", 8), ("build", 4), ("drop", 8), ("breakdown", 4), ("drop", 8)], [("intro", 4), ("drop", 8), ("breakdown", 4), ("build", 4), ("drop", 8)]],
    48: [[("intro", 4), ("verse", 8), ("build", 4), ("drop", 8), ("breakdown", 4), ("build", 4), ("drop", 16)], [("intro", 4), ("verse", 8), ("breakdown", 4), ("build", 4), ("drop", 16), ("verse", 8)],
         [("intro", 4), ("drop", 8), ("verse", 8), ("breakdown", 4), ("build", 4), ("drop", 16)]],
    64: [[("intro", 8), ("verse", 8), ("build", 4), ("drop", 16), ("breakdown", 8), ("build", 4), ("drop", 16)], [("intro", 4), ("verse", 16), ("breakdown", 4), ("build", 4), ("drop", 16), ("verse", 8), ("drop", 8)],
         [("intro", 4), ("verse", 8), ("breakdown", 4), ("build", 4), ("drop", 16), ("breakdown", 8), ("build", 4), ("drop", 16)]],
    88: [[("intro", 8), ("verse", 16), ("breakdown", 4), ("build", 4), ("drop", 16), ("verse", 8), ("breakdown", 8), ("build", 4), ("drop", 16)],
         [("intro", 8), ("verse", 8), ("build", 4), ("drop", 16), ("verse", 8), ("breakdown", 8), ("build", 8), ("drop", 24)]],
}


def limit(kind: str, bar_s: float) -> int:
    n = TOP.get(kind, CAP.get(kind, 8))
    while n > 4 and n * bar_s > LONG.get(kind, 30.0):
        n -= 4 if n <= 8 else 8
    return max(4, n)


def _spread(items: list, left: int, bar_s: float) -> int:
    order = [k for k in ("chorus", "drop", "verse", "postchorus", "prechorus", "bridge", "breakdown", "intro") if any(x[0] == k for x in items)]
    for k in order:
        for x in reversed(items):
            if x[0] != k:
                continue
            step = 8 if x[2] % 8 == 0 and k in ("chorus", "drop", "verse") and left >= 8 else 4
            while left >= step and x[2] + step <= limit(k, bar_s):
                x[2] += step
                left -= step
                if k == "verse":
                    break
    return left


def _merge(items: list) -> list:
    out = []
    for x in items:
        if out and out[-1][0] == x[0] and x[0] not in ("verse", "chorus", "drop"):
            continue
        out.append(x)
    return out


def _early(items: list, total: int, bar_s: float) -> None:
    first = next((i for i, x in enumerate(items) if x[0] in HOOK), 0)
    want = max(24.0, min(48.0, 0.36 * total * bar_s))
    for k, low in (("intro", 4), ("bridge", 4), ("breakdown", 4), ("prechorus", 4), ("build", 4), ("verse", 8)):
        for x in items[:first]:
            while x[0] == k and x[2] > low and sum(y[2] for y in items[:first]) * bar_s > want:
                x[2] -= 4


def club(total: int, seed: int, bar_s: float) -> list:
    key = max([k for k in CLUB if k <= total] or [32])
    rng = random.Random(f"{seed}:club")
    items = [[k, E[k], n] for k, n in rng.choice(CLUB[key])]
    if total >= 44:
        for x in items:
            if x[0] in ("intro", "breakdown", "build") and rng.random() < 0.35:
                x[2] = 12 - x[2]
            elif x[0] == "verse" and rng.random() < 0.25:
                x[2] = 24 - x[2] if total >= 64 else 12
    if rng.random() < 0.2 and items[0][0] == "intro" and total < 64:
        items.pop(0)
    while sum(x[2] for x in items) + 4 > total and len(items) > 3:
        big = [x for x in items if x[2] > 8 or x[2] > 4 and x[0] not in ("verse", "drop")]
        if big:
            max(big, key=lambda x: x[2])[2] -= 4 if max(x[2] for x in big) <= 8 else 8
        else:
            items.pop(next((i for i, x in enumerate(items) if x[0] in ("intro", "breakdown")), 0))
    _early(items, total, bar_s)
    left = _spread(items, total - sum(x[2] for x in items) - 4, bar_s)
    while left >= 24:
        items += [["breakdown", 0.4, 8 if left >= 32 else 4], ["build", 0.74, 4], ["drop", 1.0, 16]]
        left -= sum(x[2] for x in items[-3:])
        left = _spread(items, left, bar_s)
    n = max(0, left) + 4
    if n > 11 and any(x[0] == "drop" for x in items):
        more = (n - 4) // 4 * 4
        last = [x for x in items if x[0] == "drop"][-1]
        last[2] += more
        n -= more
    items.append(["outro", E["outro"], n])
    seen = 0
    drops = sum(x[0] == "drop" for x in items)
    for x in items:
        if x[0] == "drop":
            seen += 1
            x[1] = 1.0 if seen == drops else 0.92
    return items


def _trade(items: list, bar_s: float, rng: random.Random) -> None:
    if rng.random() > 0.5:
        return
    give = [x for x in items[1:] if x[2] >= 12 or x[2] == 8 and x[0] not in ("verse",) + HOOK]
    take = [x for x in items[2:] if x[2] + 4 <= limit(x[0], bar_s) and x[0] not in ("intro",)]
    if give and take:
        a, b = rng.choice(give), rng.choice(take)
        if a is not b:
            a[2] -= 4
            b[2] += 4


def song(secs: list, total: int, bar_s: float, seed: int = 0) -> list:
    hook = "drop" if any(s["kind"] == "drop" for s in secs) else "chorus"
    items = [[s["kind"], s["energy"], s["bars"]] for s in secs]
    end = items.pop() if items[-1][0] == "outro" else ["outro", E["outro"], 4]
    items = _merge(items)
    while len(items) > 1 and items[-1][0] not in BIG:
        if items[-2][0] in BIG:
            items.pop()
        else:
            items[-1][0], items[-1][1] = hook, 1.0
    for x in items:
        x[2] = max(4, min(limit(x[0], bar_s), int(x[2] / 4 + 0.5) * 4))
    if not any(x[0] in ("verse", "bridge", "breakdown", "build", "prechorus") for x in items):
        at = next((i for i, x in enumerate(items) if x[0] in HOOK), 0)
        items.insert(at, ["verse", 0.6, 8])
    _early(items, total, bar_s)
    while sum(x[2] for x in items) + 4 > total and len(items) > 1:
        cut = [x for x in items if x[2] > (8 if x[0] in ("verse", "chorus", "drop") else 4)]
        if cut:
            max(cut, key=lambda x: (x[2], x[0] not in HOOK))[2] -= 4
            continue
        for k in ("postchorus", "bridge", "breakdown", "prechorus", "build", "intro", "verse", "chorus", "drop"):
            i = next((i for i in range(len(items) - 1, -1, -1) if items[i][0] == k and not (k in HOOK and sum(y[0] in HOOK for y in items) == 1)), None)
            if i is not None:
                items.pop(i)
                break
        else:
            break
        items = _merge(items)
    left = _spread(items, total - sum(x[2] for x in items) - 4, bar_s)
    turn = 0
    while left >= 12:
        n = min(limit(hook, bar_s), max(8, (left - 4) // 8 * 8))
        mid = ("bridge", 0.55) if turn % 2 == 0 and not any(x[0] in ("bridge", "breakdown") for x in items) else ("verse", 0.6)
        w = min(limit(mid[0], bar_s), max(4, (left - n) // 4 * 4)) if left - n >= 4 else 0
        if mid[0] == "verse" and w < 8:
            mid = ("bridge", 0.5)
        if w:
            items.append([mid[0], mid[1], w])
        items.append([hook, 1.0, n])
        left -= w + n
        turn += 1
        left = _spread(items, left, bar_s)
    end[2] = 4 + max(0, left)
    if end[2] > 8:
        more = (end[2] - 4) // 4 * 4
        tail = next(x for x in reversed(items) if x[0] in HOOK or x is items[0])
        tail[2] += more
        end[2] -= more
    big = [x for x in items if x[0] == hook]
    if big and total >= 40:
        _trade(items, bar_s, random.Random(f"{seed}:trade"))
    if big:
        big[-1][1] = max(x[1] for x in big)
    return items + [end]


def apply(secs: list, total: int, form_key: str, arch: str, bpm: float, bpb: int, seed: int, fixed: bool) -> list:
    if bpb != 4 or total < 24:
        return secs
    bar_s = 240.0 / bpm
    if arch in GROOVE and form_key == "club" and not fixed:
        got = club(total, seed, bar_s)
    else:
        got = song(secs, total, bar_s, seed)
    if sum(x[2] for x in got) != total or min(x[2] for x in got) < 1:
        return secs
    return [{"kind": k, "energy": round(float(e), 3), "bars": int(n)} for k, e, n in got]
