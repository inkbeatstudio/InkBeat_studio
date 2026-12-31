from __future__ import annotations

import json
import threading
import time
from pathlib import Path

LIMIT = 600
NEAR = 0.6
_LOCK = threading.Lock()


def history_path() -> Path:
    return Path.home() / ".inkbeat" / "arranger_history.json"


def riff_line(spec: dict) -> list | None:
    from . import profiles as PR

    if not (PR.PROFILES.get((spec.get("fusion") or [spec.get("genre")])[0]) or {}).get("riff") or spec.get("no_riff"):
        return None
    t = next((t for t in spec["tracks"] if t["role"] == "chords"), None)
    return [n for n in t["notes"] if n["velocity"] >= 65 and n["pitch"] >= 47] if t else None


def main_line(spec: dict) -> list:
    line = riff_line(spec)
    if line:
        return line
    t = next((t for t in spec["tracks"] if t["role"] == "lead"), None)
    return t["notes"] if t else []


def _lead_mono(spec: dict, a: int, b: int) -> list:
    out, last = [], -1
    for n in sorted(main_line(spec), key=lambda n: (n["start_tick"], -n["pitch"])):
        if a <= n["start_tick"] < b and n["start_tick"] != last:
            out.append(n)
            last = n["start_tick"]
    return out


def signature(spec: dict) -> dict:
    bar = spec["meter"]["numerator"] * spec["ppq"] * 4 // spec["meter"]["denominator"]
    s16 = spec["ppq"] // 4
    sec = next((s for s in spec["sections"] if s["kind"] in ("chorus", "drop")), spec["sections"][0])
    mono = _lead_mono(spec, sec["start_tick"], sec["start_tick"] + 4 * bar)
    ints = [b["pitch"] - a["pitch"] for a, b in zip(mono, mono[1:])]
    rhy = [round((n["start_tick"] - sec["start_tick"]) / s16) for n in mono[:12]]
    dr = next((t for t in spec["tracks"] if t["role"] == "drums"), None)
    groove = sorted({(n["pitch"], round(((n["start_tick"] - sec["start_tick"]) % (2 * bar)) / s16)) for n in (dr["notes"] if dr else [])
                     if sec["start_tick"] <= n["start_tick"] < sec["start_tick"] + 2 * bar})
    return {"genre": spec["genre"], "ints": ints[:16], "rhy": rhy, "prog": [c["label"] for c in spec["chords"][:8]],
            "degrees": _degrees(spec), "form": [s["kind"] for s in spec["sections"]], "groove": [list(x) for x in groove][:64],
            "seed": spec["seed"], "t": int(time.time())}


def _degrees(spec: dict) -> list:
    tonic = spec["key"]["tonic"] if isinstance(spec.get("key"), dict) and "tonic" in spec["key"] else None
    if tonic is None:
        return []
    return [(c["root"] - tonic) % 12 for c in spec["chords"][:8]]


def _grams(seq: list, k: int) -> set:
    return {tuple(seq[i:i + k]) for i in range(max(0, len(seq) - k + 1))}


def _jac(a: set, b: set) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


def similarity(a: dict, b: dict) -> float:
    hook = _jac(_grams(a["ints"], 3), _grams(b["ints"], 3))
    rhy = _jac(set(a["rhy"]), set(b["rhy"]))
    harm = 1.0 if a.get("degrees") and a.get("degrees") == b.get("degrees") else _jac(_grams(a.get("degrees") or [], 2), _grams(b.get("degrees") or [], 2))
    form = 1.0 if a["form"] == b["form"] else 0.0
    groove = _jac({tuple(x) for x in a["groove"]}, {tuple(x) for x in b["groove"]})
    return round(0.45 * hook + 0.15 * rhy + 0.15 * harm + 0.1 * form + 0.15 * groove, 4)


def load() -> list:
    p = history_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def remember(sigs: list) -> None:
    with _LOCK:
        h = (load() + sigs)[-LIMIT:]
        p = history_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)


def clear() -> int:
    with _LOCK:
        n = len(load())
        history_path().unlink(missing_ok=True)
        return n


def nearest(sig: dict, pool: list) -> float:
    return max((similarity(sig, x) for x in pool if x.get("genre") == sig["genre"]), default=0.0)


def hook_score(spec: dict) -> float:
    bar = spec["meter"]["numerator"] * spec["ppq"] * 4 // spec["meter"]["denominator"]
    sec = next((s for s in spec["sections"] if s["kind"] in ("chorus", "drop")), None)
    if sec is None:
        return 0.5
    mono = _lead_mono(spec, sec["start_tick"], sec["end_tick"])
    if len(mono) < 6:
        return 0.3
    p = [n["pitch"] for n in mono]
    ints = [b - a for a, b in zip(p, p[1:])]
    rng = max(p) - min(p)
    steps = sum(1 for i in ints if 0 < abs(i) <= 2) / len(ints)
    leaps = sum(1 for i in ints if abs(i) >= 5) / len(ints)
    rep = sum(1 for i in ints if i == 0) / len(ints)
    s_range = 1.0 - min(1.0, abs(rng - 9) / 9)
    s_steps = 1.0 - min(1.0, abs(steps - 0.55) / 0.55)
    s_leaps = 1.0 - min(1.0, abs(leaps - 0.15) / 0.3)
    s_rep = 1.0 - min(1.0, abs(rep - 0.15) / 0.4)
    bars = {}
    for n in mono:
        k = (n["start_tick"] - sec["start_tick"]) // (2 * bar)
        bars.setdefault(k, []).append(n["pitch"])
    cells = [tuple(b - a for a, b in zip(v, v[1:]))[:6] for v in bars.values() if len(v) > 2]
    recur = (len(cells) - len(set(cells))) / max(1, len(cells)) if cells else 0.0
    s_recur = 1.0 - min(1.0, abs(recur - 0.4) / 0.6)
    peak = max(range(len(p)), key=lambda i: p[i]) / max(1, len(p) - 1)
    s_peak = 1.0 - min(1.0, abs(peak - 0.6) / 0.6)
    return round(0.2 * s_range + 0.2 * s_steps + 0.12 * s_leaps + 0.1 * s_rep + 0.25 * s_recur + 0.13 * s_peak, 4)


def bar_len(spec: dict) -> int:
    return spec["meter"]["numerator"] * spec["ppq"] * 4 // spec["meter"]["denominator"]


def natural_score(spec: dict) -> float:
    from . import genremodel as GM
    from . import popmodel as PM

    sc = (0, 2, 3, 5, 7, 8, 10) if spec["key"]["mode"] == "minor" else (0, 2, 4, 5, 7, 9, 11)
    mod = spec.get("modulation") or {}
    vals, tab = [], spec.get("manner") or GM.melody_table(spec["genre"])
    bar = bar_len(spec)
    for s in spec["sections"]:
        if s["kind"] not in ("verse", "chorus", "drop"):
            continue
        up = mod.get("semitones", 0) if mod and s["start_tick"] >= mod["start_tick"] else 0
        deg, bars = [], {}
        for n in _lead_mono(spec, s["start_tick"], s["end_tick"]):
            b, q = divmod(n["start_tick"] - s["start_tick"], bar)
            bars.setdefault(b, []).append(round(q * 4 / spec["ppq"]))
            o, r = divmod(n["pitch"] - spec["key"]["tonic"] - up, 12)
            deg.append(o * 7 + min(range(7), key=lambda i: abs(sc[i] - r)))
        if len(deg) > 6:
            vals.append(PM.naturalness([b - a for a, b in zip(deg, deg[1:])], tab))
        if len(bars) > 3 and spec["meter"]["numerator"] == 4 and spec["meter"]["denominator"] == 4:
            vals.append(PM.rhythm_naturalness(list(bars.values()), tab))
    return round(sum(vals) / len(vals), 4) if vals else 0.5


def score(spec: dict, pool: list) -> dict:
    sig = signature(spec)
    near = nearest(sig, pool)
    hook = hook_score(spec)
    issues = len(spec.get("report", {}).get("issues", []))
    en = [s["energy"] for s in spec["sections"]]
    contour = min(1.0, (max(en) - min(en)) / 0.6)
    natural = natural_score(spec)
    total = 0.25 * hook + 0.3 * natural + 0.15 * contour + 0.3 * (1.0 - max(0.0, near - 0.35) / 0.65) - 0.3 * issues
    return {"total": round(total, 4), "hook": hook, "novelty": round(1.0 - near, 4), "contour": round(contour, 3), "natural": natural, "issues": issues, "sig": sig}
