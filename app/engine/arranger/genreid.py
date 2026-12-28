from __future__ import annotations

import math
import threading
from pathlib import Path

import numpy as np

FILE = Path(__file__).resolve().parent.parent / "data" / "genre_ear.npz"
KINDS = ["mfcc", "spectral_contrast", "chroma_stft", "spectral_centroid", "spectral_bandwidth", "spectral_rolloff", "zcr"]
FAMILIES = {
    "rap": ("trap", "drill", "boombap", "ua_rap", "emorap", "lounge_rap", "phonk", "ua_poprap"), "house": ("house", "techhouse", "deephouse", "afrohouse", "ukgarage", "edm", "dance_pop", "ua_pophouse", "ua_slap"),
    "techno": ("techno", "melodic_techno", "trance", "techhouse"), "dnb": ("dnb", "liquid", "neuro", "breakbeat"), "dubstep": ("dubstep", "future_bass", "melodic_bass", "neuro", "phonk"), "breaks": ("breakbeat", "edm", "ukgarage"),
    "synth": ("synthwave", "ua_wave", "dance_pop"), "chill": ("chillout", "lofi", "deephouse", "liquid", "lounge_rap"), "ambient": ("chillout", "cinematic"), "chip": ("edm", "synthwave"), "rock": ("rock", "poprock", "hardrock", "indierock"),
    "indie": ("indierock", "ua_wave", "poprock"), "punk": ("poppunk", "hardrock", "rock"), "metal": ("metal", "hardrock"), "folk": ("indie_folk", "ballad"), "pop": ("ua_pop", "kpop", "dance_pop", "ballad", "ua_poprap", "ua_pophouse", "poprock", "ua_wave"),
    "soul": ("rnb", "ua_poprap", "lofi", "house"), "reggae": ("reggaeton", "afrobeats"), "latin": ("reggaeton",), "jazz": ("lofi", "chillout", "lounge_rap"), "classical": ("cinematic", "ballad"), "score": ("cinematic",), "world": ("ethno", "afrobeats", "afrohouse"), "blues": ("rock", "rnb"),
}
_C: dict = {}
_LOCK = threading.Lock()


def _net() -> dict | None:
    with _LOCK:
        if "n" not in _C:
            try:
                z = np.load(FILE, allow_pickle=False)
                _C["n"] = {k: z[k] for k in z.files}
            except Exception:
                _C["n"] = None
        return _C["n"]


def features(y: np.ndarray, sr: int) -> np.ndarray:
    import librosa
    from scipy import stats

    x = np.atleast_2d(np.asarray(y, np.float32)).mean(0)
    if sr != 44100:
        x = librosa.resample(x, orig_sr=sr, target_sr=44100)
        sr = 44100
    if x.size > 30 * sr:
        a = (x.size - 30 * sr) // 2
        x = x[a:a + 30 * sr]
    s = np.abs(librosa.stft(x, n_fft=2048, hop_length=512))
    F = librosa.feature
    got = {"zcr": F.zero_crossing_rate(x, frame_length=2048, hop_length=512), "chroma_stft": F.chroma_stft(S=s ** 2, n_chroma=12, sr=22050), "spectral_centroid": F.spectral_centroid(S=s, sr=22050),
           "spectral_bandwidth": F.spectral_bandwidth(S=s, sr=22050), "spectral_contrast": F.spectral_contrast(S=s, n_bands=6, sr=22050), "spectral_rolloff": F.spectral_rolloff(S=s, sr=22050),
           "mfcc": F.mfcc(S=librosa.power_to_db(F.melspectrogram(sr=sr, S=s ** 2)), n_mfcc=20)}
    fs = (lambda v: v.mean(1), lambda v: v.std(1), lambda v: stats.skew(v, axis=1), lambda v: stats.kurtosis(v, axis=1), lambda v: np.median(v, 1))
    return np.nan_to_num(np.concatenate([np.asarray(f(got[k]), np.float32) for k in KINDS for f in fs]))


def hear(y: np.ndarray, sr: int) -> dict | None:
    n = _net()
    if n is None:
        return None
    x = (np.clip(features(y, sr), n["lo"], n["hi"]) - n["mean"]) / n["std"]
    h = np.maximum(0, n["a_weight"] @ x + n["a_bias"])
    e = np.tanh(n["b_weight"] @ h + n["b_bias"])
    z = n["c_weight"] @ e + n["c_bias"]
    p = np.exp(z - z.max())
    p /= p.sum()
    return {"p": {str(k): round(float(v), 4) for k, v in zip(n["names"], p)}, "ear": [round(float(v), 3) for v in e]}


def of_project(pid: str) -> dict | None:
    from . import tone as TN

    got = TN.mix_of(pid)
    return hear(*got) if got else None


def rank(ref: dict, ear: dict | None = None, known: list | None = None, common: dict | None = None) -> list[tuple[str, float]]:
    from . import reference as REF

    base = dict((p, s) for s, p in REF.score_genres(ref))
    p = (ear or {}).get("p") or {}
    v = np.array((ear or {}).get("ear") or [], np.float32)
    out = {}
    for pid, s in base.items():
        if p:
            fam = sum(p.get(f, 0.0) / (1 + 0.25 * i.index(pid)) for f, i in FAMILIES.items() if pid in i)
            s += 1.5 * math.log10(max(0.01, fam) / 0.1)
        out[pid] = s
    if v.size:
        near: dict = {}
        for g, e in known or []:
            e = np.array(e, np.float32)
            if e.size == v.size:
                near.setdefault(g, []).append(float(e @ v / (np.linalg.norm(e) * np.linalg.norm(v) + 1e-6)))
        for g, c in near.items():
            if g in out:
                c.sort(reverse=True)
                out[g] += 2.2 * max(0.0, sum(c[:3]) / len(c[:3]) - 0.45) * min(1.0, 0.55 + 0.15 * len(c))
        for g, e in (common or {}).items():
            e = np.array(e, np.float32)
            if g in out and e.size == v.size:
                out[g] += 0.8 * max(0.0, float(e @ v / (np.linalg.norm(e) * np.linalg.norm(v) + 1e-6)) - 0.5)
    return sorted(((g, round(s, 3)) for g, s in out.items()), key=lambda x: (-x[1], x[0]))


def confidence(rows: list) -> int:
    z = np.array([s for _, s in rows[:12]])
    p = np.exp(1.6 * (z - z.max()))
    return int(round(100 * float(p[0] / p.sum())))
