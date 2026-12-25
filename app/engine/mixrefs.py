from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import project as P

SR = 32000
VERSION = 2
BANDS = [25.0 * 2 ** (k / 3) for k in range(28)]


def _hp(x: np.ndarray, f: float, sr: int) -> np.ndarray:
    from scipy.signal import lfilter

    a = np.exp(-2 * np.pi * f / sr)
    y = x
    for _ in range(2):
        lp = lfilter([1 - a], [1, -a], y)
        y = y - lp
    return y


def width(y: np.ndarray, sr: int) -> float:
    if y.shape[0] < 2:
        return -40.0
    m = _hp((y[0] + y[1]) / 2, 300, sr)
    s = _hp((y[0] - y[1]) / 2, 300, sr)
    return float(10 * np.log10((s ** 2).mean() + 1e-12) - 10 * np.log10((m ** 2).mean() + 1e-12))


def curve(y: np.ndarray, sr: int) -> list[float]:
    x = y.mean(axis=0)
    n = 8192
    hop = max(n, len(x) // 60)
    acc = np.zeros(n // 2 + 1)
    k = 0
    win = np.hanning(n)
    for s in range(0, max(1, len(x) - n), hop):
        seg = x[s:s + n]
        if len(seg) < n:
            break
        acc += np.abs(np.fft.rfft(seg * win)) ** 2
        k += 1
    if not k:
        return [0.0] * len(BANDS)
    acc /= k
    fr = np.fft.rfftfreq(n, 1 / sr)
    out = []
    for f in BANDS:
        lo, hi = f / 2 ** (1 / 6), f * 2 ** (1 / 6)
        sel = (fr >= lo) & (fr < hi)
        out.append(float(10 * np.log10(acc[sel].mean() * (hi - lo) + 1e-20)) if sel.any() else -120.0)
    ref = np.mean(out[6:26])
    return [round(v - ref, 2) for v in out]


def dynamics(y: np.ndarray, sr: int) -> dict:
    from .album import lufs

    lu = lufs(y, sr)
    pk = float(20 * np.log10(np.abs(y).max() + 1e-9))
    blk = int(3 * sr)
    st = []
    for s in range(0, y.shape[1] - blk, sr):
        e = float(np.mean(y[:, s:s + blk] ** 2))
        if e > 1e-7:
            st.append(10 * np.log10(e))
    lra = float(np.percentile(st, 90) - np.percentile(st, 30)) if len(st) > 10 else 0.0
    return {"lufs": round(lu, 2), "plr": round(pk - lu, 2), "lra": round(lra, 2)}


def _mix(d: Path) -> np.ndarray | None:
    acc = None
    for f in sorted((d / "stems").glob("*.wav")):
        y, _ = P.load_audio(f, sr=SR)
        y = np.atleast_2d(y)
        if y.shape[0] == 1:
            y = np.vstack([y, y])
        y = y[:2]
        if acc is None:
            acc = y.copy()
        else:
            n = max(acc.shape[1], y.shape[1])
            acc = np.pad(acc, ((0, 0), (0, n - acc.shape[1]))) + np.pad(y, ((0, 0), (0, n - y.shape[1])))
    return acc


def _arch(pid: str) -> str | None:
    try:
        from .arranger import profiles as PR, reference as REF

        g = REF.guess_genres(REF.analyse(pid), 1)
        return PR.get(g[0])["arch"] if g else None
    except Exception:
        return None


def song(pid: str) -> dict | None:
    d = P.workspace() / pid
    stems = sorted((d / "stems").glob("*.wav"))
    if not stems:
        return None
    stamp = max(f.stat().st_mtime for f in stems)
    cache = d / "cache" / "mixref.json"
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("v") == VERSION and c.get("stamp") == stamp:
            return c["m"]
    except Exception:
        pass
    y = _mix(d)
    if y is None or y.shape[1] < SR * 20:
        return None
    peak = float(np.abs(y).max()) or 1.0
    y = y / peak * 0.95
    m = {"pid": pid, "title": "", "arch": _arch(pid), "width": round(width(y, SR), 2), "curve": curve(y, SR), **dynamics(y, SR)}
    try:
        m["title"] = P.load_project(pid).get("title") or pid
    except Exception:
        m["title"] = pid
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"v": VERSION, "stamp": stamp, "m": m}, ensure_ascii=False), encoding="utf-8")
    return m


_BUSY = {"on": False}


def cached(pid: str) -> dict | None:
    d = P.workspace() / pid
    stems = sorted((d / "stems").glob("*.wav"))
    if not stems:
        return None
    try:
        c = json.loads((d / "cache" / "mixref.json").read_text(encoding="utf-8"))
        if c.get("v") == VERSION and c.get("stamp") == max(f.stat().st_mtime for f in stems):
            return c["m"]
    except Exception:
        return None
    return None


def candidates() -> list[str]:
    return [p["id"] for p in P.list_projects() if p.get("kind") == "audio" and p.get("mode") in ("mix", "stems")]


def ready(limit: int = 40) -> dict:
    import threading

    ids = candidates()[:limit]
    got = [m for m in (cached(i) for i in ids) if m]
    missing = len(ids) - len(got)
    if missing and not _BUSY["on"]:
        _BUSY["on"] = True

        def work():
            try:
                for i in ids:
                    if cached(i) is None:
                        try:
                            song(i)
                        except Exception as e:
                            print("mixref", i, e)
            finally:
                _BUSY["on"] = False

        threading.Thread(target=work, daemon=True).start()
    return {"songs": got, "pending": missing}


def songs(limit: int = 40) -> list[dict]:
    out = []
    for p in P.list_projects():
        if p.get("kind") != "audio" or p.get("mode") not in ("mix", "stems"):
            continue
        try:
            m = song(p["id"])
        except Exception:
            m = None
        if m:
            out.append(m)
        if len(out) >= limit:
            break
    return out


def targets(arch: str | None, refs: list[dict]) -> dict | None:
    same = [r for r in refs if arch and r.get("arch") == arch]
    use = same if len(same) >= 1 else refs
    if not use:
        return None
    med = lambda k: float(np.median([r[k] for r in use]))
    cv = np.median(np.array([r["curve"] for r in use]), axis=0)
    return {"n": len(use), "same": len(same), "arch": arch, "titles": [r["title"] for r in use][:6], "width": round(med("width"), 2), "plr": round(med("plr"), 2),
            "lra": round(med("lra"), 2), "lufs": round(med("lufs"), 2), "curve": [round(float(v), 2) for v in cv]}
