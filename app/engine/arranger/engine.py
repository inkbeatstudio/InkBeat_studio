from __future__ import annotations

import random
import time

from . import contracts as K
from . import form as F
from . import harmony as H
from . import mixplan as MP
from . import parts as PT
from . import profiles as PR
from . import prompt as PP
from . import theory as T
from .grooves import lanes

LEAD_RANGE = {"trap": (72, 89), "ballad": (62, 81), "theme": (53, 74), "oriental": (64, 84), "phonk": (72, 88), "rock": (59, 81), "soul": (62, 81),
              "folk": (64, 86), "latin": (64, 86), "hypno": (60, 79), "anthem": (65, 86), "hook": (63, 84), "pop": (62, 81)}


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def resolve(req: dict) -> dict:
    text = str(req.get("prompt") or "")[: K.LIMITS["prompt"]]
    parsed = PP.parse(text)
    pid = PR.match(text, req.get("preset") or req.get("profile"))
    prof = PR.get(pid)
    seed = int(req.get("seed") if req.get("seed") not in (None, "") else random.randrange(1, 2 ** 31 - 1)) & 0x7FFFFFFF
    rng = random.Random(seed)
    bpm = req.get("bpm") or parsed.get("bpm")
    bpm = float(bpm) if bpm else float(rng.randint(*prof["bpm"]))
    bpm = float(_clamp(round(bpm, 2), *K.LIMITS["bpm"]))
    key_txt = req.get("key") or parsed.get("key")
    if key_txt in (None, "", "auto"):
        key_txt = rng.choice(prof["keys"])
    tonic, mode = T.parse_key(key_txt, (9, prof["modes"][0]))
    meter = req.get("meter") or parsed.get("meter") or [4, 4]
    if isinstance(meter, (int, float)):
        meter = [int(meter), 4]
    num, den = int(meter[0]), int(meter[1] if len(meter) > 1 else 4)
    if den != 4 or num not in K.METERS:
        raise K.SpecError(f"Розмір {num}/{den} поки не підтримується: оберіть 2/4, 3/4, 4/4, 5/4, 6/4 або 7/4.")
    seconds = req.get("seconds") or parsed.get("seconds") or 90
    seconds = float(_clamp(float(seconds), *K.LIMITS["seconds"]))
    energy = float(_clamp(float(req.get("energy") if req.get("energy") is not None else parsed.get("energy", 0.75)), 0.1, 1.0))
    complexity = float(_clamp(float(req.get("complexity") if req.get("complexity") is not None else parsed.get("complexity", 0.55)), 0.0, 1.0))
    human = float(_clamp(float(req.get("humanize") if req.get("humanize") is not None else 0.5), 0.0, 1.0))
    exclude = sorted(set((req.get("exclude") or []) + parsed.get("exclude", [])) & set(K.ROLES))
    title = (str(req.get("title") or "").strip() or prof["name"])[: K.LIMITS["title"]]
    return {"profile_id": pid, "profile": prof, "seed": seed, "bpm": bpm, "tonic": tonic, "mode": mode, "meter": [num, 4], "seconds": seconds,
            "energy": energy, "complexity": complexity, "humanize": human, "exclude": exclude, "title": title, "prompt": text,
            "pump": bool(req.get("pump", True)), "parsed": parsed}


def plan(req: dict) -> dict:
    r = resolve(req)
    prof = r["profile"]
    rng = random.Random(r["seed"])
    bpb = r["meter"][0]
    bars = F.bars_for(r["seconds"], r["bpm"], bpb)
    bars = int(_clamp(bars, *K.LIMITS["bars"]))
    custom = None
    if r["parsed"].get("drops") == 2 and prof.get("form") not in ("club", "bass"):
        custom = PR.FORMS["bass"]
    secs = F.plan_form(prof.get("form", "song"), bars, r["energy"], custom)
    ppq = K.PPQ
    bar = bpb * ppq
    sections = [{**s, "start_tick": s["start_bar"] * bar, "end_tick": (s["start_bar"] + s["bars"]) * bar} for s in secs]
    chords = H.build_chords(secs, prof, r["tonic"], r["mode"], bpb, ppq, rng, req.get("locked_chords"))
    total = bars * bar
    return {"schema_version": K.SCHEMA_VERSION, "engine": K.ENGINE_VERSION, "title": r["title"], "seed": r["seed"], "prompt": r["prompt"],
            "genre": r["profile_id"], "genre_name": prof["name"], "arch": prof["arch"], "bpm": r["bpm"], "meter": {"numerator": bpb, "denominator": 4},
            "key": {"tonic": r["tonic"], "mode": r["mode"], "name": T.key_name(r["tonic"], r["mode"])}, "target_seconds": r["seconds"],
            "actual_seconds": round(total / ppq * 60.0 / r["bpm"], 2), "total_ticks": total, "ppq": ppq, "energy": r["energy"], "complexity": r["complexity"],
            "humanize": r["humanize"], "exclude": r["exclude"], "pump": r["pump"], "sections": sections, "chords": chords, "tracks": [], "assets": [],
            "provenance": {"engine": "inkbeat-arranger", "version": K.ENGINE_VERSION, "seed": r["seed"], "profile": r["profile_id"], "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                           "models": [], "fallbacks": []}}


def active_roles(spec: dict, prof: dict) -> dict:
    act = PR.ACTIVE.get(prof.get("form", "song")) or PR.ACTIVE["song"]
    mapping = {"build": "prechorus", "drop": "chorus", "breakdown": "bridge", "prechorus": "build", "chorus": "drop", "bridge": "breakdown"}
    out = {}
    for s in spec["sections"]:
        roles = act.get(s["kind"]) or act.get(mapping.get(s["kind"], ""), []) or act.get("verse", [])
        roles = list(roles)
        if spec["complexity"] < 0.35:
            roles = [r for r in roles if r not in ("counter", "arp", "perc")]
        if prof.get("arp") == "none":
            roles = [r for r in roles if r != "arp"]
        if prof.get("counter") == "none":
            roles = [r for r in roles if r != "counter"]
        out[s["id"]] = [r for r in roles if r not in spec["exclude"]]
    return out


def compose(spec: dict, roles: list[str] | None = None, section_ids: list[str] | None = None, seed: int | None = None) -> list[dict]:
    prof = PR.get(spec["genre"])
    rng = random.Random(seed if seed is not None else spec["seed"])
    C = PT.Ctx(spec, prof, rng)
    keep_drums = roles is not None and "drums" not in roles
    drng = random.Random(spec["seed"] ^ 0x5bd1e995) if keep_drums else rng
    groove = lanes(prof["drums"])
    act = active_roles(spec, prof)
    want = [r for r in K.ROLES if (roles is None or r in roles) and r not in spec["exclude"]]
    notes = {r: [] for r in K.ROLES}
    memory: dict = {}
    cmem: dict = {}
    pick = random.Random(spec["seed"]).randrange(0, 8) if keep_drums else rng.randrange(0, 8)
    secs = spec["sections"]
    lo, hi = LEAD_RANGE.get(prof["lead"], (62, 82))
    for i, s in enumerate(secs):
        nxt = secs[i + 1] if i + 1 < len(secs) else None
        here = act[s["id"]]
        inside = section_ids is None or s["id"] in section_ids
        C.rng, saved = drng, C.rng
        drum_notes = PT.drums(C, s, nxt, groove, pick + (1 if s["kind"] in ("chorus", "drop") else 0))
        C.rng = saved
        if "drums" in here and "drums" in want and inside:
            notes["drums"] += drum_notes
        elif "drums" not in here:
            C.kicks.update({s["start_bar"] + b: [] for b in range(s["bars"])})
        if not inside:
            continue
        if "perc" in here and "perc" in want:
            notes["perc"] += PT.perc(C, s, groove)
        if "bass" in here and "bass" in want:
            notes["bass"] += PT.bass(C, s, prof["bass"])
        if "chords" in here and "chords" in want:
            notes["chords"] += PT.chords(C, s, prof["chords"])
        if "pad" in here and "pad" in want:
            notes["pad"] += PT.pad(C, s)
        if "arp" in here and "arp" in want:
            notes["arp"] += PT.arp(C, s, prof["arp"])
        lead_here = []
        if "lead" in here and ("lead" in want or "counter" in want):
            reg = 12 if s["kind"] in ("chorus", "drop") and s.get("index", 1) >= 3 and hi + 12 <= 96 and prof["lead"] not in ("theme",) else 0
            lead_here = PT.melody(C, s, prof["lead"], lo, hi, memory, 0)
            if reg and lead_here:
                lead_here = [[a, b, p + 12 if p + 12 <= hi + 7 else p, v] for a, b, p, v in lead_here]
            if "lead" in want:
                notes["lead"] += lead_here
        if "counter" in here and "counter" in want:
            notes["counter"] += PT.counter(C, s, prof["counter"], lead_here)
        if "fx" in here and "fx" in want:
            notes["fx"] += PT.fx(C, s, nxt)
    out = []
    for r in want:
        ns = PT.humanize(C, notes[r], r)
        ns = _clean(ns, r, spec["total_ticks"], spec["ppq"])
        out.append({"role": r, "notes": ns})
    return out


def _clean(ns: list, role: str, total: int, ppq: int) -> list:
    ns = [n for n in ns if 0 <= n[0] < total and n[1] > 0]
    ns.sort(key=lambda n: (n[0], n[2]))
    seen = {}
    for n in ns:
        k = (n[0] // 4, n[2])
        if k not in seen or seen[k][3] < n[3]:
            seen[k] = n
    ns = sorted(seen.values(), key=lambda n: (n[0], n[2]))
    if role in ("bass", "lead"):
        for i in range(len(ns) - 1):
            j = i + 1
            while j < len(ns) and ns[j][0] == ns[i][0]:
                j += 1
            if j < len(ns) and ns[i][0] + ns[i][1] > ns[j][0]:
                ns[i][1] = max(10, ns[j][0] - ns[i][0] - 4)
    return [[int(a), int(b), int(c), int(d)] for a, b, c, d in ns]


def generate(req: dict) -> dict:
    spec = plan(req)
    prof = PR.get(spec["genre"])
    overrides = req.get("instruments") or {}
    parts = compose(spec)
    tracks = []
    for p in parts:
        r = p["role"]
        if not p["notes"]:
            continue
        inst = dict(overrides.get(r) or prof["inst"][r])
        mix = dict(MP.ROLE_MIX[r])
        tid = f"arr_{r}"
        tracks.append({"id": tid, "role": r, "name": K.ROLE_NAMES[r], "color": K.ROLE_COLORS[r], "instrument_ref": inst,
                       "notes": [{"id": f"{tid}_{i}", "start_tick": n[0], "duration_tick": n[1], "pitch": n[2], "velocity": n[3]} for i, n in enumerate(p["notes"])],
                       "fx": MP.chain(r, prof["arch"], inst), "mix": {"vol": mix["vol"], "pan": mix["pan"]},
                       "sends": {"bus_rev": mix["rev"], "bus_dly": mix["dly"]}, "automation": MP.automation(spec, r, prof["arch"]), "glide": r == "bass" and str(prof["bass"]).startswith("808")})
    spec["tracks"] = tracks
    spec["buses"] = MP.buses(prof["arch"])
    spec["master_fx"] = MP.master()
    spec["warnings"] = K.validate(spec)
    spec["report"] = quality_report(spec)
    return spec


def quality_report(spec: dict) -> dict:
    ppq = spec["ppq"]
    bar = spec["meter"]["numerator"] * ppq
    rep = {"tracks": {}, "repetition": {}, "issues": []}
    for t in spec["tracks"]:
        ns = t["notes"]
        bars_with = {n["start_tick"] // bar for n in ns}
        pitches = [n["pitch"] for n in ns]
        rep["tracks"][t["role"]] = {"notes": len(ns), "bars": len(bars_with), "range": [min(pitches), max(pitches)] if pitches else None}
        if t["role"] in ("lead", "bass", "chords"):
            sig = {}
            for n in ns:
                b = n["start_tick"] // bar
                sig.setdefault(b // 4, []).append((n["start_tick"] % (4 * bar), n["pitch"]))
            uniq = len({tuple(v) for v in sig.values()})
            rep["repetition"][t["role"]] = {"phrases": len(sig), "unique": uniq}
            if len(sig) >= 6 and uniq <= 1:
                rep["issues"].append(f"{t['role']}: однакові 4-тактові фрази на всю пісню")
    roles = {t["role"] for t in spec["tracks"]}
    for need in ("bass", "chords"):
        if need not in roles and need not in spec["exclude"]:
            rep["issues"].append(f"немає партії {need}")
    return rep
