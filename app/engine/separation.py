from __future__ import annotations

import re
from pathlib import Path

import numpy as np

MODELS = {
    "all": {"name": "htdemucs_ft+htdemucs_6s+allinst", "label": "All instruments: lead and backing vocals, strings, brass, woodwinds, synth, organ"},
    "studio": {"name": "vocal_a+htdemucs_ft+htdemucs_6s", "label": "6 stems, studio vocals: three models combined"},
    "best": {"name": "htdemucs_ft+htdemucs_6s", "label": "6 stems, maximum quality: two models combined"},
    "6": {"name": "htdemucs_6s", "label": "6 stems: vocals, drums, bass, guitar, keys, other"},
    "4": {"name": "htdemucs_ft", "label": "4 stems, maximum quality: vocals, drums, bass, other"},
    "4fast": {"name": "htdemucs", "label": "4 stems, fast"},
}

STEM_INFO = {
    "vocals": ("Lead Vocal", "lead", 53, "#f43f5e"),
    "backing": ("Backing Vocals", "pad", 52, "#fb7185"),
    "drums": ("Drums", "drums", 0, "#f59e0b"),
    "percussion": ("Percussion", "drums", 0, "#fbbf24"),
    "bass": ("Bass", "bass", 33, "#8b5cf6"),
    "guitar": ("Guitar", "guitar", 27, "#22c55e"),
    "piano": ("Keys", "keys", 0, "#3b82f6"),
    "synth": ("Synth", "poly", 81, "#06b6d4"),
    "strings": ("Strings", "pad", 48, "#14b8a6"),
    "brass": ("Brass", "mono_inst", 61, "#eab308"),
    "woodwinds": ("Woodwinds", "mono_inst", 73, "#84cc16"),
    "pad": ("Pad", "pad", 89, "#6366f1"),
    "organ": ("Organ", "keys", 16, "#60a5fa"),
    "fx": ("FX", "skip", 0, "#64748b"),
    "other": ("Other / Melody", "poly", 81, "#06b6d4"),
}

KEYWORDS = [
    (r"back(ing)?[\s_-]*vo|bvox|bgv|chor(us|al)?[\s_-]*vo|бек|бэк", "backing"),
    (r"vocal|vox|voice|sing|вокал|голос", "vocals"),
    (r"perc|shaker|conga|bongo|tamb|перкус", "percussion"),
    (r"drum|kick|snare|hat|beat|барабан|ударн", "drums"),
    (r"bass|808|бас", "bass"),
    (r"guitar|gtr|гітар|гитар", "guitar"),
    (r"piano|keys|keyboard|rhodes|organ|клавіш|клавиш|піаніно|пианино|фортеп", "piano"),
    (r"synth|lead|arp|pluck|синт", "synth"),
    (r"string|violin|cello|viola|orchestr|струн|скрип", "strings"),
    (r"brass|trumpet|horn|trombone|sax|дух|труб", "brass"),
    (r"wood|flute|clarinet|oboe|флейт", "woodwinds"),
    (r"\bpad\b|atmos|ambient", "pad"),
    (r"organ|орган", "organ"),
    (r"\bfx\b|sfx|effect|noise|riser|ефект|эффект", "fx"),
    (r"instrument|other|music|інше|другое", "other"),
]

AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus"}


def named_kind(filename: str) -> str | None:
    n = Path(filename).stem.lower()
    for pat, kind in KEYWORDS:
        if re.search(pat, n):
            return kind
    return None


def classify_stem(filename: str) -> str:
    return named_kind(filename) or "other"


def is_beat_name(filename: str) -> bool:
    return bool(re.search(r"beat|біт|бит|instrumental|інструментал|минус|мінус|\bminus\b|karaoke|караоке|backing[\s_-]*track", Path(filename).stem.lower()))


def is_mix_name(filename: str) -> bool:
    return bool(re.search(r"\bmix\b|master|full|song|мікс|микс|пісня|песня|reference|\bref\b|готов", Path(filename).stem.lower()))


def device_name() -> str:
    from . import modules

    if not modules.engine_check(wait=True):
        return "cpu"
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        mps = getattr(torch.backends, "mps", None)
        if mps is not None and mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def _load_model(name: str):
    from demucs.pretrained import get_model

    model = get_model(name)
    model.eval()
    return model


def _run_model(model, audio: np.ndarray, dev: str, shifts: int, overlap: float, progress=None, log=None) -> dict:
    import torch
    import demucs.apply

    if audio.shape[0] == 1:
        audio = np.concatenate([audio, audio], 0)
    audio = audio[:2]
    wav = torch.from_numpy(np.ascontiguousarray(audio)).float()
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    wav = (wav - mean) / std
    n_models = len(getattr(model, "models", [model])) * max(1, shifts)
    state = {"done": 0}

    class _Bar:
        def __init__(self, iterable=None, total=None, **kw):
            self.iterable = list(iterable) if iterable is not None else []
            self.total = len(self.iterable) or total or 1

        def __iter__(self):
            for i, x in enumerate(self.iterable):
                if progress:
                    progress(min(0.999, (state["done"] + (i + 1) / self.total) / n_models))
                yield x
            state["done"] += 1

        def update(self, *a, **k):
            pass

        def close(self):
            pass

    class _TqdmModule:
        tqdm = _Bar

    old = demucs.apply.tqdm
    demucs.apply.tqdm = _TqdmModule
    try:
        with torch.no_grad():
            try:
                out = demucs.apply.apply_model(model, wav[None], device=dev, shifts=shifts, split=True, overlap=overlap,
                                               progress=True, num_workers=0)[0]
            except Exception:
                if dev != "mps":
                    raise
                if log:
                    log("Відеокарта Mac не впоралась із цією моделлю — продовжую на процесорі…")
                model.cpu()
                out = demucs.apply.apply_model(model, wav[None], device="cpu", shifts=shifts, split=True, overlap=overlap,
                                               progress=True, num_workers=0)[0]
    finally:
        demucs.apply.tqdm = old
    out = out * std + mean
    return {src: out[i].cpu().numpy().astype(np.float32) for i, src in enumerate(model.sources)}


def split_by_masks(target: np.ndarray, guides: dict, n_fft: int = 4096, hop: int = 1024, power: float = 2.0,
                   chunk_s: float = 20.0, sr: int = 44100) -> dict:
    import librosa

    names = list(guides)
    n = target.shape[-1]
    out = {k: np.zeros_like(target, dtype=np.float32) for k in names}
    step = int(chunk_s * sr)
    pad = n_fft * 2
    ramp = (np.sin(np.linspace(0, np.pi / 2, 2 * pad)) ** 2).astype(np.float32)
    starts = list(range(0, n, step))
    if len(starts) > 1 and n - starts[-1] < 4 * pad:
        starts.pop()
    for si, a in enumerate(starts):
        lo, hi = max(0, a - pad), (n if si == len(starts) - 1 else min(n, a + step + pad))
        for ch in range(target.shape[0]):
            T = librosa.stft(target[ch, lo:hi], n_fft=n_fft, hop_length=hop)
            P = {k: np.abs(librosa.stft(guides[k][min(ch, guides[k].shape[0] - 1), lo:hi], n_fft=n_fft, hop_length=hop)) ** power for k in names}
            tot = sum(P.values()) + 1e-10
            for k in names:
                y = librosa.istft(T * (P[k] / tot), hop_length=hop, length=hi - lo).astype(np.float32)
                fade = np.ones(hi - lo, np.float32)
                if lo > 0:
                    fade[:2 * pad] *= ramp
                if hi < n:
                    fade[-2 * pad:] *= 1 - ramp
                out[k][ch, lo:hi] += y * fade
    return out


ALL_NAMES = ("accordion acoustic-guitar back-vocal banjo bass bassoon bells bowed_strings brass cello clarinet congas digital-piano dobro double-bass "
             "drums electric-guitar flute french-horn glockenspiel guitar harmonica harp harpsichord hh keys kick lead-vocal mandolin marimba oboe organ "
             "percussion piano saxophone sitar snare strings synth tambourine timpani toms triangle trombone trumpet tuba ukulele viola violin vocal wind "
             "wind-chimes woodwind").split()
ALL_HEADS = ["lead-vocal", "back-vocal", "strings", "brass", "woodwind", "synth", "organ", "guitar", "keys", "percussion"]
ALL_SPLIT = {"strings": "strings", "brass": "brass", "woodwind": "woodwinds", "synth": "synth", "organ": "organ"}
ALL_ABSORB = ("guitar", "keys", "percussion")


def split_with_rest(target: np.ndarray, guides: dict, rest: str = "other", n_fft: int = 4096, hop: int = 1024, chunk_s: float = 20.0, sr: int = 44100) -> dict:
    import librosa

    names = list(guides)
    n = target.shape[-1]
    keys = names + [rest]
    out = {k: np.zeros_like(target, dtype=np.float32) for k in keys}
    step = int(chunk_s * sr)
    pad = n_fft * 2
    ramp = (np.sin(np.linspace(0, np.pi / 2, 2 * pad)) ** 2).astype(np.float32)
    starts = list(range(0, n, step))
    if len(starts) > 1 and n - starts[-1] < 4 * pad:
        starts.pop()
    for si, a in enumerate(starts):
        lo, hi = max(0, a - pad), (n if si == len(starts) - 1 else min(n, a + step + pad))
        for ch in range(target.shape[0]):
            T = librosa.stft(target[ch, lo:hi], n_fft=n_fft, hop_length=hop)
            PT = np.abs(T) ** 2
            P = {k: np.abs(librosa.stft(guides[k][min(ch, guides[k].shape[0] - 1), lo:hi], n_fft=n_fft, hop_length=hop)) ** 2 for k in names}
            P[rest] = np.maximum(PT - sum(P.values()), 0.0)
            tot = sum(P.values()) + 1e-10
            for k in keys:
                y = librosa.istft(T * (P[k] / tot), hop_length=hop, length=hi - lo).astype(np.float32)
                fade = np.ones(hi - lo, np.float32)
                if lo > 0:
                    fade[:2 * pad] *= ramp
                if hi < n:
                    fade[-2 * pad:] *= 1 - ramp
                out[k][ch, lo:hi] += y * fade
    return out


def _energy_db(y: np.ndarray) -> float:
    return float(10 * np.log10(np.mean(np.asarray(y, np.float64) ** 2) + 1e-12))


def refine_all(res: dict, sr: int, progress=None, log=None) -> dict:
    from . import bandnet, extra_models

    p = extra_models.path("allinst")
    if p is None:
        if log:
            log("Модуль «Усі інструменти» не встановлено — лишаю основні доріжки.")
        return res
    if log:
        log("Розкладаю мелодійну частину на окремі інструменти (найдовший етап)…")
    dev = device_name()
    keep = [ALL_NAMES.index(k) for k in ALL_HEADS]
    rest = (res["vocals"] + res["other"]).astype(np.float32)
    net = bandnet.load(p, dev, keep=keep)
    try:
        heads = bandnet.run(net, rest, sr, dev, overlap=1.25 if dev == "cpu" else 2, progress=progress)
    finally:
        bandnet.release()
    H = {k: heads[i] for i, k in enumerate(ALL_HEADS)}
    mix_db = _energy_db(sum(res.values()))
    out = dict(res)
    if _energy_db(H["back-vocal"]) > mix_db - 30:
        v = split_by_masks(res["vocals"], {"vocals": H["lead-vocal"], "backing": H["back-vocal"]}, sr=sr)
        if _energy_db(v["backing"]) > mix_db - 30:
            out["vocals"], out["backing"] = v["vocals"], v["backing"]
    guides = {k: H[k] for k in list(ALL_SPLIT) + list(ALL_ABSORB)}
    parts = split_with_rest(res["other"], guides, sr=sr)
    other = parts["other"]
    for k in ALL_ABSORB:
        other = other + parts[k]
    for k, name in ALL_SPLIT.items():
        if _energy_db(parts[k]) > mix_db - 30:
            out[name] = parts[k]
            if log:
                log(f"Знайдено окрему партію: {STEM_INFO[name][0]}.")
        else:
            other = other + parts[k]
    out["other"] = other
    return out


def separate(audio: np.ndarray, sr: int, model_key: str = "6", progress=None, log=None) -> tuple:
    if model_key == "all":
        from . import extra_models

        base = "studio" if extra_models.path("vocal") is not None else "best"
        if extra_models.path("allinst") is None:
            if log:
                log("Модуль «Усі інструменти» не встановлено — розбираю в режимі «Максимум».")
            return separate(audio, sr, base, progress, log)
        res, msr = separate(audio, sr, base, (lambda f: progress(0.55 * f)) if progress else None, log)
        res = refine_all(res, msr, (lambda f: progress(0.55 + 0.44 * f)) if progress else None, log)
        if progress:
            progress(1.0)
        return res, msr
    key = model_key if model_key in MODELS else "6"
    if key == "studio":
        from . import extra_models

        if extra_models.path("vocal") is None:
            if log:
                log("Модуль «Студійний вокал» не встановлено — розбираю в режимі «Максимум».")
            key = "best"
    from . import modules

    modules.ensure_engine(progress, log)
    dev = device_name()
    gpu = dev in ("cuda", "mps")
    names = ["htdemucs_ft", "htdemucs_6s"] if key in ("best", "studio") else [MODELS[key]["name"]]
    if log:
        log("Готую модуль розділення (перший раз завантажується, 80–300 МБ)…")
    models = [_load_model(n) for n in names]
    msr = models[0].samplerate
    if sr != msr:
        import librosa

        audio = librosa.resample(audio, orig_sr=sr, target_sr=msr, axis=-1)
    if log:
        log(f"Розділяю на {'відеокарті' if gpu else 'процесорі'}…")
    if key not in ("best", "studio"):
        res = _run_model(models[0], audio, dev, 1, 0.25, progress, log)
        if progress:
            progress(1.0)
        return res, msr
    vocal = None
    w0 = 0.0
    if key == "studio":
        from . import extra_models

        w0 = 0.5 if not gpu else 0.35
        if log:
            log("Крок 1 з 3: студійне відділення вокалу (найдовший етап)…")
        vocal = extra_models.apply("vocal", audio, msr, (lambda f: progress(w0 * f)) if progress else None,
                                   overlap=2 if gpu else 1.25)
        vocal = np.ascontiguousarray(vocal[:, : audio.shape[1]] if vocal.shape[0] == audio.shape[0] else np.repeat(vocal, audio.shape[0], 0)[:, : audio.shape[1]])
        audio = (np.atleast_2d(audio)[:, : vocal.shape[1]] - vocal).astype(np.float32)
    shifts = 2 if gpu else 1
    w = [0.62, 0.30] if not gpu else [0.66, 0.26]
    if w0:
        w = [(1 - w0) * 0.66, (1 - w0) * 0.3]
    base = w0
    if log:
        log("Крок 2 з 3: найчистіші барабани й бас…" if vocal is not None else "Крок 1 з 2: найчистіші вокал, барабани й бас…")
    ft = _run_model(models[0], audio, dev, shifts, 0.5 if gpu else 0.25, (lambda f: progress(base + w[0] * f)) if progress else None, log)
    if log:
        log("Крок 3 з 3: відділяю гітару й клавішні від решти мелодії…" if vocal is not None else "Крок 2 з 2: відділяю гітару й клавішні від решти мелодії…")
    s6 = _run_model(models[1], audio, dev, shifts, 0.25, (lambda f: progress(base + w[0] + w[1] * f)) if progress else None, log)
    other = ft["other"]
    if vocal is not None:
        n = min(other.shape[1], ft["vocals"].shape[1])
        other = other[:, :n] + ft["vocals"][:, :n]
    parts = split_by_masks(other, {k: s6[k] for k in ("guitar", "piano", "other") if k in s6}, sr=msr)
    if progress:
        progress(0.99)
    res = {"vocals": vocal if vocal is not None else ft["vocals"], "drums": ft["drums"], "bass": ft["bass"]}
    res.update(parts)
    if progress:
        progress(1.0)
    return res, msr


def _windows(y: np.ndarray, sr: int, n: int = 3, length: float = 8.0) -> np.ndarray:
    mono = np.atleast_2d(y).mean(axis=0)
    L = int(length * sr)
    if len(mono) <= L * n:
        return np.atleast_2d(y)
    hop = sr // 2
    e = np.array([np.mean(mono[i:i + L] ** 2) for i in range(0, len(mono) - L, hop)])
    picks = []
    for i in np.argsort(-e):
        s = i * hop
        if all(abs(s - p) >= L for p in picks):
            picks.append(s)
        if len(picks) >= n:
            break
    picks.sort()
    gap = np.zeros((np.atleast_2d(y).shape[0], sr // 4), np.float32)
    segs = []
    for s in picks:
        segs += [np.atleast_2d(y)[:, s:s + L], gap]
    return np.concatenate(segs[:-1], axis=1)


class StemProbe:
    def __init__(self, log=None):
        self.model = None
        self.ok = None
        self.log = log

    def available(self) -> bool:
        if self.ok is None:
            from importlib.util import find_spec

            self.ok = find_spec("demucs") is not None and find_spec("torch") is not None
            if self.ok:
                try:
                    self.model = _load_model("htdemucs_6s")
                except Exception as e:
                    if self.log:
                        self.log("Модель для розпізнавання стемів недоступна (немає інтернету або модуль не завантажено) — визначаю за звуком.")
                    self.ok = False
        return bool(self.ok)

    def shares(self, y: np.ndarray, sr: int) -> dict | None:
        if not self.available():
            return None
        clip = _windows(y, sr)
        msr = self.model.samplerate
        if sr != msr:
            import librosa

            clip = librosa.resample(clip, orig_sr=sr, target_sr=msr, axis=-1)
        try:
            res = _run_model(self.model, clip, device_name(), 1, 0.1)
        except Exception:
            return None
        e = {k: float(np.mean(v ** 2)) for k, v in res.items()}
        tot = sum(e.values()) + 1e-12
        return {k: v / tot for k, v in e.items()}


def audio_features(y: np.ndarray, sr: int) -> dict:
    import librosa

    mono = np.atleast_2d(y).mean(axis=0).astype(np.float32)
    if sr != 22050:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=22050)
        sr = 22050
    clip = _windows(mono[None], sr, 4, 6.0)[0]
    if np.sqrt(np.mean(clip ** 2)) < 1e-5:
        return {"silent": True}
    S = np.abs(librosa.stft(clip, n_fft=2048, hop_length=512))
    H, P = librosa.decompose.hpss(S, margin=1.5)
    eh, ep = float((H ** 2).sum()), float((P ** 2).sum())
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    pw = (S ** 2).sum(axis=1)
    tot = pw.sum() + 1e-12
    band = lambda lo, hi: float(pw[(freqs >= lo) & (freqs < hi)].sum() / tot)
    cent = float(librosa.feature.spectral_centroid(S=S, sr=sr).mean())
    flat = float(librosa.feature.spectral_flatness(S=S).mean())
    on = librosa.onset.onset_detect(y=clip, sr=sr, units="time")
    rate = len(on) / (len(clip) / sr)
    f0, vflag, vprob = librosa.pyin(clip[: sr * 12], fmin=60, fmax=1100, sr=sr, frame_length=2048)
    voiced = float(np.nanmean(vflag)) if vflag is not None else 0.0
    f0v = f0[vflag] if vflag is not None and np.any(vflag) else np.array([])
    med_f0 = float(np.median(f0v)) if len(f0v) else 0.0
    jitter = float(np.median(np.abs(np.diff(12 * np.log2(f0v))))) if len(f0v) > 10 else 0.0
    C = librosa.feature.chroma_stft(S=H, sr=sr)
    poly = float(np.mean(np.sum(C > 0.5 * C.max(axis=0, keepdims=True), axis=0)))
    return {"silent": False, "perc": ep / (eh + ep + 1e-12), "sub": band(20, 120), "low": band(20, 250), "mid": band(250, 4000),
            "high": band(4000, 11025), "centroid": cent, "flatness": flat, "onset_rate": rate, "voiced": voiced,
            "f0": med_f0, "jitter": jitter, "poly": poly}


def kind_from_features(f: dict) -> tuple:
    if f.get("silent"):
        return "fx", 0.2
    if f["perc"] > 0.55 and f["onset_rate"] > 1.5:
        if f["sub"] > 0.12 or f["low"] > 0.3:
            return "drums", min(1.0, f["perc"])
        return "percussion", 0.6
    if f["low"] > 0.62 and f["centroid"] < 700 and (f["f0"] == 0 or f["f0"] < 260):
        return "bass", min(1.0, f["low"])
    if f["voiced"] > 0.35 and 85 < f["f0"] < 900 and f["poly"] < 2.6 and f["jitter"] > 0.05 and f["mid"] > 0.5:
        return "vocals", min(1.0, f["voiced"] + 0.3)
    if f["flatness"] > 0.25 and f["voiced"] < 0.15:
        return "fx", 0.4
    if f["poly"] >= 2.6 and f["perc"] < 0.35:
        return ("pad", 0.4) if f["onset_rate"] < 0.8 else ("piano", 0.4)
    return "other", 0.3


SHARE_KIND = {"vocals": "vocals", "drums": "drums", "bass": "bass", "guitar": "guitar", "piano": "piano", "other": "other"}


def kind_from_shares(sh: dict) -> tuple:
    top = max(sh, key=sh.get)
    big = [k for k, v in sh.items() if v > 0.12]
    mixture = sh[top] < 0.55 and len(big) >= 3 and "drums" in big
    return SHARE_KIND.get(top, "other"), float(sh[top]), mixture


def _env(y: np.ndarray, sr: int, rate: int = 200) -> np.ndarray:
    mono = np.abs(np.atleast_2d(y).mean(axis=0))
    k = max(1, sr // rate)
    n = len(mono) // k
    return mono[: n * k].reshape(n, k).mean(axis=1)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    n = min(len(a), len(b))
    if n < 50:
        return 0.0
    a, b = a[:n] - a[:n].mean(), b[:n] - b[:n].mean()
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def find_reference_mix(stems: dict, kinds: dict, sr: int) -> str | None:
    if len(stems) < 3:
        return None
    best, best_c = None, 0.0
    for k, y in stems.items():
        others = [v for kk, v in stems.items() if kk != k]
        L = min(y.shape[1], min(v.shape[1] for v in others))
        tot = sum(v[:, :L] for v in others)
        a = np.atleast_2d(y)[:, :L].mean(axis=0)
        b = tot.mean(axis=0)
        n = min(L, sr * 90)
        c = _corr(a[:n], b[:n])
        ra, rb = np.sqrt(np.mean(a[:n] ** 2)), np.sqrt(np.mean(b[:n] ** 2))
        if c > 0.9 and ra > 0.5 * rb and c > best_c:
            best, best_c = k, c
    return best


def find_offset(stem: np.ndarray, target: np.ndarray, sr: int, max_s: float = 8.0) -> int:
    import scipy.signal

    f = 4
    a = scipy.signal.decimate(np.atleast_2d(stem).mean(axis=0), f, ftype="fir")
    b = scipy.signal.decimate(np.atleast_2d(target).mean(axis=0), f, ftype="fir")
    r = sr // f
    n = min(len(a), len(b), r * 90)
    a, b = a[:n], b[:n]
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-6 or nb < 1e-6:
        return 0
    m = 1 << int(np.ceil(np.log2(2 * n)))
    x = np.fft.irfft(np.fft.rfft(b, m) * np.conj(np.fft.rfft(a, m)), m) / (na * nb)
    lim = int(max_s * r)
    lags = np.concatenate([x[:lim + 1], x[-lim:]])
    idx = int(np.argmax(lags))
    lag = idx if idx <= lim else idx - len(lags)
    if abs(lag) * f < sr * 0.002 or lags[idx] < 0.45 or lags[idx] < x[0] + 0.2:
        return 0
    return int(lag * f)


def collect_stem_files(paths: list[Path]) -> list[tuple[Path, str]]:
    files = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            files += [f for f in sorted(p.iterdir()) if f.suffix.lower() in AUDIO_EXT]
        elif p.suffix.lower() in AUDIO_EXT:
            files.append(p)
    return [(f, classify_stem(f.name)) for f in files]
