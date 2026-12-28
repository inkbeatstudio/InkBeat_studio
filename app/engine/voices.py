from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import numpy as np

SR = 44100
KEEP = 28.0
NEED = 6.0
LIMIT = 60


def folder() -> Path:
    d = Path.home() / ".inkbeat" / "voices"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _file(vid: str, ext: str) -> Path:
    return folder() / (Path(str(vid)).name + ext)


def audio(vid: str) -> Path | None:
    f = _file(vid, ".wav")
    return f if vid and f.is_file() else None


def items() -> list[dict]:
    out = []
    for f in folder().glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(d, dict) and f.with_suffix(".wav").is_file():
            out.append(dict(d, id=f.stem))
    return sorted(out, key=lambda d: d.get("at", 0))


def best_part(y: np.ndarray, sr: int) -> np.ndarray:
    import librosa

    m = np.atleast_2d(np.asarray(y, np.float32)).mean(axis=0)
    if sr != SR:
        m = librosa.resample(m, orig_sr=sr, target_sr=SR)
    if not m.size or float(np.abs(m).max()) < 1e-3:
        return np.zeros(0, np.float32)
    m = m / float(np.abs(m).max()) * 0.9
    parts = [(a, b) for a, b in librosa.effects.split(m, top_db=32, frame_length=2048, hop_length=512) if b - a > 0.35 * SR]
    parts.sort(key=lambda p: -float(np.sqrt(np.mean(m[p[0]:p[1]] ** 2))))
    took, n = [], 0
    for a, b in parts:
        if n >= KEEP * SR:
            break
        b = min(b, a + int(KEEP * SR - n))
        took.append((a, b))
        n += b - a
    out, f = [], int(0.012 * SR)
    for a, b in sorted(took):
        x = m[a:b].copy()
        if x.size > 2 * f:
            x[:f] *= np.linspace(0, 1, f, dtype=np.float32)
            x[-f:] *= np.linspace(1, 0, f, dtype=np.float32)
        out += [x, np.zeros(int(0.08 * SR), np.float32)]
    return np.concatenate(out) if out else np.zeros(0, np.float32)


def add(y: np.ndarray, sr: int, name: str, kind: str) -> dict:
    import soundfile as sf

    from . import compose as CM

    if len(items()) >= LIMIT:
        raise ValueError("Збережено вже 60 голосів. Видаліть непотрібні.")
    x = best_part(y, sr)
    if x.size < NEED * SR:
        raise ValueError("Замало співу: потрібно хоча б 6 секунд голосу без музики, краще 15–30.")
    vid = uuid.uuid4().hex[:10]
    sf.write(str(_file(vid, ".wav")), x, SR, subtype="PCM_16")
    f0 = float(CM._f0_median(x[None], SR))
    d = {"name": (str(name or "").strip() or "Голос")[:40], "kind": kind if kind in ("made", "own") else "own", "high": bool(f0 >= 185), "f0": round(f0), "seconds": round(x.size / SR, 1), "at": time.time()}
    _file(vid, ".json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return dict(d, id=vid)


def rename(vid: str, name: str) -> dict:
    f = _file(vid, ".json")
    d = json.loads(f.read_text(encoding="utf-8"))
    d["name"] = (str(name or "").strip() or d["name"])[:40]
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return dict(d, id=f.stem)


def remove(vid: str) -> None:
    for e in (".wav", ".json"):
        _file(vid, e).unlink(missing_ok=True)
