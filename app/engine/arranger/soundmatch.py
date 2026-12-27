from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from . import profiles as PR

NOTES = {"Kick": 36, "Snare": 38, "Closed Hat": 42, "Open Hat": 46}
WEIGHT = {36: 0.8, 38: 1.0, 42: 0.5, 46: 0.3}
SR = 44100
EDGES = np.geomspace(2, 512, 25).astype(int)
VOICE = {"guitar": PR.CLEAN, "piano": PR.PIANO, "woodwinds": PR.FLUTE, "strings": PR.VIOLIN, "brass": PR.gm(56, 0, "Trumpet"), "synth": PR.SYNC}
COMP = {"piano": PR.PIANO, "guitar": PR.CLEAN, "strings": PR.gm(49, 0, "Slow Strings")}


def shape(m: np.ndarray, sr: int = SR) -> np.ndarray | None:
    m = np.asarray(m, np.float32)
    if m.ndim > 1:
        m = m.mean(axis=0)
    if sr != SR and m.size:
        m = np.interp(np.arange(0, m.size, sr / SR), np.arange(m.size), m)
    pk = float(np.abs(m).max()) if m.size else 0.0
    if pk <= 1e-5:
        return None
    m = m / pk
    m = m[int(np.argmax(np.abs(m) > 0.05)):]
    rows, win = [], np.hanning(1024)
    for i in range(0, int(0.18 * SR), 882):
        x = m[i:i + 1024]
        s = np.abs(np.fft.rfft(np.pad(x, (0, 1024 - x.size)) * win)) ** 2
        rows.append([s[a:max(b, a + 1)].sum() for a, b in zip(EDGES, EDGES[1:])])
    v = np.maximum(np.log10(np.array(rows) + 1e-6), -4.0).ravel()
    v = v - v.mean()
    return v / (np.linalg.norm(v) + 1e-9)


@lru_cache(maxsize=1)
def library() -> dict:
    import soundfile as sf

    from .. import content as CT

    out = {}
    for inst in CT._pack("prokits")["instruments"]:
        row = {}
        for z in inst["zones"]:
            if z["lo"] in WEIGHT:
                y, sr = sf.read(str(CT.BUNDLED / "kits" / z["path"]), dtype="float32", always_2d=True)
                row[z["lo"]] = shape(y.T, sr)
        out[inst["id"]] = row
    return out


def nearest_kit(hits: dict) -> tuple[str, float] | None:
    want = {n: [v for v in vs if v is not None] for n, vs in hits.items()}
    want = {n: vs for n, vs in want.items() if vs}
    if not ({36, 38} & set(want)):
        return None
    best = None
    for kid, row in library().items():
        num = den = 0.0
        for n, vs in want.items():
            if row.get(n) is not None:
                num += WEIGHT[n] * max(float(v @ row[n]) for v in vs)
                den += WEIGHT[n]
        if den and (best is None or num / den > best[1]):
            best = (kid, num / den)
    return best


def from_project(pid: str) -> dict:
    from .. import samples
    from ..project import load_audio, load_project, workspace

    pdir = workspace() / pid
    p = load_project(pid)
    out: dict = {}
    hits: dict = {}
    for t in p["tracks"]:
        f = pdir / "cache" / f"{t['id']}_drums.json"
        if t.get("role") != "drums" or not f.exists():
            continue
        try:
            y, sr = load_audio(pdir / "stems" / f"{t['id']}.wav")
            for h in samples.drum_hits(y, sr, json.loads(f.read_text(encoding="utf-8")), 2):
                if h["class"] in NOTES:
                    hits.setdefault(NOTES[h["class"]], []).append(shape(h["audio"], sr))
        except Exception:
            continue
    got = nearest_kit(hits)
    if got:
        out["kit"], out["likeness"] = got[0], round(got[1], 3)
    kinds = {t.get("kind") for t in p["tracks"] if t.get("role") != "skip"}
    out["comp"] = next((k for k in ("piano", "guitar", "strings") if k in kinds), None)
    return out


def instruments(found: dict, genre: str, lead_kind: str | None) -> dict:
    prof = PR.get(genre)
    out = {}
    if found.get("kit") and prof["inst"]["drums"].get("engine") == "kit":
        out["drums"] = {**prof["inst"]["drums"], "pro": found["kit"]}
    if lead_kind in VOICE:
        out["lead"] = dict(VOICE[lead_kind])
    if found.get("comp") in COMP and prof["inst"]["chords"].get("engine") == "gm" and COMP[found["comp"]] != out.get("lead"):
        out["chords"] = dict(COMP[found["comp"]])
    return out
