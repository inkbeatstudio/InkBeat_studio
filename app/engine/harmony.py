from __future__ import annotations

import numpy as np
import librosa

NOTE_NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
NOTE_NAMES_UA = NOTE_NAMES

KK_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

CHORD_TYPES = {
    "": [0, 4, 7],
    "m": [0, 3, 7],
    "7": [0, 4, 7, 10],
    "maj7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10],
    "sus4": [0, 5, 7],
    "sus2": [0, 2, 7],
    "dim": [0, 3, 6],
}
TYPE_PRIOR = {"": 1.0, "m": 1.0, "7": 0.86, "maj7": 0.85, "m7": 0.86, "sus4": 0.84, "sus2": 0.82, "dim": 0.8}


def chroma_of(y: np.ndarray, sr: int, hop: int = 512) -> np.ndarray:
    y = librosa.effects.harmonic(y, margin=2.0) if len(y) > sr else y
    return librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop, bins_per_octave=36)


TEMPERLEY_MAJOR = np.array([5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0])
TEMPERLEY_MINOR = np.array([5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0])
AS_MAJOR = np.array([0.238, 0.006, 0.111, 0.006, 0.137, 0.094, 0.016, 0.214, 0.009, 0.080, 0.008, 0.081])
AS_MINOR = np.array([0.220, 0.006, 0.104, 0.123, 0.019, 0.103, 0.012, 0.214, 0.062, 0.022, 0.061, 0.052])
PROFILES = [(KK_MAJOR, KK_MINOR, 1.0), (TEMPERLEY_MAJOR, TEMPERLEY_MINOR, 1.0), (AS_MAJOR, AS_MINOR, 1.2)]


def _z(v):
    v = np.asarray(v, dtype=float)
    return (v - v.mean()) / (v.std() + 1e-9)


def _edge_tonic(chroma: np.ndarray, bass: np.ndarray | None, tonic: int, mode: str) -> float:
    tri = [tonic, (tonic + (3 if mode == "minor" else 4)) % 12, (tonic + 7) % 12]
    n = chroma.shape[1]
    k = max(4, n // 12)
    sel = np.r_[0:min(n, k), max(0, n - k):n]
    c = chroma[:, sel]
    c = c / (c.sum(axis=0, keepdims=True) + 1e-9)
    v = float(c[tri].sum(axis=0).mean() + 0.5 * c[tonic].mean())
    if bass is not None and np.asarray(bass).size:
        b = np.asarray(bass)
        m = b.shape[1]
        kb = max(4, m // 12)
        bs = b[:, np.r_[0:min(m, kb), max(0, m - kb):m]]
        bs = bs / (bs.sum(axis=0, keepdims=True) + 1e-9)
        v += 1.5 * float(bs[tonic].mean())
    return v


def detect_key(chroma: np.ndarray, bass_chroma: np.ndarray | None = None) -> dict:
    prof = np.asarray(chroma).sum(axis=1)
    if prof.sum() <= 0:
        return {"tonic": 0, "mode": "major", "name": "C major", "confidence": 0.0}
    frames = np.asarray(chroma)
    peak = frames / (frames.max(axis=0, keepdims=True) + 1e-9)
    prof = 0.6 * prof / (prof.sum() + 1e-9) + 0.4 * peak.mean(axis=1) / (peak.mean(axis=1).sum() + 1e-9)
    if bass_chroma is not None and np.asarray(bass_chroma).size and np.asarray(bass_chroma).sum() > 0:
        bp = np.asarray(bass_chroma).sum(axis=1)
        prof = prof + 0.35 * bp / (bp.sum() + 1e-9)
    zp = _z(prof)
    score = {}
    for maj, mnr, w in PROFILES:
        for mode, kp in (("major", maj), ("minor", mnr)):
            zk = _z(kp)
            for t in range(12):
                score[(t, mode)] = score.get((t, mode), 0.0) + w * float(np.corrcoef(zp, np.roll(zk, t))[0, 1])
    tw = sum(w for *_, w in PROFILES)
    results = sorted(((v / tw, t, m) for (t, m), v in score.items()), reverse=True)
    r1, t1, m1 = results[0]
    t2, m2 = ((t1 + 9) % 12, "minor") if m1 == "major" else ((t1 + 3) % 12, "major")
    j = next(i for i, x in enumerate(results) if x[1] == t2 and x[2] == m2)
    if j <= 4 and r1 - results[j][0] < 0.3:
        if _edge_tonic(frames, bass_chroma, t2, m2) > _edge_tonic(frames, bass_chroma, t1, m1) * 1.3:
            results.insert(0, results.pop(j))
    r, t, mode = results[0]
    second = results[1][0]
    return {"tonic": t, "mode": mode, "name": f"{NOTE_NAMES[t]} {mode}",
            "confidence": float(np.clip((r - second) * 5 + r * 0.5, 0, 1)),
            "alternatives": [f"{NOTE_NAMES[x[1]]} {x[2]}" for x in results[1:ALT_N]]}


def beat_sync(feat: np.ndarray, beat_frames: np.ndarray, aggregate=np.mean) -> np.ndarray:
    n = feat.shape[1]
    bf = np.clip(np.asarray(beat_frames, dtype=int), 0, n - 1)
    idx = np.unique(np.concatenate([bf, [n]]))
    out = librosa.util.sync(feat, idx, aggregate=aggregate, pad=False)
    if out.shape[1] < len(beat_frames):
        out = np.pad(out, ((0, 0), (0, len(beat_frames) - out.shape[1])), mode="edge")
    return out[:, : len(beat_frames)]


ALT_N = 4
MAJ_DEG = {0: "", 2: "m", 4: "m", 5: "", 7: "", 9: "m", 11: "dim"}
MIN_DEG = {0: "m", 2: "dim", 3: "", 5: "m", 7: "m", 8: "", 10: ""}
MINOR_KINDS = ("m", "m7", "m9", "m6")
MAJOR_KINDS = ("", "maj7", "7", "6", "sus2", "sus4", "add9", "maj9")


def key_fit(tonic: int, mode: str, segs: list[dict]) -> float:
    real = [x for x in segs if x["label"] != "N" and x.get("root") is not None]
    if not real:
        return 0.0
    deg = MAJ_DEG if mode == "major" else MIN_DEG
    tk = MAJOR_KINDS if mode == "major" else MINOR_KINDS
    total = sum(x["end_beat"] - x["start_beat"] for x in real) + 1e-9
    dia = home = 0.0
    for x in real:
        d = x["end_beat"] - x["start_beat"]
        iv = (int(x["root"]) - tonic) % 12
        k = x.get("kind") or ""
        if iv in deg:
            want = deg[iv]
            dia += d * (1.0 if (want == "m") == (k in MINOR_KINDS) or (iv == 7 and mode == "minor" and k in ("", "7")) else 0.4)
        if iv == 0 and k in tk:
            home += d
    sc = 0.5 * dia / total + home / total
    if real[0]["root"] == tonic and (real[0].get("kind") or "") in tk:
        sc += 0.08
    if real[-1]["root"] == tonic and (real[-1].get("kind") or "") in tk:
        sc += 0.06
    return sc


def vote_key(key: dict, segs: list[dict], margin: float = 0.06) -> dict:
    names = [key["name"]] + list(key.get("alternatives") or [])
    cands = []
    for n in names:
        parts = n.split()
        if len(parts) == 2 and parts[0] in NOTE_NAMES and parts[1] in ("major", "minor"):
            c = (NOTE_NAMES.index(parts[0]), parts[1])
            if c not in cands:
                cands.append(c)
    if len(cands) < 2:
        return key
    base = key_fit(cands[0][0], cands[0][1], segs)
    best = max(cands[1:], key=lambda c: key_fit(c[0], c[1], segs))
    if key_fit(best[0], best[1], segs) <= base + margin:
        return key
    t, m = best
    new = dict(key)
    new.update(tonic=t, mode=m, name=f"{NOTE_NAMES[t]} {m}", alternatives=[x for x in names if x != f"{NOTE_NAMES[t]} {m}"][:3])
    return new


def refine_key_with_chords(key: dict, segs: list[dict]) -> dict:
    if not segs:
        return key
    t = key["tonic"]
    if key["mode"] == "major":
        alt_t, alt_mode, maj_t, min_t = (t + 9) % 12, "minor", t, (t + 9) % 12
    else:
        alt_t, alt_mode, maj_t, min_t = (t + 3) % 12, "major", (t + 3) % 12, t
    dur = {"maj": 0.0, "min": 0.0}
    real = [s for s in segs if s["label"] != "N"]
    for s in real:
        d = s["end_beat"] - s["start_beat"]
        if s["root"] == maj_t and s["kind"] in ("", "maj7", "sus2", "sus4"):
            dur["maj"] += d
        if s["root"] == min_t and s["kind"] in ("m", "m7"):
            dur["min"] += d
    total = sum(s["end_beat"] - s["start_beat"] for s in real) + 1e-9
    score_min = dur["min"] / total - dur["maj"] / total
    for s, w in ((real[0], 0.06), (real[-1], 0.04)) if real else ():
        if s["root"] == min_t and s["kind"] in ("m", "m7"):
            score_min += w
        if s["root"] == maj_t and s["kind"] in ("", "maj7"):
            score_min -= w
    want_minor = score_min > 0
    if want_minor == (key["mode"] == "minor"):
        return key
    new = dict(key)
    new.update(tonic=alt_t, mode=alt_mode, name=f"{NOTE_NAMES[alt_t]} {alt_mode}",
               alternatives=[key["name"]] + [a for a in key.get("alternatives", []) if a != new["name"]
                                             and a != f"{NOTE_NAMES[alt_t]} {alt_mode}"][:1])
    return new


def _templates():
    labels, mats, roots, kinds = [], [], [], []
    for root in range(12):
        for kind, ivs in CHORD_TYPES.items():
            v = np.zeros(12)
            for k, i in enumerate(ivs):
                v[(root + i) % 12] = 1.0 if k < 3 else 0.6
            v[root] += 0.3
            mats.append(v / np.linalg.norm(v))
            labels.append(NOTE_NAMES[root] + kind)
            roots.append(root)
            kinds.append(kind)
    return labels, np.array(mats), roots, kinds


def detect_chords(harm_chroma: np.ndarray, bass_chroma: np.ndarray | None, beat_frames: np.ndarray,
                  key: dict | None = None, self_bias: float = 0.35) -> list[dict]:
    labels, T, roots, kinds = _templates()
    n_beats = len(beat_frames)
    if n_beats < 2:
        return []
    sync = beat_sync(harm_chroma, beat_frames)
    energy = sync.sum(axis=0)
    sync_n = sync / (np.linalg.norm(sync, axis=0, keepdims=True) + 1e-9)
    emis = T @ sync_n
    prior = np.array([TYPE_PRIOR[k] for k in kinds])[:, None]
    emis = emis * prior
    if bass_chroma is not None:
        bsync = beat_sync(bass_chroma, beat_frames)
        bsync = bsync / (bsync.max(axis=0, keepdims=True) + 1e-9)
        root_support = bsync[np.array(roots)]
        emis = emis + 0.25 * root_support
    if key is not None:
        pcs = {(key["tonic"] + i) % 12 for i in ([0, 2, 4, 5, 7, 9, 11] if key["mode"] == "major"
                                                 else [0, 2, 3, 5, 7, 8, 10])}
        diatonic = np.array([all(((r + i) % 12) in pcs for i in CHORD_TYPES[k][:3])
                             for r, k in zip(roots, kinds)], dtype=float)
        emis = emis + 0.06 * diatonic[:, None]
    L = len(labels)
    logp = np.log(np.clip(emis, 1e-4, None)) * 6.0
    trans = np.full((L, L), -self_bias * 6.0)
    np.fill_diagonal(trans, 0.0)
    dp = logp[:, 0].copy()
    back = np.zeros((L, n_beats), dtype=int)
    for t in range(1, n_beats):
        cand = dp[:, None] + trans
        back[:, t] = np.argmax(cand, axis=0)
        dp = cand[back[:, t], np.arange(L)] + logp[:, t]
    path = np.zeros(n_beats, dtype=int)
    path[-1] = int(np.argmax(dp))
    for t in range(n_beats - 1, 0, -1):
        path[t - 1] = back[path[t], t]
    silent = energy < (np.percentile(energy, 90) * 0.04 + 1e-9)
    segs = []
    for b in range(n_beats):
        lab = "N" if silent[b] else labels[path[b]]
        if segs and segs[-1]["label"] == lab:
            segs[-1]["end_beat"] = b + 1
        else:
            r = roots[path[b]]
            segs.append({"start_beat": b, "end_beat": b + 1, "label": lab,
                         "root": None if lab == "N" else r,
                         "kind": None if lab == "N" else kinds[path[b]]})
    return segs


def chord_voicing(root: int, kind: str, center: int = 60) -> list[int]:
    ivs = CHORD_TYPES.get(kind, [0, 4, 7])
    base = center - 6 + ((root - (center - 6)) % 12)
    notes = sorted(base + i for i in ivs)
    while notes[-1] > center + 12:
        notes = notes[:-1] + [notes[-1] - 12]
        notes.sort()
    return notes
