from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np

from . import contracts as K
from . import profiles as PR
from . import theory as T

KIND_ROLES = {"drums": ("drums",), "percussion": ("perc",), "bass": ("bass",), "piano": ("chords",), "guitar": ("chords",),
              "synth": ("arp", "pad"), "strings": ("pad", "counter"), "pad": ("pad",), "brass": ("counter",), "woodwinds": ("counter",),
              "vocals": ("lead",), "backing": (), "other": ("arp", "pad"), "fx": ("fx",)}
SEC_KIND = {"intro": "intro", "verse": "verse", "prechorus": "prechorus", "chorus": "chorus", "bridge": "bridge", "outro": "outro",
            "inst": "breakdown", "drop": "drop", "build": "build", "breakdown": "breakdown", "postchorus": "postchorus"}
KICK, SNARE, HAT = (35, 36), (37, 38, 39, 40), (42, 44, 46)


def _rms_db(y: np.ndarray, sr: int, a: float, b: float) -> float:
    i, j = max(0, int(a * sr)), max(0, int(b * sr))
    seg = y[i:j]
    if len(seg) < 32:
        return -120.0
    return float(20 * np.log10(np.sqrt(np.mean(seg.astype(np.float64) ** 2)) + 1e-9))


def _cls(pitch: int) -> int | None:
    if pitch in KICK:
        return 36
    if pitch in SNARE:
        return 39 if pitch == 39 else 38
    if pitch in HAT:
        return 46 if pitch == 46 else 42
    return None


def _medoid(units: list) -> int:
    keys = [set(u) for u in units]
    sim = lambda a, b: len(a & b) / len(a | b) if a | b else 1.0
    return max(range(len(keys)), key=lambda i: (sum(sim(keys[i], k) for k in keys), -i))


def _bass(notes: list, sections: list, chords: list, bpb: int, unit: int = 1) -> list:
    steps = 4 * bpb * unit
    out = []
    root_at = lambda b: next((int(c["root"]) % 12 for c in chords if c.get("root") is not None and c["label"] != "N" and c["start"] - 0.05 <= b < c["end"] - 0.05), None)
    for s in sections:
        bars = {}
        for a, d, p, v in ((n[0], n[1], n[2], n[3]) for n in notes if s["start"] - 0.06 <= n[0] < s["end"] - 0.06):
            q = int(round((a - s["start"]) * 4))
            root = root_at(a)
            if root is None or q < 0:
                continue
            bars.setdefault(q // steps, {})[q % steps] = (max(1, min(steps, int(round(d * 4)))), (int(p) - root) % 12, int(v))
        full = [x for k, x in bars.items() if (k + 1) * unit <= max(1, s["bars"] - 1) and x]
        if len(full) < 2:
            out.append(None)
            continue
        rhythm = tuple(sorted(full[_medoid(full)]))
        same = [x for x in full if tuple(sorted(x)) == rhythm]
        out.append([[st, int(np.median([x[st][0] for x in same])), Counter(x[st][1] for x in same).most_common(1)[0][0],
                     int(np.median([x[st][2] for x in same]))] for st in rhythm])
    return out


def _beat(notes: list, sections: list, bpb: int, unit: int = 2) -> list:
    steps = 4 * bpb * unit
    out = []
    for s in sections:
        units = {}
        for n in notes:
            c = _cls(int(n[2]))
            q = int(round((n[0] - s["start"]) * 4))
            if c is None or q < 0 or n[0] >= s["end"] - 0.06:
                continue
            u = units.setdefault(q // steps, {})
            u[(q % steps, c)] = max(u.get((q % steps, c), 0), int(n[3]))
        full = [x for k, x in units.items() if (k + 1) * unit <= s["bars"] and x]
        solid = [x for x in full if (0, 36) in x]
        if len(solid) < 2 or len(solid) < 0.4 * len(full):
            out.append(None)
            continue
        out.append([[st, c, v] for (st, c), v in sorted(solid[_medoid(solid)].items())])
    return out


LEAD_LEAST = 0.9
LEAD_KINDS = {"vocals": 0.5, "synth": 0.15, "woodwinds": 0.2, "brass": 0.15, "guitar": 0.1, "strings": 0.05, "piano": 0.05, "other": 0.1}


def _skyline(notes: list, top: bool) -> list:
    out: list = []
    for n in sorted(notes, key=lambda x: (round(x[0] * 8), -x[2] if top else x[2])):
        if out and n[0] - out[-1][0] < 0.12:
            continue
        if out and out[-1][0] + out[-1][1] > n[0]:
            out[-1][1] = n[0] - out[-1][0]
        out.append([float(n[0]), float(n[1]), int(n[2]), int(n[3])])
    return [n for n in out if n[1] >= 0.1]


def exact_lines(tracks: list, start: float, end: float) -> dict:
    best, bass = None, []
    for t in tracks:
        ns = [n for n in t["notes"] if start - 0.06 <= n[0] < end and int(n[3]) >= 20]
        if t.get("is_drums") or t.get("virtual") or t.get("drum_part") or len(ns) < 12:
            continue
        if t["kind"] == "bass" and t.get("enabled", True):
            bass += ns
            continue
        if t["kind"] not in LEAD_KINDS:
            continue
        line = _skyline(ns, True)
        if len(line) < 12:
            continue
        mid = sorted(n[2] for n in line)[len(line) // 2]
        cover = len({int(n[0] // 4) for n in line}) / max(1.0, (end - start) / 4)
        mono = len(line) / len(ns)
        fit = 1.0 if 55 <= mid <= 86 else 0.4
        sc = (LEAD_KINDS[t["kind"]] + 0.45 * mono + 0.35 * min(1.0, cover * 1.4) + 0.2 * min(1.0, len({n[2] for n in line}) / 6)) * fit
        if best is None or sc > best[0]:
            best = (sc, line, t["kind"])
    if best and best[0] < LEAD_LEAST:
        best = None
    cut = lambda ns: [[round(max(0.0, a - start), 4), round(d, 4), p, v] for a, d, p, v in ns]
    return {"lead": cut(best[1]) if best else [], "lead_kind": best[2] if best else None, "bass": cut(_skyline(bass, False)) if bass else []}


def _apply_exact(spec: dict, lines: dict) -> dict:
    from .engine import LEAD_RANGE, shifted_chords
    from . import profiles as PR

    ppq = K.beat_ticks(spec)
    grid = ppq // 4
    bars = max(1, spec["total_ticks"] // K.bar_ticks(spec))
    by = {t["role"]: t for t in spec["tracks"]}
    chords = shifted_chords(spec)
    used = {}
    for role in ("lead", "bass"):
        t, src = by.get(role), lines.get(role) or []
        if t is None or len({int(n[0] // spec["meter"]["numerator"]) for n in src}) < max(3, 0.15 * bars):
            continue
        lo, hi = LEAD_RANGE.get(PR.get(spec["genre"])["lead"], (60, 79)) if role == "lead" else (28, 52)
        ps = sorted(n[2] for n in src)
        move = 12 * round(((lo + hi) / 2 - ps[len(ps) // 2]) / 12)
        rows: list = []
        for a, d, p, v in src:
            x = int(round(a * ppq))
            q = int(round(x / grid)) * grid
            x = q + int(round((x - q) * 0.25))
            if x >= spec["total_ticks"] or x < 0:
                continue
            p = p + move
            while p > hi + 5:
                p -= 12
            while p < lo - 5:
                p += 12
            n = max(grid // 2, int(round(d * ppq)))
            c = next((c for c in chords if c["start_tick"] <= x < c["end_tick"]), None)
            if role == "bass" and c and n < grid and p % 12 not in T.chord_pcs(c["root"], c["quality"]):
                continue
            if rows and x - rows[-1][0] < grid // 2:
                continue
            if rows and rows[-1][0] + rows[-1][1] > x:
                rows[-1][1] = x - rows[-1][0]
            rows.append([x, min(n, spec["total_ticks"] - x), p, max(50, min(120, v))])
        if len(rows) < 12:
            continue
        t["notes"] = [{"id": f"{t['id']}_{i}", "start_tick": n[0], "duration_tick": max(1, n[1]), "pitch": n[2], "velocity": n[3]} for i, n in enumerate(rows)]
        used[role] = len(rows)
    return used


def _edges(sections: list) -> None:
    if len(sections) < 3:
        return
    beat = lambda s: bool({"drums", "bass"} & set(s["roles"]))
    if not any(beat(s) for s in sections[1:-1]):
        return
    if not beat(sections[0]) and sections[0]["bars"] <= 16:
        sections[0]["kind"] = "intro"
    if not beat(sections[-1]) and sections[-1]["bars"] <= 16:
        sections[-1]["kind"] = "outro"


def _groove(notes: list, start: float, strength: float, bpb: int) -> dict:
    if strength > 0.9:
        return {}
    by = {}
    for n in notes:
        x = (n[0] - start) * 4
        q = round(x)
        off = (x - q) / 4 / (1.0 - strength)
        if abs(off) <= 0.11:
            by.setdefault(int(q) % (4 * bpb), []).append(off)
    if 0 not in by or sum(len(v) for v in by.values()) < 64:
        return {}
    base = float(np.median(by[0]))
    return {str(k): round(float(np.clip(np.median(v) - base, -0.06, 0.09)), 4) for k, v in sorted(by.items()) if len(v) >= 6}


def analyse(pid: str) -> dict:
    from .. import project as P
    from .audio_score import loudness

    pdir = P.workspace() / pid
    p = P.load_project(pid)
    b = P.build(pid)
    tm = b["timing"]
    bpb = int(tm["bpb"])
    per = float(tm["period"])
    pad = float(tm["pad"])
    secs_b = [s for s in b["sections"] if s["end"] > s["start"]]
    if not secs_b:
        raise ValueError("У розібраній пісні не знайдено структури.")
    s0 = float(secs_b[0]["start"])
    to_t = lambda beat: beat * per - pad
    import soundfile as sf

    def load(name):
        f = pdir / "preview" / f"{name}.wav"
        if not f.exists():
            return None, 1
        y, sr = sf.read(str(f), dtype="float32", always_2d=True)
        return y.mean(1), sr

    mix, msr = load("_mix")
    sections = []
    for s in secs_b:
        bars = max(1, int(round((s["end"] - s["start"]) / bpb)))
        kind = SEC_KIND.get(str(s.get("kind")), "verse")
        db = _rms_db(mix, msr, to_t(s["start"]), to_t(s["end"])) if mix is not None else -20.0
        sections.append({"kind": kind, "bars": bars, "db": db, "start": float(s["start"]), "end": float(s["end"]), "roles": []})
    dbs = [s["db"] for s in sections]
    lo, hi = min(dbs), max(dbs)
    for s in sections:
        e = 0.35 + 0.65 * ((s["db"] - lo) / (hi - lo) if hi - lo > 1.0 else 0.7)
        if s["kind"] == "breakdown" and e > 0.75:
            s["kind"] = "verse"
        s["energy"] = round(max(0.2, min(1.0, e)), 3)
    kinds = Counter()
    power = {}
    for t in p["tracks"]:
        if t.get("drum_part") or t.get("role") == "skip" and t.get("kind") != "vocals":
            continue
        y, sr = load(t["id"])
        if y is None:
            continue
        lv = [_rms_db(y, sr, to_t(s["start"]), to_t(s["end"])) for s in sections]
        top = max(lv)
        mix_top = max(dbs)
        if top < mix_top - 30:
            continue
        kinds[t["kind"]] += 1
        first = (KIND_ROLES.get(t["kind"]) or (None,))[0]
        if first:
            on = np.concatenate([y[max(0, int(to_t(s["start"]) * sr)):max(0, int(to_t(s["end"]) * sr))] for s, v in zip(sections, lv) if v > top - 12])
            loud = loudness(np.vstack([on, on]).astype(np.float32), sr)
            if loud is not None:
                power[first] = power.get(first, 0.0) + 10 ** (loud / 10)
        for s, v in zip(sections, lv):
            if v > top - 16 and v > mix_top - 36:
                s["roles"] += list(KIND_ROLES.get(t["kind"], ()))
    known = sorted({r for k in kinds for r in KIND_ROLES.get(k, ())})
    for s in sections:
        s["roles"] = sorted(set(s["roles"]))
    _edges(sections)
    steps = 4 * bpb
    pats = []
    drums = [n for t in b["tracks"] if t["is_drums"] and t.get("enabled", True) for n in t["notes"]]
    for s in sections:
        bars = {}
        for n in drums:
            c = _cls(int(n[2]))
            if c is None or not (s["start"] <= n[0] < s["end"]):
                continue
            rel = n[0] - s["start"]
            bi, st = int(rel // bpb), int(round((rel % bpb) * 4))
            if st >= steps:
                bi, st = bi + 1, 0
            bars.setdefault(bi, {})[(st, c)] = max(bars.get(bi, {}).get((st, c), 0), int(n[3]))
        full = [v for k, v in bars.items() if k < s["bars"] - 1 and v]
        if not full:
            pats.append(None)
            continue
        cnt = Counter(tuple(sorted(v)) for v in full)
        best, _ = cnt.most_common(1)[0]
        vel = {}
        for v in full:
            for k, x in v.items():
                vel.setdefault(k, []).append(x)
        pats.append(even_kick([[st, c, int(np.median(vel[(st, c)]))] for st, c in best]))
    chords = []
    for c in b["chords"]:
        if c["label"] == "N" or c.get("root") is None or c["end"] <= s0:
            continue
        a, e = max(0.0, c["start"] - s0), c["end"] - s0
        chords.append([round(a, 3), round(e, 3), int(c["root"]) % 12, str(c.get("kind") or "")])
    key = b["key"]
    bass_notes = sorted(n for t in b["tracks"] if t["kind"] == "bass" and t.get("enabled", True) for n in t["notes"])
    bass = _bass(bass_notes, sections, b["chords"], bpb, 2)
    beat = _beat(drums, sections, bpb, 2)
    st = p.get("settings") or {}
    exact = str(st.get("grid", "1/16")) == "1/16"
    groove = _groove(drums, s0, float(st.get("quantize", 0.6)), bpb) if exact else {}
    levels = {r: round(float(np.clip(10 * np.log10(v / power["drums"]), -24, 9)), 1) for r, v in power.items() if r != "drums"} if power.get("drums") else {}
    return {"pid": pid, "title": p.get("title") or pid, "bpm": round(float(tm["bpm"]), 2), "bpb": bpb,
            "key": {"tonic": int(key["tonic"]) % 12, "mode": key["mode"] if key["mode"] in ("major", "minor") else "minor"},
            "sections": [{k: s[k] for k in ("kind", "bars", "energy", "roles")} for s in sections], "roles": known,
            "kinds": dict(kinds), "drums": pats, "beat": beat, "bass": bass, "groove": groove, "levels": levels, "chords": chords, "height": _height(b["tracks"]), "lines": exact_lines(b["tracks"], s0, float(secs_b[-1]["end"])), "seconds": round(sum(s["bars"] for s in sections) * bpb * per, 1)}


def even_kick(pat: list | None) -> list | None:
    if not pat:
        return pat
    beats = {0, 4, 8, 12}
    kicks, snares = {st for st, c, _ in pat if c == 36}, {st for st, c, _ in pat if c in (38, 39, 40)}
    if len(beats & kicks) < 3 or len(beats & snares) < 3 or max(st for st, _, _ in pat) > 15:
        return pat
    vel = max(v for st, c, v in pat if c == 36)
    out = [x for x in pat if not (x[1] in (38, 39, 40) and x[0] in (0, 8))]
    out += [[st, 36, vel] for st in sorted(beats - kicks)]
    return sorted(out)


def register(ref: dict) -> str | None:
    mid = ref.get("height")
    if mid is None:
        return None
    if mid < 60.5:
        return "dark" if ref["key"]["mode"] == "minor" else "low"
    return "bright" if mid > 74 else None


def _height(tracks: list) -> float | None:
    rows = []
    for t in tracks:
        if t.get("is_drums") or t.get("virtual") or t.get("drum_part") or t["kind"] in ("bass", "vocals", "backing", "drums", "percussion"):
            continue
        rows += [(int(n[2]), float(n[1])) for n in t["notes"] if int(n[3]) >= 20]
    if len(rows) < 24:
        return None
    rows.sort()
    half, acc = sum(d for _, d in rows) / 2, 0.0
    for p, d in rows:
        acc += d
        if acc >= half:
            return float(p)
    return None


def copied(spec: dict, ref: dict) -> int:
    from . import originality as OR

    old = set(OR.grams([[n[0], n[2]] for n in (ref.get("lines") or {}).get("lead") or []]))
    return len(old & set(OR.fingerprint(spec)))


def _feel(ref: dict) -> dict:
    four = half = rolls = 0
    n = 0
    for pat in ref.get("drums") or []:
        if not pat:
            continue
        n += 1
        kicks = {st for st, c, _ in pat if c == 36}
        snares = {st for st, c, _ in pat if c in (38, 39)}
        hats = [st for st, c, _ in pat if c in (42, 46)]
        four += int(len({0, 4, 8, 12} & kicks) >= 3)
        half += int(snares == {8} or snares == {8, 24})
        rolls += int(len(hats) >= 12)
    n = max(1, n)
    return {"four": four / n, "half": half / n, "rolls": rolls / n}


def guess_genres(ref: dict, top: int = 5) -> list[str]:
    return [p for _, p in score_genres(ref)[:top]]


def score_genres(ref: dict) -> list[tuple[float, str]]:
    bpm = float(ref["bpm"])
    f = _feel(ref)
    kinds = ref.get("kinds") or {}
    scores = []
    for pid, prof in PR.PROFILES.items():
        lo, hi = prof["bpm"]
        fit = min(abs(bpm * m - min(max(bpm * m, lo), hi)) for m in (1, 2, 0.5))
        s = -fit / 6.0
        if abs(bpm - min(max(bpm, lo), hi)) < 0.5:
            s += 0.5
        a = prof["arch"]
        if a in ("house", "techno", "trance"):
            s += 2.0 * f["four"] - 1.0
        if a == "trap":
            s += 1.2 * f["half"] + 1.2 * f["rolls"] - 0.6
        if a == "rock":
            s += 2.0 if kinds.get("guitar") else -1.0
        if a in ("ballad", "cine"):
            s += 0.8 if (kinds.get("piano") or kinds.get("strings")) and not kinds.get("drums") else -0.4
        if a == "dnb":
            s += 0.5 if bpm > 160 or bpm * 2 > 160 and bpm < 95 else -1.0
        if a == "pop" and kinds.get("vocals"):
            s += 0.3 - (0.8 * f["four"] if pid != "dance_pop" else 0.0)
        if pid in ("ua_pophouse", "ua_poprap") and kinds.get("vocals"):
            s += 0.35
        scores.append((round(s, 3), pid))
    scores.sort(key=lambda x: -x[0])
    return scores


def request(ref: dict, genre: str | None = None, seed: int | None = None, keep_chords: bool = True, keep_drums: bool = True,
            keep_tempo: bool = True, keep_key: bool = True, melody: bool = True, quality: str = "studio", keep_bass: bool = True, keep_feel: bool = True, exact: bool = False) -> dict:
    prof_id = genre if genre in PR.PROFILES else guess_genres(ref, 1)[0]
    bpb = int(ref["bpb"]) if int(ref["bpb"]) in K.METERS else 4
    bpm = float(ref["bpm"])
    lo, hi = K.LIMITS["bpm"]
    while bpm > hi:
        bpm /= 2
    while bpm < lo:
        bpm *= 2
    lo_g, hi_g = PR.get(prof_id)["bpm"]
    f = 2 if not (lo_g - 6 <= bpm <= hi_g + 6) and lo_g - 6 <= bpm * 2 <= min(hi, hi_g + 6) else 1
    bpm *= f
    names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
    req = {"profile": prof_id, "meter": [bpb, 4], "modulate": False, "quality": quality,
           "sections_exact": [{"kind": s["kind"], "bars": int(s["bars"]) * f, "energy": s["energy"]} for s in ref["sections"]][:40],
           "title": f"За зразком: {ref.get('title') or ''}".strip()[: K.LIMITS["title"]]}
    if keep_tempo:
        req["bpm"] = round(bpm, 2)
    if keep_key:
        req["key"] = f"{names[ref['key']['tonic']]} {ref['key']['mode']}"
    if seed is not None:
        req["seed"] = int(seed)
    roles = set(ref.get("roles") or [])
    exclude = [r for r in ("perc", "counter") if roles and r not in roles]
    if not melody:
        exclude.append("lead")
    if exclude:
        req["exclude"] = exclude
    drums = ref["drums"] if keep_drums else None
    chords = ref["chords"] if keep_chords and keep_key else None
    if f == 2:
        drums = [[[st * 2, c, v] for st, c, v in p] if p else None for p in drums] if drums else drums
        chords = [[a * 2, e * 2, r, k] for a, e, r, k in chords] if chords else chords
    req["reference"] = {"sections": [s["roles"] for s in ref["sections"]], "roles": sorted(roles), "drums": drums, "pat_bars": f,
                        "chords": chords, "melody": bool(melody),
                        "bass": (ref.get("bass") if f == 1 else None) if keep_bass else None, "groove": (ref.get("groove") if f == 1 else None) if keep_feel else None,
                        "levels": ref.get("levels") if keep_feel else None}
    if exact:
        req["reference"]["lines"] = {r: [[n[0] * f, n[1] * f, n[2], n[3]] for n in (ref.get("lines") or {}).get(r) or []] for r in ("lead", "bass")}
        req["lead_kind"] = (ref.get("lines") or {}).get("lead_kind")
    return req


def locked_chords(rf: dict, bpb: int, ppq: int, total_bars: int) -> list | None:
    raw = rf.get("chords")
    if not raw:
        return None
    end = total_bars * bpb * ppq
    out, prev = [], None
    for a, e, root, kind in raw:
        st = int(round(a * 2)) * ppq // 2
        en = min(end, int(round(e * 2)) * ppq // 2)
        if en - st < ppq or st >= end:
            continue
        q = kind if kind in T.QUALITY else ("m" if kind.startswith("m") and not kind.startswith("maj") else "")
        if out and out[-1]["root"] == root and out[-1]["quality"] == q:
            out[-1]["end_tick"] = en
            continue
        if out and st > out[-1]["end_tick"]:
            out[-1]["end_tick"] = st
        if out and st < out[-1]["end_tick"]:
            st = out[-1]["end_tick"]
        out.append({"start_tick": st, "end_tick": en, "root": int(root) % 12, "quality": q})
    if len(out) < 2:
        return None
    if out[0]["start_tick"] > 0:
        out[0]["start_tick"] = 0
    out[-1]["end_tick"] = end
    for c in out:
        c["voicing"] = T.voice(c["root"], c["quality"], prev, 53, 77, 4)
        prev = c["voicing"]
        c["label"], c["kind"] = T.chord_label(c["root"], c["quality"])
    return out


def fit_chords(spec: dict, chords: list) -> list:
    secs = spec["sections"]
    for c in chords:
        s = next((s for s in secs if s["start_tick"] <= c["start_tick"] < s["end_tick"]), secs[-1])
        c["section"] = s["id"]
    return chords


def _expand(spec: dict, rf: dict) -> dict:
    bk = rf.get("by_kind")
    if not isinstance(bk, dict):
        return rf
    near = {"drop": "chorus", "chorus": "drop", "postchorus": "chorus", "prechorus": "build", "build": "prechorus", "breakdown": "bridge", "bridge": "breakdown"}
    pick = lambda m, k: (m or {}).get(k) or (m or {}).get(near.get(k, ""))
    kinds = [s["kind"] for s in spec["sections"]]
    every = list(rf.get("roles") or [])
    return dict(rf, sections=[pick(bk.get("roles"), k) or every for k in kinds], drums=[pick(bk.get("drums"), k) for k in kinds], bass=[pick(bk.get("bass"), k) for k in kinds])


def _apply_bass(spec: dict, pats: list, bar: int, s16: int) -> None:
    from .engine import shifted_chords

    unit = 2 * bar
    tr = next((t for t in spec["tracks"] if t["role"] == "bass"), None)
    if not tr or not tr["notes"]:
        return
    chords = shifted_chords(spec)
    pitches = sorted(n["pitch"] for n in tr["notes"])
    mid = pitches[len(pitches) // 2]
    lo, hi = pitches[0], max(pitches[-1], pitches[0] + 11)
    scale = {(spec["key"]["tonic"] + x) % 12 for x in ((0, 2, 3, 5, 7, 8, 10, 11) if spec["key"]["mode"] == "minor" else (0, 2, 4, 5, 7, 9, 11))}
    loud = sorted(n["velocity"] for n in tr["notes"])[len(tr["notes"]) // 2]
    notes = list(tr["notes"])
    for i, s in enumerate(spec["sections"]):
        pat = pats[i] if i < len(pats) else None
        end = s["end_tick"] - bar
        if not pat or end <= s["start_tick"] or not any(s["start_tick"] <= n["start_tick"] < s["end_tick"] for n in notes):
            continue
        notes = [n for n in notes if not s["start_tick"] <= n["start_tick"] < end]
        mean = sum(x[3] for x in pat) / len(pat)
        for b0 in range(s["start_tick"], end, unit):
            for j, (st, ln, iv, v) in enumerate(pat):
                t0 = b0 + int(st) * s16
                if t0 >= min(end, b0 + unit):
                    continue
                ch = next((c for c in chords if c["start_tick"] <= t0 < c["end_tick"]), None)
                if ch is None:
                    continue
                iv = int(iv) if int(iv) in (0, 7, 10, 3, 4, 5) else 0
                pc = (ch["root"] + iv) % 12
                if iv and pc not in scale:
                    pc = ch["root"] % 12
                cand = [p for p in range(lo, hi + 1) if p % 12 == pc] or [mid + ((pc - mid + 6) % 12) - 6]
                p = min(cand, key=lambda x: (abs(x - mid), x))
                stop = b0 + int(pat[j + 1][0]) * s16 if j + 1 < len(pat) else b0 + unit + int(pat[0][0]) * s16
                dur = max(s16 // 2, min(int(ln) * s16, stop - t0, end - t0))
                notes.append({"start_tick": t0, "duration_tick": dur, "pitch": p, "velocity": max(40, min(124, int(round(loud + 0.6 * (v - mean)))))})
    notes.sort(key=lambda n: (n["start_tick"], n["pitch"]))
    for a, b in zip(notes, notes[1:]):
        if a["start_tick"] + a["duration_tick"] > b["start_tick"] > a["start_tick"]:
            a["duration_tick"] = max(1, b["start_tick"] - a["start_tick"])
    for i, n in enumerate(notes):
        n["id"] = f"{tr['id']}_{i}"
    tr["notes"] = notes


def _apply_groove(spec: dict, groove: dict, bar: int, s16: int) -> None:
    shift = {int(k): float(v) * 4 * s16 for k, v in groove.items()}
    for t in spec["tracks"]:
        if t["role"] in ("fx", "pad"):
            continue
        for n in t["notes"]:
            q = int(round(n["start_tick"] / s16))
            if abs(n["start_tick"] - q * s16) > s16 * 0.2:
                continue
            d = int(round(shift.get(q % (bar // s16), 0.0)))
            a = max(0, n["start_tick"] + d)
            n["duration_tick"] = max(1, min(n["duration_tick"], spec["total_ticks"] - a))
            n["start_tick"] = a
        t["notes"].sort(key=lambda n: (n["start_tick"], n["pitch"]))


def role_targets(levels: dict | None) -> dict:
    from .mixplan import TARGET_DB

    out = {}
    for r, v in (levels or {}).items():
        if r in TARGET_DB and r != "drums":
            base = TARGET_DB[r]
            out[r] = round(base + max(-3.0, min(1.0 if r == "bass" else 3.0, 0.5 * (float(v) - base))), 1)
    return out


def apply(spec: dict, rf: dict) -> None:
    rf = _expand(spec, rf)
    ppq = spec["ppq"]
    bar = spec["meter"]["numerator"] * ppq
    tg = role_targets(rf.get("levels"))
    if tg:
        spec["role_targets"] = {**(spec.get("role_targets") or {}), **tg}
    _apply_parts(spec, rf)
    if spec["meter"].get("denominator") == 4 and not spec.get("virtual_meter"):
        if rf.get("bass"):
            _apply_bass(spec, rf["bass"], bar, ppq // 4)
        if rf.get("groove"):
            _apply_groove(spec, rf["groove"], bar, ppq // 4)
    if rf.get("lines"):
        spec["exact"] = _apply_exact(spec, rf["lines"])


def _apply_parts(spec: dict, rf: dict) -> None:
    ppq = spec["ppq"]
    bpb = spec["meter"]["numerator"]
    bar = bpb * ppq
    s16 = ppq // 4
    known = set(rf.get("roles") or [])
    act = rf.get("sections") or []
    for t in spec["tracks"]:
        r = t["role"]
        if r in ("drums", "fx") or r not in known:
            continue
        if r == "lead" and (rf.get("keep_lead") or not rf.get("melody", True)):
            continue
        keep = []
        for n in t["notes"]:
            i = next((k for k, s in enumerate(spec["sections"]) if s["start_tick"] <= n["start_tick"] < s["end_tick"]), None)
            if i is None or i >= len(act) or r in act[i]:
                keep.append(n)
        t["notes"] = keep
    pats = rf.get("drums")
    dr = next((t for t in spec["tracks"] if t["role"] == "drums"), None)
    if not pats or dr is None or spec.get("virtual_meter"):
        return
    core = set(KICK) | set(SNARE) | (set() if rf.get("core") == "beat" else set(HAT))
    notes = list(dr["notes"])
    out = []
    span = max(1, int(rf.get("pat_bars") or 1))
    period = span * bar
    for i, s in enumerate(spec["sections"]):
        pat = pats[i] if i < len(pats) else None
        body_end = s["end_tick"] - bar
        if not pat or body_end <= s["start_tick"]:
            continue
        notes = [n for n in notes if not (s["start_tick"] <= n["start_tick"] < body_end and n["pitch"] in core)]
        for b0 in range(s["start_tick"], body_end, period):
            for st, c, v in pat:
                t0 = b0 + st * s16
                if st >= 4 * bpb * span or t0 >= body_end or c not in core:
                    continue
                out.append({"start_tick": t0, "duration_tick": s16, "pitch": int(c), "velocity": max(30, min(127, int(v)))})
    allnotes = sorted(notes + out, key=lambda n: (n["start_tick"], n["pitch"]))
    for i, n in enumerate(allnotes):
        n["id"] = f"{dr['id']}_{i}"
    dr["notes"] = allnotes
