from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

import numpy as np

SR = 44100
PARTS = ("kick", "snare", "cymbals", "toms")
ALIAS = {"bombo": "kick", "redoblante": "snare", "platillos": "cymbals", "toms": "toms", "hh": "cymbals"}
_CACHE: dict = {}


def available() -> bool:
    from . import extra_models

    return find_spec("torch") is not None and find_spec("demucs") is not None and extra_models.path("drums") is not None


def _model(dev: str):
    from . import extra_models

    p = extra_models.path("drums")
    key = (str(p), dev)
    if key in _CACHE:
        return _CACHE[key]
    import torch
    from demucs.hdemucs import HDemucs

    with torch.serialization.safe_globals([HDemucs]):
        pkg = torch.load(str(p), map_location="cpu", weights_only=True)
    if not isinstance(pkg, dict) or pkg.get("klass") is not HDemucs:
        raise ValueError("Файл моделі барабанів не підходить.")
    kw = dict(pkg["kwargs"])
    model = HDemucs(**kw)
    model.load_state_dict(pkg["state"])
    model.eval().to(dev)
    _CACHE.clear()
    _CACHE[key] = model
    return model


def separate(y: np.ndarray, sr: int, progress=None) -> dict:
    import torch
    import demucs.apply

    from .separation import device_name

    dev = device_name()
    dev = dev if dev == "cuda" else "cpu"
    x = np.atleast_2d(np.asarray(y, np.float32))
    if sr != SR:
        import librosa

        x = librosa.resample(x, orig_sr=sr, target_sr=SR, axis=-1)
    if x.shape[0] == 1:
        x = np.concatenate([x, x], 0)
    x = x[:2]
    model = _model(dev)
    wav = torch.from_numpy(np.ascontiguousarray(x))
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.inference_mode():
        out = demucs.apply.apply_model(model, ((wav - mean) / std)[None], device=dev, shifts=1, split=True, overlap=0.25,
                                       progress=False, num_workers=0)[0]
    out = (out * std + mean).cpu().numpy()
    if progress:
        progress(1.0)
    names = [ALIAS.get(str(s).lower(), str(s).lower()) for s in getattr(model, "sources", PARTS)]
    res = {name: out[i] for i, name in enumerate(names) if name in PARTS}
    if set(res) != set(PARTS):
        raise ValueError("Модель барабанів повернула невідомі партії.")
    return res


KEEP = {"kick": (36,), "snare": (38, 39), "cymbals": (42, 46, 49, 51), "toms": (45, 47, 50)}
STORE_SR = 44100


def save_parts(folder: Path, tid: str, parts: dict):
    import librosa
    import soundfile as sf

    folder.mkdir(parents=True, exist_ok=True)
    for name in PARTS:
        mono = np.atleast_2d(parts[name]).mean(0)
        if STORE_SR != SR:
            mono = librosa.resample(mono, orig_sr=SR, target_sr=STORE_SR)
        sf.write(str(folder / f"{tid}_drum_{name}.flac"), mono, STORE_SR, subtype="PCM_16")


def load_parts(folder: Path, tid: str) -> dict | None:
    import soundfile as sf

    out = {}
    for name in PARTS:
        f = folder / f"{tid}_drum_{name}.flac"
        if not f.exists():
            return None
        out[name], _ = sf.read(str(f), dtype="float32")
    return out


def events(parts: dict, sr: int, sensitivity: float = 0.5) -> list[dict]:
    from .drums import transcribe_drums

    peak = max(float(np.max(np.abs(np.atleast_2d(v)))) for v in parts.values()) + 1e-9
    out = []
    for name in PARTS:
        mono = np.atleast_2d(parts[name]).mean(0)
        if float(np.max(np.abs(mono))) < peak * 0.03:
            continue
        sens = sensitivity - 0.1 if name == "toms" else sensitivity
        out += [e for e in transcribe_drums(mono, sr, sens) if e["note"] in KEEP[name]]
    out.sort(key=lambda e: (e["t"], e["note"]))
    return out


def transcribe(y: np.ndarray, sr: int, sensitivity: float = 0.5, folder: Path | None = None, tid: str = "", progress=None) -> list[dict]:
    parts = separate(y, sr, progress)
    if folder is not None and tid:
        try:
            save_parts(folder, tid, parts)
        except Exception:
            pass
    return events(parts, SR, sensitivity)
