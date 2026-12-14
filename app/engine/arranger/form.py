from __future__ import annotations

from .profiles import FORMS

LABEL = {"intro": ("Intro", "Інтро", "intro"), "verse": ("Verse", "Куплет", "verse"), "prechorus": ("Pre-Chorus", "Пре-приспів", "prechorus"),
         "chorus": ("Chorus", "Приспів", "chorus"), "postchorus": ("Post-Chorus", "Після приспіву", "chorus"), "build": ("Build", "Наростання", "prechorus"), "drop": ("Drop", "Дроп", "chorus"),
         "breakdown": ("Breakdown", "Брейкдаун", "bridge"), "bridge": ("Bridge", "Брідж", "bridge"), "outro": ("Outro", "Кінцівка", "outro")}
COLORS = {"intro": "#6b7280", "verse": "#3b82f6", "prechorus": "#a855f7", "chorus": "#f43f5e", "postchorus": "#fb7185", "build": "#a855f7", "drop": "#f43f5e",
          "breakdown": "#14b8a6", "bridge": "#f59e0b", "outro": "#6b7280"}
BASE_BARS = {"intro": 8, "verse": 16, "prechorus": 8, "chorus": 16, "postchorus": 8, "build": 8, "drop": 16, "breakdown": 8, "bridge": 8, "outro": 8}
MIN_BARS = {"intro": 4, "verse": 8, "prechorus": 4, "chorus": 8, "postchorus": 4, "build": 4, "drop": 8, "breakdown": 4, "bridge": 4, "outro": 4}
PRIORITY = ["drop", "chorus", "verse", "build", "prechorus", "intro", "breakdown", "bridge", "postchorus", "outro"]


def bars_for(seconds: float, bpm: float, bpb: int) -> int:
    bar_s = 60.0 / bpm * bpb
    return max(4, int(round(seconds / bar_s)))


DROP_ORDER = ["postchorus", "bridge", "breakdown", "prechorus", "build", "verse", "chorus", "drop", "intro", "outro"]


def _trim(seq: list[tuple[str, float]], total: int) -> list[list]:
    items = [[k, e, BASE_BARS[k]] for k, e in seq]

    def removable():
        kinds = [x[0] for x in items]
        for k in DROP_ORDER:
            idx = [i for i, x in enumerate(items) if x[0] == k]
            if not idx:
                continue
            if k in ("chorus", "drop") and kinds.count(k) <= 1:
                continue
            if k in ("intro", "outro") and len(items) <= 3:
                continue
            if k == "verse" and kinds.count("verse") <= 1:
                continue
            return idx[-1] if k in ("verse", "chorus", "drop", "prechorus", "build") and len(idx) > 1 else idx[0]
        return None

    while sum(MIN_BARS[x[0]] for x in items) > total and len(items) > 2:
        r = removable()
        if r is None:
            break
        items.pop(r)
    merged = []
    for x in items:
        if merged and merged[-1][0] == x[0]:
            continue
        merged.append(x)
    items[:] = merged
    unit = 4 if total >= 16 else 2 if total >= 8 else 1
    mins = sum(MIN_BARS[y[0]] for y in items)
    if total >= mins:
        for x in items:
            x[2] = MIN_BARS[x[0]]
    else:
        for x in items:
            x[2] = max(2 if total >= 2 * len(items) else 1, int(MIN_BARS[x[0]] * total / mins) // 2 * 2)
    grow = sorted(items, key=lambda x: -PRIORITY_W.get(x[0], 0))
    guard = 0
    while sum(x[2] for x in items) + unit <= total and guard < 400:
        guard += 1
        for x in grow:
            if sum(y[2] for y in items) + unit > total:
                break
            cap = 32 if x[0] in ("chorus", "drop", "verse") else 16 if x[0] in ("build", "prechorus", "bridge", "breakdown") else 8
            step = 8 if x[0] in ("chorus", "drop", "verse") and x[2] % 8 == 0 and total - sum(y[2] for y in items) >= 8 and total >= 64 else unit
            if x[2] + step <= cap and x[2] < BASE_BARS[x[0]] * (1 if guard < 50 else 2):
                x[2] += step
        if guard > 60 and all(x[2] >= (32 if x[0] in ("chorus", "drop", "verse") else 16 if x[0] in ("build", "prechorus", "bridge", "breakdown") else 8) for x in items):
            break
    rest = total - sum(x[2] for x in items)
    if rest > 0:
        tgt = items[-1] if items[-1][0] == "outro" else max(items, key=lambda x: PRIORITY_W.get(x[0], 0))
        tgt[2] += rest
    while sum(x[2] for x in items) > total:
        big = max(items, key=lambda x: x[2])
        big[2] -= 1
    return [x for x in items if x[2] > 0]


PRIORITY_W = {"drop": 9, "chorus": 9, "postchorus": 3, "verse": 7, "build": 5, "prechorus": 5, "breakdown": 4, "bridge": 4, "intro": 3, "outro": 2}


def plan_form(form_key: str, total_bars: int, energy: float = 0.7, custom: list | None = None) -> list[dict]:
    seq = custom or FORMS.get(form_key) or FORMS["song"]
    seq = [(k, max(0.1, min(1.0, e * (0.75 + 0.5 * energy) if k not in ("intro", "outro") else e))) for k, e in seq]
    items = _trim(seq, total_bars)
    out, bar, counts, totals = [], 0, {}, {}
    for k, _, _ in items:
        totals[k] = totals.get(k, 0) + 1
    for i, (k, e, n) in enumerate(items):
        counts[k] = counts.get(k, 0) + 1
        en, ua, ui_kind = LABEL[k]
        suf = f" {counts[k]}" if totals[k] > 1 else ""
        out.append({"id": f"s{i}", "kind": k, "ui_kind": ui_kind, "start_bar": bar, "bars": int(n), "energy": round(float(e), 3),
                    "index": counts[k], "name": en + suf, "name_ua": ua + suf, "color": COLORS[k]})
        bar += int(n)
    return out


DEFAULT_ENERGY = {"intro": 0.3, "verse": 0.55, "prechorus": 0.68, "chorus": 0.95, "postchorus": 0.85, "bridge": 0.55, "outro": 0.3, "build": 0.7, "drop": 1.0, "breakdown": 0.4}


def exact_form(items: list) -> list[dict]:
    out, bar, counts, totals = [], 0, {}, {}
    clean = []
    for it in items:
        k = str(it.get("kind") or "verse")
        if k not in LABEL:
            k = "verse"
        n = max(1, min(64, int(it.get("bars") or 4)))
        e = float(it.get("energy") if it.get("energy") is not None else DEFAULT_ENERGY.get(k, 0.6))
        clean.append((k, max(0.1, min(1.0, e)), n))
        totals[k] = totals.get(k, 0) + 1
    for i, (k, e, n) in enumerate(clean):
        counts[k] = counts.get(k, 0) + 1
        en, ua, ui_kind = LABEL[k]
        suf = f" {counts[k]}" if totals[k] > 1 else ""
        out.append({"id": f"s{i}", "kind": k, "ui_kind": ui_kind, "start_bar": bar, "bars": n, "energy": round(e, 3),
                    "index": counts[k], "name": en + suf, "name_ua": ua + suf, "color": COLORS[k]})
        bar += n
    return out
