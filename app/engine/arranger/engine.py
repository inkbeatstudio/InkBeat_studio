from __future__ import annotations

import random
import zlib
import time

from . import beatbook as BB
from . import hands as HA
from . import basslines as BL
from . import beatriff as BR
from . import candy as CY
from . import contracts as K
from . import form as F
from . import genremodel as GM
from . import harmony as H
from . import fusion as FU
from . import mixplan as MP
from . import shape as SH
from . import mood as MD
from . import parts as PT
from . import perform as PF
from . import profiles as PR
from . import prompt as PP
from . import stage as SG
from . import story as ST
from . import soundprint as SP
from . import theory as T
from .grooves import lanes, mutate

LEAD_RANGE = {"trap": (58, 77), "ballad": (59, 78), "theme": (53, 74), "oriental": (59, 79), "phonk": (58, 77), "rock": (58, 79), "soul": (58, 77),
              "folk": (60, 79), "latin": (60, 79), "hypno": (57, 76), "anthem": (62, 81), "hook": (60, 79), "pop": (60, 79)}
LIFT_TOP = 84


def _clamp(x, lo, hi):
    return max(lo, min(hi, x))


def resolve(req: dict) -> dict:
    text = str(req.get("prompt") or "")[: K.LIMITS["prompt"]]
    parsed = PP.parse(text)
    seed = int(req.get("seed") if req.get("seed") not in (None, "") else random.randrange(1, 2 ** 31 - 1)) & 0x7FFFFFFF
    surprise = bool(req.get("surprise")) and not PR.has_genre(text) and not (req.get("preset") or req.get("profile"))
    rs = random.Random(seed ^ 0x53555250)
    mixed = [] if surprise else FU.wanted(req)
    pid = rs.choice(sorted(PR.PROFILES)) if surprise else mixed[0] if mixed else PR.match(text, req.get("preset") or req.get("profile"))
    mood = req.get("mood") if req.get("mood") in ("dark", "low", "bright") else MD.parse(text)
    cast = FU.roles(req, mixed)
    prof = FU.profile(pid, mixed[1:], mood, cast)
    way = FU.way(req) if mixed else "blend"
    if way == "turns":
        prof["bpm"] = FU.meet(mixed)
    if surprise:
        req = {**req, "energy": req.get("energy") if req.get("energy") is not None else parsed.get("energy", round(rs.uniform(0.5, 0.95), 2)),
               "complexity": req.get("complexity") if req.get("complexity") is not None else round(rs.uniform(0.35, 0.8), 2)}
    rng = random.Random(seed)
    bpm_given = req.get("bpm") or parsed.get("bpm")
    key_txt = req.get("key") or parsed.get("key")
    want_mode = req.get("mode") or parsed.get("mode")
    if key_txt in (None, "", "auto"):
        rk = random.Random(seed ^ 0x6B657973)
        names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
        if want_mode in ("major", "minor"):
            pool = [k for k in prof["keys"] if k.endswith(want_mode)]
            key_txt = rk.choice(pool) if pool and rk.random() < 0.55 else f"{rk.choice(names)} {want_mode}"
        elif rk.random() < 0.55:
            key_txt = rk.choice(prof["keys"])
        else:
            key_txt = f"{rk.choice(names)} {rk.choice(prof['modes'])}"
    tonic, mode = T.parse_key(key_txt, (9, prof["modes"][0]))
    meter = req.get("meter")
    if parsed.get("meter") and (not meter or list(meter) in ([4, 4], [4])):
        meter = parsed["meter"]
    meter = meter or [4, 4]
    if isinstance(meter, (int, float)):
        meter = [int(meter), 4]
    num, den = int(meter[0]), int(meter[1] if len(meter) > 1 else 4)
    if not ((den == 4 and num in K.METERS) or (den == 8 and num in K.COMPOUND)):
        raise K.SpecError(f"Розмір {num}/{den} поки не підтримується: оберіть 2/4, 3/4, 4/4, 5/4, 7/4, 6/8 або 12/8.")
    if bpm_given:
        bpm = float(bpm_given)
    else:
        bpm = float(rng.randint(*prof["bpm"]))
        if den == 8:
            bpm = round(bpm * (0.93 if num == 6 else 1.2))
    lim = (45, 198) if den == 8 else K.LIMITS["bpm"]
    bpm = float(_clamp(round(bpm, 2), *lim))
    if den == 8:
        bpm = round(bpm / 1.5, 4)
    seconds = req.get("seconds") or parsed.get("seconds") or req.get("default_seconds") or 90
    seconds = float(_clamp(float(seconds), *K.LIMITS["seconds"]))
    energy = float(_clamp(float(req.get("energy") if req.get("energy") is not None else parsed.get("energy", 0.75)), 0.1, 1.0))
    complexity = float(_clamp(float(req.get("complexity") if req.get("complexity") is not None else parsed.get("complexity", 0.55)), 0.0, 1.0))
    human = float(_clamp(float(req.get("humanize") if req.get("humanize") is not None else 0.5), 0.0, 1.0))
    exclude = sorted(set((req.get("exclude") or []) + parsed.get("exclude", [])) & set(K.ROLES))
    title = (str(req.get("title") or "").strip() or prof["name"])[: K.LIMITS["title"]]
    return {"profile_id": pid, "profile": prof, "seed": seed, "bpm": bpm, "tonic": tonic, "mode": mode, "meter": [num, den], "seconds": seconds,
            "energy": energy, "complexity": complexity, "humanize": human, "exclude": exclude, "title": title, "prompt": text, "sound": "light" if req.get("sound") == "light" else "best",
            "pump": bool(req.get("pump", True)), "parsed": parsed, "mood": mood, "fusion": mixed[1:], "fusion_roles": cast, "fusion_way": way}


def plan(req: dict) -> dict:
    r = resolve(req)
    prof = r["profile"]
    rng = random.Random(r["seed"])
    num, den = r["meter"]
    bpb = num // 3 if den == 8 else num
    bars = F.bars_for(r["seconds"], r["bpm"], bpb)
    bars = int(_clamp(bars, *K.LIMITS["bars"]))
    custom = None
    fk = prof.get("form", "song")
    variants = PR.FORM_VARIANTS.get(fk) or [PR.FORMS.get(fk) or PR.FORMS["song"]]
    want = req.get("form_variant")
    free = want is None and req.get("postchorus") is None and not r["parsed"].get("hook_first") and not r["parsed"].get("drops")
    if want is None and r["parsed"].get("hook_first") and fk in PR.HOOK_FIRST:
        want = PR.HOOK_FIRST[fk]
    if want is None:
        want = random.Random(r["seed"] ^ 0x666F726D).randrange(len(variants))
    want = int(want) % len(variants)
    custom = variants[want]
    pc = req.get("postchorus")
    if fk in ("song", "beat") and pc is not False and (pc is True or random.Random(r["seed"] ^ 0x706F7374).random() < 0.35):
        out_ = []
        for k, e in custom:
            out_.append((k, e))
            if k == "chorus":
                out_.append(("postchorus", round(e * 0.9, 2)))
        custom = out_
    if r["parsed"].get("drops") == 2 and fk not in ("club", "bass"):
        custom = PR.FORMS["bass"]
        want = -1
    if bpb == 2 and bars >= 16:
        secs = F.plan_form(prof.get("form", "song"), bars // 2, r["energy"], custom)
        for x in secs:
            x["start_bar"] *= 2
            x["bars"] *= 2
        secs[-1]["bars"] += bars - (secs[-1]["start_bar"] + secs[-1]["bars"])
    else:
        secs = F.plan_form(prof.get("form", "song"), bars, r["energy"], custom)
    learned = GM.form(r["profile_id"], bars, r["energy"], r["seed"]) if free and bpb == 4 and den == 4 else None
    if learned:
        secs, want = F.exact_form(learned), -2
    if den == 4 and not r["parsed"].get("drops"):
        secs = F.exact_form(SH.apply(secs, bars, fk, prof["arch"], r["bpm"], bpb, r["seed"], not free))
    if isinstance(req.get("sections_exact"), list) and req["sections_exact"]:
        secs = F.exact_form(req["sections_exact"][:40])
        bars = sum(x["bars"] for x in secs)
    ppq = K.PPQ
    bar = bpb * ppq
    sections = [{**s, "start_tick": s["start_bar"] * bar, "end_tick": (s["start_bar"] + s["bars"]) * bar} for s in secs]
    locked = req.get("locked_chords")
    rf = req.get("reference")
    if not locked and isinstance(rf, dict) and rf.get("loops") and rf.get("loops_mode") == r["mode"] and bpb == 4:
        lp, rows = rf["loops"], []
        for s in secs:
            row = lp.get({"drop": "chorus", "postchorus": "chorus", "prechorus": "chorus", "build": "chorus"}.get(s["kind"], "verse")) or next(iter(lp.values()))
            rows += [[(s["start_bar"] + b) * bpb, (s["start_bar"] + b + 1) * bpb, (row[b % len(row)][0] + r["tonic"]) % 12, row[b % len(row)][1]] for b in range(s["bars"])]
        rf = dict(rf, chords=rows)
    if not locked and isinstance(rf, dict) and rf.get("chords"):
        from . import reference as REF

        locked = REF.locked_chords(rf, bpb, ppq, bars)
        for c in locked or []:
            c["section"] = next((x["id"] for x in secs if x["start_bar"] * bar <= c["start_tick"] < (x["start_bar"] + x["bars"]) * bar), secs[-1]["id"])
    chords = H.build_chords(secs, prof, r["tonic"], r["mode"], bpb, ppq, rng, locked, FU.harmony(r["profile_id"], r["fusion"], r["fusion_roles"]), r["seed"], r["bpm"], req.get("cycles"))
    total = bars * bar
    spec = {"schema_version": K.SCHEMA_VERSION, "engine": K.ENGINE_VERSION, "title": r["title"], "seed": r["seed"], "prompt": r["prompt"],
            "genre": r["profile_id"], "genre_name": prof["name"], "arch": prof["arch"], "form_variant": want, "bpm": r["bpm"], "meter": {"numerator": bpb, "denominator": 4},
            "key": {"tonic": r["tonic"], "mode": r["mode"], "name": T.key_name(r["tonic"], r["mode"])}, "target_seconds": r["seconds"],
            "actual_seconds": round(total / ppq * 60.0 / r["bpm"], 2), "total_ticks": total, "ppq": ppq, "energy": r["energy"], "complexity": r["complexity"],
            "humanize": r["humanize"], "exclude": r["exclude"], "pump": r["pump"], "sound": r["sound"], "sections": sections, "chords": chords, "tracks": [], "assets": [],
            "provenance": {"engine": "inkbeat-arranger", "version": K.ENGINE_VERSION, "seed": r["seed"], "profile": r["profile_id"], "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                           "models": [], "fallbacks": []}}
    if r["mood"]:
        spec["mood"] = r["mood"]
    if r["fusion"]:
        spec["fusion"] = r["fusion"]
        spec["fusion_way"] = r["fusion_way"]
        if r["fusion_roles"]:
            spec["fusion_roles"] = r["fusion_roles"]
    for k in ("manner", "fit", "ctrls", "cycles", "liking", "midi", "phrase"):
        if req.get(k) and isinstance(req[k], (dict, list)):
            spec[k] = req[k]
    spec = _to_real(spec, num) if den == 8 else spec
    mod = modulation(spec, prof, req, random.Random(r["seed"] ^ 0x4D4F44))
    if mod:
        spec["modulation"] = mod
    return spec


MOD_ARCH = {"pop", "ballad", "rock", "rnb", "folk", "cine", "latin"}


def modulation(spec: dict, prof: dict, req: dict, rng: random.Random) -> dict | None:
    want = req.get("modulate")
    if want is False or str(want).lower() in ("0", "false", "no", "off"):
        return None
    forced = want is True or str(want).lower() in ("1", "true", "yes", "on")
    choruses = [x for x in spec["sections"] if x["kind"] in ("chorus", "drop")]
    if len(choruses) < 2:
        return None
    if not forced and (prof["arch"] not in MOD_ARCH or spec["actual_seconds"] < 90 or rng.random() >= 0.4):
        return None
    last = choruses[-1]
    return {"start_tick": last["start_tick"], "semitones": rng.choice([1, 2, 2]), "section": last["id"]}


def shifted_chords(spec: dict) -> list:
    mod = spec.get("modulation") or {}
    if not mod:
        return spec["chords"]
    out = []
    for c in spec["chords"]:
        if c["start_tick"] >= mod["start_tick"]:
            root = (c["root"] + mod["semitones"]) % 12
            out.append({**c, "root": root, "label": T.chord_label(root, c["kind"])[0] + c["label"][len(T.chord_label(c["root"], c["kind"])[0]):]})
        else:
            out.append(c)
    return out


def _to_real(v: dict, num: int) -> dict:
    s = dict(v)
    k = lambda t: t * 3 // 2
    s["meter"] = {"numerator": num, "denominator": 8}
    s["pulse_bpm"] = v["bpm"]
    s["bpm"] = round(v["bpm"] * 1.5, 2)
    s["total_ticks"] = k(v["total_ticks"])
    s["sections"] = [{**x, "start_tick": k(x["start_tick"]), "end_tick": k(x["end_tick"])} for x in v["sections"]]
    s["chords"] = [{**c, "start_tick": k(c["start_tick"]), "end_tick": k(c["end_tick"])} for c in v["chords"]]
    return s


def _to_virtual(spec: dict) -> dict:
    v = dict(spec)
    k = lambda t: t * 2 // 3
    v["meter"] = {"numerator": spec["meter"]["numerator"] // 3, "denominator": 4}
    v["bpm"] = spec.get("pulse_bpm") or round(spec["bpm"] / 1.5, 3)
    v["total_ticks"] = k(spec["total_ticks"])
    v["sections"] = [{**x, "start_tick": k(x["start_tick"]), "end_tick": k(x["end_tick"])} for x in spec["sections"]]
    v["chords"] = [{**c, "start_tick": k(c["start_tick"]), "end_tick": k(c["end_tick"])} for c in spec["chords"]]
    if spec.get("modulation"):
        v["modulation"] = {**spec["modulation"], "start_tick": k(spec["modulation"]["start_tick"])}
    v["no_swing"] = True
    return v


def _warp(t: int, ppq: int) -> float:
    beat, r = divmod(t, ppq)
    f = r / ppq
    g = f * 4 / 3 if f <= 0.5 else 2 / 3 + (f - 0.5) * 2 / 3
    return (beat + g) * ppq * 1.5


def _unwarp(t: float, ppq: int) -> int:
    beat, r = divmod(t, ppq * 1.5)
    g = r / (ppq * 1.5)
    f = g * 3 / 4 if g <= 2 / 3 else 0.5 + (g - 2 / 3) * 1.5
    return int(round((beat + f) * ppq))


def _warp_notes(ns: list, ppq: int) -> list:
    out = []
    for a, d, p, v in ns:
        st = _warp(a, ppq)
        en = _warp(a + d, ppq)
        out.append([int(round(st)), max(30, int(round(en - st))), p, v])
    return out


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
        idx = s.get("index", 1)
        have = prof.get("inst", {})
        if s["kind"] == "verse" and idx == 1 and spec["complexity"] < 0.75 and len(roles) > 4:
            roles = [r for r in roles if r != "counter"]
        if s["kind"] == "verse" and idx >= 2 and "perc" in have and "perc" not in roles and spec["complexity"] >= 0.35:
            roles.append("perc")
        if s["kind"] in ("chorus", "drop") and idx >= 2:
            for r in ("counter", "perc"):
                if r in have and r not in roles and prof.get(r if r != "perc" else "drums") != "none" and spec["complexity"] >= 0.35:
                    roles.append(r)
        if prof.get("counter") == "none":
            roles = [r for r in roles if r != "counter"]
        if s["kind"] in ("verse", "drop", "postchorus") and "pad" in have and "pad" not in roles and prof["arch"] not in ("rock", "folk") and not _riffy(spec, prof):
            roles.append("pad")
        if _riffy(spec, prof) and s["kind"] in ("intro", "verse", "outro"):
            roles = [r for r in roles if r != "lead"]
        if prof.get("arp") == "twin":
            roles = [r for r in roles if r not in ("arp", "pad")] + (["arp"] if "chords" in roles and s["kind"] != "intro" else []) + (["pad"] if "pad" in roles and s["kind"] in ("bridge", "breakdown") else [])
        out[s["id"]] = [r for r in roles if r not in spec["exclude"]]
    return out


def _riffy(spec: dict, prof: dict) -> bool:
    return bool(prof.get("riff")) and not spec.get("no_riff")


def want_roles(roles: list[str] | None) -> list[str]:
    return list(K.ROLES) if roles is None else list(roles)


def compose(spec: dict, roles: list[str] | None = None, section_ids: list[str] | None = None, seed: int | None = None,
            kicks: list[int] | None = None, heard: list | None = None) -> list[dict]:
    if K.compound(spec):
        v = dict(_to_virtual(spec), virtual_meter=True)
        vk = [_unwarp(t, spec["ppq"]) for t in kicks] if kicks is not None else None
        parts = compose(v, roles, section_ids, seed, vk)
        return [{"role": p["role"], "notes": _clean(_warp_notes(p["notes"], spec["ppq"]), p["role"], spec["total_ticks"], spec["ppq"])} for p in parts]
    prof = FU.of(spec)
    rng = random.Random(seed if seed is not None else spec["seed"])
    C = PT.Ctx(spec, prof, rng)
    if kicks is not None and (roles is None or "drums" not in roles):
        for s in spec["sections"]:
            for b in range(s["bars"]):
                C.kicks[s["start_bar"] + b] = []
        for t in sorted(set(int(x) for x in kicks)):
            if 0 <= t < spec["total_ticks"]:
                C.kicks.setdefault(t // C.bar, []).append(t)
    keep_drums = roles is not None and "drums" not in roles
    drng = random.Random(spec["seed"] ^ 0x5bd1e995) if keep_drums else rng
    groove = mutate(lanes(prof["drums"], spec["bpm"], spec["meter"]["numerator"] if spec["meter"]["denominator"] == 4 and not spec.get("virtual_meter") else 0, spec["seed"]), random.Random(spec["seed"] ^ 0x67726F6F), prof.get("drums"))
    mixed = groove
    if prof.get("hats") and prof["hats"] != prof["drums"] and C.steps() == 16 and not spec.get("virtual_meter"):
        mixed = FU.groove(groove, lanes(prof["hats"], spec["bpm"], 4, spec["seed"]))
    turn = FU.turns(spec, prof, lambda name: mutate(lanes(name, spec["bpm"], 4, spec["seed"]), random.Random(spec["seed"] ^ 0x67726F6F), name)) if C.steps() == 16 and not spec.get("virtual_meter") else {}
    whole = prof
    C.riff_seed = seed if seed is not None and "chords" in want_roles(roles) else spec["seed"]
    C.reply_seed = seed if seed is not None and "lead" in want_roles(roles) else spec["seed"]
    C.riff_plucked = BR.plucked(next((t.get("instrument_ref") for t in spec.get("tracks") or [] if t.get("role") == "chords"), None) or _pick_inst(prof, "chords", spec["seed"]))
    given = {t.get("role"): t.get("instrument_ref") for t in spec.get("tracks") or []}
    if turn:
        given = {}
    C.refs = {r: given.get(r) or _pick_inst(prof, r, spec["seed"]) for r in ("chords", "pad", "arp", "counter") if prof["alts"].get(r)}
    C.bass_seed = seed if seed is not None and "bass" in want_roles(roles) else spec["seed"]
    beat = _riffy(spec, prof) and C.steps() == 16
    C.human_drums = bool(groove.get("human")) and not groove.get("book")
    act = active_roles(spec, prof)
    want = [r for r in K.ROLES if (roles is None or r in roles) and r not in spec["exclude"]]
    notes = {r: [] for r in K.ROLES}
    memory: dict = {}
    tale = ST.plan(spec, prof)
    cmem: dict = {}
    pick = random.Random(spec["seed"]).randrange(0, 8) if keep_drums else rng.randrange(0, 8)
    secs = spec["sections"]
    mood = spec.get("mood")
    lo, hi = MD.span(*LEAD_RANGE.get(prof["lead"], (62, 82)), mood)
    fx_inst = next((t.get("instrument_ref") for t in spec.get("tracks") or [] if t.get("role") == "fx"), None) or spec.get("fx_inst") or _plain(_pick_inst(prof, "fx", spec["seed"]), spec)
    fx_kind = PT.fx_kind(fx_inst)
    fx_kit = CY.is_kit(fx_inst) and not spec.get("virtual_meter")
    for i, s in enumerate(secs):
        nxt = secs[i + 1] if i + 1 < len(secs) else None
        if turn:
            prof, groove = turn[s["id"]]
            act[s["id"]] = active_roles(dict(spec, sections=[s]), prof)[s["id"]]
            mixed = groove
            C.p = prof
            C.human_drums = bool(groove.get("human")) and not groove.get("book")
            C.swing = 0.0 if spec.get("no_swing") else float(prof.get("swing") or 0.0)
            beat = _riffy(spec, prof)
            lo, hi = MD.span(*LEAD_RANGE.get(prof["lead"], (62, 82)), mood)
        here = act[s["id"]]
        inside = section_ids is None or s["id"] in section_ids
        C.rng, saved = drng, C.rng
        drum_notes = PT.drums(C, s, nxt, mixed if s["kind"] in ("chorus", "drop", "postchorus", "prechorus", "build") or s.get("index", 1) >= 2 else groove, pick + (1 if s["kind"] in ("chorus", "drop", "postchorus") else 0))
        C.rng = saved
        if "drums" in here and "drums" in want and inside:
            notes["drums"] += drum_notes
        elif "drums" not in here:
            C.kicks.update({s["start_bar"] + b: [] for b in range(s["bars"])})
        if not inside:
            continue
        if "perc" in here and "perc" in want:
            notes["perc"] += PT.perc(C, s, groove)

        def voice(s=s, here=here):
            if "lead" not in here or not ("lead" in want or "counter" in want):
                return []
            reg = 12 if s["kind"] in ("chorus", "drop") and s.get("index", 1) >= 3 and prof["lead"] not in ("theme",) and mood not in ("dark", "low") else 0
            got = BR.answer(C, s, lo, hi, [n for n in notes["chords"] if n[0] >= s["start_bar"] * C.bar]) if beat else PT.melody(C, s, prof["lead"], lo, hi, memory, 0)
            if reg and got and max(n[2] for n in got) + 12 <= LIFT_TOP:
                got = [[a, b, p + 12, v] for a, b, p, v in got]
            return got

        early = not beat and BL.on(C, prof["bass"])
        lead_here = voice() if early else []
        if "bass" in here and "bass" in want:
            ear = lead_here or [n for n in heard or [] if s["start_tick"] <= n[0] < s["end_tick"]]
            notes["bass"] += BL.line(C, s, prof["bass"], ear, drum_notes) or PT.bass(C, s, prof["bass"])
        if "chords" in here and "chords" in want:
            if _riffy(spec, prof) and C.steps() == 16:
                played = BR.chords(C, s)
            else:
                played = PT.follow_chords(C, s, PT.chords(C, s, prof["chords"]))
                if C.human > 0 and C.complexity >= 0.3 and not spec.get("virtual_meter"):
                    played = HA.phrase(C, s, played, prof["chords"], C.refs["chords"], nxt is None or nxt["kind"] in ("chorus", "drop"))
            if prof["chords"] in HA.RING:
                played = HA.ring(C, played, C.refs["chords"], s["end_tick"])
            notes["chords"] += played
        if "pad" in here and "pad" in want:
            notes["pad"] += PT.pad(C, s)
        if prof.get("arp") == "twin" and "arp" in here and "arp" in want:
            notes["arp"] += _twin(C, [n for n in notes["chords"] or heard_chords(spec, s) if s["start_tick"] <= n[0] < s["end_tick"]], s)
        elif "arp" in here and "arp" in want:
            notes["arp"] += PT.follow_chords(C, s, PT.arp(C, s, prof["arp"]))
        if not early:
            lead_here = voice()
        if lead_here:
            if "lead" in want:
                notes["lead"] += lead_here
        if "counter" in here and "counter" in want:
            notes["counter"] += PT.counter(C, s, prof["counter"], lead_here)
            if (s["id"] == tale["last"] or s["kind"] in ("chorus", "drop") and s.get("index", 1) >= 2) and not _riffy(spec, prof) and prof["arch"] in SINGING and C.complexity >= 0.35:
                low = ST.thirds(C, s, lead_here)
                if len(low) >= 6:
                    notes["counter"] = [n for n in notes["counter"] if n[0] < s["start_bar"] * C.bar] + low
        if fx_kit:
            if "fx" in want:
                notes["fx"] += CY.section(C, s, nxt, secs[i - 1] if i > 0 else None, prof)
        elif "fx" in here and "fx" in want:
            notes["fx"] += PT.fx(C, s, nxt, secs[i - 1] if i > 0 else None, fx_kind)
    prof = whole
    C.p = whole
    if mood:
        for r in ("chords", "pad", "arp", "counter"):
            if not (r == "chords" and _riffy(spec, prof)):
                notes[r] = MD.fold(notes[r], r, mood)
    sung = [n[0] for n in notes["lead"]] or [n[0] for n in heard or []]
    _events(C, prof, secs, notes, want, section_ids, sung)
    if "drums" in want:
        _replies(C, prof, secs, notes, sung, section_ids)
    ST.tell(C, notes, want, tale, _cut, section_ids)
    out = []
    mod = spec.get("modulation") or {}
    for r in want:
        ns = notes[r]
        if mod and r not in ("drums", "perc") and not (r == "fx" and fx_kit):
            ns = [[a, b, p + mod["semitones"] if a >= mod["start_tick"] else p, v] for a, b, p, v in ns]
        ns = PT.humanize(C, ns, r)
        if r == "drums":
            ns = PT.choke(ns, spec["ppq"])
            C.kick_times = sorted({n[0] for n in ns if n[2] == 36})
        ns = _clean(ns, r, spec["total_ticks"], spec["ppq"])
        if section_ids is not None:
            spans = [(x["start_tick"], x["end_tick"]) for x in secs if x["id"] in section_ids]
            ns = [n for n in ns if any(a0 <= n[0] < b0 for a0, b0 in spans)]
        out.append({"role": r, "notes": ns})
    return out


def heard_chords(spec: dict, s: dict) -> list:
    t = next((t for t in spec.get("tracks") or [] if t.get("role") == "chords"), None)
    return [[n["start_tick"], n["duration_tick"], n["pitch"], n["velocity"]] for n in (t or {}).get("notes") or [] if s["start_tick"] <= n["start_tick"] < s["end_tick"]]


def _twin(C, rows: list, s: dict) -> list:
    rng = random.Random(f"{C.spec['seed']}:twin:{s['start_bar']}")
    late: dict = {}
    out = []
    for a, d, p, v in rows:
        if a not in late:
            late[a] = rng.randrange(0, max(2, C.ppq // 40)), rng.randrange(-8, 9)
        out.append([a + late[a][0], max(30, d - late[a][0]), p, max(30, min(127, v + late[a][1]))])
    return out


SINGING = ("pop", "rock", "ballad", "folk", "rnb", "house", "synthwave", "latin", "afro")
CALM_FORMS = ("ballad", "cine", "chill")
ACOUSTIC = ("rock", "folk", "ballad", "pop", "cine", "latin", "afro", "rnb")


def _cut(ns: list, a: int, b: int) -> list:
    out = []
    for n in ns:
        if a <= n[0] < b:
            continue
        if n[0] < a < n[0] + n[1]:
            n = [n[0], max(30, a - n[0]), n[2], n[3]]
        out.append(n)
    return out


def _events(C, prof: dict, secs: list, notes: dict, want: list, section_ids, sung: list) -> None:
    form = prof.get("form", "song")
    ppq, bar, s16 = C.ppq, C.bar, C.s16
    rng = random.Random(C.spec["seed"] ^ 0x2545F491)
    for i, s in enumerate(secs):
        if section_ids is not None and s["id"] not in section_ids:
            continue
        nxt = secs[i + 1] if i + 1 < len(secs) else None
        a = s["start_bar"] * bar
        end = a + s["bars"] * bar
        if nxt and s["kind"] in ("build", "prechorus") and nxt["kind"] in ("drop", "chorus") and form not in CALM_FORMS and s["bars"] >= 4:
            club = form in ("club", "bass")
            gap = ppq if club else ppq // 2
            for r in want:
                if r == "fx" or (r == "drums" and not club):
                    continue
                notes[r] = _cut(notes[r], end - gap, end)
        if nxt and nxt["kind"] in ("chorus", "drop") and s["kind"] in ("verse", "bridge", "breakdown") and s["bars"] >= 4 and C.complexity >= 0.3 and C.steps() == 16 and not _riffy(C.spec, prof):
            brk = random.Random(f"{C.spec['seed']}:breath:{s['start_bar']}")
            if brk.random() < (0.3 if form in CALM_FORMS else 0.6):
                hole = 2 * s16 if form in CALM_FORMS else brk.choice([2 * s16, ppq])
                for r in ("bass", "chords", "pad", "arp"):
                    if r in want:
                        notes[r] = _cut(notes[r], end - hole, end)
        if s["kind"] in ("chorus", "drop") and i and secs[i - 1]["kind"] not in ("chorus", "drop"):
            for r in ("chords", "bass"):
                if r in want:
                    notes[r] = [[n[0], n[1], n[2], min(122, n[3] + 7)] if a <= n[0] < a + s16 // 2 else n for n in notes[r]]
        if _riffy(C.spec, prof) and s["kind"] == "verse" and s.get("index", 1) >= 2 and s["bars"] >= 8 and rng.random() < 0.4:
            hole = 2 * bar
            if "bass" in want:
                notes["bass"] = _cut(notes["bass"], a, a + hole)
            if "drums" in want:
                notes["drums"] = [n for n in notes["drums"] if not (a <= n[0] < a + hole) or n[2] in (42, 44, 46)]
        if nxt and _riffy(C.spec, prof) and s["kind"] == "verse" and nxt["kind"] in ("chorus", "drop") and s["bars"] >= 4 and rng.random() < 0.8:
            hole = rng.choice([ppq, ppq, 2 * ppq])
            for r in ("bass", "pad", "perc"):
                if r in want:
                    notes[r] = _cut(notes[r], end - hole, end)
            if "drums" in want:
                notes["drums"] = [n for n in notes["drums"] if not (end - hole <= n[0] < end) or n[2] in (38, 39, 40, 46)]
        if "drums" in want and s["kind"] not in ("intro", "outro") and s["bars"] >= 12 and s["energy"] >= 0.5:
            acoustic = prof["arch"] in ACOUSTIC
            for b in range(8, s["bars"], 8):
                t1 = a + b * bar
                if t1 >= end - bar:
                    continue
                t0 = t1 - ppq
                kept = [n for n in notes["drums"] if not (t0 <= n[0] < t1) or n[2] in (35, 36)]
                if len(kept) == len(notes["drums"]) and not any(t0 - 3 * bar <= n[0] < t1 for n in notes["drums"]):
                    continue
                notes["drums"] = kept
                if sum(t0 <= t < t1 for t in sung) >= 3:
                    notes["drums"].append([t1 - 2 * s16, s16, 38, 84])
                    continue
                if C.steps() == 16 and prof.get("drums") in BB.BOOK:
                    for k, nt, v in BB.fill(prof["drums"], rng, False)[1]:
                        if k >= 12:
                            notes["drums"].append([t0 + (k - 12) * s16, s16, nt, int(v * 0.95)])
                    if acoustic:
                        notes["drums"].append([t1, ppq * 2, 49, 92])
                    continue
                seq = rng.choice([[38, 38, 47, 45], [50, 47, 45, 43], [38, 47, 38, 43]]) if acoustic else rng.choice([[38, 38, 38, 38], [39, 39, 38, 38], [38, 0, 38, 38]])
                for k, nt in enumerate(seq):
                    if nt:
                        notes["drums"].append([t0 + k * s16, s16, nt, 72 + 9 * k])
                if acoustic:
                    notes["drums"].append([t1, ppq * 2, 49, 92])


def _replies(C, prof: dict, secs: list, notes: dict, sung: list, section_ids) -> None:
    if prof["arch"] not in ACOUSTIC + ("house",) or not sung or C.steps() != 16 or C.complexity < 0.35:
        return
    rng = random.Random(C.spec["seed"] ^ 0x51A7)
    s16, bar = C.s16, C.bar
    hit = {(n[0] + s16 // 2) // s16 for n in notes["drums"] if n[2] not in (42, 44, 46, 51)}
    for s in secs:
        if section_ids is not None and s["id"] not in section_ids or s["kind"] in ("intro", "outro") or s["energy"] < 0.45:
            continue
        a = s["start_bar"] * bar
        if not any(a <= n[0] < a + bar for n in notes["drums"]):
            continue
        for b in range(3, s["bars"], 4):
            if (b + 1) % 8 == 0:
                continue
            z = a + (b + 1) * bar
            if any(z - 4 * s16 <= t < z for t in sung) or not any(z - 2 * bar <= t < z for t in sung) or rng.random() > 0.65:
                continue
            opts = [((-3, 38, 46), (-1, 38, 66)), ((-4, 38, 44), (-3, 38, 50), (-1, 36, 88)), ((-3, 36, 84), (-2, 38, 60))]
            if prof.get("drums") in BB.LIVE:
                opts.append(((-2, 47, 74), (-1, 45, 82)))
            seq = rng.choice(opts)
            for k, p, v in seq:
                if (z + k * s16) // s16 not in hit:
                    notes["drums"].append([z + k * s16, s16, p, v])


def _clean(ns: list, role: str, total: int, ppq: int) -> list:
    ns = [[n[0], min(n[1], total - n[0]), n[2], n[3]] for n in ns if 0 <= n[0] < total and n[1] > 0]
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
    if role not in ("drums", "perc"):
        nxt, keep = {}, []
        for n in reversed(ns):
            k = nxt.get(n[2])
            if k is not None and k - n[0] < 60:
                continue
            if k is not None and n[0] + n[1] > k - 30:
                n[1] = k - n[0] - 30
            nxt[n[2]] = n[0]
            keep.append(n)
        ns = keep[::-1]
    return [[int(a), int(b), int(c), int(d)] for a, b, c, d in ns]


CANDIDATES = {"fast": 1, "studio": 6, "ultimate": 14}
AUDIO_TOP = {"fast": 0, "studio": 2, "ultimate": 3}
EAR_TOP = {"fast": 0, "studio": 4, "ultimate": 8}
AUDIO_WEIGHT = 0.5
AUDIO_WORKERS = 3


FIT_WEIGHT = 0.3


def generate_best(req: dict, pool: list | None = None, candidates: int | None = None, audio: bool = True, progress=None) -> dict:
    from . import novelty as NV
    from . import taste as TS

    quality = str(req.get("quality") or "studio")
    n = max(1, min(32, int(candidates or CANDIDATES.get(quality, 4))))
    base = plan(req)["seed"]
    tried, all_ = [], []
    prof = TS.load() if req.get("taste", True) else None
    from . import manner as MN
    from . import originality as OR

    spare = 3 if n == 1 and req.get("seed") in (None, "") else 0
    for i in range(n + spare):
        if progress and i:
            progress(0.5 * i / (n + spare), f"Складаю й порівнюю {n} варіанти композиції…")
        spec = generate(dict(req, seed=(base + i * 104729) & 0x7FFFFFFF))
        spec["originality"] = OR.check(spec)
        same = spec["originality"]["matches"]
        if i and i >= n and not all_[-1][0]["originality"]["matches"]:
            break
        sc = NV.score(spec, pool or [])
        if same:
            sc = dict(sc, total=round(sc["total"] - 0.5, 4))
        fv = MN.fit(spec) if n > 1 else None
        if fv is not None:
            sc = dict(sc, total=round(sc["total"] + FIT_WEIGHT * fv, 4), fit=fv)
        tv = TS.score(spec, prof) if prof is not None and n > 1 else None
        if tv is not None:
            sc = dict(sc, total=round(sc["total"] + TS.WEIGHT * tv, 4), taste=tv)
        tried.append({"seed": spec["seed"], "total": sc["total"], "hook": sc["hook"], "novelty": sc["novelty"], **({"taste": tv} if tv is not None else {})})
        all_.append((spec, sc))
    from . import registry as RG

    common = RG.shared([OR.fingerprint(sp) for sp, _ in all_])
    if common:
        for i, m in enumerate(common):
            all_[i][0]["originality"]["shared"] = m
            if m:
                all_[i] = (all_[i][0], dict(all_[i][1], total=round(all_[i][1]["total"] - 0.5, 4)))
                tried[i]["total"] = all_[i][1]["total"]
    best = max(all_, key=lambda x: x[1]["total"])
    heard = []
    k = min(len(all_), AUDIO_TOP.get(quality, 2)) if audio else 0
    if k >= 2:
        from . import audio_score as AS

        top = sorted(all_, key=lambda x: -x[1]["total"])[:k]
        import os
        import threading
        from concurrent.futures import ThreadPoolExecutor

        lock = threading.Lock()
        done = [0]
        msg = lambda: f"Порівнюю звучання найкращих варіантів: {min(k, done[0] + 1)} з {k}…"

        def stop():
            if not progress:
                return False
            try:
                with lock:
                    progress(0.5 + 0.5 * done[0] / k, msg())
            except BaseException:
                return True
            return False

        def one(sp):
            try:
                r = AS.score_spec(sp, cancel=stop, sr=AS.SR if quality == "ultimate" else AS.QUICK_SR)
            except Exception:
                r = None
            with lock:
                done[0] += 1
            return r

        if progress:
            progress(0.5, msg())
        workers = max(1, min(k, AUDIO_WORKERS, (os.cpu_count() or 2) // 2))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            res = list(ex.map(one, [sp for sp, _ in top]))
        if any(r is None for r in res):
            res = []
        if res:
            final = [(1 - AUDIO_WEIGHT) * sc["total"] + AUDIO_WEIGHT * float(r["score"]) for (_, sc), r in zip(top, res)]
            j = max(range(k), key=lambda i: final[i])
            best = top[j]
            for (sp, _), r, f in zip(top, res, final):
                heard.append({"seed": sp["seed"], "final": round(f, 4), **{key: float(v) for key, v in r.items() if key in ("score", "clarity", "low_end", "tilt", "contrast", "headroom", "peak")}})
    judged = _judged(all_, top if heard else [], heard, best, quality, progress) if audio and len(all_) > 1 else None
    if judged:
        best = judged[0]
    spec, sc = best
    for (sp, _), r in zip(top if heard else [], res if heard else []):
        if sp is spec and r.get("loud"):
            spec["audio_probe"] = {"sig": r["probe"], "loud": r["loud"], "crest": r.get("crest")}
    spec["selection"] = {"candidates": tried, "chosen": spec["seed"], "hook": sc["hook"], "novelty": sc["novelty"], "contour": sc["contour"]}
    if "taste" in sc:
        spec["selection"]["taste"] = sc["taste"]
    if judged:
        spec["selection"]["ear"] = judged[1]
    if heard:
        spec["selection"]["audio"] = heard
        pk = next((h["peak"] for h in heard if h["seed"] == spec["seed"]), 0.0)
        if pk > 0.98:
            import math

            spec["master_vol"] = round(20 * math.log10(0.89 / pk), 1)
    spec["signature"] = sc["sig"]
    if audio and req.get("producer", True) is not False:
        from .. import producer as PD

        PD.improve(spec, quality, {r for r in ("lead", "chords") if (req.get("instruments") or {}).get(r)} | ({"lead"} if PP.parse(str(req.get("prompt") or "")).get("voice") or req.get("voice") else set()),
                   (lambda f, m=None: progress(1.0, m or "Автопродюсер слухає композицію…")) if progress else None)
    return spec


def _judged(all_: list, top: list, heard: list, best: tuple, quality: str, progress=None) -> tuple | None:
    k = min(len(all_), EAR_TOP.get(quality, 4))
    if k < 2:
        return None
    from .. import ear as EA

    if not EA.ready():
        return None
    base = {id(sp): h["final"] for (sp, _), h in zip(top, heard)}
    rows = [best] + [x for x in sorted(all_, key=lambda x: -x[1]["total"]) if x[0] is not best[0]][: k - 1]

    def stop():
        try:
            if progress:
                progress(1.0, msg)
        except BaseException:
            return True
        return False

    msg = f"Слухач порівнює {k} найкращих варіантів…"
    got = EA.compare([sp for sp, _ in rows], stop, lambda f: progress(1.0, msg) if progress else None)
    if not got:
        return None
    pts = EA.points(got)
    final = [(base.get(id(sp), sc["total"]) + sc["total"]) / 2 + p for (sp, sc), p in zip(rows, pts)]
    j = max(range(len(rows)), key=lambda i: final[i])
    return rows[j], [{"seed": sp["seed"], "final": round(f, 4), **g} for (sp, _), g, f in zip(rows, got, final)]


def _voice_id(ref: dict) -> tuple:
    return ref.get("engine"), ref.get("program"), ref.get("preset"), ref.get("kit"), tuple(ref.get("pack") or ())


def _voice(prof: dict, voice: str, seed: int) -> dict:
    bank = PR.VOICES[voice]
    mine = {_voice_id(a) for a in (prof.get("alts") or {}).get("lead") or [prof["inst"]["lead"]]}
    bank = [a for a in bank if _voice_id(a) in mine] or bank
    return dict(bank[random.Random(f"{seed}:voice").randrange(len(bank))])


def _plain(ref: dict, spec: dict) -> dict:
    return {k: v for k, v in ref.items() if k != "pack"} if spec.get("sound") == "light" and ref.get("pack") and ref.get("engine") == "synth" else ref


def _pick_inst(prof: dict, role: str, seed: int) -> dict:
    import zlib

    alts = (prof.get("alts") or {}).get(role)
    if not alts:
        return prof["inst"][role]
    k = zlib.crc32(f"{seed}:{role}".encode())
    if role == "lead" and "chords" in prof.get("inst", {}):
        busy = _voice_id(_pick_inst(prof, "chords", seed))
        alts = [a for a in alts if _voice_id(a) != busy] or alts
    if role == "arp" and "lead" in prof.get("inst", {}):
        busy = _voice_id(_pick_inst(prof, "lead", seed))
        alts = [a for a in alts if _voice_id(a) != busy] or alts
    return alts[k % len(alts)]


def generate(req: dict) -> dict:
    spec = plan(req)
    prof = FU.of(spec)
    overrides = dict(req.get("instruments") or {})
    voice = req.get("voice") or PP.parse(str(req.get("prompt") or "")[: K.LIMITS["prompt"]]).get("voice")
    if voice in PR.VOICES:
        overrides.setdefault("lead", _voice(prof, str(voice), spec["seed"]))
    if overrides.get("fx"):
        spec["fx_inst"] = overrides["fx"]
    if ((req.get("reference") or {}).get("lines") or {}).get("lead"):
        spec["no_riff"] = True
    parts = compose(spec)
    SG.polish(spec, parts, str(prof.get("drums") or ""))
    tracks = []
    owned = FU.split(spec)
    rows = []
    for p in parts:
        if owned and p["role"] != "fx":
            for i, (g, spans) in enumerate(owned.items()):
                mine = [n for n in p["notes"] if any(a <= n[0] < b for a, b in spans)]
                rows.append((p["role"], mine, FU.MD.profile(g, spec.get("mood")), i, spans))
        else:
            rows.append((p["role"], p["notes"], prof, 0, None))
    for r, notes, own, order, spans in rows:
        if not notes:
            continue
        twin = own.get("arp") == "twin"
        inst = dict(overrides.get(r) or (overrides.get("chords") if r == "arp" and twin else None) or _plain(_pick_inst(own, r, spec["seed"]), spec))
        if r == "perc" and inst.get("engine") == "kit" and not inst.get("pk"):
            main = overrides.get("drums") or own["inst"]["drums"]
            if main.get("engine") == "kit" and main.get("pk"):
                inst.update({k: main[k] for k in ("pk", "pro") if main.get(k)})
        if inst.get("engine") == "kit" and "take" not in inst:
            inst["take"] = zlib.crc32(f"{spec['seed']}:kit".encode()) % 60
        mix = dict(MP.ROLE_MIX[r])
        if twin and r in ("chords", "arp"):
            mix = dict(MP.ROLE_MIX["chords"], pan=-0.8 if r == "chords" else 0.8)
        tid = f"arr_{r}" + (f"_{order + 1}" if order else "")
        tracks.append({"id": tid, "role": r, "name": K.ROLE_NAMES[r] + (f" {order + 1}" if order else ""), "color": K.ROLE_COLORS[r], "instrument_ref": inst,
                       "notes": [{"id": f"{tid}_{i}", "start_tick": n[0], "duration_tick": n[1], "pitch": n[2], "velocity": n[3]} for i, n in enumerate(notes)],
                       "fx": MP.chain("chords" if r == "arp" and twin else r, own["arch"], inst), "mix": {"vol": mix["vol"], "pan": mix["pan"]},
                       "sends": {"bus_rev": mix["rev"], "bus_room": MP.room_send(r, own["arch"]), "bus_dly": mix["dly"]}, "automation": MP.automation(spec, r, own["arch"], own.get(r) if r in ("bass", "chords", "lead") else None), "glide": r == "bass" and str(own["bass"]).startswith("808")})
        if spans:
            tracks[-1]["spans"] = [list(x) for x in spans]
            tracks[-1]["turn"] = order
    spec["tracks"] = tracks
    spec["role_targets"] = {**MP.targets(prof["arch"], _riffy(spec, prof)), "fx": SG.level(prof["arch"])}
    if prof.get("arp") == "twin":
        spec["role_targets"]["arp"] = spec["role_targets"]["chords"]
    if isinstance(req.get("reference"), dict):
        from . import reference as REF

        REF.apply(spec, req["reference"])
        spec["tracks"] = [t for t in spec["tracks"] if t["notes"]]
        if isinstance(req["reference"].get("tone"), dict):
            spec["tone"] = req["reference"]["tone"]
        spec["reference"] = {"title": str(req["reference"].get("title") or "")[:120]}
    PF.apply(spec)
    SP.breathe(spec)
    spec["buses"] = MP.buses(prof["arch"])
    spec["master_fx"] = MP.master()
    spec["warnings"] = K.validate(spec)
    spec["report"] = quality_report(spec)
    return spec


def quality_report(spec: dict) -> dict:
    bar = K.bar_ticks(spec)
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
