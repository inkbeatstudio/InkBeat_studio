import re
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

SR = 44100
BANDS = {"k": (35, 110), "b": (180, 420), "m": (900, 3200), "h": (7000, 15000)}


def envelopes(y: np.ndarray) -> dict:
    out = {}
    for k, (lo, hi) in BANDS.items():
        x = sosfiltfilt(butter(3, (lo, hi), "bandpass", fs=SR, output="sos"), y)
        w = int(SR * (0.012 if k == "k" else 0.004))
        out[k] = np.sqrt(np.convolve(x * x, np.ones(w) / w, "same") + 1e-12)
    return out


def attacks(env: np.ndarray, times: np.ndarray, back: float, ahead: float) -> tuple[np.ndarray, np.ndarray]:
    lev, rise = [], []
    for t in times:
        a = int(t * SR)
        p = env[max(0, a - int(back * SR)):max(1, a - int(0.003 * SR))]
        q = env[a:a + int(ahead * SR)]
        hi = float(q.max()) if len(q) else 1e-6
        lo = float(np.median(p)) if len(p) else 1e-6
        lev.append(20 * np.log10(hi + 1e-9))
        rise.append(20 * np.log10((hi + 1e-9) / (lo + 1e-9)))
    return np.array(lev), np.array(rise)


def transcribe(path, bpm: float, have: set, sub: int = 1) -> dict | None:
    y, sr = sf.read(str(path), dtype="float32", always_2d=True)
    if sr != SR:
        return None
    y = y.mean(1)
    step = 60.0 / bpm / 4 / sub
    n = int(round(len(y) / SR / step / (16 * sub))) * 16 * sub
    if n < 32 * sub or np.abs(y).max() < 0.01:
        return None
    y = np.concatenate([np.zeros(2048, np.float32), y, np.zeros(4096, np.float32)])
    ts = np.arange(n) * step + 2048 / SR
    env = envelopes(y)
    ln = min(0.045, step * 0.7)
    lev, up = {}, {}
    for b in BANDS:
        lev[b], up[b] = attacks(env[b], ts, 0.03, max(0.03, ln) if b == "k" else ln)
    top = {b: float(np.percentile(lev[b], 98)) for b in BANDS}
    vel = lambda b, i: int(np.clip(round(118 + 1.6 * (lev[b][i] - top[b])), 25, 122))
    out = {}
    low = have & {35, 36}
    if low:
        out["k"] = [(i, vel("k", i)) for i in range(n) if up["k"][i] > 7 and lev["k"][i] > top["k"] - 12]
    sn = have & {38, 39, 40}
    if sn:
        s = [i for i in range(n) if up["m"][i] > 9 and lev["m"][i] > top["m"] - 9]
        kick = {i for i, _ in out.get("k", [])}
        ref = np.median([lev["m"][i] for i in s if i not in kick]) if any(i not in kick for i in s) else top["m"]
        alone = [i for i in s if i not in kick]
        both = [i for i in s if i in kick]
        if alone:
            both = [i for i in both if lev["m"][i] > ref - 2]
        elif both:
            strong = max(lev["m"][i] for i in both)
            both = [i for i in both if lev["m"][i] > strong - 2.5]
        out["s"] = [(i, vel("m", i)) for i in sorted(alone + both)]
    if have & {42, 44, 46, 51, 70}:
        out["h"] = [(i, vel("h", i)) for i in range(n) if up["h"][i] > 6 and lev["h"][i] > top["h"] - 22]
        if 46 in have or 51 in have:
            tail = []
            for i, _ in out["h"]:
                a = int(ts[i] * SR)
                e0 = env["h"][a:a + int(ln * SR)].max()
                e1 = np.median(env["h"][a + int(0.07 * SR):a + int(min(0.12, 2 * step * sub) * SR)])
                tail.append(20 * np.log10((e1 + 1e-9) / (e0 + 1e-9)))
            out["o"] = [x for x, t in zip(out["h"], tail) if t > -14]
            keep = {i for i, _ in out["o"]}
            out["h"] = [x for x in out["h"] if x[0] not in keep]
    return {"n": n, "sub": sub, "bpm": bpm, "lanes": out}


def bpm_of(path) -> float:
    return float(re.match(r"(\d+)bpm", Path(path).name).group(1))
