from __future__ import annotations

import difflib
import re
from importlib.util import find_spec

import numpy as np

_CACHE: dict = {}
_WORD = re.compile(r"[^\w']+", re.UNICODE)


def _best() -> str | None:
    from . import extra_models

    for k in ("lyrics_pro", "lyrics"):
        if extra_models.path(k) is not None:
            return k
    return None


def available() -> bool:
    return find_spec("faster_whisper") is not None and _best() is not None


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

    p = extra_models.path(_best() or "lyrics")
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


NOISE = re.compile(r"(дякую за перегляд|дякую за увагу|підписуйтес|субтитр|редактор субтитр|продовження в наступн|спасибо за просмотр|продолжение следует|thanks? (you )?for watching|subscribe|subtitles? by|captions? by|amara\.org|www\.|\.com|♪|♫)", re.I)
LANGS = ("uk", "en", "pl", "de", "fr", "es", "it", "pt", "ru", "be", "cs", "sk", "ro", "tr", "ja", "ko", "zh")


def to16k(y: np.ndarray, sr: int) -> np.ndarray:
    import librosa

    mono = np.atleast_2d(y).mean(0).astype(np.float32)
    if sr != 16000:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=16000)
    peak = float(np.max(np.abs(mono))) + 1e-9
    return (mono / peak * 0.9).astype(np.float32)


def vad_segments(mono: np.ndarray, sr: int = 16000, on: float = 0.1, off: float = 0.1, min_silence: float = 1.0,
                 max_len: float = 30.0, pad: float = 0.2, min_len: float = 0.3) -> list[tuple[float, float]]:
    from scipy.ndimage import median_filter

    hop = sr // 50
    n = len(mono) // hop
    if n < 3:
        return []
    fr = mono[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(fr ** 2, axis=1) + 1e-12)
    rms = median_filter(rms, size=5)
    if float(rms.max()) < 3e-4:
        return []
    r = rms / (float(rms.max()) + 1e-12)
    r[rms < 1e-4] = 0.0
    segs, start, act = [], 0, False
    for i, v in enumerate(r):
        if not act and v > on:
            act, start = True, i
        elif act and v < off:
            act = False
            segs.append([start, i])
    if act:
        segs.append([start, n])
    fps = sr / hop
    merged: list[list[int]] = []
    for a, b in segs:
        if merged and (a - merged[-1][1]) / fps < min_silence and (b - merged[-1][0]) / fps <= max_len:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    out: list[tuple[float, float]] = []
    total = len(mono) / sr
    for a, b in merged:
        while (b - a) / fps > max_len:
            lo, hi = a + int(fps * max_len * 0.5), a + int(fps * max_len)
            cut = lo + int(np.argmin(r[lo:hi]))
            out.append((a / fps, cut / fps))
            a = cut
        out.append((a / fps, b / fps))
    res = []
    for a, b in out:
        if b - a < min_len:
            continue
        res.append((max(0.0, a - pad), min(total, b + pad)))
    return res


def detect_lang(model, mono: np.ndarray, segs: list[tuple[float, float]], sr: int = 16000) -> str:
    votes: dict[str, float] = {}
    for a, b in sorted(segs, key=lambda x: x[0] - x[1])[:4]:
        chunk = mono[int(a * sr): int(min(b, a + 30) * sr)]
        try:
            lang, prob, allp = model.detect_language(chunk)
        except Exception:
            continue
        for code, pr in allp[:5]:
            votes[code] = votes.get(code, 0.0) + float(pr) * (1.2 if code in LANGS else 1.0)
    return max(votes, key=votes.get) if votes else "uk"


def _bad(seg) -> bool:
    text = (seg.text or "").strip()
    if not re.search(r"\w", text):
        return True
    if NOISE.search(text):
        return True
    if getattr(seg, "compression_ratio", 0) > 2.4:
        return True
    return getattr(seg, "no_speech_prob", 0) > 0.6 and getattr(seg, "avg_logprob", 0) < -0.8


def _squash(words: list[list]) -> list[list]:
    out: list[list] = []
    run = 0
    for w in words:
        if out and norm(out[-1][2]) == norm(w[2]) and norm(w[2]):
            run += 1
            if run >= 4:
                continue
        else:
            run = 0
        out.append(w)
    return out


def build_lines(words: list[list], max_words: int = 9, max_dur: float = 6.5) -> list[dict]:
    lines: list[list] = []
    cur: list = []
    for w in words:
        if cur:
            gap = w[0] - cur[-1][1]
            long = len(cur) >= max_words and gap > 0.12
            if w[4] or gap > 0.45 or long or w[1] - cur[0][0] > max_dur or re.search(r"[.!?…]$", cur[-1][2]):
                lines.append(cur)
                cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    merged: list[list] = []
    for ln in lines:
        if merged and len(ln) == 1 and ln[0][0] - merged[-1][-1][1] < 0.8 and len(merged[-1]) < max_words:
            merged[-1].extend(ln)
        else:
            merged.append(ln)
    out = []
    for ln in merged:
        text = " ".join(x[2] for x in ln).strip()
        text = re.sub(r"\s+([,.!?…:;])", r"\1", text)
        text = re.sub(r"[,.;:]+$", "", text).strip()
        if not text:
            continue
        text = text[0].upper() + text[1:]
        probs = [float(x[3]) for x in ln]
        out.append({"text": text, "t0": round(ln[0][0], 3), "t1": round(ln[-1][1], 3), "ws": [[round(x[0], 3), round(x[1], 3)] for x in ln],
                    "words": [x[2] for x in ln], "probs": [round(p, 3) for p in probs], "conf": round(float(np.mean(probs)), 3)})
    return out


def transcribe(y: np.ndarray, sr: int, lang: str | None = None, progress=None) -> dict:
    mono = to16k(y, sr)
    segs = vad_segments(mono)
    if not segs:
        raise ValueError("У доріжці не чути голосу. Виберіть доріжку з вокалом.")
    model = _model()
    if progress:
        progress(0.03)
    if not lang or lang == "auto":
        lang = detect_lang(model, mono, segs)
    if progress:
        progress(0.08)
    total = sum(b - a for a, b in segs) or 1.0
    done = 0.0
    words: list[list] = []
    for a, b in segs:
        chunk = mono[int(a * 16000): int(b * 16000)]
        out, _ = model.transcribe(chunk, language=lang, beam_size=5, word_timestamps=True, vad_filter=False, condition_on_previous_text=False,
                                  temperature=[0.0, 0.2, 0.4], compression_ratio_threshold=2.4, log_prob_threshold=-1.0, no_speech_threshold=0.6)
        first = True
        for s in out:
            if _bad(s):
                continue
            for w in s.words or []:
                t = w.word.strip()
                if not t or not re.search(r"\w", t):
                    continue
                words.append([a + float(w.start), a + float(max(w.end, w.start + 0.05)), t, float(w.probability), first])
                first = False
        done += b - a
        if progress:
            progress(0.08 + 0.9 * done / total)
    words = _squash(sorted(words, key=lambda w: w[0]))
    return {"lang": lang, "lines": build_lines(words)}


SECTION_UA = {"intro": "Інтро", "вступ": "Інтро", "інтро": "Інтро", "verse": "Куплет", "куплет": "Куплет", "pre": "Пре-приспів", "передприспів": "Пре-приспів",
              "chorus": "Приспів", "приспів": "Приспів", "hook": "Приспів", "bridge": "Бридж", "бридж": "Бридж", "outro": "Аутро", "кінцівка": "Аутро",
              "аутро": "Аутро", "break": "Програш", "програш": "Програш", "inst": "Програш", "solo": "Програш", "drop": "Приспів"}


def _section_title(name: str) -> str:
    k = re.sub(r"[^a-zа-яіїєґ]", "", (name or "").lower())
    for key, ua in SECTION_UA.items():
        if k.startswith(key):
            return ua
    return (name or "").strip().capitalize() or "Куплет"


def _line_key(text: str) -> str:
    return " ".join(norm(w) for w in text.split() if norm(w))


def structure(lines: list[dict], sections: list[tuple[float, float, str]] | None = None) -> dict:
    if not lines:
        return {"text": "", "blocks": []}
    blocks: list[dict] = []
    for i, ln in enumerate(lines):
        mid = (ln["t0"] + ln["t1"]) / 2
        sec = None
        for k, (a, b, name) in enumerate(sections or []):
            if a <= mid < b:
                sec = (k, name)
                break
        gap = ln["t0"] - lines[i - 1]["t1"] if i else 0.0
        if not blocks or (sec is not None and blocks[-1]["sec"] != sec[0]) or (sec is None and gap > 2.5):
            blocks.append({"sec": sec[0] if sec else None, "name": sec[1] if sec else "", "lines": []})
        blocks[-1]["lines"].append(i)
    keys = [_line_key(ln["text"]) for ln in lines]
    owner = {i: bi for bi, b in enumerate(blocks) for i in b["lines"]}
    repeated = [any(j != i and owner[j] != owner[i] and len(keys[i]) > 3 and _sim(keys[i], keys[j]) >= 0.75 for j in range(len(keys))) for i in range(len(keys))]
    for b in blocks:
        b["repeat"] = sum(1 for i in b["lines"] if repeated[i]) / max(1, len(b["lines"]))
        title = _section_title(b["name"]) if b["name"] else ""
        if b["repeat"] >= 0.5 and len(b["lines"]) >= 2:
            title = "Приспів"
        elif title == "Приспів" and b["repeat"] < 0.25:
            title = "Куплет"
        b["title"] = title or "Куплет"
    num: dict[str, int] = {}
    seen_chorus = False
    for b in blocks:
        t = b["title"]
        if t == "Куплет":
            num[t] = num.get(t, 0) + 1
            b["title"] = f"Куплет {num[t]}"
        elif t == "Приспів":
            seen_chorus = True
    text = "\n\n".join(b["title"] + "\n" + "\n".join(lines[i]["text"] for i in b["lines"]) for b in blocks)
    for b in blocks:
        for i in b["lines"]:
            lines[i]["block"] = b["title"]
    return {"text": text, "blocks": [{"title": b["title"], "lines": b["lines"], "repeat": round(b["repeat"], 2)} for b in blocks], "chorus": seen_chorus}
