from __future__ import annotations

CROSS = (120.0, 500.0, 3500.0)
KNEAD = (0.42, 0.36, 0.34, 0.34)
LOUD = -12.0
TOP = 0.97


def bands(y, sr: int) -> list:
    import numpy as np

    n = len(y)
    size = int(2 ** np.ceil(np.log2(n + sr)))
    spec = np.fft.rfft(y, size, axis=0)
    f = np.fft.rfftfreq(size, 1 / sr)
    with np.errstate(divide="ignore"):
        oct_ = np.log2(np.maximum(f, 1e-3))
    low = [1 / (1 + 2.0 ** (8 * (oct_ - np.log2(c)))) for c in CROSS]
    cut = [low[0], low[1] - low[0], low[2] - low[1], 1 - low[2]]
    return [np.fft.irfft(spec * np.clip(g, 0, 1)[:, None], size, axis=0)[:n].astype(np.float32) for g in cut]


def _level(p, sr: int, sec: float):
    import numpy as np
    from scipy.ndimage import uniform_filter1d

    return 10 * np.log10(uniform_filter1d(p, max(3, int(sec * sr)), mode="nearest") + 1e-9)


def knead(y, sr: int, amount: float = 1.0):
    import numpy as np
    from scipy.ndimage import uniform_filter1d

    out = np.zeros_like(y)
    hop = max(1, sr // 1000)
    t = np.arange(len(y))
    for part, k in zip(bands(y, sr), KNEAD):
        p = (part ** 2).mean(axis=1)[::hop]
        rate = sr / hop
        fast, slow = _level(p, rate, 0.09), _level(p, rate, 3.0)
        g = -k * amount * np.clip(fast - slow, -14, 12)
        g[slow < -55] = 0.0
        g = uniform_filter1d(np.clip(g, -5.0, 4.5), max(3, int(0.06 * rate)), mode="nearest")
        out += part * (10 ** (np.interp(t, np.arange(len(g)) * hop, g) / 20))[:, None].astype(np.float32)
    return out


def limit(y, sr: int, top: float = TOP):
    import numpy as np
    from scipy.ndimage import maximum_filter1d, uniform_filter1d

    peak = np.abs(y).max(axis=1)
    if not len(peak) or peak.max() <= top:
        return y
    w = max(3, int(0.005 * sr) | 1)
    g = np.minimum(1.0, top / np.maximum(maximum_filter1d(peak, w), 1e-6))
    slow = -maximum_filter1d(-g, 1)
    r = max(3, int(0.05 * sr) | 1)
    soft = np.minimum(slow, uniform_filter1d(g, r))
    g = uniform_filter1d(np.minimum(g, soft), w)
    return np.clip(y * g[:, None], -top, top).astype(np.float32)


def master(y, sr: int, loud: float = LOUD, amount: float = 0.6):
    import numpy as np

    from .album import lufs

    z = knead(y, sr, amount)
    for _ in range(3):
        now = lufs(z.T, sr)
        if not np.isfinite(now) or abs(loud - now) < 0.3:
            break
        z = limit(z * 10 ** (float(np.clip(loud - now, -14, 14)) / 20), sr)
    return limit(z, sr)
