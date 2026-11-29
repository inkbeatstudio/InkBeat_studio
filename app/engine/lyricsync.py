from __future__ import annotations

import difflib
import re
from importlib.util import find_spec

import numpy as np

_CACHE: dict = {}
_WORD = re.compile(r"[^\w']+", re.UNICODE)


def available() -> bool:
    from . import extra_models

    return find_spec("faster_whisper") is not None and extra_models.path("lyrics") is not None


def norm(w: str) -> str:
    w = w.lower().replace("’", "'").replace("ʼ", "'").replace("`", "'").replace("ё", "е")
    return _WORD.sub("", w).strip("'")


def _sim(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def align_words(lyric: list[str], heard: list[tuple[float, float, str]]) -> list[tuple[float, float] | None]:
    a = [norm(w) for w in lyric]
    b = [norm(w[2]) for w in heard]
    n, m = len(a), len(b)
    if not n:
        return []
    if not m:
        return [None] * n
    gap = -0.45
    score = np.zeros((n + 1, m + 1), np.float32)
    move = np.zeros((n + 1, m + 1), np.int8)
    score[1:, 0] = gap * np.arange(1, n + 1)
    score[0, 1:] = gap * 0.6 * np.arange(1, m + 1)
    move[1:, 0] = 1
    move[0, 1:] = 2
    for i in range(1, n + 1):
        ai = a[i - 1]
        for j in range(1, m + 1):
            s = _sim(ai, b[j - 1])
            d = score[i - 1, j - 1] + (s * 2 - 0.8)
            u = score[i - 1, j] + gap
            l = score[i, j - 1] + gap * 0.6
            if d >= u and d >= l:
                score[i, j], move[i, j] = d, 0
            elif u >= l:
                score[i, j], move[i, j] = u, 1
            else:
                score[i, j], move[i, j] = l, 2
    out: list = [None] * n
    i, j = n, m
    while i > 0 and j > 0:
        mv = move[i, j]
        if mv == 0:
            if _sim(a[i - 1], b[j - 1]) >= 0.5:
                out[i - 1] = (heard[j - 1][0], heard[j - 1][1])
            i, j = i - 1, j - 1
        elif mv == 1:
            i -= 1
        else:
            j -= 1
    return out


def _fill(times: list, total_end: float) -> list[tuple[float, float]]:
    n = len(times)
    known = [i for i, t in enumerate(times) if t]
    if not known:
        return []
    res = list(times)
    for i in range(n):
        if res[i]:
            continue
        p = max([k for k in known if k < i], default=None)
        q = min([k for k in known if k > i], default=None)
        if p is None:
            t1 = times[q][0]
            res[i] = (max(0.0, t1 - 0.35 * (q - i)), max(0.0, t1 - 0.35 * (q - i) + 0.3))
        elif q is None:
            t0 = times[p][1]
            res[i] = (t0 + 0.3 * (i - p - 1), min(total_end, t0 + 0.3 * (i - p)))
        else:
            t0, t1 = times[p][1], times[q][0]
            k = (i - p) / (q - p)
            span = max(0.0, t1 - t0)
            res[i] = (t0 + span * (k - 0.5 / (q - p)), t0 + span * (k + 0.5 / (q - p)))
    return [(float(a), float(max(a + 0.05, b))) for a, b in res]


def align_lines(lines: list[str], heard: list[tuple[float, float, str]], total_end: float) -> list[dict]:
    words, owner = [], []
    for li, text in enumerate(lines):
        for w in text.split():
            if norm(w):
                words.append(w)
                owner.append(li)
    raw = align_words(words, heard)
    matched = sum(1 for t in raw if t)
    filled = _fill(raw, total_end) if matched else []
    out = []
    for li, text in enumerate(lines):
        idx = [k for k, o in enumerate(owner) if o == li]
        if not filled or not idx:
            out.append({"text": text, "t0": None, "t1": None, "ws": [], "hit": 0.0})
            continue
        ws = [filled[k] for k in idx]
        hit = sum(1 for k in idx if raw[k]) / len(idx)
        out.append({"text": text, "t0": ws[0][0], "t1": ws[-1][1], "ws": [list(w) for w in ws], "hit": round(hit, 3)})
    prev = None
    for row in out:
        if row["t0"] is None:
            continue
        if prev is not None and row["t0"] < prev["t1"]:
            prev["t1"] = max(prev["t0"] + 0.1, row["t0"] - 0.02)
            prev["ws"] = [[a, min(b, prev["t1"])] for a, b in prev["ws"]]
        prev = row
    return out


def _model():
    from . import extra_models
    from .separation import device_name

    p = extra_models.path("lyrics")
    dev = "cuda" if device_name() == "cuda" else "cpu"
    key = (str(p), dev)
    if key not in _CACHE:
        from faster_whisper import WhisperModel

        _CACHE.clear()
        _CACHE[key] = WhisperModel(str(p), device=dev, compute_type="float16" if dev == "cuda" else "int8")
    return _CACHE[key]


def hear(y: np.ndarray, sr: int, lang: str | None, prompt: str = "", progress=None) -> list[tuple[float, float, str]]:
    import librosa

    mono = np.atleast_2d(y).mean(0).astype(np.float32)
    if sr != 16000:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=16000)
    peak = float(np.max(np.abs(mono))) + 1e-9
    mono = mono / peak * 0.9
    total = len(mono) / 16000
    segs, _ = _model().transcribe(mono, language=lang or None, word_timestamps=True, vad_filter=True, beam_size=5,
                                  initial_prompt=prompt[:220] or None, condition_on_previous_text=False)
    out = []
    for s in segs:
        for w in s.words or []:
            out.append((float(w.start), float(w.end), w.word.strip()))
        if progress and total:
            progress(min(0.99, s.end / total))
    return out


def sync(y: np.ndarray, sr: int, lines: list[str], lang: str | None = None, progress=None) -> list[dict]:
    lines = [ln.strip() for ln in lines if ln.strip()]
    if not lines:
        raise ValueError("Немає тексту для синхронізації.")
    heard = hear(y, sr, lang, " ".join(lines), progress)
    if not heard:
        raise ValueError("У доріжці не вдалося розчути слова. Виберіть доріжку з вокалом.")
    return align_lines(lines, heard, np.atleast_2d(y).shape[1] / sr)
