from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from .tunemodel import CHROMA

DATA = Path(__file__).resolve().parents[1] / "data" / "tune_critic.npz"


def _like(a: set, b: set) -> float:
    return len(a & b) / max(1, len(a | b))


def feats(o: list, chords: list, major: bool) -> list:
    a = np.array(o, np.float32)
    s, l, p = a[:, 0], a[:, 1], a[:, 2]
    n = len(a)
    d, g = np.diff(p), np.diff(s)
    ch = np.array(chords)[np.minimum(len(chords) - 1, (s // 8).astype(int))]
    tone = np.array([CHROMA[q][int(x - r) % 12] for (r, q), x in zip(ch, p)])
    beat = s % 4 == 0
    f = [n / 8, l.mean(), np.ptp(p), p.std(), (l >= 6).mean(), (l == 1).mean()]
    f += [(d == k).mean() for k in range(-7, 8)] + [(abs(d) > 7).mean(), (abs(d) > 4).mean()]
    f += [(g == k).mean() for k in (1, 2, 3, 4, 6, 8)] + [(g > 8).mean(), g.max() / 8]
    f += [(s % 16 == k).mean() for k in range(16)]
    f += [(p % 12 == k).mean() for k in range(12)]
    f += [tone.mean(), tone[beat].mean() if beat.any() else 0.5, (tone * l).sum() / l.sum(), float(major)]
    bars: dict = {}
    for x, _, q in o:
        bars.setdefault(x // 16, set()).add((x % 16, q))
    hits = {b: {t for t, _ in v} for b, v in bars.items()}
    e: set = set()
    for k in (1, 2, 4):
        f += [np.mean([_like(bars.get(b, e), bars.get(b - k, e)) for b in range(k, 8)]), np.mean([_like(hits.get(b, e), hits.get(b - k, e)) for b in range(k, 8)])]
    turn = d[1:] * d[:-1]
    big = abs(d[:-1]) > 4
    f += [(turn < 0).mean(), (abs(d[1:][big]).mean() if big.any() else 2.0), len(set(p)), l[-1], tone[-1], 8 - len(bars)]
    pairs = list(zip(d.astype(int), g.astype(int)))
    f += [max(pairs.count(x) for x in set(pairs)) / n, len(set(pairs)) / n, float(np.argmax(p)) / n, (p == p.max()).mean(), (p == p.min()).mean()]
    half = [p[s < 64], p[s >= 64]]
    f += [half[1].mean() - half[0].mean() if len(half[0]) and len(half[1]) else 0.0, len(half[0]) / n]
    return [float(x) for x in f]


@lru_cache(maxsize=1)
def load() -> dict | None:
    try:
        z = np.load(DATA, allow_pickle=False)
        return {k: z[k].astype(np.float32) for k in z.files}
    except Exception:
        return None


def score(o: list, chords: list, major: bool) -> float:
    m = load()
    if not m or len(o) < 4:
        return 0.0
    from .tunemodel import _gelu

    x = np.clip((np.array(feats(o, chords, major), np.float32) - m["mean"]) / m["std"], -4, 4)
    return float((_gelu(x @ m["w1"].T + m["b1"]) @ m["w2"].T + m["b2"])[0])
