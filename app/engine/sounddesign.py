from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.signal import oaconvolve, sosfilt

SR = 44100
TAU = 2 * np.pi


def ns(sec: float) -> int:
    return max(1, int(round(sec * SR)))


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def tline(n: int) -> np.ndarray:
    return np.arange(n) / SR


def st(x, pan=0.0):
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        return x
    p = (np.clip(pan, -1, 1) + 1) * np.pi / 4
    return np.vstack([x * np.cos(p), x * np.sin(p)]) * np.sqrt(2)


def mono(x):
    x = np.asarray(x)
    return x.mean(axis=0) if x.ndim == 2 else x


def fit(x, n):
    x = np.atleast_1d(x)
    if x.shape[-1] >= n:
        return x[..., :n]
    pad = [(0, 0)] * (x.ndim - 1) + [(0, n - x.shape[-1])]
    return np.pad(x, pad)


def fade(x, a=0.002, r=0.01):
    x = np.array(x, dtype=np.float64)
    n = x.shape[-1]
    ia, ir = min(n, ns(a)), min(n, ns(r))
    if ia > 1:
        x[..., :ia] *= np.linspace(0, 1, ia)
    if ir > 1:
        x[..., -ir:] *= np.linspace(1, 0, ir)
    return x


def env_exp(n, tau, hold=0.0):
    t = tline(n)
    return np.where(t < hold, 1.0, np.exp(-np.maximum(0, t - hold) / max(1e-4, tau)))


def adsr(n, a=0.005, d=0.15, s=0.7, r=0.2, gate=None):
    t = tline(n)
    g = n / SR if gate is None else gate
    e = np.where(t < a, t / max(a, 1e-5), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    lv = s + (1 - s) * np.exp(-max(0, g - a) / max(d, 1e-4)) if g >= a else g / max(a, 1e-5)
    return np.where(t < g, e, lv * np.exp(-(t - g) / max(r / 3, 1e-4)))


def noise(n, rng):
    return rng.uniform(-1, 1, n)


def pink(n, rng):
    w = rng.standard_normal(n)
    f = np.fft.rfft(w)
    k = np.arange(len(f))
    k[0] = 1
    f /= np.sqrt(k)
    y = np.fft.irfft(f, n)
    return y / (np.abs(y).max() + 1e-9)


def _phase(f, n, ph0=0.0):
    inc = np.broadcast_to(np.asarray(f, dtype=np.float64), (n,)) / SR
    return (ph0 + np.cumsum(inc)) % 1.0, inc


def _blep(t, dt):
    out = np.zeros_like(t)
    dt = np.maximum(dt, 1e-9)
    m = t < dt
    x = t[m] / dt[m]
    out[m] = x + x - x * x - 1
    m = t > 1 - dt
    x = (t[m] - 1) / dt[m]
    out[m] = x * x + x + x + 1
    return out


def saw(f, n, ph0=0.0):
    ph, dt = _phase(f, n, ph0)
    return 2 * ph - 1 - _blep(ph, dt)


def square(f, n, ph0=0.0, pw=0.5):
    ph, dt = _phase(f, n, ph0)
    a = 2 * ph - 1 - _blep(ph, dt)
    p2 = (ph + pw) % 1.0
    b = 2 * p2 - 1 - _blep(p2, dt)
    return (a - b) * 0.5


def sine(f, n, ph0=0.0):
    ph, _ = _phase(f, n, ph0)
    return np.sin(TAU * ph)


def tri(f, n, ph0=0.0):
    ph, _ = _phase(f, n, ph0)
    return 1 - 4 * np.abs(ph - 0.5)


def _bq(kind, f, q=0.707, gain=0.0):
    f = float(np.clip(f, 10, SR * 0.45))
    w = TAU * f / SR
    c, s = np.cos(w), np.sin(w)
    al = s / (2 * max(q, 1e-3))
    A = 10 ** (gain / 40)
    if kind == "lp":
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]; a = [1 + al, -2 * c, 1 - al]
    elif kind == "hp":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]; a = [1 + al, -2 * c, 1 - al]
    elif kind == "bp":
        b = [al, 0, -al]; a = [1 + al, -2 * c, 1 - al]
    elif kind == "peak":
        b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
    elif kind == "low":
        sa = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) - (A - 1) * c + sa), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sa)]
        a = [(A + 1) + (A - 1) * c + sa, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sa]
    elif kind == "high":
        sa = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa)]
        a = [(A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa]
    else:
        raise ValueError(kind)
    return np.array([[b[0] / a[0], b[1] / a[0], b[2] / a[0], 1.0, a[1] / a[0], a[2] / a[0]]])


def filt(x, kind, f, q=0.707, gain=0.0, order=1):
    sos = np.vstack([_bq(kind, f, q, gain)] * order)
    return sosfilt(sos, x, axis=-1)


def sweep(x, kind, fc, q=0.707, block=64):
    x = np.asarray(x, dtype=np.float64)
    n = x.shape[-1]
    fc = np.broadcast_to(np.asarray(fc, dtype=np.float64), (n,))
    out = np.empty_like(x)
    zi = np.zeros((1,) + x.shape[:-1] + (2,))
    for i in range(0, n, block):
        sos = _bq(kind, fc[i], q)
        out[..., i:i + block], zi = sosfilt(sos, x[..., i:i + block], axis=-1, zi=zi)
    return out


def sat(x, drive=2.0):
    d = max(1e-3, drive)
    return np.tanh(x * d) / np.tanh(d)


def softclip(x, ceil=0.97):
    return np.tanh(x / ceil) * ceil


def fold(x, amt=1.0):
    return np.sin(x * (1 + amt) * np.pi / 2)


def crush(x, bits=8, down=1):
    q = 2 ** (bits - 1)
    y = np.round(x * q) / q
    if down > 1:
        idx = (np.arange(y.shape[-1]) // down) * down
        y = y[..., idx]
    return y


def chorus(x, depth=0.0025, rate=0.7, mix=0.45, base=0.011):
    x = st(x)
    n = x.shape[1]
    t = tline(n)
    i = np.arange(n, dtype=np.float64)
    out = np.empty_like(x)
    for ch in range(2):
        d = (base + depth * (0.5 + 0.5 * np.sin(TAU * rate * t + ch * np.pi / 2))) * SR
        out[ch] = np.interp(i - d, i, x[ch], left=0.0)
    return x * (1 - mix * 0.5) + out * mix


def delay(x, sec, fb=0.35, mix=0.25, hp=350, lp=4500, pingpong=True, taps=6):
    x = st(x)
    d = ns(sec)
    n = x.shape[1]
    out = np.zeros((2, n + d * taps))
    out[:, :n] += x
    cur = filt(filt(x, "hp", hp), "lp", lp)
    for k in range(1, taps + 1):
        g = mix * fb ** (k - 1)
        if g < 0.004:
            break
        src = cur[::-1] if pingpong and k % 2 == 1 else cur
        out[:, k * d:k * d + n] += src * g
        cur = filt(cur, "lp", lp * 0.85)
    return out


@lru_cache(maxsize=24)
def _ir(decay: float, damp: float, size: float, seed: int):
    rng = np.random.default_rng(seed)
    n = ns(decay * 1.15)
    t = tline(n)
    out = []
    for ch in range(2):
        w = rng.standard_normal(n)
        lo = filt(w, "lp", 2200)
        hi = w - lo
        y = lo * np.exp(-6.9 * t / decay) + hi * np.exp(-6.9 * t / max(0.05, decay * damp))
        er = np.zeros(n)
        for k in range(10):
            p = int(SR * size * 0.004 * (1 + k * 1.7 + rng.random()))
            if p < n:
                er[p] += (0.75 ** k) * (1 if rng.random() > 0.5 else -1) * 4
        y = y + er
        att = ns(0.004 + size * 0.01)
        y[:att] *= np.linspace(0, 1, att)
        out.append(y / np.sqrt(np.sum(y ** 2)))
    return np.array(out)


def reverb(x, decay=1.6, mix=0.22, damp=0.45, size=1.0, pre=0.012, hp=220, lp=9000, seed=7):
    x = st(x)
    ir = _ir(round(decay, 2), round(damp, 2), round(size, 2), seed)
    send = filt(filt(x, "hp", hp), "lp", lp)
    p = ns(pre)
    n = x.shape[1]
    wet = np.zeros((2, n + ir.shape[1] + p))
    for ch in range(2):
        w = oaconvolve(send[ch], ir[ch])
        wet[ch, p:p + len(w)] += w
    out = np.zeros_like(wet)
    out[:, :n] += x * (1 - mix * 0.35)
    return out + wet * mix * 1.6


def widen(x, amt=0.3):
    x = st(x)
    m, s = (x[0] + x[1]) / 2, (x[0] - x[1]) / 2
    s = s * (1 + amt)
    return np.vstack([m + s, m - s])


def haas(x, ms=12.0, mix=0.5):
    x = mono(x)
    d = ns(ms / 1000)
    r = np.concatenate([np.zeros(d), x])[:len(x)]
    return np.vstack([x, x * (1 - mix) + r * mix])


def pump(x, bpm, depth=0.55, curve=0.18, every=1.0):
    n = x.shape[-1]
    t = tline(n)
    beat = 60.0 / bpm * every
    ph = (t % beat) / beat
    g = 1 - depth * np.exp(-ph / max(1e-3, curve)) * (1 - ph)
    return x * g


def glue(x, thresh=0.35, ratio=3.0, drive=1.15):
    x = st(x)
    env = filt(np.abs(x).max(axis=0), "lp", 12)
    env = np.maximum(env, 1e-6)
    over = np.maximum(1.0, env / thresh)
    g = over ** (1 / ratio - 1)
    return sat(x * g * 1.25, drive)


def lofi(x, rng, amount=0.6, bpm=None):
    x = st(x)
    n = x.shape[1]
    t = tline(n)
    i = np.arange(n, dtype=np.float64)
    wow = (0.0018 * np.sin(TAU * 0.55 * t) + 0.0004 * np.sin(TAU * 6.3 * t + 1.1)) * amount * SR
    y = np.vstack([np.interp(i - 40 - wow, i, x[ch], left=0.0) for ch in range(2)])
    y = filt(filt(y, "lp", 9000 - 4500 * amount, 0.6), "hp", 70)
    y = sat(y, 1 + amount)
    y = crush(y, bits=int(14 - 5 * amount))
    cr = np.zeros(n)
    k = rng.integers(0, n, int(n / SR * 9 * amount) + 1)
    cr[k] = rng.uniform(-0.25, 0.25, len(k))
    cr = filt(cr, "bp", 2500, 0.8)
    hiss = filt(noise(n, rng), "bp", 6000, 0.5) * 0.004 * amount
    return y + (cr + hiss) * amount


def tape_stop(x, start, length=0.6):
    x = st(x)
    n = x.shape[1]
    s0, L = ns(start), ns(length)
    rate = np.ones(n)
    seg = np.linspace(1, 0, L) ** 1.6
    rate[s0:s0 + L] = seg[: max(0, min(L, n - s0))]
    rate[s0 + L:] = 0
    pos = np.cumsum(rate)
    pos = np.clip(pos, 0, n - 1)
    return np.vstack([np.interp(pos, np.arange(n), x[ch]) for ch in range(2)])


def normalize(x, peak=0.89):
    m = float(np.abs(x).max()) if np.size(x) else 0.0
    return x * (peak / m) if m > 1e-9 else x


def finish(x, peak=0.89, hp=25):
    y = filt(np.asarray(x, dtype=np.float64), "hp", hp)
    y = normalize(y, 1.0)
    y = softclip(y * 1.05, 0.98)
    return normalize(fade(y, 0.0005, 0.006), peak)


def trim(x, floor_db=-58.0, keep=0.05):
    x = st(x)
    e = np.abs(x).max(axis=0)
    thr = e.max() * 10 ** (floor_db / 20)
    idx = np.nonzero(e > thr)[0]
    if not len(idx):
        return x
    end = min(x.shape[1], idx[-1] + ns(keep))
    return fade(x[:, :end], 0.0, min(0.05, end / SR / 4))


def wrap_tail(x, n):
    x = st(x)
    out = fit(x, n).copy()
    tail = x[:, n:]
    k = 0
    while tail.shape[1] > 0 and k < 4:
        m = min(n, tail.shape[1])
        out[:, :m] += tail[:, :m]
        tail = tail[:, m:]
        k += 1
    return out


def kick(rng, f0=240, f1=50, ptau=0.035, decay=0.42, hold=0.02, click=0.6, knock=0.3, drive=1.6, dur=0.9, sub=0.0, tone=1.0):
    n = ns(dur)
    t = tline(n)
    f = f1 + (f0 - f1) * np.exp(-t / ptau)
    body = np.sin(TAU * np.cumsum(f) / SR)
    amp = env_exp(n, decay, hold)
    y = body * amp
    if sub > 0:
        y += sine(f1 * 0.5 + 0 * t, n) * env_exp(n, decay * 1.8, hold) * sub * 0.5
    c = filt(noise(n, rng), "bp", 4500 * tone, 0.7) * env_exp(n, 0.0035) * click
    c += np.sin(TAU * 1200 * tone * t) * env_exp(n, 0.002) * click * 0.6
    k = filt(noise(n, rng), "bp", 180, 1.2) * env_exp(n, 0.025) * knock * 2.5
    y = sat(y + c + k, drive)
    y = filt(y, "hp", 28)
    return fade(y, 0.0003, 0.02)


def snare(rng, tone=190, decay=0.11, ndecay=0.17, nmix=0.7, bright=1.0, snap=0.5, room=0.18, dur=0.6, drive=1.4):
    n = ns(dur)
    t = tline(n)
    f = tone * (1 + 0.35 * np.exp(-t / 0.012))
    body = (np.sin(TAU * np.cumsum(f) / SR) + 0.55 * np.sin(TAU * np.cumsum(f * 1.62) / SR)) * env_exp(n, decay)
    w = noise(n, rng)
    nz = filt(filt(w, "hp", 1100), "lp", 8000 * bright, 0.6) * env_exp(n, ndecay)
    nz = filt(nz, "peak", 4500 * bright, 0.8, 1.5)
    sn = filt(w, "bp", 3200, 1.5) * env_exp(n, 0.006) * snap * 2
    y = sat(body * (1 - nmix) * 1.4 + nz * nmix * 1.6 + sn, drive)
    if room > 0:
        y = mono(fit(reverb(y, 0.45, room, 0.35, 0.4, 0.004, 400), n))
    return fade(y, 0.0003, 0.02)


def clap(rng, decay=0.16, f=1400, spread=0.011, bursts=4, room=0.25, dur=0.7, bright=1.0):
    n = ns(dur)
    y = np.zeros(n)
    w = noise(n, rng)
    for k in range(bursts):
        s = int((k * spread + rng.uniform(-0.002, 0.002)) * SR) if k else 0
        e = np.zeros(n)
        L = n - s
        e[s:] = np.exp(-tline(L) / (decay if k == bursts - 1 else 0.0065))
        y += w * e * (0.7 + 0.3 * rng.random())
    y = filt(filt(y, "bp", f, 0.9), "high", 4000 * bright, 0.7, 4)
    y = sat(y * 1.5, 1.5)
    if room > 0:
        y = mono(fit(reverb(y, 0.7, room, 0.4, 0.5, 0.006, 500), n))
    return fade(y, 0.0003, 0.02)


METAL = np.array([205.3, 304.4, 369.6, 522.7, 540.0, 800.0])


def hat(rng, decay=0.045, pitch=1.0, hp=7200, nmix=0.35, dur=None, bright=1.0, ring=1.0):
    dur = dur or min(2.0, max(0.12, decay * 7))
    n = ns(dur)
    m = sum(square(f * pitch * ring, n, rng.random()) for f in METAL) / len(METAL)
    y = filt(m, "bp", 9000 * bright, 0.9) * (1 - nmix) + filt(noise(n, rng), "hp", 9000) * nmix
    y = filt(filt(y, "hp", hp, 0.7, 2), "lp", 13000 * min(1.15, bright), 0.7)
    e = env_exp(n, decay) * (0.6 + 0.4 * env_exp(n, decay * 0.3))
    return fade(filt(sat(y * e * 2.2, 1.3), "lp", 15000, 0.7), 0.0002, 0.01)


def cymbal(rng, decay=1.6, pitch=1.0, kind="crash", dur=None):
    dur = dur or decay * 1.4
    n = ns(dur)
    m = sum(square(f * pitch * 1.5, n, rng.random()) for f in METAL) / len(METAL)
    w = noise(n, rng)
    if kind == "ride":
        bell = sum(np.sin(TAU * f * tline(n)) * env_exp(n, decay * 0.5) for f in (3150 * pitch, 4890 * pitch, 6800 * pitch)) / 3
        y = filt(m, "bp", 5000, 0.7) * 0.6 + filt(w, "hp", 7000) * 0.25 + bell * 0.45
        e = env_exp(n, decay * 0.7)
    else:
        y = filt(m, "hp", 4000) * 0.45 + filt(w, "hp", 3500) * 0.75
        e = env_exp(n, decay) * np.minimum(1, tline(n) / 0.004)
    return fade(filt(sat(filt(y, "hp", 2500) * e * 2, 1.2), "lp", 14000, 0.7), 0.0005, 0.08)


def rim(rng, f=1700, decay=0.018):
    n = ns(0.25)
    t = tline(n)
    y = np.sin(TAU * f * t) * env_exp(n, decay) + filt(noise(n, rng), "bp", 2400, 2) * env_exp(n, 0.008) * 1.4
    y += np.sin(TAU * 480 * t) * env_exp(n, decay * 1.5) * 0.5
    return fade(sat(y, 1.6), 0.0002, 0.01)


def tom(rng, f=140, decay=0.32, drop=0.45):
    n = ns(decay * 3)
    t = tline(n)
    fr = f * (1 + drop * np.exp(-t / 0.05))
    y = np.sin(TAU * np.cumsum(fr) / SR) * env_exp(n, decay) + filt(noise(n, rng), "bp", f * 3, 1.5) * env_exp(n, 0.02) * 0.6
    return fade(sat(y, 1.3), 0.0003, 0.02)


def conga(rng, f=330, decay=0.16, slap=0.5):
    n = ns(0.6)
    t = tline(n)
    fr = f * (1 + 0.25 * np.exp(-t / 0.012))
    y = np.sin(TAU * np.cumsum(fr) / SR) * env_exp(n, decay) + filt(noise(n, rng), "bp", 1800, 1.2) * env_exp(n, 0.012) * slap
    return fade(sat(y, 1.2), 0.0002, 0.02)


def shaker(rng, dur=0.16, f=7000, att=0.012):
    n = ns(dur + 0.05)
    t = tline(n)
    e = np.minimum(1, t / att) * np.exp(-np.maximum(0, t - att) / (dur * 0.35))
    y = filt(filt(noise(n, rng), "bp", f, 1.2), "hp", 3000) * e
    return fade(y * 1.8, 0.0005, 0.01)


def tamb(rng, decay=0.22):
    n = ns(decay * 3)
    t = tline(n)
    j = sum(np.sin(TAU * rng.uniform(5200, 9800) * t + rng.random() * 6) * env_exp(n, decay * rng.uniform(0.5, 1)) for _ in range(9)) / 9
    sh = fit(shaker(rng, decay * 0.6, 8500, 0.002), n)
    return fade(j * 0.8 + sh * 0.6, 0.0002, 0.02)


def cowbell(rng, decay=0.28, pitch=1.0):
    n = ns(decay * 3)
    y = (square(540 * pitch, n) + square(800 * pitch, n)) * 0.5
    y = filt(y, "bp", 1500 * pitch, 1.4)
    e = 0.65 * env_exp(n, 0.03) + 0.35 * env_exp(n, decay)
    return fade(sat(y * e * 2.4, 1.4), 0.0002, 0.02)


def clave(rng, f=2500, decay=0.025):
    n = ns(0.25)
    return fade(np.sin(TAU * f * tline(n)) * env_exp(n, decay) * 1.1, 0.0002, 0.01)


def woodblock(rng, f=900):
    n = ns(0.3)
    t = tline(n)
    y = (np.sin(TAU * f * t) + 0.5 * np.sin(TAU * f * 2.7 * t)) * env_exp(n, 0.04) + filt(noise(n, rng), "bp", f * 2, 3) * env_exp(n, 0.006)
    return fade(y, 0.0002, 0.01)


def snap(rng):
    n = ns(0.5)
    y = filt(noise(n, rng), "bp", 2600, 2.2) * env_exp(n, 0.012) * 2.2
    y += filt(noise(n, rng), "bp", 1200, 1.5) * env_exp(n, 0.004)
    return fade(mono(fit(reverb(y, 0.6, 0.35, 0.4, 0.4, 0.004, 600), n)), 0.0002, 0.02)


def triangle(rng, f=1250, decay=1.2):
    n = ns(decay * 2)
    t = tline(n)
    y = sum(np.sin(TAU * f * r * t) * env_exp(n, decay / (1 + i)) / (1 + i) for i, r in enumerate((1, 2.76, 5.4, 8.9)))
    return fade(y, 0.0003, 0.05)


def logdrum(rng, f=55, decay=0.42, wood=0.6):
    n = ns(decay * 2.5)
    t = tline(n)
    fr = f * (1 + 1.6 * np.exp(-t / 0.018))
    y = np.sin(TAU * np.cumsum(fr) / SR) * env_exp(n, decay, 0.01)
    y += filt(np.sin(TAU * np.cumsum(fr * 2.01) / SR), "bp", 700, 1.5) * env_exp(n, decay * 0.4) * wood
    y += filt(noise(n, rng), "bp", 1500, 2) * env_exp(n, 0.006) * 0.4
    return fade(sat(y * 1.3, 2.2), 0.0002, 0.03)


def riser(rng, dur=4.0, kind="noise", f0=300, f1=9000):
    n = ns(dur)
    t = tline(n)
    k = t / dur
    fc = f0 * (f1 / f0) ** (k ** 1.4)
    y = sweep(noise(n, rng), "bp", fc, 2.0) * 1.6
    if kind != "noise":
        pf = 110 * 2 ** (3 * k ** 1.6)
        y = y * 0.6 + sum(saw(pf * r, n, rng.random()) for r in (1, 1.007, 0.993)) / 3 * 0.35
    y = st(y * (k ** 1.8))
    y = reverb(chorus(y, 0.003, 0.4, 0.4), 2.4, 0.3)
    return fade(fit(y, n + ns(1.0)), 0.01, 0.4)


def downlifter(rng, dur=2.5):
    n = ns(dur)
    t = tline(n)
    k = t / dur
    fc = 9000 * (200 / 9000) ** (k ** 0.7)
    y = sweep(noise(n, rng), "bp", fc, 1.6) * (1 - k) ** 1.2 * 1.8
    return fade(fit(reverb(st(y), 2.0, 0.3), n + ns(1.0)), 0.003, 0.3)


def impact(rng, dur=3.5):
    n = ns(dur)
    t = tline(n)
    f = 30 + 90 * np.exp(-t / 0.25)
    sub = np.sin(TAU * np.cumsum(f) / SR) * env_exp(n, 1.1, 0.02)
    hit = filt(noise(n, rng), "lp", 5000) * env_exp(n, 0.12) * 0.8
    y = sat(sub * 1.2 + hit, 1.8)
    return fade(fit(reverb(st(y), 3.2, 0.35, 0.5, 1.6), n + ns(1.5)), 0.0003, 0.6)


def subdrop(rng, dur=2.0):
    n = ns(dur)
    t = tline(n)
    f = 25 + 55 * np.exp(-t / 0.5)
    return fade(sat(np.sin(TAU * np.cumsum(f) / SR) * env_exp(n, dur * 0.45, 0.05) * 1.3, 1.5), 0.0005, 0.2)


def reverse_crash(rng, dur=2.2):
    c = cymbal(rng, dur * 0.8, 1.0, "crash", dur)
    y = reverb(st(c), 1.8, 0.3)[:, ::-1]
    return fade(y[:, -ns(dur):], 0.05, 0.003)


def laser(rng, dur=0.7):
    n = ns(dur)
    t = tline(n)
    f = 200 + 3800 * np.exp(-t / 0.08)
    y = np.sin(TAU * np.cumsum(f) / SR + 2.5 * np.sin(TAU * np.cumsum(f * 1.5) / SR)) * env_exp(n, 0.2)
    return fade(fit(delay(st(y), 0.12, 0.45, 0.4), n + ns(0.8)), 0.0005, 0.2)


def whoosh(rng, dur=1.6):
    n = ns(dur)
    t = tline(n)
    k = t / dur
    e = np.sin(np.pi * k) ** 2
    fc = 400 + 5000 * np.sin(np.pi * k)
    y = sweep(noise(n, rng), "bp", fc, 1.2) * e * 1.6
    pan = np.sin(np.pi * (k - 0.5))
    p = (pan + 1) * np.pi / 4
    return fade(np.vstack([y * np.cos(p), y * np.sin(p)]) * 1.4, 0.01, 0.1)


def vinyl(rng, dur=6.0):
    n = ns(dur)
    cr = np.zeros(n)
    k = rng.integers(0, n, int(dur * 30))
    cr[k] = rng.uniform(-0.6, 0.6, len(k))
    y = filt(cr, "bp", 2400, 0.7) + filt(noise(n, rng), "bp", 5000, 0.4) * 0.03 + np.sin(TAU * 60 * tline(n)) * 0.006
    return fade(st(y * 1.5, 0), 0.05, 0.05)


VOWELS = {"a": [(800, 80, 1.0), (1150, 90, 0.5), (2900, 120, 0.25), (3900, 130, 0.12)],
          "o": [(450, 70, 1.0), (800, 80, 0.4), (2830, 100, 0.12), (3800, 120, 0.06)],
          "e": [(400, 60, 1.0), (1700, 90, 0.45), (2600, 100, 0.3), (3200, 120, 0.12)],
          "i": [(300, 50, 1.0), (2250, 90, 0.35), (2950, 110, 0.25), (3600, 120, 0.1)],
          "u": [(330, 60, 1.0), (700, 70, 0.3), (2500, 100, 0.08), (3500, 120, 0.04)]}


def vox(rng, m, dur, vowel="a", vib=0.25, breath=0.15, scoop=1.0, vel=1.0):
    n = ns(dur + 0.25)
    t = tline(n)
    f0 = hz(m)
    vibr = 1 + 0.012 * vib * np.sin(TAU * 5.4 * t) * np.minimum(1, t / 0.25)
    sc = 2 ** (-scoop * np.exp(-t / 0.035) / 12)
    jit = 1 + 0.002 * filt(rng.standard_normal(n), "lp", 30)
    src = saw(f0 * vibr * sc * jit, n) * 0.6 + noise(n, rng) * breath
    y = np.zeros(n)
    for f, bw, g in VOWELS.get(vowel, VOWELS["a"]):
        y += filt(src, "bp", f, f / bw, order=2) * g
    e = adsr(n, 0.012, 0.25, 0.8, 0.12, gate=dur)
    return fade(y * e * 18.0 * vel, 0.001, 0.02)


def ks(rng, f, dur, bright=0.6, damp=0.996, pick=0.5):
    n = ns(dur + 0.3)
    N = max(2, int(round(SR / f)))
    total = n + N + 1
    y = np.zeros(total)
    exc = filt(noise(N, rng), "lp", 1500 + 9000 * bright)
    y[:N] = exc - np.roll(exc, int(N * pick)) * 0.5
    for k in range(N, total, N):
        m = min(N, total - k)
        y[k:k + m] = damp * 0.5 * (y[k - N:k - N + m] + y[k - N + 1:k - N + m + 1])
        if m == N:
            y[k + N - 1] = damp * 0.5 * (y[k - 1] + y[k])
    out = y[:n]
    return fade(out * adsr(n, 0.001, 1.0, 1.0, 0.15, gate=dur), 0.0005, 0.02)


def fm(rng, f, n, ratio, index, ienv_tau, amp_tau, hold=0.0):
    t = tline(n)
    ie = index * np.exp(-t / max(1e-3, ienv_tau))
    mod = np.sin(TAU * f * ratio * t) * ie
    return np.sin(TAU * f * t + mod) * env_exp(n, amp_tau, hold)


def inst_ep(rng, m, vel, dur, bright=1.0):
    f = hz(m)
    n = ns(dur + 0.8)
    low = np.clip((84 - m) / 36, 0.2, 1.4)
    y = fm(rng, f, n, 1.0, 1.6 * vel * bright, 0.5, 2.2 * low, 0.01) * 0.8
    y += fm(rng, f, n, 14.0, 0.9 * vel * bright, 0.03, 0.25) * 0.18
    y += np.sin(TAU * f * 2 * tline(n)) * env_exp(n, 0.8 * low) * 0.08
    y *= adsr(n, 0.002, 5, 1, 0.25, gate=dur)
    t = tline(n)
    p = 0.35 * np.sin(TAU * 4.2 * t)
    return np.vstack([y * (1 - p), y * (1 + p)]) * 0.7


def inst_bell(rng, m, vel, dur):
    f = hz(m)
    n = ns(dur + 1.6)
    y = fm(rng, f, n, 3.5, 3.0 * vel, 0.6, 1.4) * 0.7 + fm(rng, f * 2, n, 1.0, 0.6, 0.2, 0.5) * 0.15
    return st(y * adsr(n, 0.001, 9, 1, 0.6, gate=dur + 1.0), rng.uniform(-0.3, 0.3))


def inst_kalimba(rng, m, vel, dur):
    f = hz(m)
    n = ns(min(dur, 1.0) + 1.0)
    t = tline(n)
    y = sum(np.sin(TAU * f * r * t) * env_exp(n, d) * g for r, d, g in ((1, 0.9, 1), (5.4, 0.12, 0.25), (9.8, 0.05, 0.12)))
    y += filt(noise(n, rng), "bp", f * 2, 4) * env_exp(n, 0.004) * 0.2
    return st(y * 0.8 * vel, rng.uniform(-0.25, 0.25))


def inst_marimba(rng, m, vel, dur):
    f = hz(m)
    n = ns(0.9)
    t = tline(n)
    y = sum(np.sin(TAU * f * r * t) * env_exp(n, d) * g for r, d, g in ((1, 0.35, 1), (3.93, 0.06, 0.35), (9.2, 0.02, 0.1)))
    return st(y * vel, rng.uniform(-0.2, 0.2))


def inst_pluck(rng, m, vel, dur, bright=1.0, decay=0.35):
    f = hz(m)
    n = ns(min(dur, 1.2) + 0.5)
    t = tline(n)
    x = (saw(f, n, rng.random()) + saw(f * 1.006, n, rng.random()) + 0.5 * square(f * 0.5, n)) / 2.5
    fc = 300 + (5500 * bright * vel) * np.exp(-t / 0.09)
    y = sweep(x, "lp", fc, 1.1) * env_exp(n, decay, 0.005)
    return chorus(st(y), 0.002, 0.9, 0.35)


def inst_pad(rng, m, vel, dur, cutoff=2200, voices=7, det=0.18):
    f = hz(m)
    n = ns(dur + 1.0)
    t = tline(n)
    L = np.zeros(n)
    R = np.zeros(n)
    for v in range(voices):
        d = (v - (voices - 1) / 2) / max(1, (voices - 1) / 2) * det
        x = saw(f * 2 ** (d / 12), n, rng.random())
        p = (v / max(1, voices - 1))
        L += x * (1 - p)
        R += x * p
    y = np.vstack([L, R]) / voices * 1.6
    lfo = cutoff * (1 + 0.25 * np.sin(TAU * 0.3 * t + rng.random() * 6))
    y = sweep(y, "lp", lfo, 0.8)
    return y * adsr(n, 0.35, 0.8, 0.85, 0.9, gate=dur) * vel


def inst_supersaw(rng, m, vel, dur, cutoff=5200):
    f = hz(m)
    n = ns(dur + 0.4)
    y = inst_pad(rng, m, 1.0, dur, cutoff, 7, 0.22)
    y = fit(y, n) * adsr(n, 0.004, 0.3, 0.85, 0.25, gate=dur)[None, :]
    return y * vel


def inst_lead(rng, m, vel, dur, shape="saw", cutoff=4200):
    f = hz(m)
    n = ns(dur + 0.3)
    t = tline(n)
    vib = 1 + 0.006 * np.sin(TAU * 5.5 * t) * np.clip((t - 0.18) / 0.3, 0, 1)
    x = square(f * vib, n, 0, 0.35) if shape == "square" else (saw(f * vib, n) + saw(f * vib * 1.004, n)) / 2
    y = filt(x, "lp", cutoff, 0.9) * adsr(n, 0.006, 0.25, 0.8, 0.18, gate=dur)
    return chorus(st(y * vel), 0.0018, 0.6, 0.3)


def inst_organ(rng, m, vel, dur):
    f = hz(m)
    n = ns(dur + 0.2)
    t = tline(n)
    y = sum(np.sin(TAU * f * h * t) * g for h, g in ((0.5, 0.5), (1, 1), (2, 0.6), (3, 0.35), (4, 0.25), (6, 0.12)))
    y = y / 2.8 * adsr(n, 0.01, 0.2, 1.0, 0.08, gate=dur)
    return chorus(st(y * vel), 0.004, 5.8, 0.5)


def inst_brass(rng, m, vel, dur):
    f = hz(m)
    n = ns(dur + 0.3)
    t = tline(n)
    x = (saw(f, n) + saw(f * 1.005, n) + saw(f * 0.995, n)) / 3
    fc = 600 + 3200 * vel * np.minimum(1, t / 0.06) * (0.6 + 0.4 * np.exp(-t / 0.4))
    y = sweep(x, "lp", fc, 0.9) * adsr(n, 0.03, 0.3, 0.8, 0.15, gate=dur)
    return widen(st(y), 0.4)


def inst_flute(rng, m, vel, dur):
    f = hz(m)
    n = ns(dur + 0.3)
    t = tline(n)
    vib = 1 + 0.008 * np.sin(TAU * 5.2 * t) * np.clip((t - 0.2) / 0.3, 0, 1)
    x = np.sin(TAU * np.cumsum(f * vib) / SR) + 0.18 * np.sin(TAU * np.cumsum(2 * f * vib) / SR)
    br = filt(noise(n, rng), "bp", f * 2, 6) * 0.25 * (0.4 + 0.6 * np.exp(-t / 0.15))
    y = (x + br) * adsr(n, 0.06, 0.3, 0.85, 0.12, gate=dur)
    return st(y * vel * 0.8)


def inst_guitar(rng, m, vel, dur, bright=0.55):
    y = ks(rng, hz(m), dur, bright * (0.6 + 0.4 * vel))
    y = filt(filt(y, "peak", 2500, 1.0, 3), "hp", 80)
    return st(y * vel * 1.4, rng.uniform(-0.3, 0.3))


def inst_bandura(rng, m, vel, dur):
    f = hz(m)
    a = ks(rng, f, dur, 0.8, 0.9985, 0.3)
    y = a * 1.2 + fit(ks(rng, f * 2.0, dur * 0.6, 0.6, 0.997, 0.2), len(a)) * 0.25
    y = filt(y, "peak", 3200, 1.2, 4)
    return chorus(st(y * vel, rng.uniform(-0.25, 0.25)), 0.0015, 0.5, 0.25)


def inst_sopilka(rng, m, vel, dur):
    f = hz(m)
    n = ns(dur + 0.25)
    t = tline(n)
    vib = 1 + 0.01 * np.sin(TAU * 5.8 * t) * np.clip((t - 0.15) / 0.25, 0, 1)
    orn = 1 + 0.06 * np.exp(-t / 0.02)
    x = np.sin(TAU * np.cumsum(f * vib * orn) / SR) + 0.3 * np.sin(TAU * np.cumsum(3 * f * vib) / SR) * 0.4
    br = filt(noise(n, rng), "bp", f * 3, 5) * 0.3
    return st((x + br) * adsr(n, 0.03, 0.2, 0.8, 0.1, gate=dur) * vel * 0.8)


def bass808(rng, m, dur, drive=1.8, glide_to=None, glide_at=0.6, decay=None, punch=0.6, tone=0.25):
    n = ns(dur + 0.08)
    t = tline(n)
    f0 = hz(m)
    f = np.full(n, f0)
    if glide_to is not None:
        k = np.clip((t - dur * glide_at) / max(0.04, dur * 0.25), 0, 1)
        f = f0 * (hz(glide_to) / f0) ** (k * k * (3 - 2 * k))
    f = f * (1 + punch * 0.9 * np.exp(-t / 0.018))
    ph = np.cumsum(f) / SR
    y = np.sin(TAU * ph) + tone * np.sin(TAU * 2 * ph) * 0.5 + tone * 0.25 * np.sin(TAU * 3 * ph)
    amp = adsr(n, 0.002, decay or 9.0, 1.0, 0.06, gate=dur) if decay is None else env_exp(n, decay, 0.02)
    y = sat(y * amp * 1.1, drive)
    y += filt(noise(n, rng), "bp", 3000, 1) * env_exp(n, 0.003) * 0.3 * punch
    return fade(filt(y, "hp", 25), 0.0005, 0.03)


def reese(rng, m, dur, cutoff=900):
    f = hz(m)
    n = ns(dur + 0.1)
    t = tline(n)
    x = (saw(f, n, 0) + saw(f * 1.012, n, 0.3) + saw(f * 0.989, n, 0.7)) / 3
    y = sweep(x, "lp", cutoff * (1 + 0.4 * np.sin(TAU * 0.25 * t)), 1.2)
    y = sat(y * 1.4, 1.6) + np.sin(TAU * f * t) * 0.5
    return fade(y * adsr(n, 0.005, 0.2, 0.9, 0.06, gate=dur), 0.0005, 0.02)


def bass_pluck(rng, m, dur, cutoff=1400):
    f = hz(m)
    n = ns(dur + 0.1)
    t = tline(n)
    x = saw(f, n) * 0.6 + square(f * 0.5, n) * 0.4
    y = sweep(x, "lp", 120 + cutoff * np.exp(-t / 0.06), 1.4) + np.sin(TAU * f * 0.5 * t) * 0.35
    return fade(sat(y * adsr(n, 0.002, 0.15, 0.6, 0.05, gate=dur) * 1.3, 1.4), 0.0005, 0.02)


def bass_sub(rng, m, dur):
    f = hz(m)
    n = ns(dur + 0.08)
    t = tline(n)
    y = np.sin(TAU * f * t) + 0.15 * np.sin(TAU * 2 * f * t)
    return fade(sat(y * adsr(n, 0.004, 0.3, 0.95, 0.05, gate=dur), 1.3), 0.0005, 0.02)


SYNTH = {"ep": inst_ep, "bell": inst_bell, "kalimba": inst_kalimba, "marimba": inst_marimba, "pluck": inst_pluck, "pad": inst_pad, "supersaw": inst_supersaw,
         "lead": inst_lead, "square": lambda r, m, v, d: inst_lead(r, m, v, d, "square", 3600), "organ": inst_organ, "brass": inst_brass, "flute": inst_flute,
         "guitar": inst_guitar, "bandura": inst_bandura, "sopilka": inst_sopilka, "darkpad": lambda r, m, v, d: inst_pad(r, m, v, d, 900, 5, 0.12),
         "keys": lambda r, m, v, d: inst_ep(r, m, v, d, 0.6), "glass": lambda r, m, v, d: inst_bell(r, m + 12, v * 0.7, d)}

FX = {
    "ep": dict(chorus=0.25, reverb=(1.6, 0.18), sat=1.2, eq=[("low", 200, 0.7, -2)]),
    "keys": dict(reverb=(1.4, 0.16), sat=1.15),
    "bell": dict(reverb=(2.6, 0.3), delay=(0.375, 0.35, 0.22)),
    "glass": dict(reverb=(3.0, 0.32), delay=(0.375, 0.4, 0.25)),
    "kalimba": dict(reverb=(1.8, 0.22), delay=(0.25, 0.3, 0.18)),
    "marimba": dict(reverb=(1.2, 0.15)),
    "pluck": dict(reverb=(1.8, 0.2), delay=(0.375, 0.35, 0.25), width=0.3),
    "pad": dict(reverb=(3.2, 0.35), width=0.5, eq=[("hp", 180, 0.7, 0)]),
    "darkpad": dict(reverb=(3.6, 0.4), width=0.5),
    "supersaw": dict(reverb=(2.2, 0.25), width=0.4, sat=1.2),
    "lead": dict(reverb=(1.6, 0.18), delay=(0.375, 0.3, 0.2)),
    "square": dict(reverb=(1.4, 0.16), delay=(0.25, 0.3, 0.2)),
    "organ": dict(reverb=(1.4, 0.18), sat=1.3),
    "brass": dict(reverb=(1.8, 0.2), sat=1.2),
    "flute": dict(reverb=(2.4, 0.28), delay=(0.375, 0.3, 0.2)),
    "guitar": dict(reverb=(1.5, 0.18), chorus=0.2),
    "bandura": dict(reverb=(1.8, 0.22)),
    "sopilka": dict(reverb=(2.2, 0.28), delay=(0.5, 0.25, 0.15)),
    "vox": dict(reverb=(2.0, 0.25), delay=(0.375, 0.3, 0.2), width=0.2),
}


def chain(y, spec, bpm=120, rng=None):
    y = st(y)
    for kind, f, q, g in spec.get("eq", []):
        y = filt(y, kind, f, q, g)
    if spec.get("sat"):
        y = sat(y, spec["sat"])
    if spec.get("chorus"):
        y = chorus(y, 0.0025, 0.8, spec["chorus"])
    if spec.get("delay"):
        sec, fb, mix = spec["delay"]
        y = delay(y, sec * 120 / bpm, fb, mix)
    if spec.get("width"):
        y = widen(y, spec["width"])
    if spec.get("reverb"):
        dc, mx = spec["reverb"]
        y = reverb(y, dc, mx)
    if spec.get("lofi") and rng is not None:
        y = lofi(y, rng, spec["lofi"], bpm)
    return y


class Kit:
    def __init__(self, rng, spec):
        self.rng = rng
        self.spec = spec
        self.cache = {}

    def get(self, key):
        if key not in self.cache:
            self.cache[key] = make_hit(self.rng, self.spec, key)
        return self.cache[key]


HIT_KEYS = {"k": "kick", "s": "snare", "c": "clap", "h": "hat", "o": "open", "p": "perc", "r": "rim", "t": "tom", "y": "ride", "x": "crash", "b": "cow", "l": "log", "z": "shaker"}


def make_hit(rng, spec, key):
    k = HIT_KEYS.get(key, key)
    p = dict(spec.get(k, {}))
    fn = p.pop("fn", None)
    if k == "kick":
        return kick(rng, **p)
    if k == "snare":
        return snare(rng, **p)
    if k == "clap":
        return clap(rng, **p)
    if k == "hat":
        return hat(rng, **p)
    if k == "open":
        return hat(rng, **dict(dict(decay=0.28), **p))
    if k == "rim":
        return rim(rng, **p)
    if k == "tom":
        return tom(rng, **p)
    if k == "ride":
        return cymbal(rng, **dict(dict(kind="ride", decay=1.2), **p))
    if k == "crash":
        return cymbal(rng, **dict(dict(decay=1.8), **p))
    if k == "cow":
        return cowbell(rng, **p)
    if k == "log":
        return logdrum(rng, **p)
    if k == "shaker":
        return shaker(rng, **p)
    if k == "perc":
        name = fn or "conga"
        return PERC[name](rng, **p)
    return snare(rng)


PERC = {"conga": conga, "bongo": lambda r, **k: conga(r, **dict(dict(f=480, decay=0.1), **k)), "rim": rim, "shaker": shaker, "tamb": tamb, "cowbell": cowbell,
        "clave": clave, "woodblock": woodblock, "snap": snap, "triangle": triangle, "tom": tom, "log": logdrum}


def place(buf, x, at, gain=1.0, pan=0.0):
    s = int(round(at * SR))
    if s >= buf.shape[1] or s < 0:
        return
    x = st(x, pan) if np.ndim(x) == 1 else x
    n = min(x.shape[1], buf.shape[1] - s)
    buf[:, s:s + n] += x[:, :n] * gain


def render_notes(rng, notes, inst, bpm, total_beats, gs=None, fx=None, vel_scale=1.0, tail=2.5):
    beat = 60.0 / bpm
    n = ns(total_beats * beat)
    buf = np.zeros((2, n + ns(tail + 2)))
    fn = SYNTH.get(inst)
    for b, d, m, v in notes:
        dur = max(0.05, d * beat)
        if fn is not None:
            x = fn(rng, m, v * vel_scale, dur)
        elif inst == "vox":
            x = st(vox(rng, m, dur, "aoeiu"[int(m) % 5], vel=v * vel_scale), rng.uniform(-0.2, 0.2))
        elif gs is not None:
            x = gs.note(inst, int(m), int(np.clip(v * vel_scale * 127, 20, 127)), dur)
            if x is None:
                x = inst_ep(rng, m, v, dur)
        else:
            x = inst_ep(rng, m, v, dur)
        place(buf, x, b * beat, 0.55)
    spec = fx if fx is not None else FX.get(inst, dict(reverb=(1.6, 0.18)))
    y = chain(buf, spec, bpm, rng)
    return wrap_tail(y, n)


def render_808(rng, notes, bpm, total_beats, kind="808", drive=1.8):
    beat = 60.0 / bpm
    n = ns(total_beats * beat)
    buf = np.zeros((2, n + ns(2.0)))
    notes = sorted(notes, key=lambda x: x[0])
    for i, (b, d, m, v) in enumerate(notes):
        dur = max(0.06, d * beat)
        nxt = notes[i + 1] if i + 1 < len(notes) else None
        glide = None
        if kind == "808" and nxt and abs(nxt[0] - (b + d)) < 0.05 and nxt[2] != m and rng.random() < 0.6:
            glide = nxt[2]
        if kind == "808":
            x = bass808(rng, m, dur, drive, glide_to=glide, glide_at=0.75, punch=0.5)
        elif kind == "reese":
            x = reese(rng, m, dur)
        elif kind == "pluck":
            x = bass_pluck(rng, m, dur)
        else:
            x = bass_sub(rng, m, dur)
        place(buf, st(x), b * beat, 0.8 * v)
    return wrap_tail(buf, n)


def drum_loop(rng, kit, bpm, pattern, bars=2, swing=0.0, human=0.008, rolls=False, room=0.0, lofi_amt=0.0, gains=None, pans=None):
    step = 60.0 / bpm / 4
    n = ns(bars * 16 * step)
    buf = np.zeros((2, n + ns(2.0)))
    G = dict(k=1.0, s=0.9, c=0.85, h=0.45, o=0.5, p=0.55, r=0.55, t=0.7, y=0.4, x=0.5, b=0.55, l=0.8, z=0.4)
    P = dict(h=0.22, o=0.18, p=-0.3, r=0.2, t=-0.15, z=0.35, b=-0.2, y=0.25)
    G.update(gains or {})
    P.update(pans or {})
    for key, line in pattern.items():
        steps = line.replace("|", "")
        L = len(steps)
        for i, ch in enumerate(steps):
            if ch not in "xX-":
                continue
            ii = i % (bars * 16)
            at = ii * step + (swing * step if ii % 2 == 1 else 0) + rng.normal(0, human) * (key != "k")
            v = G.get(key, 0.6) * (1.0 if ch == "X" else 0.45 if ch == "-" else 0.82 + 0.18 * rng.random())
            if key == "h" and ii % 4 == 2:
                v *= 0.78
            place(buf, kit.get(key), max(0, at), v, P.get(key, 0))
            if rolls and key == "h" and ch == "x" and i + 1 < L and steps[i + 1] == "r":
                for r in range(1, 3):
                    place(buf, kit.get("h"), at + r * step / 3, v * (0.6 + 0.15 * r), P.get("h", 0))
        if rolls and key == "h":
            for i, ch in enumerate(steps):
                if ch == "r":
                    for r in range(3):
                        place(buf, kit.get("h"), (i % (bars * 16)) * step + r * step / 3, G["h"] * (0.5 + 0.2 * r), P.get("h", 0))
    y = normalize(buf, 0.8)
    if room > 0:
        y = reverb(y, 0.8, room, 0.4, 0.6)
    y = glue(y, 0.55, 1.8, 1.0)
    if lofi_amt > 0:
        y = lofi(y, rng, lofi_amt)
    return wrap_tail(y, n)


SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "major": [0, 2, 4, 5, 7, 9, 11], "dorian": [0, 2, 3, 5, 7, 9, 10], "phrygian": [0, 1, 3, 5, 7, 8, 10],
          "harmonic": [0, 2, 3, 5, 7, 8, 11], "ukr": [0, 2, 3, 6, 7, 9, 10]}


def chord_tones(tonic, mode, deg, ext=3):
    sc = SCALES.get(mode, SCALES["minor"])
    out = []
    for i in range(ext):
        d = deg + 2 * i
        out.append(tonic + sc[d % 7] + 12 * (d // 7))
    return out


def voice_lead(chords, center=62):
    out = []
    prev = None
    for ch in chords:
        best = None
        for inv in range(len(ch)):
            v = sorted([(p + (12 if i < inv else 0)) for i, p in enumerate(ch)])
            for sh in (-24, -12, 0, 12, 24):
                cand = [p + sh for p in v]
                c = abs(np.mean(cand) - center) * 0.6 + (sum(abs(a - b) for a, b in zip(cand, prev)) if prev and len(prev) == len(cand) else 0)
                if best is None or c < best[0]:
                    best = (c, cand)
        out.append(best[1])
        prev = best[1]
    return out


def motif(rng, tonic, mode, chords, rhythm, bars, lo=60, hi=84, repeat=True):
    sc = SCALES.get(mode, SCALES["minor"])
    pool = sorted({tonic + s + o for s in sc for o in range(-24, 37, 12) if lo <= tonic + s + o <= hi})
    if not pool:
        pool = list(range(lo, hi))
    base = []
    cur = pool[len(pool) // 2]
    first = None
    notes = []
    per = max(1, len(chords) // bars) if bars else 1
    for bar in range(bars):
        ch = chords[min(len(chords) - 1, bar * len(chords) // bars)]
        tones = {p % 12 for p in ch}
        if repeat and bar % 2 == 1 and first is not None and rng.random() < 0.75:
            shift = 0
            for (pos, ln, m, v) in first:
                cand = min(pool, key=lambda p: abs(p - m) + (0 if p % 12 in tones or pos % 1 else 1.5))
                notes.append((bar * 4 + pos, ln, cand + shift, v))
            continue
        rh = rhythm[bar % len(rhythm)] if rhythm and isinstance(rhythm[0], list) else rhythm
        cur_bar = []
        for i, (pos, ln) in enumerate(rh):
            strong = abs(pos - round(pos)) < 1e-6 and int(round(pos)) % 2 == 0
            step = int(rng.choice([-2, -1, -1, 0, 1, 1, 2, 3, -3], p=[0.08, 0.2, 0.12, 0.08, 0.2, 0.12, 0.08, 0.06, 0.06]))
            idx = int(np.clip(pool.index(min(pool, key=lambda p: abs(p - cur))) + step, 0, len(pool) - 1))
            m = pool[idx]
            if strong:
                m = min(pool, key=lambda p: abs(p - m) + (0 if p % 12 in tones else 2))
            cur = m
            v = 0.95 if strong else 0.72 + 0.15 * rng.random()
            cur_bar.append((pos, ln, m, v))
            notes.append((bar * 4 + pos, ln, m, v))
        if bar == bars - 1:
            last = notes[-1]
            root = min(pool, key=lambda p: abs(p - last[2]) + (0 if p % 12 == tonic % 12 else 3))
            notes[-1] = (last[0], last[1], root, last[3])
        if first is None:
            first = cur_bar
    return notes
