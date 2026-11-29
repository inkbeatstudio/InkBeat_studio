import numpy as np
import scipy.signal as ss


def music(sr=44100, dur=20.0, seed=0, stereo=True, beat=0.47, jitter=0.004):
    rng = np.random.default_rng(seed)
    t = np.arange(int(sr * dur)) / sr
    y = np.zeros_like(t)
    chords = [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]]
    for k in range(int(dur // 2)):
        a, b = int(k * 2 * sr), int((k + 1) * 2 * sr)
        tt = t[: b - a]
        env = np.minimum(1, tt / 0.01) * np.exp(-tt * 0.8) * np.minimum(1, (tt[-1] - tt) / 0.03)
        for m in chords[k % 4]:
            f = 440 * 2 ** ((m - 69) / 12)
            for h in range(1, 7):
                y[a:b] += 0.05 / h * np.sin(2 * np.pi * f * h * tt + rng.random() * 6) * env
    for k in np.arange(0, dur, beat):
        a = int((k + (rng.random() - 0.5) * 2 * jitter) * sr) if k > 0 else 0
        if a >= y.size:
            break
        n = int(0.3 * sr)
        tt = np.arange(min(n, len(y) - a)) / sr
        ph = 2 * np.pi * np.cumsum(45 + 80 * np.exp(-tt * 35)) / sr
        y[a:a + tt.size] += 0.35 * np.sin(ph) * np.exp(-tt * 9) * np.minimum(1, (tt[-1] - tt) / 0.02)
    b, a = ss.butter(2, [3000 / (sr / 2), 12000 / (sr / 2)], "band")
    for k in np.arange(beat / 2, dur, beat):
        s = int(k * sr)
        n = int(0.06 * sr)
        if s + n < y.size:
            y[s:s + n] += 0.08 * ss.lfilter(b, a, rng.standard_normal(n)) * np.exp(-np.arange(n) / sr * 60)
    y += 1e-4 * rng.standard_normal(y.size)
    y *= 0.5 / np.abs(y).max()
    if stereo:
        d = int(0.0004 * sr)
        return np.stack([y, np.r_[np.zeros(d), y[:-d]] * 0.97]).astype(np.float32)
    return y[None].astype(np.float32)


def vocal(sr=44100, dur=16.0, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(int(sr * dur)) / sr
    notes = [64, 67, 69, 67, 64, 62, 60, 62]
    f0 = np.zeros_like(t)
    for i, m in enumerate(notes * 4):
        a, b = int(i * 0.5 * sr), int((i + 1) * 0.5 * sr)
        if a >= t.size:
            break
        f0[a:b] = 440 * 2 ** ((m - 69) / 12)
    f0 *= 1 + 0.01 * np.sin(2 * np.pi * 5.5 * t)
    ph = 2 * np.pi * np.cumsum(f0) / sr
    y = sum(np.sin(h * ph) / h ** 1.3 for h in range(1, 16)) * 0.15
    gate = ((np.floor(t / 4) % 2 == 0) | (t % 4 < 3.2)).astype(float)
    gate = np.convolve(gate, np.hanning(int(0.03 * sr)) / np.hanning(int(0.03 * sr)).sum(), "same")
    y *= gate
    return np.stack([y, y]).astype(np.float32)


def add_clicks(y, sr, times, amp=0.6):
    y = y.copy()
    for t in times:
        i = int(t * sr)
        y[:, i] += amp
        y[:, i + 1] -= amp * 0.7
    return y


def add_clipping(y, sr, t0, t1, gain=4.0):
    y = y.copy()
    a, b = int(t0 * sr), int(t1 * sr)
    y[:, a:b] = np.clip(y[:, a:b] * gain, -1, 1)
    return y


def add_dropout(y, sr, t0, dur):
    y = y.copy()
    a = int(t0 * sr)
    y[:, a:a + int(dur * sr)] = 0
    return y


def add_hum(y, sr, base=50.0, level=0.01):
    t = np.arange(y.shape[1]) / sr
    h = sum(level / k * np.sin(2 * np.pi * base * k * t) for k in (1, 2, 3, 4))
    return (y + h).astype(np.float32)


def add_hiss(y, sr, level=0.003, seed=5):
    rng = np.random.default_rng(seed)
    b, a = ss.butter(2, 5000 / (sr / 2), "high")
    n = ss.lfilter(b, a, rng.standard_normal(y.shape)) * level * 3
    return (y + n).astype(np.float32)


def lowpass(y, sr, fc=11000):
    sos = ss.butter(16, fc / (sr / 2), output="sos")
    return ss.sosfiltfilt(sos, y, axis=1).astype(np.float32)
