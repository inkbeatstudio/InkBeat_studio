from __future__ import annotations

import re

import numpy as np

from . import theory as T

TAG = re.compile(r"^\s*\[([^\]]+)\]\s*$")
SUNG = {"verse": "verse", "prechorus": "pre-chorus", "chorus": "chorus", "postchorus": "chorus", "drop": "chorus", "hook": "chorus", "bridge": "bridge", "build": "pre-chorus"}
QUIET = {"intro": "intro", "outro": "outro", "breakdown": "inst", "inst": "inst"}
WORDS = {"куплет": "verse", "приспів": "chorus", "передприспів": "pre-chorus", "предприспів": "pre-chorus", "пре-приспів": "pre-chorus", "бридж": "bridge", "брідж": "bridge", "вступ": "intro", "інтро": "intro", "кінцівка": "outro",
         "програш": "inst", "хук": "chorus"}


def clean(text: str) -> str:
    out = []
    for line in str(text or "").replace("\r", "").split("\n"):
        m = re.match(r"^\s*[\[(]?\s*([А-Яа-яІіЇїЄєҐґ\-]+)\s*\d*\s*[\])]?\s*:?\s*$", line)
        key = m and WORDS.get(m.group(1).lower())
        out.append(f"[{key}]" if key else line.strip())
    return "\n".join(out).strip()


def tagged(text: str) -> bool:
    return any(TAG.match(x) for x in text.split("\n"))


def stanzas(text: str) -> list[list[str]]:
    out, cur = [], []
    for line in text.split("\n") + [""]:
        if line.strip():
            cur.append(line.strip())
        elif cur:
            out.append(cur)
            cur = []
    if len(out) == 1 and len(out[0]) > 6:
        one = out[0]
        out = [one[i:i + 4] for i in range(0, len(one), 4)]
        if len(out) > 1 and len(out[-1]) == 1:
            out[-2] += out.pop()
    return out


def _norm(st: list[str]) -> str:
    return re.sub(r"\W+", " ", " ".join(st).lower()).strip()


def _split(st: list[list[str]]) -> tuple[list, list]:
    seen: dict = {}
    for s in st:
        seen[_norm(s)] = seen.get(_norm(s), 0) + 1
    rep = next((k for s in st for k in [_norm(s)] if seen[k] > 1), None)
    if rep is not None:
        return [s for s in st if _norm(s) != rep], next(s for s in st if _norm(s) == rep)
    if len(st) == 1:
        return st, st[0]
    return [s for i, s in enumerate(st) if i != 1], st[1]


def lay(text: str, sections: list[dict]) -> str:
    text = clean(text)
    if tagged(text) or not text:
        return text
    st = stanzas(text)
    verses, chorus = _split(st)
    kinds = [str(s.get("kind") or "") for s in sections] or ["verse", "chorus", "verse", "chorus"]
    if not any(SUNG.get(k) for k in kinds):
        kinds = ["verse", "chorus", "verse", "chorus"]
    if not any(SUNG.get(k) == "chorus" for k in kinds):
        verses, chorus = st, None
    left = list(verses)
    slots = sum(1 for k in kinds if SUNG.get(k) in ("verse", "bridge", "pre-chorus"))
    out = []
    for k in kinds:
        tag = SUNG.get(k)
        if tag is None:
            out.append(f"[{QUIET.get(k, 'inst')}]")
            continue
        if tag == "chorus":
            out.append("[chorus]\n" + "\n".join(chorus or []))
            continue
        if tag == "pre-chorus" and len(left) < slots:
            out.append("[build-up]")
            slots -= 1
            continue
        take = left.pop(0) if left else None
        while take and left and len(left) >= slots > 0:
            take = take + left.pop(0)
        slots -= 1
        out.append(f"[{tag}]\n" + "\n".join(take) if take else "[inst]")
    if left:
        extra = "\n".join(x for s in left for x in s)
        at = max((i for i, x in enumerate(out) if x.startswith("[verse]")), default=len(out) - 1)
        out[at] += "\n" + extra
    return "\n\n".join(out)


def _frames(m: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    import librosa

    x = librosa.resample(np.asarray(m, np.float32), orig_sr=sr, target_sr=16000) if sr != 16000 else np.asarray(m, np.float32)
    hop = 320
    if x.size < 4096:
        return np.zeros(0), np.zeros(0), np.zeros(0)
    f0 = librosa.yin(x, fmin=75, fmax=700, sr=16000, frame_length=1024, hop_length=hop)
    rms = librosa.feature.rms(y=x, frame_length=1024, hop_length=hop)[0]
    n = min(f0.size, rms.size)
    return np.arange(n) * hop / 16000.0, f0[:n], 20 * np.log10(rms[:n] + 1e-7)


def rate(voc: np.ndarray, sr: int, chords: list[dict], scale: list[int], sung: list[tuple[float, float]]) -> dict:
    m = np.atleast_2d(voc).mean(axis=0)
    t, f0, db = _frames(m, sr)
    if not t.size or db.max() < -60:
        return {"total": 0.0, "fit": 0.0, "cover": 0.0, "clean": 0.0}
    loud = db > np.percentile(db, 97) - 24
    midi = 69 + 12 * np.log2(np.maximum(f0, 1.0) / 440.0)
    calm = np.zeros(t.size, bool)
    calm[1:-1] = (np.abs(np.diff(midi))[:-1] < 0.6) & (np.abs(np.diff(midi))[1:] < 0.6)
    use = loud & calm
    good = weight = 0.0
    for i in np.where(use)[0][::3]:
        pc = midi[i] % 12
        c = next((c for c in chords if c["start"] <= t[i] < c["end"]), None)
        near = lambda pcs: min(abs((pc - x + 6) % 12 - 6) for x in pcs)
        a = near(scale)
        s = max(0.0, 1.0 - a / 0.6) * 0.6
        if c is not None:
            s += max(0.0, 1.0 - near(T.chord_pcs(c["root"], c.get("quality") or "")) / 0.8) * 0.4
        else:
            s /= 0.6
        good += s
        weight += 1
    fit = good / weight if weight else 0.0
    inside = np.zeros(t.size, bool)
    for a, b in sung:
        inside |= (t >= a) & (t < b)
    if inside.any():
        cover = min(1.0, float(loud[inside].mean()) / 0.45)
        spill = float(loud[~inside].mean()) if (~inside).any() else 0.0
    else:
        cover, spill = min(1.0, float(loud.mean()) / 0.4), 0.0
    clean_ = 1.0 - min(1.0, spill * 1.5)
    return {"total": round(0.55 * fit + 0.35 * cover + 0.1 * clean_, 4), "fit": round(fit, 3), "cover": round(cover, 3), "clean": round(clean_, 3)}
