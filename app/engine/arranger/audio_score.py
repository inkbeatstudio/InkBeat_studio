from __future__ import annotations

import json
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import contracts as K

PRESETS_FILE = Path(__file__).with_name("ui_presets.json")
PLAIN_KITS = {"808", "acoustic"}
SR = 22050
WEIGHTS = {"clarity": 0.3, "low_end": 0.2, "tilt": 0.15, "contrast": 0.25, "headroom": 0.1}
TILT_TARGET = -4.5


@lru_cache(maxsize=1)
def presets() -> dict:
    return json.loads(PRESETS_FILE.read_text(encoding="utf-8"))


def _fx(lst: list, ids: dict) -> list:
    table = presets()["fx"]
    out = []
    for it in lst or []:
        typ, preset = it[0], it[1]
        if typ not in table:
            continue
        params = json.loads(json.dumps(table[typ].get(preset) or table[typ].get("") or {}))
        if len(it) > 2 and str(it[2]).startswith("@"):
            src = ids.get(str(it[2])[1:])
            if not src:
                continue
            params["source"] = src
        out.append({"type": typ, "on": True, "params": params})
    return out


def _drum_voices(kit: str, notes: list) -> tuple[list, dict]:
    table = presets()["kits"].get(kit)
    if not table:
        return notes, {}
    voices, index, out = [], {}, []
    for n in notes:
        v = min((70, 100, 127), key=lambda x: abs(x - n[3]))
        key = f"{n[2]}:{v}"
        if key not in table["voices"]:
            out.append(n)
            continue
        if key not in index:
            index[key] = len(voices)
            voices.append(table["voices"][key])
        out.append([n[0], n[1], n[2], n[3], {"voice": index[key]}])
    return out, ({"voices": voices, "curves": table["curves"], "waves": table["waves"]} if voices else {})


def plan_from_spec(spec: dict, work_dir: Path, sr: int = SR) -> tuple[dict, list]:
    from . import adapter as AD

    ppq = K.beat_ticks(spec)
    period = 60.0 / K.app_bpm(spec)
    ids = {t["role"]: t["id"] for t in spec["tracks"]}
    reasons: list = []
    tracks = []
    for t in spec["tracks"]:
        inst, _ = AD.resolve_instrument(work_dir, t["instrument_ref"], t["role"], reasons, spec.get("sound") or "best")
        notes = [[n["start_tick"] / ppq, n["duration_tick"] / ppq, n["pitch"], n["velocity"]] for n in t["notes"]]
        extra = {}
        if inst.get("type") == "synth":
            syn = presets()["synth"]
            inst = {"type": "synth", "preset": inst.get("preset"), "params": syn.get(inst.get("preset")) or syn.get("Плак")}
        elif inst.get("type") == "drums":
            kit = str(inst.get("kit") or "808")
            if kit.startswith("pk:"):
                ref = t["instrument_ref"].get("kit")
                kit = ref if ref in presets()["kits"] or ref in PLAIN_KITS else "808"
                inst = {"type": "drums", "kit": kit, "pads": {}}
            if kit not in PLAIN_KITS:
                notes, extra = _drum_voices(kit, notes)
        tracks.append({"id": t["id"], "name": t["name"], "inst": inst, "vol": t["mix"]["vol"], "pan": t["mix"]["pan"], "mute": False, "solo": False, "mode": "midi",
                       "sends": {k: v for k, v in t["sends"].items() if v > -59}, "auto": t.get("automation") or {}, "fx": _fx(t["fx"], ids), "notes": notes, **extra})
    buses = [{"id": b["id"], "vol": b.get("vol", 0), "pan": b.get("pan", 0), "mute": bool(b.get("mute")), "fx": _fx(b["fx"], ids)} for b in spec.get("buses") or []]
    plan = {"format": "inkbeat-render-plan", "version": 1, "sr": sr, "period": period, "bpm": K.app_bpm(spec), "bpb": spec["meter"]["numerator"], "from": 0,
            "end": spec["total_ticks"] / ppq, "tail": 1.0, "tonic": spec["key"]["tonic"], "mode": spec["key"]["mode"], "project_dir": str(work_dir),
            "tracks": tracks, "buses": buses, "master": {"vol": 0, "fx": _fx(spec.get("master_fx") or [], ids)}}
    return plan, reasons


def _bands(sr: int) -> np.ndarray:
    return np.geomspace(40.0, min(10000.0, sr / 2 - 100), 25)


def _band_energy(x: np.ndarray, sr: int, n: int = 4096, hop: int = 2048) -> np.ndarray:
    mono = x.mean(axis=0) if x.ndim == 2 else x
    if mono.size < n:
        mono = np.pad(mono, (0, n - mono.size))
    frames = 1 + (mono.size - n) // hop
    idx = np.arange(n)[None, :] + hop * np.arange(frames)[:, None]
    spec = np.abs(np.fft.rfft(mono[idx] * np.hanning(n)[None, :], axis=1)) ** 2
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    edges = _bands(sr)
    out = np.zeros((frames, len(edges) - 1))
    for i in range(len(edges) - 1):
        m = (freqs >= edges[i]) & (freqs < edges[i + 1])
        if m.any():
            out[:, i] = spec[:, m].sum(axis=1)
    return out


def metrics(mix: np.ndarray, stems: dict, roles: dict, spec: dict, sr: int) -> dict:
    db = lambda e: 10 * np.log10(e + 1e-12)
    total = _band_energy(mix, sr)
    per = {sid: _band_energy(x, sr) for sid, x in stems.items()}
    frames = min([total.shape[0]] + [e.shape[0] for e in per.values()])
    total = total[:frames]
    E = np.stack([e[:frames] for e in per.values()]) if per else np.zeros((1, frames, total.shape[1]))
    loud = db(total) > db(total.max()) - 45
    srt = np.sort(E, axis=0)
    first, second = srt[-1], srt[-2] if E.shape[0] > 1 else np.zeros_like(srt[-1])
    strong = loud & (db(second) > db(total) - 6) & (db(first) - db(second) < 6)
    clarity = 1.0 - float(strong.sum()) / max(1, int(loud.sum()))
    ids = list(per.keys())
    drum = [i for i, s in enumerate(ids) if roles.get(s) in ("drums", "perc")]
    bass = [i for i, s in enumerate(ids) if roles.get(s) == "bass"]
    edges = _bands(sr)
    low = (edges[:-1] >= 40) & (edges[1:] <= 160)
    if drum and bass and low.any():
        d = db(E[drum].sum(axis=0)[:, low])
        b = db(E[bass].sum(axis=0)[:, low])
        both = (d > db(total[:, low]) - 10) & (b > db(total[:, low]) - 10)
        low_end = 1.0 - float(both.mean())
    else:
        low_end = 1.0
    avg = total.mean(axis=0)
    centers = np.sqrt(edges[:-1] * edges[1:])
    sel = (centers >= 100) & (centers <= 8000) & (avg > 0)
    slope = float(np.polyfit(np.log2(centers[sel]), db(avg[sel]), 1)[0]) if sel.sum() > 3 else TILT_TARGET
    tilt = max(0.0, 1.0 - abs(slope - TILT_TARGET) / 4.0)
    hop_s = 2048 / sr
    rms_t = db(total.sum(axis=1))
    sec_db, sec_en = [], []
    period = 60.0 / K.app_bpm(spec)
    bar_beats = K.bar_ticks(spec) / K.beat_ticks(spec)
    for s in spec["sections"]:
        a = int(s["start_bar"] * bar_beats * period / hop_s)
        b = int((s["start_bar"] + s["bars"]) * bar_beats * period / hop_s)
        if b - a >= 2 and b <= rms_t.size:
            sec_db.append(float(np.mean(rms_t[a:b])))
            sec_en.append(float(s["energy"]))
    if len(sec_db) >= 3 and np.std(sec_en) > 1e-6 and np.std(sec_db) > 1e-6:
        contrast = (float(np.corrcoef(sec_db, sec_en)[0, 1]) + 1) / 2
    else:
        contrast = 0.5
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    headroom = 1.0 if peak <= 0.99 else max(0.0, 1.0 - (20 * np.log10(peak) + 0.1) / 3)
    parts = {"clarity": clarity, "low_end": low_end, "tilt": tilt, "contrast": contrast, "headroom": headroom}
    score = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"score": round(score, 4), **{k: round(v, 4) for k, v in parts.items()}, "tilt_db_oct": round(slope, 2), "peak": round(peak, 3)}


def score_spec(spec: dict, work_dir: Path | None = None) -> dict | None:
    from .. import native_render as NR
    import soundfile as sf

    if not NR.binary():
        return None
    with tempfile.TemporaryDirectory(prefix="inkbeat_ascore_") as tmp:
        tmp = Path(tmp)
        wd = work_dir or tmp
        plan, _ = plan_from_spec(spec, wd)
        rep = NR.render(plan, wd, tmp / "mix.wav", sr=SR, stems_dir=tmp / "stems", timeout=300.0)
        if not rep.get("ok", True) and rep.get("error"):
            return None
        mix, sr = sf.read(str(tmp / "mix.wav"), dtype="float32", always_2d=True)
        roles = {t["id"]: t["role"] for t in spec["tracks"]}
        stems = {}
        for st in rep.get("stems") or []:
            if st.get("kind") == "track":
                x, _ = sf.read(st["file"], dtype="float32", always_2d=True)
                stems[str(st["id"])] = x.T
        out = metrics(mix.T, stems, roles, spec, sr)
        out["render_seconds"] = rep.get("seconds")
        out["warnings"] = len(rep.get("warnings") or [])
        return out


BAL_REF = -15.0
BAL_PEAK = -2.0


def _loud(x: np.ndarray, sr: int) -> float | None:
    x = np.atleast_2d(x)
    m = x.mean(axis=0) if x.shape[0] > 1 else x[0]
    blk = int(0.4 * sr)
    n = m.size // blk
    if n < 1:
        return None
    e = (m[: n * blk].reshape(n, blk) ** 2).mean(axis=1)
    e = e[e > 1e-9]
    if not e.size:
        return None
    top = np.sort(e)[e.size // 2:]
    return float(10 * np.log10(top.mean()))


def balance(spec: dict, work_dir: Path | None = None) -> dict | None:
    from .. import native_render as NR
    from .mixplan import TARGET_DB
    import soundfile as sf

    if not NR.binary() or not spec.get("tracks"):
        return None
    with tempfile.TemporaryDirectory(prefix="inkbeat_bal_") as tmp:
        tmp = Path(tmp)
        wd = work_dir or tmp
        plan, _ = plan_from_spec(spec, wd)
        plan["master"] = {"vol": 0, "fx": []}
        rep = NR.render(plan, wd, tmp / "a.wav", sr=SR, stems_dir=tmp / "s1", timeout=300.0)
        if rep.get("error"):
            return None
        idx = {str(st["id"]): st["file"] for st in rep.get("stems") or [] if st.get("kind") == "track"}
        changes = {}
        for t in spec["tracks"]:
            f = idx.get(str(t["id"]))
            if not f:
                continue
            x, sr = sf.read(f, dtype="float32", always_2d=True)
            lv = _loud(x.T, sr)
            if lv is None:
                continue
            want = BAL_REF + TARGET_DB.get(t["role"], -8.0)
            nv = round(max(-30.0, min(6.0, t["mix"]["vol"] + want - lv)) * 2) / 2
            changes[t["id"]] = {"from": t["mix"]["vol"], "to": nv, "loud": round(lv, 1)}
            t["mix"]["vol"] = nv
        plan2, _ = plan_from_spec(spec, wd)
        plan2["master"] = {"vol": 0, "fx": []}
        rep2 = NR.render(plan2, wd, tmp / "b.wav", sr=SR, timeout=300.0)
        if rep2.get("error"):
            return {"tracks": changes}
        mix, _ = sf.read(str(tmp / "b.wav"), dtype="float32", always_2d=True)
        peak = float(np.max(np.abs(mix))) if mix.size else 0.0
        pk_db = 20 * np.log10(peak + 1e-9)
        mv = round(min(6.0, max(-24.0, BAL_PEAK - pk_db)) * 2) / 2
        for t in spec["tracks"]:
            t["mix"]["vol"] = round(max(-40.0, min(10.0, t["mix"]["vol"] + mv)) * 2) / 2
            if t["id"] in changes:
                changes[t["id"]]["to"] = t["mix"]["vol"]
        spec["master_vol"] = 0.0
        out = {"tracks": changes, "mix_peak_db": round(pk_db, 2), "trim_db": mv, "mix_loud": round((_loud(mix.T, SR) or -99) + mv, 1)}
        spec["balance"] = out
        return out
