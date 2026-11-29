from __future__ import annotations

from importlib.util import find_spec

import numpy as np

_CACHE: dict = {}


def available() -> bool:
    from . import extra_models

    return find_spec("torch") is not None and find_spec("beat_this") is not None and extra_models.path("beats") is not None


def track(mono: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    from . import extra_models

    dev = extra_models.device()
    if dev == "mps":
        dev = "cpu"
    key = (str(extra_models.path("beats")), dev)
    if key not in _CACHE:
        from beat_this.inference import Audio2Beats

        _CACHE.clear()
        _CACHE[key] = Audio2Beats(checkpoint_path=key[0], device=dev, dbn=False)
    beats, downs = _CACHE[key](np.asarray(mono, dtype=np.float32), sr)
    return np.asarray(beats, float), np.asarray(downs, float)


def _fit(beats: np.ndarray, period: float):
    idx = np.round((beats - beats[0]) / period)
    A = np.stack([idx, np.ones_like(idx)], 1)
    w = np.ones(len(beats))
    sol = np.array([period, beats[0]])
    for _ in range(4):
        sol = np.linalg.lstsq(A * w[:, None], beats * w, rcond=None)[0]
        res = beats - A @ sol
        s = np.median(np.abs(res)) * 1.4826 + 1e-4
        w = 1.0 / np.maximum(1.0, np.abs(res) / (2.5 * s))
    return sol, idx, beats - A @ sol


def grid_from(beats: np.ndarray, downs: np.ndarray, duration: float, bpb: int = 4) -> dict | None:
    beats = np.sort(np.asarray(beats, float))
    if len(beats) < 8:
        return None
    period0 = float(np.median(np.diff(beats)))
    if not 60 / 260 <= period0 <= 60 / 40:
        return None
    (period, t0), idx, res = _fit(beats, period0)
    bpm = 60.0 / period
    while bpm < 60:
        bpm *= 2
        period /= 2
    while bpm > 200:
        bpm /= 2
        period *= 2
    phase = t0 % period
    n = int(np.ceil((duration - phase) / period)) + 1
    grid = phase + period * np.arange(max(1, n))
    grid = grid[grid < duration + 1e-6]
    jitter = float(np.median(np.abs(res)))
    half = len(res) // 2
    tempo_drift = float(abs(np.median(res[half:]) - np.median(res[:half])) / period0 + np.percentile(np.abs(res), 90) / period0 * 0.5)
    conf = float(np.clip(1.0 - jitter / (0.06 * period) - tempo_drift, 0.05, 0.99))
    db = 0
    downs = np.asarray(downs, float)
    if len(downs) and len(grid):
        near = np.abs(grid[:, None] - downs[None, :]).argmin(0)
        votes = np.bincount(near % bpb, minlength=bpb)
        db = int(np.argmax(votes))
    return {"bpm": float(round(bpm, 3)), "beat0": float(phase), "confidence": round(conf, 3), "beats": grid.tolist(),
            "downbeat": db, "drift": round(tempo_drift, 4)}


def estimate(mono: np.ndarray, sr: int, duration: float, bpb: int = 4) -> dict | None:
    beats, downs = track(mono, sr)
    return grid_from(beats, downs, duration, bpb)
