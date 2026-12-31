from __future__ import annotations

SHAPE = {"intro": -4.0, "verse": -2.2, "prechorus": -1.2, "build": -2.5, "chorus": 0.0, "drop": 0.0, "postchorus": -0.3, "bridge": -3.0, "breakdown": -4.0, "outro": -4.0}
BIG = ("chorus", "drop")
UP, DOWN, EASE = 14.0, 6.0, 0.9


def spans(sections, ppq, beat: float) -> list:
    out = []
    try:
        for s in sections or []:
            a, b = float(s["start_tick"]) / float(ppq) * beat, float(s["end_tick"]) / float(ppq) * beat
            if b - a > 1.0:
                out.append((str(s["kind"]), a, b))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return []
    return out


def level(y, sr: int, rows: list, ease: float = EASE):
    import numpy as np

    from .album import lufs

    got = []
    seen: dict = {}
    for kind, a, b in rows:
        part = y[int(a * sr):int(b * sr)]
        seen[kind] = seen.get(kind, 0) + 1
        if len(part) < sr:
            continue
        v = float(lufs(part.T, sr))
        if v > -60:
            got.append((kind, a, b, v, SHAPE.get(kind, -2.0) + (0.7 if kind == "verse" and seen[kind] > 1 else 0.0)))
    big = [v for k, _, _, v, _ in got if k in BIG]
    if not big or len(got) < 2:
        return y
    top = max(big)
    gain = np.zeros(len(y), np.float32)
    last = 0.0
    for kind, a, b, v, want in got:
        d = top + want - v
        d = float(np.clip(d * (1.0 if kind in BIG or d > 6 else ease), -DOWN, UP))
        i, j = int(a * sr), min(len(y), int(b * sr))
        gain[i:j] = d
        k = min(int(0.03 * sr), i)
        gain[i - k:i] = np.linspace(last, d, k, dtype=np.float32) if k else gain[i - k:i]
        last = d
    if j < len(y):
        gain[j:] = last
    return y * (10 ** (gain / 20))[:, None]
