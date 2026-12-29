import argparse
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
KITS = ROOT / "app" / "content" / "kits"
KICKS, SNARES, CLAPS = (35, 36), (38, 40), (39,)
EDGE = 0.012
SPLIT = 420.0
RANGE = {"kick": (0.24, 0.5), "snare": (0.2, 0.42), "clap": (0.2, 0.4)}
LENGTH = {"kick": 0.42, "snare": 0.4, "clap": 0.38}


def fft_peak(x, sr, lo, hi):
    n = 1 << 15
    s = np.abs(np.fft.rfft(x * np.hanning(len(x)), n))
    f = np.fft.rfftfreq(n, 1 / sr)
    m = (f >= lo) & (f <= hi)
    return float(f[m][np.argmax(s[m])])


def tone(x, sr, cut, f, slope, n):
    w = x[cut - int(0.024 * sr):cut]
    t = np.arange(-len(w), 0) / sr
    env = 10 ** (slope * t / 20)
    a = np.stack([np.sin(2 * np.pi * f * t) * env, np.cos(2 * np.pi * f * t) * env], 1)
    c = np.linalg.lstsq(a, w, rcond=None)[0]
    k = np.arange(n) / sr
    e = 10 ** (slope * k / 20)
    return (c[0] * np.sin(2 * np.pi * f * k) + c[1] * np.cos(2 * np.pi * f * k)) * e


def slope_of(db, dt, t60):
    k = np.arange(len(db)) * dt
    s = np.polyfit(k, db, 1)[0] if len(db) > 2 else -200.0
    return float(np.clip(s, -60 / t60[0], -60 / t60[1]))


def split_low(x, sr):
    s = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    g = 1 / (1 + (f / SPLIT) ** 8)
    return np.fft.irfft(s * g, len(x)), np.fft.irfft(s * (1 - g), len(x))


def noise_tail(x, sr, cut, n, t60, rng):
    win, hop = 512, 128
    w = np.hanning(win + 1)[:-1]
    frames = [x[i:i + win] * w for i in range(max(0, int(np.argmax(np.abs(x))) + int(0.008 * sr)), cut - win + 1, hop)]
    if len(frames) < 2:
        return np.zeros(n)
    p = np.abs(np.fft.rfft(np.array(frames), axis=1)) ** 2
    f = np.fft.rfftfreq(win, 1 / sr)
    edges = np.geomspace(SPLIT * 0.8, min(17000, sr / 2), 19)
    count = n // hop + 6
    gain = np.zeros((count, len(f)))
    at = np.arange(count) * hop / sr
    for lo, hi in zip(edges, edges[1:]):
        m = (f >= lo) & (f < hi)
        if not m.any():
            continue
        db = 10 * np.log10(p[:, m].mean(1) + 1e-14)
        s = slope_of(db, hop / sr, t60)
        s *= 1.0 + 0.35 * max(0.0, np.log2(max(lo, 3000) / 3000))
        level = np.median(db[-3:])
        gain[:, m] = 10 ** ((level + s * at[:, None]) / 20)
    noise = rng.standard_normal((count, win)) * w
    spec = np.fft.rfft(noise, axis=1)
    spec *= gain / np.sqrt((w ** 2).sum())
    y = np.zeros(count * hop + win)
    for i, fr in enumerate(np.fft.irfft(spec, win, axis=1)):
        y[i * hop:i * hop + win] += fr * w
    y /= (w ** 2).sum() / hop
    return y[win // 2:win // 2 + n] * 1.0


def extend(x, sr, kind, seed=0):
    rng = np.random.default_rng(seed)
    stereo = np.atleast_2d(x.T).T
    mono = stereo.mean(1)
    cut = len(mono) - int(EDGE * sr)
    n = int(LENGTH[kind] * sr) - cut
    if n < int(0.03 * sr) or cut < int(0.05 * sr):
        return x
    out = []
    for c in range(stereo.shape[1]):
        y = stereo[:, c]
        low, high = split_low(y, sr)
        a = low[max(0, cut - int(0.045 * sr)):cut]
        q = fft_peak(a, sr, 35 if kind == "kick" else 110, 130 if kind == "kick" else SPLIT)
        h = int(0.01 * sr)
        beg = min(cut - 3 * h, int(np.argmax(np.abs(low))) + h)
        db = [20 * np.log10(np.sqrt((low[i:i + 2 * h] ** 2).mean()) + 1e-7) for i in range(max(0, beg), cut - 2 * h, h)]
        tail = tone(low, sr, cut, q, slope_of(np.array(db), h / sr, RANGE[kind]), n)
        lim = np.sqrt((a ** 2).mean()) * 1.6 + 1e-9
        tail *= min(1.0, lim / (np.abs(tail[: max(1, int(sr / max(q, 30)))]).max() + 1e-9))
        if kind != "kick":
            tail = tail + noise_tail(high, sr, cut, n, RANGE[kind], rng)
        z = np.zeros(cut + n)
        z[:cut] = y[:cut]
        z[cut:] = tail
        f = int(0.006 * sr)
        r = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, f))
        mix = y[cut:cut + f] / np.maximum(1e-3, np.linspace(1, 1 - f / (EDGE * sr), f))
        z[cut:cut + f] = tail[:f] * r + mix * (1 - r)
        e = int(0.04 * sr)
        z[-e:] *= np.linspace(1, 0, e) ** 2
        out.append(z)
    z = np.stack(out, 1)
    return z if x.ndim > 1 else z[:, 0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=KITS)
    ap.add_argument("--out", type=Path, default=KITS)
    A = ap.parse_args()
    n = 0
    for f in sorted(A.src.glob("*.flac")):
        note = int(f.stem.rsplit("_", 1)[1])
        kind = "kick" if note in KICKS else "snare" if note in SNARES else "clap" if note in CLAPS else None
        if not kind:
            continue
        x, sr = sf.read(str(f), dtype="float64")
        y = extend(x, sr, kind, note)
        if len(y) > len(x):
            sf.write(str(A.out / f.name), np.clip(y, -1, 1), sr, subtype="PCM_16")
            n += 1
    print(n)


if __name__ == "__main__":
    main()
