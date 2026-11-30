from __future__ import annotations

from pathlib import Path

import numpy as np
import scipy.signal as ss

EPS = 1e-12


def db(x, floor=-200.0):
    return np.maximum(floor, 20 * np.log10(np.maximum(np.abs(x), EPS)))


def pdb(p, floor=-200.0):
    return np.maximum(floor, 10 * np.log10(np.maximum(p, EPS)))


def load(path: Path):
    import soundfile as sf

    path = Path(path)
    info = {"format": path.suffix.lower().lstrip("."), "subtype": None}
    try:
        meta = sf.info(str(path))
        y, sr = sf.read(str(path), dtype="float32", always_2d=True)
        info["subtype"] = meta.subtype
        y = y.T
    except Exception:
        import librosa

        y, sr = librosa.load(str(path), sr=None, mono=False)
        y = np.atleast_2d(y).astype(np.float32)
        info["subtype"] = "DECODED"
    if y.shape[0] > 2:
        y = y[:2]
    if not np.isfinite(y).all():
        y = np.nan_to_num(y, nan=0.0, posinf=1.0, neginf=-1.0)
    return np.ascontiguousarray(y, dtype=np.float32), int(sr), info


def bit_depth_of(subtype: str | None) -> int | None:
    if not subtype:
        return None
    return {"PCM_16": 16, "PCM_24": 24, "PCM_32": 32, "FLOAT": 32, "DOUBLE": 64, "PCM_U8": 8, "PCM_S8": 8}.get(subtype)


def mono(y):
    return np.atleast_2d(y).mean(axis=0)


def k_filter(sr):
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = np.tan(np.pi * f0 / sr)
    Vh = 10 ** (G / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b1 = np.array([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0])
    a1 = np.array([1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0])
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = np.tan(np.pi * f0 / sr)
    b2 = np.array([1.0, -2.0, 1.0])
    a2 = np.array([1.0, 2 * (K * K - 1) / (1 + K / Q + K * K), (1 - K / Q + K * K) / (1 + K / Q + K * K)])
    return (b1, a1), (b2, a2)


def loudness(y, sr, short_hop=1.0):
    y = np.atleast_2d(y).astype(np.float64)
    (b1, a1), (b2, a2) = k_filter(sr)
    z = ss.lfilter(b2, a2, ss.lfilter(b1, a1, y, axis=1), axis=1)
    p = (z ** 2).sum(axis=0)
    n = p.shape[0]
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    if n < blk:
        v = p.mean() if n else 0.0
        l = -0.691 + 10 * np.log10(v + EPS)
        return {"integrated": float(l) if v > 0 else None, "momentary_max": float(l) if v > 0 else None, "short_term": [], "short_term_max": None, "lra": None, "short_hop": short_hop}
    c = np.concatenate([[0.0], np.cumsum(p)])
    starts = np.arange(0, n - blk + 1, hop)
    ms = (c[starts + blk] - c[starts]) / blk
    lm = -0.691 + 10 * np.log10(ms + EPS)
    g = ms[lm > -70]
    integ = None
    if g.size:
        rel = -0.691 + 10 * np.log10(g.mean()) - 10
        g2 = ms[(lm > -70) & (lm > rel)]
        if g2.size:
            integ = float(-0.691 + 10 * np.log10(g2.mean()))
    sb, sh = int(3.0 * sr), int(short_hop * sr)
    st = []
    if n >= sb:
        s2 = np.arange(0, n - sb + 1, sh)
        sv = (c[s2 + sb] - c[s2]) / sb
        st = (-0.691 + 10 * np.log10(sv + EPS)).tolist()
    lra = None
    if len(st) > 2:
        sa = np.array(st)
        sg = sa[sa > -70]
        if sg.size:
            rel = -0.691 + 10 * np.log10(np.mean(10 ** ((sg + 0.691) / 10))) - 20
            sg = sg[sg > rel]
            if sg.size > 2:
                lra = float(np.percentile(sg, 95) - np.percentile(sg, 10))
    return {"integrated": integ, "momentary_max": float(lm.max()), "short_term": [round(float(x), 2) for x in st],
            "short_term_max": float(max(st)) if st else None, "lra": lra, "short_hop": short_hop}


def true_peak(y, sr, chunk=2 ** 20):
    y = np.atleast_2d(y)
    up = 4 if sr < 96000 else 2
    peaks, overs = [], []
    for ch in range(y.shape[0]):
        m = 0.0
        for a in range(0, y.shape[1], chunk):
            seg = y[ch, max(0, a - 64): a + chunk + 64]
            u = ss.resample_poly(seg, up, 1)
            off = (a - max(0, a - 64)) * up
            u = u[off: off + min(chunk, y.shape[1] - a) * up]
            if u.size:
                m = max(m, float(np.abs(u).max()))
                idx = np.flatnonzero(np.abs(u) > 1.0)
                if idx.size:
                    t = (a + idx / up) / sr
                    overs.append((ch, t))
        peaks.append(m)
    return {"dbtp": [float(db(p)) for p in peaks], "max_dbtp": float(db(max(peaks) if peaks else 0)), "overs": overs, "oversample": up}


def frame_rms(x, sr, win=0.05, hop=0.025):
    w, h = max(1, int(win * sr)), max(1, int(hop * sr))
    x = np.asarray(x, dtype=np.float64)
    if x.size < w:
        return np.array([np.sqrt(np.mean(x ** 2) + EPS)]), h
    c = np.concatenate([[0.0], np.cumsum(x * x)])
    s = np.arange(0, x.size - w + 1, h)
    return np.sqrt((c[s + w] - c[s]) / w + EPS), h


def basic_levels(y, sr):
    y = np.atleast_2d(y)
    out = {}
    pk = np.abs(y).max(axis=1)
    rms = np.sqrt((y.astype(np.float64) ** 2).mean(axis=1) + EPS)
    out["peak_dbfs"] = [float(db(p)) for p in pk]
    out["rms_dbfs"] = [float(db(r)) for r in rms]
    out["crest_db"] = [float(db(p) - db(r)) for p, r in zip(pk, rms)]
    out["dc"] = [float(v) for v in y.mean(axis=1)]
    fr, _ = frame_rms(mono(y), sr, 0.05, 0.025)
    frdb = db(fr)
    act = frdb[frdb > -80]
    if act.size > 10:
        out["noise_floor_dbfs"] = float(np.percentile(act, 5))
        out["dynamic_range_db"] = float(np.percentile(act, 95) - np.percentile(act, 10))
    else:
        out["noise_floor_dbfs"] = None
        out["dynamic_range_db"] = None
    return out


def stereo_stats(y, sr, win=0.5):
    y = np.atleast_2d(y)
    if y.shape[0] < 2:
        return {"stereo": False}
    L, R = y[0].astype(np.float64), y[1].astype(np.float64)
    M, S = (L + R) / 2, (L - R) / 2
    eL, eR, eM, eS = (L * L).mean(), (R * R).mean(), (M * M).mean(), (S * S).mean()
    corr = float((L * R).mean() / np.sqrt(eL * eR + EPS)) if eL > 0 and eR > 0 else 1.0
    w = int(win * sr)
    n = L.size // w
    wc = []
    if n:
        Lw, Rw = L[: n * w].reshape(n, w), R[: n * w].reshape(n, w)
        num = (Lw * Rw).mean(axis=1)
        den = np.sqrt((Lw ** 2).mean(axis=1) * (Rw ** 2).mean(axis=1)) + EPS
        act = np.maximum((Lw ** 2).mean(axis=1), (Rw ** 2).mean(axis=1)) > 1e-7
        wc = np.where(act, num / den, 1.0)
    return {"stereo": True, "correlation": corr, "balance_db": float(pdb(eL) - pdb(eR)), "side_to_mid_db": float(pdb(eS) - pdb(eM)),
            "mono_loss_db": float(pdb(eM) - pdb((eL + eR) / 2)), "window_corr": [round(float(v), 3) for v in wc], "window_s": win,
            "identical": bool(np.max(np.abs(L - R)) < 1e-6)}


def avg_spectrum(x, sr, n_fft=16384, max_frames=600):
    x = np.asarray(x, dtype=np.float64)
    if x.size < n_fft:
        x = np.pad(x, (0, n_fft - x.size))
    hop = max(n_fft // 2, (x.size - n_fft) // max_frames + 1)
    win = np.hanning(n_fft)
    acc = np.zeros(n_fft // 2 + 1)
    k = 0
    for a in range(0, x.size - n_fft + 1, hop):
        acc += np.abs(np.fft.rfft(x[a:a + n_fft] * win)) ** 2
        k += 1
    acc /= max(1, k)
    return np.fft.rfftfreq(n_fft, 1 / sr), acc


def stft_mag(x, sr, n_fft=2048, hop=512):
    import librosa

    return np.abs(librosa.stft(np.asarray(x, dtype=np.float32), n_fft=n_fft, hop_length=hop)), hop


def spectral_features(x, sr, n_fft=2048, hop=1024):
    import librosa

    S, _ = stft_mag(x, sr, n_fft, hop)
    P = S ** 2 + EPS
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    tot = P.sum(axis=0)
    cent = (freqs[:, None] * P).sum(axis=0) / tot
    cum = np.cumsum(P, axis=0) / tot
    roll = freqs[np.argmax(cum >= 0.85, axis=0)]
    flat = np.exp(np.mean(np.log(P), axis=0)) / P.mean(axis=0)
    pn = P / tot
    ent = -(pn * np.log2(pn)).sum(axis=0) / np.log2(P.shape[0])
    lS = np.log(S + 1e-6)
    flux = np.r_[0, np.sqrt((np.maximum(0, np.diff(lS, axis=1)) ** 2).mean(axis=0))]
    rms = np.sqrt(P.sum(axis=0) / n_fft)
    mf = librosa.feature.mfcc(S=librosa.power_to_db(librosa.feature.melspectrogram(S=P, sr=sr, n_mels=64)), n_mfcc=20)
    return {"hop_s": hop / sr, "centroid": cent, "rolloff": roll, "flatness": flat, "entropy": ent, "flux": flux, "rms": rms, "mfcc": mf}


def summarize(feat):
    out = {}
    for k in ("centroid", "rolloff", "flatness", "entropy", "flux"):
        v = feat[k]
        out[k] = {"mean": float(np.mean(v)), "p10": float(np.percentile(v, 10)), "p90": float(np.percentile(v, 90))}
    out["mfcc_mean"] = [round(float(v), 3) for v in feat["mfcc"].mean(axis=1)]
    out["mfcc_std"] = [round(float(v), 3) for v in feat["mfcc"].std(axis=1)]
    return out


def haar_dwt(x, levels=6):
    x = np.asarray(x, dtype=np.float64)
    out = []
    a = x[: (x.size // 2 ** levels) * 2 ** levels]
    for _ in range(levels):
        e, o = a[0::2], a[1::2]
        out.append((e - o) / np.sqrt(2))
        a = (e + o) / np.sqrt(2)
    return a, out


def hnr(x, sr, fmin=70, fmax=1000, win=0.04):
    w = int(win * sr)
    x = np.asarray(x, dtype=np.float64)
    vals = []
    lo, hi = int(sr / fmax), int(sr / fmin)
    for a in range(0, x.size - w, w):
        seg = x[a:a + w] * np.hanning(w)
        if np.sqrt(np.mean(seg ** 2)) < 1e-4:
            continue
        r = np.correlate(seg, seg, "full")[w - 1:]
        if r[0] <= 0 or hi >= r.size:
            continue
        r = r / r[0]
        m = float(np.max(r[lo:hi]))
        if 0 < m < 1:
            vals.append(10 * np.log10(m / (1 - m)))
    return float(np.median(vals)) if vals else None


def cepstrum_peak(x, sr, n_fft=4096):
    f, P = avg_spectrum(x, sr, n_fft, 200)
    c = np.fft.irfft(np.log(P + EPS))
    q0, q1 = int(sr / 1000), int(sr / 60)
    if q1 >= c.size // 2:
        return None
    k = q0 + int(np.argmax(c[q0:q1]))
    return {"quefrency_s": k / sr, "f0_hz": sr / k, "strength": float(c[k] / (np.std(c[q0:q1]) + EPS))}


def bandwidth(f, P, sr):
    Pd = ss.medfilt(pdb(P), 9)
    df = f[1] - f[0]
    band = (f > 200) & (f < 4000)
    ref = np.percentile(Pd[band], 90) if band.any() else Pd.max()
    above = np.flatnonzero(Pd > ref - 70)
    top = float(f[above[-1]]) if above.size else float(f[-1])
    k1, k2, k3 = int(1000 / df), int(200 / df), int(1500 / df)
    best = None
    for i in range(int(3000 / df), len(f) - k3 - 1, max(1, int(50 / df))):
        below = Pd[i - k1:i].mean()
        abv = Pd[i + k2:i + k3].mean()
        drop = below - abv
        if drop < 30:
            continue
        rest = np.percentile(Pd[i + k2:], 90)
        if rest > below - 25:
            continue
        near = np.median(Pd[max(0, i - int(2000 / df)):i])
        if near < ref - 45:
            continue
        raw = P[max(0, i - int(2000 / df)):i] + 1e-20
        if np.exp(np.mean(np.log(raw))) / np.mean(raw) < 0.02:
            continue
        if best is None or drop > best[1]:
            best = (i, drop, below, abv)
    if best is None:
        return {"cutoff_hz": top, "steepness_db": 0.0, "nyquist": sr / 2, "brickwall": False}
    i, drop, below, abv = best
    mid = (below + abv) / 2
    seg = Pd[i - k1:i + k3]
    cross = np.flatnonzero(seg < mid)
    ci = i - k1 + int(cross[0]) if cross.size else i
    cut = float(f[ci])
    return {"cutoff_hz": cut, "steepness_db": float(drop), "nyquist": sr / 2, "brickwall": bool(cut < 0.47 * sr)}


def effective_bits(y, max_samples=2_000_000):
    x = np.atleast_2d(y).ravel()
    x = x[np.abs(x) > 1e-7]
    if x.size == 0:
        return None
    if x.size > max_samples:
        x = x[:: x.size // max_samples + 1]
    for b in range(4, 25):
        q = x * (2 ** (b - 1))
        if np.max(np.abs(q - np.round(q))) < 1e-3:
            return b
    if x.size > 200000:
        u = np.unique(np.round(x, 7)).size
        if u < 4096:
            return int(np.ceil(np.log2(u))) + 1
    return None


def hardware():
    import os

    info = {"cpu_threads": os.cpu_count() or 1, "gpu": None, "gpu_mem_gb": None, "ram_gb": None}
    try:
        import psutil

        info["ram_gb"] = round(psutil.virtual_memory().total / 1e9, 1)
    except Exception:
        try:
            info["ram_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9, 1)
        except Exception:
            pass
    try:
        from importlib.util import find_spec

        if find_spec("torch"):
            import torch

            if torch.cuda.is_available():
                info["gpu"] = torch.cuda.get_device_name(0)
                info["gpu_mem_gb"] = round(torch.cuda.get_device_properties(0).total_memory / 1e9, 1)
            elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
                info["gpu"] = "Apple GPU (MPS)"
    except Exception:
        pass
    return info
