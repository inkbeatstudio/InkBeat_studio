from __future__ import annotations

import json
import tempfile
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import contracts as K
from . import soundprint as SP
from . import stage as SG

PRESETS_FILE = Path(__file__).with_name("ui_presets.json")
PLAIN_KITS = {"808", "acoustic"}
SR = 22050
QUICK_SR = 12000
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
        if len(it) > 2 and isinstance(it[2], dict):
            params.update(it[2])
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
        inst, _ = AD.resolve_instrument(work_dir, t["instrument_ref"], t["role"], reasons, spec.get("sound") or "best", recorded_kit=False)
        notes = [[n["start_tick"] / ppq, n["duration_tick"] / ppq, n["pitch"], n["velocity"]] for n in t["notes"]]
        extra = {}
        if t.get("cc"):
            from . import perform as PF

            notes = [n + [m] if (m := PF.mods(t["cc"], n, period)) else n for n in notes]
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
                       "sends": {k: v for k, v in t["sends"].items() if v > -59}, "auto": t.get("automation") or {}, "fx": _fx(t["fx"], {**ids, **{x["role"]: x["id"] for x in spec["tracks"] if t.get("turn") is not None and x.get("turn") == t["turn"]}}), "notes": notes, **extra})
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


def metrics(mix: np.ndarray, stems: dict, roles: dict, spec: dict, sr: int, start: float = 0.0) -> dict:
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
        a = int(max(0.0, s["start_bar"] * bar_beats - start) * period / hop_s)
        b = int(((s["start_bar"] + s["bars"]) * bar_beats - start) * period / hop_s)
        if start:
            b = min(b, rms_t.size)
        if b - a >= 2 and b <= rms_t.size:
            sec_db.append(float(np.mean(rms_t[a:b])))
            sec_en.append(float(s["energy"]))
    if len(sec_db) >= (2 if start else 3) and np.std(sec_en) > 1e-6 and np.std(sec_db) > 1e-6:
        contrast = (float(np.corrcoef(sec_db, sec_en)[0, 1]) + 1) / 2
    else:
        contrast = 0.5
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    headroom = 1.0 if peak <= 0.99 else max(0.0, 1.0 - (20 * np.log10(peak) + 0.1) / 3)
    parts = {"clarity": clarity, "low_end": low_end, "tilt": tilt, "contrast": contrast, "headroom": headroom}
    score = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {"score": round(score, 4), **{k: round(v, 4) for k, v in parts.items()}, "tilt_db_oct": round(slope, 2), "peak": round(peak, 3)}


EXCERPT_BARS = 8


def excerpt(spec: dict) -> tuple[float, float] | None:
    ppq, bar = K.beat_ticks(spec), K.bar_ticks(spec)
    secs = sorted(spec.get("sections") or [], key=lambda s: s["start_tick"])
    peaks = [i for i, s in enumerate(secs) if s["kind"] in ("chorus", "drop") and i > 0]
    if not peaks:
        return None
    i = max(peaks, key=lambda k: (min(EXCERPT_BARS, (secs[k]["end_tick"] - secs[k]["start_tick"]) // bar), secs[k]["energy"], -k))
    a = max(secs[i - 1]["start_tick"], secs[i]["start_tick"] - EXCERPT_BARS * bar)
    b = min(secs[i]["end_tick"], secs[i]["start_tick"] + EXCERPT_BARS * bar)
    return (a / ppq, b / ppq) if b - a < 0.8 * spec["total_ticks"] else None


def _cut(plan: dict, span: tuple[float, float] | None) -> None:
    if not span:
        return
    a, b = span
    plan["from"], plan["end"] = a, b
    for t in plan["tracks"]:
        t["notes"] = [n for n in t["notes"] if a <= n[0] < b]


def score_spec(spec: dict, work_dir: Path | None = None, cancel=None, timeout: float = 120.0, short: bool = False, sr: int = SR) -> dict | None:
    from .. import native_render as NR
    import soundfile as sf

    if not NR.binary():
        return None
    with tempfile.TemporaryDirectory(prefix="inkbeat_ascore_") as tmp:
        tmp = Path(tmp)
        wd = work_dir or tmp
        plan, _ = plan_from_spec(spec, wd, sr)
        cut = excerpt(spec) if short else None
        _cut(plan, cut)
        rep = NR.render(plan, wd, tmp / "mix.wav", sr=sr, stems_dir=tmp / "stems", timeout=timeout, cancel=cancel)
        if not rep.get("ok", True) and rep.get("error"):
            return None
        mix, sr = sf.read(str(tmp / "mix.wav"), dtype="float32", always_2d=True)
        roles = {t["id"]: t["role"] for t in spec["tracks"]}
        stems = {}
        for st in rep.get("stems") or []:
            if st.get("kind") == "track":
                x, _ = sf.read(st["file"], dtype="float32", always_2d=True)
                stems[str(st["id"])] = x.T
        out = metrics(mix.T, stems, roles, spec, sr, cut[0] if cut else 0.0)
        out["loud"] = {sid: round(lv, 2) for sid, x in stems.items() if (lv := loudness(x, sr)) is not None}
        out["crest"] = _crest(stems, sr)
        out["excerpt"] = [round(x, 3) for x in cut] if cut else None
        out["probe"] = probe_sig(spec)
        out["render_seconds"] = rep.get("seconds")
        out["warnings"] = len(rep.get("warnings") or [])
        return out


BAL_REF = -15.0
BAL_MIX = -17.0
BAL_MAX = 14.0
BAL_PERC_GAP = 6.0
BAL_BUDGET = 150.0


def _biquads(sr: int):
    import math

    K = math.tan(math.pi * 1681.974450955533 / sr)
    Q = 0.7071752369554196
    Vh = 10 ** (3.999843853973347 / 20)
    Vb = Vh ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    shelf = (np.array([(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]),
             np.array([1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]))
    K = math.tan(math.pi * 38.13547087602444 / sr)
    Q = 0.5003270373238773
    a0 = 1 + K / Q + K * K
    hp = (np.array([1.0, -2.0, 1.0]), np.array([1.0, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]))
    return [shelf, hp]


def loudness(x: np.ndarray, sr: int) -> float | None:
    from scipy.signal import lfilter

    x = np.atleast_2d(np.asarray(x, dtype=np.float64))
    for b, a in _biquads(sr):
        x = lfilter(b, a, x, axis=1)
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    n = x.shape[1]
    if n < blk:
        return None
    p2 = (x ** 2).sum(axis=0)
    cs = np.concatenate(([0.0], np.cumsum(p2)))
    starts = np.arange(0, n - blk + 1, hop)
    z = (cs[starts + blk] - cs[starts]) / blk
    lk = -0.691 + 10 * np.log10(z + 1e-20)
    z = z[lk > -70.0]
    if not z.size:
        return None
    rel = -0.691 + 10 * np.log10(z.mean()) - 10.0
    z = z[-0.691 + 10 * np.log10(z) > rel]
    return float(-0.691 + 10 * np.log10(z.mean()))


def _loud(x: np.ndarray, sr: int) -> float | None:
    return loudness(x, sr)


def probe_sig(spec: dict) -> str:
    import hashlib

    rows = [[t["id"], t.get("instrument_ref"), len(t.get("notes") or []), t.get("fx"), t["mix"].get("vol"), t.get("sends")] for t in spec.get("tracks") or []]
    return hashlib.sha1(json.dumps(rows, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()[:16]


def _measure(spec: dict, work_dir: Path | None, cancel, budget: float) -> dict | None:
    from .. import native_render as NR
    import soundfile as sf

    with tempfile.TemporaryDirectory(prefix="inkbeat_bal_") as tmp:
        tmp = Path(tmp)
        wd = work_dir or tmp
        shaped = SP.wanted(spec)
        if shaped:
            SP.strip(spec)
        plan, _ = plan_from_spec(spec, wd)
        plan["master"] = {"vol": 0, "fx": []}
        _cut(plan, excerpt(spec))
        rep = NR.render(plan, wd, tmp / "a.wav", sr=SR, stems_dir=tmp / "s1", timeout=budget, cancel=cancel)
        if rep.get("error"):
            return None
        out, stems, sr = {}, {}, SR
        for st in rep.get("stems") or []:
            if st.get("kind") == "track":
                x, sr = sf.read(st["file"], dtype="float32", always_2d=True)
                stems[str(st["id"])] = x.T
        if shaped and stems:
            stems = SP.dress(spec, stems, sr)
        for sid, x in stems.items():
            lv = loudness(x, sr)
            if lv is not None:
                out[sid] = round(lv, 2)
        if out:
            out["__crest"] = _crest(stems, sr)
        return out


BAL_PEAK = -3.0


def _crest(stems: dict, sr: int) -> float | None:
    if not stems:
        return None
    n = max(x.shape[-1] for x in stems.values())
    mix = np.zeros((2, n), np.float32)
    for x in stems.values():
        x = np.atleast_2d(x)
        mix[:, : x.shape[-1]] += x if x.shape[0] == 2 else np.vstack([x[0], x[0]])
    lv = loudness(mix, sr)
    pk = float(np.max(np.abs(mix))) if mix.size else 0.0
    if lv is None or pk <= 0:
        return None
    return round(20 * np.log10(pk) - lv, 2)


def plan_balance(spec: dict, loud: dict, crest: float | None = None) -> dict:
    from .mixplan import TARGET_DB

    tracks = [t for t in spec["tracks"] if str(t["id"]) in loud]
    new, pred = {}, {}
    for t in tracks:
        lv = loud[str(t["id"])]
        want = BAL_REF + (spec.get("role_targets") or {}).get(t["role"], TARGET_DB.get(t["role"], -8.0))
        d = max(-BAL_MAX, min(BAL_MAX, want - lv))
        new[t["id"]] = t["mix"]["vol"] + d
        pred[t["id"]] = lv + d
    if SP.wanted(spec):
        shift = SP.levels(SP.name(spec), {str(k): v for k, v in pred.items()}, {str(t["id"]): t["role"] for t in tracks})
        for t in tracks:
            d = next((shift[g] for g, names in SP.GROUPS.items() if t["role"] in names and g in shift), 0.0)
            new[t["id"]] += d
            pred[t["id"]] += d
    drums = [pred[t["id"]] for t in tracks if t["role"] == "drums"]
    kits = {t["id"] for t in spec["tracks"] if t["role"] == "fx" and SG.is_kit(t.get("instrument_ref"))}
    tracks += [t for t in spec["tracks"] if t["id"] in kits and t not in tracks]
    body = 10 * np.log10(sum(10 ** (v / 10) for k, v in pred.items() if k not in kits) or 10 ** (BAL_REF / 10))
    for t in tracks:
        if t["id"] in kits:
            pred[t["id"]] = body + SG.level(str(spec.get("arch") or ""))
            new[t["id"]] = pred[t["id"]] - SG.KIT_LOUD
    if drums:
        cap = max(drums) - BAL_PERC_GAP
        for t in tracks:
            if t["role"] in ("perc", "fx") and t["id"] not in kits and pred[t["id"]] > cap:
                new[t["id"]] -= pred[t["id"]] - cap
                pred[t["id"]] = cap
    total = 10 * np.log10(sum(10 ** (v / 10) for k, v in pred.items() if k not in kits) or 1e-9) if pred else BAL_MIX
    trim = min(6.0, max(-24.0, BAL_MIX - total))
    if crest is not None:
        trim = min(trim, BAL_PEAK - crest - total)
    changes = {}
    for t in spec["tracks"]:
        nv = round(max(-40.0, min(10.0, new.get(t["id"], t["mix"]["vol"]) + trim)) * 2) / 2
        changes[t["id"]] = {"from": t["mix"]["vol"], "to": nv, "loud": loud.get(str(t["id"]))}
    goals = {}
    for t in tracks:
        goals[t["role"]] = max(goals.get(t["role"], -99.0), pred[t["id"]] - BAL_REF)
    return {"tracks": changes, "trim_db": round(trim, 2), "mix_loud": round(total + trim, 1), "goals": {k: round(v, 1) for k, v in goals.items()}}


def balance(spec: dict, work_dir: Path | None = None, cancel=None, step=None, budget: float = BAL_BUDGET) -> dict | None:
    from .. import native_render as NR

    if not spec.get("tracks"):
        return None
    probe = spec.get("audio_probe") or {}
    loud = probe.get("loud") if probe.get("sig") == probe_sig(spec) and not SP.wanted(spec) else None
    reused = loud is not None
    if loud is None:
        if not NR.binary():
            return None
        if step:
            step(1)
        loud = _measure(spec, work_dir, cancel, budget)
        if not loud:
            return None
    loud = dict(loud)
    crest = loud.pop("__crest", None)
    if crest is None:
        crest = probe.get("crest") if reused else None
    out = plan_balance(spec, loud, crest)
    for t in spec["tracks"]:
        if t["id"] in out["tracks"]:
            t["mix"]["vol"] = out["tracks"][t["id"]]["to"]
    if SP.wanted(spec):
        spec["role_targets"] = {**(spec.get("role_targets") or {}), **out["goals"]}
    spec["master_vol"] = 0.0
    out["reused"] = reused
    spec.pop("audio_probe", None)
    spec["balance"] = out
    return out
