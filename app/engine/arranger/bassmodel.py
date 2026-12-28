from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from .tunemodel import CHROMA

FILE = Path(__file__).resolve().parents[1] / "data" / "bass_model.npz"
REST, HOLD, ON = 0, 1, 2
SIZE = 26
DENS = (12, 20, 30, 42, 58)
DRUM, MEL = slice(24, 32), slice(32, 50)


def dense(n: int) -> int:
    return int(np.searchsorted(DENS, n))


def features(chords: list, mel: list, kick: list, snare: list, dens: int, minor: int, steps: int = 128) -> np.ndarray:
    x = np.zeros((steps, 95), np.float32)
    k, s, m = np.zeros(steps + 4), np.zeros(steps + 4), np.full(steps + 4, -1)
    for a in kick:
        if 0 <= a < steps:
            k[a] = 1
    for a in snare:
        if 0 <= a < steps:
            s[a] = 1
    sound = np.zeros(steps + 4)
    for a, d, p in mel:
        if 0 <= a < steps:
            m[a] = p % 12
            sound[a:min(steps, a + d)] = 1
    has = float(k.any())
    for t in range(steps):
        r, q = chords[min(len(chords) - 1, t // 8)]
        nr, nq = chords[min(len(chords) - 1, t // 8 + 1)]
        x[t, :12] = np.roll(CHROMA[q], 0)
        x[t, 12 + (nr - r) % 12] = 1
        x[t, 24:32] = (k[t], k[t + 1], k[t + 2], k[max(0, t - 1)], s[t], s[t + 1], has, k[t] * (t % 4 != 0))
        if m[t] >= 0:
            x[t, 32 + int(m[t] - r) % 12] = 1
            x[t, 44] = 1
        x[t, 45:50] = (sound[t], m[t + 1] >= 0, m[t + 2] >= 0, float(sound[t:t + 4].any()), float((m[max(0, t - 7):t + 1] >= 0).sum()) / 8)
        x[t, 50 + t % 16] = 1
        x[t, 66 + t // 16] = 1
        x[t, 74 + dens] = 1
        x[t, 80] = minor
        x[t, 81] = (t % 8) / 8
        pr, _ = chords[max(0, t // 8 - 1)]
        x[t, 82 + (r - pr) % 12] = 1
        x[t, 94] = float(t // 8 > 0 and pr != r and t % 8 == 0)
    return x


@lru_cache(maxsize=1)
def load() -> dict | None:
    try:
        z = np.load(FILE, allow_pickle=False)
        return {k: z[k].astype(np.float32) for k in z.files}
    except Exception:
        return None


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def sample(x: np.ndarray, n: int, rng, temp: float = 0.85, top: float = 0.92, prefix: list | None = None, pull: float = 0.0) -> list:
    w = load()
    steps, d = len(x), w["g.weight_hh_l0"].shape[1]
    h = np.zeros((n, d), np.float32)
    z = np.full((n, 64 + steps), SIZE)
    lp = np.zeros(n)
    wi, wh, bi, bh = w["g.weight_ih_l0"].T, w["g.weight_hh_l0"].T, w["g.bias_ih_l0"], w["g.bias_hh_l0"]
    for t in range(steps):
        ref = np.concatenate([w["ref.weight"][z[:, 64 + t - k]] for k in (16, 32, 64)], -1)
        f = np.repeat(x[t][None], n, 0)
        u = np.maximum(0, np.concatenate([f, w["emb.weight"][z[:, 63 + t]], ref], -1) @ w["a.weight"].T + w["a.bias"])
        a, b = u @ wi + bi, h @ wh + bh
        ar, az, an = np.split(a, 3, -1)
        br, bz, bn = np.split(b, 3, -1)
        r, q = _sig(ar + br), _sig(az + bz)
        h = (1 - q) * np.tanh(an + r * bn) + q * h
        lg = np.maximum(0, np.concatenate([h, f, ref], -1) @ w["b.weight"].T + w["b.bias"]) @ w["c.weight"].T + w["c.bias"]
        lg[z[:, 63 + t] == REST, HOLD] = -1e9
        if t == 0:
            lg[:, HOLD] = -1e9
            lg[:, REST] = -1e9
        if x[t, 94]:
            lg[:, ON] += 2.0
        if pull:
            lg[:, ON:] += pull if x[t, 24] else -pull * 0.45 if t % 4 else 0.0
        if prefix is not None and t < len(prefix):
            c = np.full(n, prefix[t])
        else:
            g = lg / temp
            p = np.exp(g - g.max(-1, keepdims=True))
            p /= p.sum(-1, keepdims=True)
            o = np.argsort(-p, -1)
            s = np.take_along_axis(p, o, -1)
            s[(np.cumsum(s, -1) - s) > top] = 0
            s /= s.sum(-1, keepdims=True)
            c = np.take_along_axis(o, (np.cumsum(s, -1) < rng.random((n, 1))).sum(-1).clip(0, SIZE - 1)[:, None], -1)[:, 0]
            lp += np.log(np.maximum(1e-9, p[np.arange(n), c]))
        z[:, 64 + t] = c
    return [(z[i, 64:].tolist(), float(lp[i] / steps)) for i in range(n)]
