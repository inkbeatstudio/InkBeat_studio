from __future__ import annotations

import io
from collections import OrderedDict

import numpy as np

from . import dsp

_LUT = None
_CACHE: OrderedDict = OrderedDict()
_MAX = 160


def lut():
    global _LUT
    if _LUT is None:
        stops = np.array([[0.00, 4, 4, 10], [0.15, 35, 12, 72], [0.32, 98, 20, 110], [0.5, 172, 40, 90], [0.66, 228, 82, 40], [0.82, 252, 160, 28], [0.94, 252, 226, 120], [1.0, 255, 252, 230]])
        x = np.linspace(0, 1, 256)
        _LUT = np.stack([np.interp(x, stops[:, 0], stops[:, i]) for i in (1, 2, 3)], axis=1).astype(np.uint8)
    return _LUT


def _frames(x, sr, t0, t1, w, nfft):
    n = x.size
    centers = ((t0 + (np.arange(w) + 0.5) * (t1 - t0) / w) * sr).astype(np.int64)
    half = nfft // 2
    idx = centers[:, None] + np.arange(-half, half)[None, :]
    valid = (idx >= 0) & (idx < n)
    F = np.where(valid, x[np.clip(idx, 0, n - 1)], 0.0)
    return F * np.hanning(nfft)[None, :]


def _nfft_for(sr, t0, t1, w, h, scale):
    hop = max(1, int((t1 - t0) * sr / max(1, w)))
    base = 1 << int(np.ceil(np.log2(max(256, hop * 4))))
    lo = 2048 if scale in ("log", "mel") else 1024
    return int(np.clip(base, lo, 16384 if sr > 48000 else 8192))


def _rows(sr, h, scale, fmin, fmax):
    r = np.arange(h)
    q = 1 - (r + 0.5) / h
    if scale == "lin":
        return fmin + q * (fmax - fmin)
    if scale == "mel":
        mel = lambda f: 2595 * np.log10(1 + f / 700)
        imel = lambda m: 700 * (10 ** (m / 2595) - 1)
        return imel(mel(fmin) + q * (mel(fmax) - mel(fmin)))
    return fmin * (fmax / fmin) ** q


def _interp_rows(M, freqs_bins, rows):
    out = np.empty((rows.size, M.shape[1]), dtype=np.float32)
    pos = np.interp(rows, freqs_bins, np.arange(freqs_bins.size))
    i0 = np.floor(pos).astype(int)
    i1 = np.minimum(i0 + 1, freqs_bins.size - 1)
    fr = (pos - i0)[:, None]
    out[:] = M[i0] * (1 - fr) + M[i1] * fr
    return out


def channel(y, ch):
    y = np.atleast_2d(y)
    if y.shape[0] == 1 or ch in ("mix", "M", None):
        return dsp.mono(y)
    if ch == "L":
        return y[0]
    if ch == "R":
        return y[1]
    if ch == "S":
        return (y[0] - y[1]) / 2
    return dsp.mono(y)


def render(key, y, sr, t0, t1, w, h, scale="log", mode="spec", fmin=None, fmax=None, ch="mix", rng=100.0, yb=None):
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    w, h = int(np.clip(w, 16, 3000)), int(np.clip(h, 16, 1600))
    fmax = float(min(fmax or sr / 2, sr / 2))
    fmin = float(max(fmin or (20.0 if scale == "log" else 0.0), 1.0 if scale == "log" else 0.0))
    nfft = _nfft_for(sr, t0, t1, w, h, scale)
    fb = np.fft.rfftfreq(nfft, 1 / sr)
    rows = _rows(sr, h, scale, fmin, fmax)
    yy = np.atleast_2d(y)
    norm = (np.hanning(nfft).sum() / 2) ** 2
    if mode == "stereo" and yy.shape[0] == 2:
        XL = np.fft.rfft(_frames(yy[0].astype(np.float64), sr, t0, t1, w, nfft), axis=1).T
        XR = np.fft.rfft(_frames(yy[1].astype(np.float64), sr, t0, t1, w, nfft), axis=1).T
        mag = dsp.pdb((np.abs(XL) ** 2 + np.abs(XR) ** 2) / 2 / norm)
        bal = (np.abs(XL) - np.abs(XR)) / (np.abs(XL) + np.abs(XR) + 1e-12)
        ph = np.cos(np.angle(XL * np.conj(XR)))
        v = _interp_rows(np.clip((mag + rng) / rng, 0, 1), fb, rows)
        b = _interp_rows(bal, fb, rows)
        p = _interp_rows(ph, fb, rows)
        r = np.clip(0.55 + 0.45 * b, 0, 1)
        g = np.clip(0.55 - 0.45 * np.abs(b) - 0.35 * (p < 0) * (-p), 0, 1)
        bl = np.clip(0.55 - 0.45 * b, 0, 1)
        neg = np.clip(-p, 0, 1)
        r = r * (1 - neg) + 0.2 * neg
        g = g * (1 - neg) + 1.0 * neg
        bl = bl * (1 - neg) + 0.4 * neg
        img = (np.stack([r, g, bl], axis=2) * (v[:, :, None] ** 0.8) * 255).astype(np.uint8)
    else:
        x = channel(yy, ch).astype(np.float64)
        X = np.fft.rfft(_frames(x, sr, t0, t1, w, nfft), axis=1).T
        mag = dsp.pdb(np.abs(X) ** 2 / norm)
        if mode == "phase":
            phase = np.angle(X)
            gd = np.angle(np.exp(1j * (phase[1:] - phase[:-1])))
            gd = np.vstack([gd, gd[-1:]])
            v = _interp_rows(np.clip((mag + rng) / rng, 0, 1), fb, rows)
            gq = _interp_rows(gd / np.pi, fb, rows)
            r = np.clip(0.5 + 0.5 * gq, 0, 1)
            bl = np.clip(0.5 - 0.5 * gq, 0, 1)
            g = 0.35 + 0.0 * gq
            img = (np.stack([r, g + 0 * r, bl], axis=2) * (v[:, :, None] ** 0.9) * 255).astype(np.uint8)
        elif mode == "diff" and yb is not None:
            xb = channel(np.atleast_2d(yb), ch).astype(np.float64)
            XB = np.fft.rfft(_frames(xb, sr, t0, t1, w, nfft), axis=1).T
            mb = dsp.pdb(np.abs(XB) ** 2 / norm)
            dd = _interp_rows(np.clip((mag - mb) / 18, -1, 1), fb, rows)
            v = _interp_rows(np.clip((np.maximum(mag, mb) + rng) / rng, 0, 1), fb, rows) ** 0.7
            r = np.clip(0.25 + 0.75 * np.maximum(dd, 0), 0, 1)
            bl = np.clip(0.25 + 0.75 * np.maximum(-dd, 0), 0, 1)
            g = np.clip(0.25 - 0.2 * np.abs(dd), 0, 1)
            img = (np.stack([r, g, bl], axis=2) * v[:, :, None] * 255).astype(np.uint8)
        else:
            q = _interp_rows(np.clip((mag + rng) / rng, 0, 1), fb, rows)
            img = lut()[(q * 255).astype(np.uint8)]
    png = to_png(img)
    _CACHE[key] = png
    while len(_CACHE) > _MAX:
        _CACHE.popitem(last=False)
    return png


def to_png(img):
    from PIL import Image

    buf = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(img), "RGB").save(buf, "PNG", compress_level=1)
    return buf.getvalue()


def wave(y, sr, t0, t1, w):
    yy = np.atleast_2d(y)
    n = yy.shape[1]
    a, b = int(max(0, t0) * sr), int(min(n / sr, t1) * sr)
    out = []
    edges = np.linspace(a, b, int(w) + 1).astype(np.int64)
    for ch in range(yy.shape[0]):
        x = yy[ch]
        mn, mx = np.zeros(int(w)), np.zeros(int(w))
        if b > a:
            seg = x[a:b]
            if b - a >= w:
                idx = edges - a
                mx = np.maximum.reduceat(seg, idx[:-1])
                mn = np.minimum.reduceat(seg, idx[:-1])
            else:
                pos = np.clip(np.linspace(0, seg.size - 1, int(w)).astype(int), 0, seg.size - 1)
                mx = mn = seg[pos]
        out.append({"min": np.round(mn, 4).tolist(), "max": np.round(mx, 4).tolist()})
    return out


def probe(y, sr, t, f, ch="mix"):
    x = channel(np.atleast_2d(y), ch).astype(np.float64)
    nfft = 4096
    c = int(t * sr)
    a = max(0, c - nfft // 2)
    seg = x[a:a + nfft]
    if seg.size < nfft:
        seg = np.pad(seg, (0, nfft - seg.size))
    X = np.fft.rfft(seg * np.hanning(nfft))
    fb = np.fft.rfftfreq(nfft, 1 / sr)
    k = int(np.clip(round(f / fb[1]), 0, fb.size - 1))
    norm = (np.hanning(nfft).sum() / 2) ** 2
    v = float(dsp.pdb(np.abs(X[k]) ** 2 / norm))
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    note = None
    if f > 20:
        m = 69 + 12 * np.log2(f / 440)
        r = int(round(m))
        note = f"{names[r % 12]}{r // 12 - 1} ({(m - r) * 100:+.0f} ц)"
    return {"t": t, "f": f, "db": round(v, 1), "note": note}


def overview_png(y, sr, w=1200, h=260, scale="log"):
    dur = np.atleast_2d(y).shape[1] / sr
    return render(("ov", id(y), w, h, scale), y, sr, 0, dur, w, h, scale)
