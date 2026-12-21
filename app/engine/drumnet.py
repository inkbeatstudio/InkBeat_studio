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


def events(parts: dict, sr: int, sensitivity: float = 0.5, mix: np.ndarray | None = None) -> list[dict]:
    from .drums import snap_onsets, transcribe_drums

    peak = max(float(np.max(np.abs(np.atleast_2d(v)))) for v in parts.values()) + 1e-9
    out = []
    for name in PARTS:
        mono = np.atleast_2d(parts[name]).mean(0)
        if float(np.max(np.abs(mono))) < peak * 0.03:
            continue
        sens = sensitivity - 0.1 if name == "toms" else sensitivity
        out += [e for e in transcribe_drums(mono, sr, sens) if e["note"] in KEEP[name]]
    if mix is not None:
        out = snap_onsets(out, mix, sr)
    out.sort(key=lambda e: (e["t"], e["note"]))
    return out


def transcribe(y: np.ndarray, sr: int, sensitivity: float = 0.5, folder: Path | None = None, tid: str = "", progress=None) -> list[dict]:
    parts = separate(y, sr, progress)
    if folder is not None and tid:
        try:
            save_parts(folder, tid, parts)
        except Exception:
            pass
    x = np.atleast_2d(np.asarray(y, np.float32)).mean(0)
    if sr != SR:
        import librosa

        x = librosa.resample(x, orig_sr=sr, target_sr=SR)
    return events(parts, SR, sensitivity, x)


HAT_NOTES = (42, 44, 46)
CYM_NOTES = (49, 51, 52, 55, 57, 59)


def split_cymbals(cym: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, list]:
    import librosa
    from scipy.ndimage import median_filter, uniform_filter1d

    from .drums import transcribe_drums

    x = np.atleast_2d(np.asarray(cym, np.float32))
    mono = x.mean(0)
    ev = [e for e in transcribe_drums(mono, sr, 0.5) if e["note"] in HAT_NOTES + CYM_NOTES]
    hats = [e for e in ev if e["note"] in HAT_NOTES]
    if not hats:
        return np.zeros_like(x), x, ev
    n_fft, hop = 2048, 256
    X = [librosa.stft(c, n_fft=n_fft, hop_length=hop) for c in x]
    M = np.mean([np.abs(c) for c in X], axis=0)
    k = max(3, int(0.2 * sr / hop))
    Ms = uniform_filter1d(M, size=5, axis=0)
    bg = median_filter(Ms, size=(1, k), origin=(0, (k - 1) // 2))
    gate = np.zeros(M.shape[1], np.float32)
    for e in hats:
        a = int(e["t"] * sr / hop)
        ln = int((0.35 if e["note"] == 46 else 0.1) * sr / hop)
        a0 = max(0, a - 1)
        seg = np.ones(max(1, min(len(gate), a + ln) - a0), np.float32)
        tail = min(len(seg), max(2, ln // 3))
        seg[-tail:] = np.linspace(1, 0, tail, dtype=np.float32)
        gate[a0:a0 + len(seg)] = np.maximum(gate[a0:a0 + len(seg)], seg)
    for e in ev:
        if e["note"] in CYM_NOTES:
            a = int(e["t"] * sr / hop)
            gate[max(0, a - 1):a + 3] *= 0.3
    mask = np.clip((Ms ** 2 - (1.4 * bg) ** 2) / (Ms ** 2 + 1e-12), 0, 1) * gate[None, :]
    freqs = librosa.fft_frequencies(sr=sr, n_fft=n_fft)
    mask[freqs < 2500] *= 0.25
    hat = np.stack([librosa.istft(c * mask, hop_length=hop, length=x.shape[1]) for c in X]).astype(np.float32)
    return hat, (x - hat).astype(np.float32), ev


DRUM_STEMS = (("kick", "Бочка", (35, 36)), ("snare", "Малий барабан", (37, 38, 39, 40)), ("toms", "Томи", (41, 43, 45, 47, 48, 50)),
              ("hihat", "Хай-хет", HAT_NOTES), ("cymbals", "Тарілки", CYM_NOTES))


def split_stems(y: np.ndarray, sr: int, progress=None) -> dict:
    import librosa

    from .drums import transcribe_drums

    parts = separate(y, sr, (lambda f: progress(0.8 * f)) if progress else None)
    hat, cym, cev = split_cymbals(parts["cymbals"], SR)
    stems = {"kick": parts["kick"], "snare": parts["snare"], "toms": parts["toms"], "hihat": hat, "cymbals": cym}
    peak = max(float(np.max(np.abs(np.atleast_2d(v)))) for v in stems.values()) + 1e-9
    out = {}
    for name, title, keep in DRUM_STEMS:
        a = np.atleast_2d(stems[name]).astype(np.float32)
        if a.shape[0] == 1:
            a = np.concatenate([a, a])
        if float(np.max(np.abs(a))) < peak * 0.03:
            continue
        mono = a.mean(0)
        ev = cev if name in ("hihat", "cymbals") else transcribe_drums(mono, SR, 0.4 if name == "toms" else 0.5)
        ev = [e for e in ev if e["note"] in keep]
        if sr != SR:
            a = librosa.resample(a, orig_sr=SR, target_sr=sr, axis=-1)
        out[name] = {"title": title, "audio": a, "events": ev}
    if progress:
        progress(1.0)
    return out
