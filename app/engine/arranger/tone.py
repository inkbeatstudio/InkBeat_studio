from __future__ import annotations

import numpy as np

THIRD = [25 * 2 ** (i / 3) for i in range(29) if 25 * 2 ** (i / 3) <= 16000]
N = 8192


def curve(y: np.ndarray, sr: int) -> list[float] | None:
    m = np.atleast_2d(y).mean(axis=0)
    win = 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)
    acc, step = np.zeros(N // 2), max(N, m.size // 60)
    for s in range(0, m.size - N, step):
        x = m[s:s + N]
        if float(np.mean(x ** 2)) < 1e-6:
            continue
        acc += np.abs(np.fft.rfft(x * win))[: N // 2] ** 2
    if acc.sum() <= 0:
        return None
    out = []
    for fc in THIRD:
        a, b = fc / 2 ** (1 / 6), fc * 2 ** (1 / 6)
        i, j = max(1, int(a * N / sr)), min(N // 2 - 1, int(np.ceil(b * N / sr)))
        out.append(10 * np.log10((float(acc[i:j + 1].mean()) * (b - a) if j >= i else 0.0) + 1e-20))
    mean = float(np.mean(out[6:26]))
    return [round(v - mean, 2) for v in out]


def mix_of(pid: str):
    from ..project import load_audio, load_project, workspace

    d = workspace() / pid
    mix, sr = None, 44100
    for t in load_project(pid)["tracks"]:
        f = d / "stems" / f"{t['id']}.wav"
        if t.get("drum_part") or t.get("virtual") or t.get("recorded") or not f.exists():
            continue
        y, sr = load_audio(f)
        y = y if y.shape[0] == 2 else np.repeat(y[:1], 2, 0)
        if mix is None:
            mix = y.copy()
        else:
            n = min(mix.shape[1], y.shape[1])
            mix = mix[:, :n] + y[:, :n]
    if mix is None or sr < 40000:
        return None
    return mix, sr


def of_project(pid: str) -> dict | None:
    from .audio_score import loudness

    got = mix_of(pid)
    if got is None:
        return None
    mix, sr = got
    win = min(mix.shape[1], 24 * sr)
    e = np.add.reduceat((mix ** 2).sum(0), np.arange(0, mix.shape[1], sr))
    k = max(1, win // sr)
    best = int(np.argmax(np.convolve(e, np.ones(k), "valid"))) * sr if e.size >= k else 0
    part = mix[:, best:best + win]
    c, lv = curve(part, sr), loudness(part, sr)
    return {"curve": c, "lufs": round(float(lv), 1)} if c and lv is not None else None

TARGET = {
    "pop": [[25, -9], [40, 4.5], [60, 8], [100, 9], [200, 4], [400, 2.5], [1000, -2.5], [2500, -4.5], [5000, -5.5], [10000, -10], [16000, -13]],
    "rnb": [[25, -6.5], [40, 4], [60, 9], [100, 9.5], [200, 6], [400, 0.5], [1000, -2], [2500, -4], [5000, -7.5], [10000, -11], [16000, -13.5]],
    "rock": [[25, -10.5], [40, 1], [60, 5.5], [100, 7], [200, 3], [400, 0], [1000, -2], [2500, -1], [5000, -5], [10000, -9], [16000, -11.5]],
    "folk": [[25, -9], [40, -1.5], [60, 6], [100, 8.5], [200, 7.5], [400, 4], [1000, -2.5], [2500, -6], [5000, -9], [10000, -12], [16000, -16]],
    "ballad": [[25, -8], [40, 2], [60, 8], [100, 9], [200, 6], [400, 4.5], [1000, -1.5], [2500, -5.5], [5000, -9.5], [10000, -11.5], [16000, -16.5]],
    "cine": [[25, -9.5], [40, 2], [60, 5.5], [100, 7.5], [200, 3], [400, 1.5], [1000, -1], [2500, -4], [5000, -6], [10000, -8.5], [16000, -11.5]],
    "lofi": [[25, -7.5], [40, 3], [60, 7.5], [100, 7.5], [200, 6], [400, 3.5], [1000, -2], [2500, -5], [5000, -9], [10000, -13], [16000, -18.5]],
    "house": [[25, -6.5], [40, 6.5], [60, 9], [100, 8.5], [200, 4], [400, 2.5], [1000, -2], [2500, -4.5], [5000, -6.5], [10000, -7.5], [16000, -9]],
    "techno": [[25, -10.5], [40, 0], [60, 9.5], [100, 9], [200, 2.5], [400, -0.5], [1000, -4], [2500, -4], [5000, -2.5], [10000, -5], [16000, -7.5]],
    "trance": [[25, -7], [40, 5.5], [60, 8], [100, 7], [200, 4], [400, 3], [1000, -2], [2500, -5.5], [5000, -5.5], [10000, -4.5], [16000, -8]],
    "trap": [[25, 3.5], [40, 11], [60, 12], [100, 11], [200, 3.5], [400, 0.5], [1000, -3], [2500, -5], [5000, -6.5], [10000, -8.5], [16000, -10]],
    "dnb": [[25, -6], [40, 6.5], [60, 11], [100, 10.5], [200, 3.5], [400, 0.5], [1000, -3.5], [2500, -3], [5000, -4.5], [10000, -5], [16000, -7.5]],
    "dubstep": [[25, 0], [40, 7.5], [60, 9.5], [100, 7], [200, 2.5], [400, 1.5], [1000, -2.5], [2500, -3], [5000, -3.5], [10000, -4], [16000, -5.5]],
    "latin": [[25, -8], [40, 3.5], [60, 9], [100, 9], [200, 4.5], [400, 1.5], [1000, -3], [2500, -5], [5000, -5], [10000, -11], [16000, -16.5]],
    "afro": [[25, -10], [40, 1.5], [60, 8], [100, 8.5], [200, 4.5], [400, 0.5], [1000, -2], [2500, -4.5], [5000, -4.5], [10000, -8], [16000, -10.5]],
}


def target(arch: str, dark: bool = False) -> list[float]:
    pts = TARGET.get(arch) or TARGET["pop"]
    x = np.log2([p[0] for p in pts])
    v = np.interp(np.log2(THIRD), x, [p[1] for p in pts])
    v = v - v[6:26].mean()
    if dark:
        v = v + np.array([1.0 if f < 220 else -1.2 * min(2.4, float(np.log2(f / 2500)) + 0.6) if f > 2500 else 0.0 for f in THIRD])
    return [float(a) for a in v]


def match(y: np.ndarray, sr: int, want: list[float], amount: float = 0.6, top: float = 5.0) -> np.ndarray:
    mine = curve(y, sr)
    if not mine or len(want) != len(mine):
        return y
    raw = np.array(want) - np.array(mine)
    soft = np.array([np.average(raw[max(0, i - 2):i + 3], weights=[2 if k == i else 1 for k in range(max(0, i - 2), min(len(raw), i + 3))]) for i in range(len(raw))])
    db = np.clip(soft * amount, -top, top)
    n = y.shape[-1]
    size = 1 << int(np.ceil(np.log2(n + sr)))
    f = np.fft.rfftfreq(size, 1 / sr)
    g = np.interp(np.log2(np.maximum(f, 1.0)), np.log2(THIRD), db)
    return np.fft.irfft(np.fft.rfft(y, size) * 10 ** (g / 20), size)[..., :n].astype(np.float32)
