from __future__ import annotations

import copy
import re
import json
import os
import shutil
from pathlib import Path

from . import contracts as K
from . import soundprint as SP
from .engine import shifted_chords
from .. import project as P
from ..jsonio import read_json, write_json

ROLE_PROGRAM = {"bass": 38, "chords": 0, "pad": 89, "arp": 81, "lead": 81, "counter": 48, "fx": 98, "perc": 0, "drums": 0}
FALLBACK_SYNTH = {"bass": "Синт-бас", "chords": "Піаніно (FM)", "pad": "Теплий пад", "arp": "Плак", "lead": "Пила-лід", "counter": "Струнні", "fx": "Райзер (шум)"}
KIT_SYN = {"808", "909", "acoustic", "rock", "trap", "lofi", "electro", "perc"}
MULTI_PARAMS = {"gain": 1, "attack": 1, "release": 1, "vel": 0.7, "tune": 0}


def _gs_index(program: int, bank: int, drums: bool) -> int | None:
    from .. import content as CT

    items = CT.builtin_list()
    if drums:
        hit = next((x for x in items if x["drums"] and x["program"] == program), None) or next((x for x in items if x["drums"]), None)
    else:
        hit = next((x for x in items if not x["drums"] and x["program"] == program and x["bank"] == bank), None) \
            or next((x for x in items if not x["drums"] and x["program"] == program and x["bank"] == 0), None)
    return hit["index"] if hit else None


def _pk_ready(gid: str | None) -> bool:
    if not gid:
        return False
    try:
        from .. import genrebank

        return any(g["id"] == gid and g.get("built") for g in genrebank.status())
    except Exception:
        return False


PACKS = {
    0: [("salamander", "grand"), ("splendid", "grand")],
    4: [("jrhodes", "st")],
    24: [("emilyguitar", "basic"), ("gmreal", "steel")],
    25: [("emilyguitar", "basic"), ("gmreal", "steel")],
    27: [("blackgreen", "green"), ("shinyguitar", "electric")],
    29: [("blackgreen", "green"), ("shinyguitar", "electric")],
    30: [("blackgreen", "green"), ("shinyguitar", "electric")],
    32: [("meatbass", "pizz")],
    33: [("growlybass", "clean"), ("blackbluebass", "dark_pluck"), ("gmreal", "fingerbass")],
    34: [("blackbluebass", "blue"), ("fashionbass", "clean")],
    42: [("vsco_strings", "vc_sus")],
    56: [("vsco_brass", "tpt")],
    60: [("vsco_brass", "horn")],
    1: [("gmreal", "bright"), ("salamander", "grand")],
    2: [("gmreal", "egrand")],
    5: [("jrhodes", "st"), ("gmreal", "ep1")],
    9: [("vsco_perc", "glock")],
    12: [("vsco_perc", "marimba")],
    13: [("vsco_perc", "xylo")],
    26: [("shinyguitar", "electric")],
    40: [("vsco_strings", "solo_vln")],
    43: [("vsco_strings", "cb_sus")],
    44: [("vsco_strings", "vln_trem"), ("gmreal", "trem")],
    45: [("vsco_strings", "vln_pizz"), ("gmreal", "pizz")],
    46: [("vsco_strings", "harp")],
    57: [("vsco_brass", "tbn")],
    58: [("vsco_brass", "tuba")],
    65: [("weresax", "alto_forte")],
    67: [("bearsax", "solo")],
    104: [("gmreal", "sitar")],
    111: [("gmreal", "shanai")],
    68: [("vsco_winds", "oboe")],
    69: [("vsco_winds", "oboe")],
    70: [("vsco_winds", "bassoon")],
    71: [("vsco_winds", "clarinet")],
    72: [("vsco_winds", "piccolo")],
    73: [("vsco_winds", "flute")],
}
SECTION = {48: [("vsco_strings", "vc_sus", 0, 52), ("vsco_strings", "vla_sus", 53, 61), ("vsco_strings", "vln_sus", 62, 127)],
           49: [("vsco_strings", "vc_sus", 0, 52), ("vsco_strings", "vla_sus", 53, 61), ("vsco_strings", "vln_sus", 62, 127)]}
ROLE_PACKS = {(48, "arp"): [("vsco_strings", "vln_spic")], (49, "arp"): [("vsco_strings", "vln_spic")]}
KIT_PACKS = {0: [("virtuosity", "basic"), ("bigrusty", "basic")], 16: [("bigrusty", "basic"), ("virtuosity", "basic")],
             40: [("swirly", "basic")], 8: [("virtuosity", "basic")], 32: [("virtuosity", "basic")]}
PK_PACKS = {}
PRO_KITS = {"trap": ("trap", 6), "drill": ("drill", 4), "phonk": ("phonk", 3), "rnb": ("rnb", 4), "pop": ("pop", 4), "house": ("house", 5), "techno": ("techno", 3),
            "dnb": ("dnb", 3), "synthwave": ("synthwave", 4), "boombap": ("boombap", 4), "lofi": ("boombap", 4), "reggaeton": ("reggaeton", 3), "afrobeat": ("afrobeat", 3),
            "amapiano": ("afrobeat", 3), "etno": ("pop", 4)}
HATS = [(0, 1.0), (-14, 0.9), (9, 0.95), (-5, 0.86)]
ALIVE = {36: [(0, 0.76)], 35: [(0, 0.76)], 42: HATS, 44: HATS, 46: HATS[:2], 38: [(0, 1.25), (-7, 1.18), (6, 1.21)], 40: [(0, 1.25), (-7, 1.18)], 39: [(0, 1.0), (-10, 0.94)], 37: HATS[:2]}
DRUM_GROUPS = [[35, 36], [38, 40, 37], [42, 44], [46, 42], [41, 43, 45, 47, 48, 50], [49, 57, 52, 55], [51, 59, 53], [39, 37, 38], [54, 70, 69], [56, 75]]
AMP = {29: [["eq", "Гітара: перед підсилювачем"], ["drive", "Гітара: овердрайв"], ["eq", "Гітарний кабінет"]],
       30: [["eq", "Гітара: перед підсилювачем"], ["drive", "Гітара: дисторшн"], ["eq", "Гітарний кабінет"]]}
HD = {"Суперсо-лід": "Суперсо-лід HD", "Суперсо-пад": "Суперсо-пад HD", "Reese": "Reese HD"}


def _installed(pack: str, inst: str) -> bool:
    from .. import content as CT

    try:
        return inst in CT._installed(pack)
    except Exception:
        return False


def pack_choices(ref: dict, role: str) -> list[list]:
    eng = ref.get("engine")
    if ref.get("phrase"):
        return []
    if ref.get("pack"):
        return [[tuple(ref["pack"])]]
    if eng == "gm":
        prog = int(ref.get("program", 0))
        if (prog, role) in ROLE_PACKS:
            return [ROLE_PACKS[(prog, role)]]
        if prog in SECTION:
            return [[(p, i) for p, i, _, _ in SECTION[prog]]]
        return [[c] for c in PACKS.get(prog, [])]
    if eng == "gmkit":
        return [[c] for c in KIT_PACKS.get(int(ref.get("program", 0)), [])]
    if eng == "kit":
        if ref.get("pk") in PK_PACKS:
            return [[c] for c in PK_PACKS[ref["pk"]]]
        if ref.get("kit") in ("acoustic", "rock") and ref.get("gm_kit") is not None:
            return [[c] for c in KIT_PACKS.get(int(ref["gm_kit"]), [])]
    return []


def _drum_fill(zones: list) -> list:
    have = {z["lo"] for z in zones if z["lo"] == z["hi"]}
    orig = set(have)
    out = list(zones)
    for grp in DRUM_GROUPS:
        for n in grp:
            if n in have:
                continue
            src = next((m for m in grp if m in orig), None)
            if src is None:
                continue
            for z in zones:
                if z["lo"] == z["hi"] == src:
                    out.append({**z, "lo": n, "hi": n, "fixed": True})
            have.add(n)
    return out


def _pack_inst(ref: dict, role: str) -> dict | None:
    from .. import content as CT

    for group in pack_choices(ref, role):
        if not all(_installed(p, i) for p, i in group):
            continue
        prog = int(ref.get("program", -1)) if ref.get("engine") == "gm" else -1
        if len(group) > 1 and prog in SECTION:
            zones = []
            for p, i, lo, hi in SECTION[prog]:
                for z in CT.pack_zones(p, i)["zones"]:
                    a, b = max(lo, z["lo"]), min(hi, z["hi"])
                    if a <= b:
                        zones.append({**z, "lo": a, "hi": b})
            return {"type": "multi", "name": "Оркестрові струнні — секція", "zones": zones, "drums": False,
                    "src": {"kind": "pack", "pack": "vsco_strings", "inst": "section"}, "params": dict(MULTI_PARAMS)}
        p, i = group[0]
        z = CT.pack_zones(p, i)
        zones = _drum_fill(z["zones"]) if z.get("drums") else z["zones"]
        return {"type": "multi", "name": z["name"], "zones": zones, "drums": bool(z.get("drums")), "src": z.get("src"), "params": dict(MULTI_PARAMS)}
    return None


CORE_SOUNDS = [("salamander", "grand"), ("vsco_strings", "vc_sus"), ("vsco_strings", "vla_sus"), ("vsco_strings", "vln_sus"), ("jrhodes", "st"),
               ("bigrusty", "basic"), ("shinyguitar", "electric"), ("vsco_strings", "vln_pizz")]


def sound_plan(prof: dict, roles: list[str], alts: bool = False) -> list[dict]:
    from .. import content as CT

    sizes = {(p["id"], i["id"]): i.get("size", 0) for p in CT.manifest()["packs"] for i in p["instruments"]}
    names = {(p["id"], i["id"]): f"{p['name']} — {i['name']}" for p in CT.manifest()["packs"] for i in p["instruments"]}
    out = []
    seen = set()
    for r, ref in ((r, ref) for r in roles for ref in ([prof["inst"][r]] + (list((prof.get("alts") or {}).get(r) or []) if alts else []))):
        ch = pack_choices(ref, r)
        if not ch:
            continue
        key = tuple(tuple(g) for g in ch)
        if key in seen:
            continue
        seen.add(key)
        ready = next((g for g in ch if all(_installed(p, i) for p, i in g)), None)
        g = ready or ch[0]
        out.append({"role": r, "installed": ready is not None, "items": [{"pack": p, "inst": i, "name": names.get((p, i), i)} for p, i in g],
                    "size": sum(sizes.get(x, 0) for x in g) if not ready else 0})
    return out


def resolve_instrument(pdir: Path, ref: dict, role: str, reasons: list, quality: str = "best", recorded_kit: bool = True) -> tuple[dict, int]:
    eng = ref.get("engine")
    if ref.get("phrase"):
        from .. import phrases as PH

        return PH.instrument(str(ref["phrase"])), int(ref.get("program", 0))
    if quality != "light" and (eng in ("gm", "gmkit", "kit") or ref.get("pack")):
        try:
            hit = _pack_inst(ref, role)
        except Exception:
            hit = None
        if hit is not None:
            return hit, int(ref.get("program", 0)) if eng == "gm" else 0
    if eng == "synth":
        name = HD.get(ref["preset"], ref["preset"]) if quality != "light" else ref["preset"]
        if role == "chords" and quality != "light" and ref["preset"] == "Суперсо-пад":
            name = "Суперсо-акорд HD"
        return {"type": "synth", "preset": name, "params": None}, ROLE_PROGRAM.get(role, 0)
    if eng in ("gm", "gmkit"):
        from .. import content as CT

        drums = eng == "gmkit"
        try:
            idx = _gs_index(int(ref.get("program", 0)), int(ref.get("bank", 0)), drums)
            if idx is None:
                raise ValueError("немає такого інструмента у вбудованій бібліотеці")
            z = CT.builtin_zones(pdir, idx)
            inst = {"type": "multi", "name": z["name"], "zones": z["zones"], "drums": bool(z.get("drums")), "src": z.get("src"), "params": dict(MULTI_PARAMS)}
            return inst, int(ref.get("program", 0))
        except Exception as e:
            reasons.append(f"{K.ROLE_NAMES.get(role, role)}: інструмент «{ref.get('name') or ref.get('program')}» недоступний ({e}), використано синтезатор")
            if drums:
                return {"type": "drums", "kit": "acoustic", "pads": {}}, 0
            name = FALLBACK_SYNTH.get(role, "Плак")
            return {"type": "synth", "preset": name, "params": None}, ROLE_PROGRAM.get(role, 0)
    if eng == "kit":
        pk = ref.get("pk")
        if pk in PRO_KITS or ref.get("pro"):
            hk = genre_kit(pk, str(ref["pro"]) if ref.get("pro") else int(ref.get("take") or 0))
            if hk:
                return hk, 0
        if pk and _pk_ready(pk):
            if recorded_kit and quality != "light":
                try:
                    hk = genre_kit(pk)
                except Exception:
                    hk = None
                if hk:
                    return hk, 0
            return {"type": "drums", "kit": "pk:" + pk, "pads": {}}, 0
        if ref.get("gm_kit") is not None and (ref.get("kit") in ("acoustic", "rock") or (quality != "light" and recorded_kit)):
            if pk and ref.get("kit") not in ("acoustic", "rock"):
                reasons.append(f"{K.ROLE_NAMES.get(role, role)}: жанровий набір «{pk}» ще не готовий, звучить записаний набір драм-машини")
            return resolve_instrument(pdir, {"engine": "gmkit", "program": ref["gm_kit"], "name": "GM"}, role, reasons, quality)
        kit = ref.get("kit") if ref.get("kit") in KIT_SYN else "808"
        if pk:
            reasons.append(f"{K.ROLE_NAMES.get(role, role)}: семпловий набір «{pk}» ще не зібрано, звучить синтезований набір «{kit}»")
        return {"type": "drums", "kit": kit, "pads": {}}, 0
    reasons.append(f"{role}: невідомий тип інструмента, використано синтезатор")
    return {"type": "synth", "preset": FALLBACK_SYNTH.get(role, "Плак"), "params": None}, ROLE_PROGRAM.get(role, 0)


KIT_NOTES = {36: ("kick", 0), 35: ("kick", 1), 38: ("snare", 0), 40: ("snare", 1), 39: ("clap", 0), 37: ("rim", 0), 42: ("hat", 0), 44: ("hat", 1),
             46: ("open", 0), 49: ("crash", 0), 57: ("crash", 0), 51: ("ride", 0), 59: ("ride", 0), 53: ("ride", 0),
             41: ("perc", 0), 43: ("perc", 1), 45: ("perc", 2), 47: ("perc", 3), 48: ("perc", 4), 50: ("perc", 5)}
PERC_NOTES = (54, 56, 60, 63, 64, 69, 70, 75, 76, 77, 81)
REAL_CYMBALS = {49: [("drum_cymbal_soft", 0, 84, 0.36), ("drum_cymbal_hard", 85, 127, 0.5)], 57: [("drum_splash_soft", 0, 84, 0.3), ("drum_splash_hard", 85, 127, 0.4)],
                51: [("ride_via", 0, 127, 0.4)], 59: [("ride_via", 0, 127, 0.4)], 53: [("ride_tri", 0, 127, 0.4)]}
LIVE_HATS = {"rnb", "lofi", "boombap", "afrobeat", "reggaeton"}
MACHINE_CLAPS = {"techno", "dnb", "synthwave"}
LIVE_PACK = ("vcsl_perc", "perc")


def _peak(spec: str) -> float:
    import numpy as np
    import soundfile as sf

    from .. import soundbank as SB

    f = SB.path(spec)
    if not f:
        return 0.0
    y, _ = sf.read(str(f), dtype="float32", always_2d=True)
    return float(np.abs(y).max()) if y.size else 0.0


def _sonicpi_ready() -> bool:
    try:
        from .. import soundbank as SB

        return bool(SB.sonicpi_status().get("installed"))
    except Exception:
        return False


def _live_zones(pk: str) -> dict:
    if not _installed(*LIVE_PACK):
        return {}
    from .. import content as CT

    try:
        zs = CT.pack_zones(*LIVE_PACK)["zones"]
    except Exception:
        return {}
    keep = {54, 69, 70} | ({42, 44, 46} if pk in LIVE_HATS else set()) | (set() if pk in MACHINE_CLAPS else {39})
    out = {}
    for z in zs:
        if z["lo"] in keep:
            out.setdefault(z["lo"], []).append(dict(z, pan=0.12 if z["lo"] in (42, 44, 46) else 0.25 if z["lo"] in (54, 69, 70) else 0.0))
    return out


def _zone(fid: str, note: int, k: int, n: int, **kw) -> dict:
    z = {"file": fid, "lo": note, "hi": note, "vlo": 0, "vhi": 127, "root": note, "tune": 0, "gain": 1, "pan": 0, "loop": None,
         "a": 0.001, "h": 0, "d": 1, "s": 1, "r": 0.2, "fixed": True}
    z.update(kw)
    if n > 1:
        z.update(seq=k + 1, seqn=n)
    return z


def pro_kit(pk: str, take=0) -> tuple[str, list]:
    from .. import content as CT

    if isinstance(take, str):
        kid = take
    elif pk in PRO_KITS:
        fam, n = PRO_KITS[pk]
        kid = f"{fam}{int(take or 0) % n + 1}"
    else:
        return "", []
    try:
        try:
            if CT.outdated("prokits"):
                CT.install("prokits", only=sorted(CT._installed("prokits") | {kid}))
            return kid, CT.pack_zones("prokits", kid)["zones"]
        except ValueError:
            CT.install("prokits", only=[kid])
            return kid, CT.pack_zones("prokits", kid)["zones"]
    except Exception:
        return "", []


def _alive(zones: list) -> list:
    out = []
    for z in zones:
        steps = ALIVE.get(z["lo"]) if z["lo"] == z["hi"] and z.get("seqn") in (None, 0, 1) else None
        if not steps:
            out.append(z)
            continue
        for k, (tune, gain) in enumerate(steps):
            out.append({**z, **({"seq": k + 1, "seqn": len(steps)} if len(steps) > 1 else {}), "tune": float(z.get("tune") or 0) + tune, "gain": round(float(z.get("gain") or 1) * gain, 4)})
    return out


def genre_kit(pk: str, take=0) -> dict | None:
    base = _genre_kit(pk)
    kid, pro = pro_kit(pk, take)
    if not pro:
        return base
    have = {z["lo"] for z in pro}
    zones = _alive([dict(z) for z in pro]) + [z for z in (base or {}).get("zones") or [] if z["lo"] not in have]
    if base is None:
        zones = _drum_fill(zones)
    for z in zones:
        if z["lo"] == z["hi"] == 46:
            z.update(choke=True, r=0.06)
    from .. import genrebank as GB

    name = (GB.BY_ID.get(pk) or {}).get("name") or pk
    num = re.sub(r"[^0-9]", "", kid)
    return {"type": "multi", "name": f"{name} · набір бітмейкера {num}", "zones": zones, "drums": True,
            "src": {"kind": "genrekit", "pk": pk, "kit": kid, "live": ((base or {}).get("src") or {}).get("live") or []}, "params": dict(MULTI_PARAMS)}


def _genre_kit(pk: str) -> dict | None:
    from .. import genrebank as GB, soundbank as SB

    items = [i for i in SB._read_index(GB.pack_id(pk)) if i.get("kind") != "loop" and i.get("role")]
    if not items:
        return None
    takes = GB.takes(pk)
    by = {}
    for it in sorted(items, key=lambda x: (x.get("name") or "", x["id"])):
        by.setdefault(it["role"], []).append(it)
    by["rim"] = [x for x in by.get("perc", []) if "Рімшот" in (x.get("name") or "")] or by.get("perc", [])
    perc_all = by.get("perc", []) + by.get("fx", [])
    real = _sonicpi_ready()
    live = _live_zones(pk)
    zones = []
    extra = []

    def files(it):
        return [it["id"]] + list(takes.get(it["id"]) or [])

    notes = dict(KIT_NOTES)
    for n in PERC_NOTES:
        notes.setdefault(n, ("perc*", 0))
    for note, (role, idx) in sorted(notes.items()):
        if note in live:
            zones += live[note]
            extra.append("live")
            continue
        if role == "perc*":
            it = perc_all[note % len(perc_all)] if perc_all else None
        else:
            lst = by.get(role) or (by.get("snare") if role == "clap" else by.get("hat") if role == "open" else by.get("crash") if role == "ride" else by.get("kick") if role == "perc" else None)
            it = lst[min(len(lst) - 1, idx)] if lst else None
        if real and note in REAL_CYMBALS:
            got = []
            for name, vlo, vhi, target in REAL_CYMBALS[note]:
                fid = f"sb:sonicpi/{name}.wav"
                p = _peak(fid)
                if p <= 0:
                    got = []
                    break
                g = target / p
                got.append(_zone(fid, note, 0, 1, vlo=vlo, vhi=vhi, gain=round(g, 4), pan=0.18 if note == 49 else -0.2 if note in (51, 59, 53) else 0.1, r=0.3))
            if got:
                zones += got
                extra.append("cymbals")
                continue
        if not it:
            continue
        fl = files(it)
        zones += [_zone(fid, note, k, len(fl)) for k, fid in enumerate(fl)]
    if not zones:
        return None
    for z in zones:
        if z["lo"] == z["hi"] == 46:
            z["choke"] = True
            z["r"] = 0.06
    name = (GB.BY_ID.get(pk) or {}).get("name") or pk
    return {"type": "multi", "name": f"{name} · InkBeat" + (" + живі тарілки й перкусія" if extra else ""), "zones": zones, "drums": True,
            "src": {"kind": "genrekit", "pk": pk, "live": sorted(set(extra))}, "params": dict(MULTI_PARAMS)}


def sound_needs(spec: dict) -> dict:
    kits, packs = [], {}
    if spec.get("sound") == "light":
        return {"kits": kits, "packs": packs}
    for t in spec.get("tracks") or []:
        ref = t.get("instrument_ref") or {}
        if ref.get("engine") == "kit" and ref.get("pk") and ref["pk"] not in kits and not _pk_ready(ref["pk"]):
            kits.append(ref["pk"])
        if ref.get("engine") == "kit" and not _installed(*LIVE_PACK):
            packs.setdefault(LIVE_PACK[0], [])
            if LIVE_PACK[1] not in packs[LIVE_PACK[0]]:
                packs[LIVE_PACK[0]].append(LIVE_PACK[1])
        ch = pack_choices(ref, t.get("role") or "")
        if not ch or any(all(_installed(p, i) for p, i in g) for g in ch):
            continue
        for p, i in ch[0]:
            if not _installed(p, i):
                packs.setdefault(p, [])
                if i not in packs[p]:
                    packs[p].append(i)
    return {"kits": kits, "packs": packs}


def _cancelled(e: BaseException) -> bool:
    return type(e).__name__ == "JobCancelled" or str(e) == "Скасовано."


def ensure_sounds(spec: dict, progress=None, cancel=None) -> list:
    from .. import content as CT, genrebank as GB

    say = progress or (lambda f, m=None: None)
    if os.environ.get("INKBEAT_NO_FETCH"):
        return []
    need = sound_needs(spec)
    notes = []
    cymbals = any((t.get("instrument_ref") or {}).get("engine") == "kit" for t in spec.get("tracks") or []) and not _sonicpi_ready() and spec.get("sound") != "light"
    steps = len(need["kits"]) + len(need["packs"]) + (1 if cymbals else 0)
    if not steps:
        return notes
    names = {p["id"]: p["name"] for p in CT.manifest()["packs"]}
    k = 0
    for gid in need["kits"]:
        say(k / steps, "Готую набір ударних для жанру…")
        try:
            GB.build(gid, progress=lambda f, a=k: say((a + f) / steps, "Готую набір ударних для жанру…"))
        except Exception as e:
            if _cancelled(e):
                raise
            notes.append(f"Набір ударних «{gid}» не вдалося підготувати: {e}")
        k += 1
    if cymbals:
        from .. import soundbank as SB

        say(k / steps, "Завантажую записані тарілки й перкусію…")
        try:
            SB.install_sonicpi(progress=lambda f, a=k: say((a + f) / steps, "Завантажую записані тарілки й перкусію…"))
        except Exception as e:
            if _cancelled(e):
                raise
            notes.append(f"Записані тарілки не завантажено ({e}). Звучать тарілки з жанрового набору.")
        k += 1
    for p, insts in need["packs"].items():
        label = f"Завантажую записані інструменти: {names.get(p, p)} ({k + 1}/{steps})…"
        say(k / steps, label)
        try:
            CT.install(p, progress=lambda f, a=k, m=label: say((a + f) / steps, m), cancel=cancel, only=insts)
        except Exception as e:
            if _cancelled(e) or (cancel and cancel()):
                raise
            notes.append(f"«{names.get(p, p)}» не завантажено ({e}). Звучить вбудований інструмент; спробуйте ще раз, коли буде інтернет.")
        k += 1
    say(1.0, "Звуки готові")
    return notes


def _fx(lst: list, ids: dict | None = None) -> list:
    out = []
    for i, it in enumerate(lst):
        typ, preset = it[0], it[1]
        fx = {"id": f"fxa{i}{abs(hash((typ, preset))) % 10000}", "type": typ, "on": True, "params": None, "preset": preset}
        if len(it) > 2 and isinstance(it[2], dict):
            from .audio_score import presets

            table = presets()["fx"].get(typ) or {}
            fx["params"] = {**copy.deepcopy(table.get(preset) or table.get("") or {}), **it[2]}
            out.append(fx)
            continue
        if len(it) > 2 and str(it[2]).startswith("@"):
            src = (ids or {}).get(str(it[2])[1:])
            if not src:
                continue
            fx["source"] = src
        out.append(fx)
    return out


def _beats(tick: int, ppq: int) -> float:
    return round(tick / ppq, 5)


def analysis_from_spec(spec: dict) -> tuple[list, list]:
    ppq = K.beat_ticks(spec)
    bar = K.bar_ticks(spec)
    chords = [{"start_beat": _beats(c["start_tick"], ppq), "end_beat": _beats(c["end_tick"], ppq), "label": c["label"], "root": c["root"], "kind": c["kind"]}
              for c in shifted_chords(spec)]
    groups, sections = {}, []
    for s in spec["sections"]:
        g = groups.setdefault(s["kind"], chr(ord("A") + len(groups)))
        sections.append({"start_bar": s["start_tick"] // bar, "end_bar": s["end_tick"] // bar, "group": g, "kind": s["ui_kind"],
                         "name": s["name"], "name_ua": s["name_ua"], "color": s["color"], "energy": s["energy"], "arr_kind": s["kind"]})
    return chords, sections


def _amp(ref: dict, inst: dict) -> list:
    src = inst.get("src") if isinstance(inst, dict) else None
    if ref.get("engine") != "gm" or not isinstance(src, dict) or src.get("kind") != "pack":
        return []
    return [list(x) for x in AMP.get(int(ref.get("program", -1)), [])]


def inst_key(inst: dict) -> str:
    return f"{inst.get('type') or ''}:{inst.get('name') or inst.get('preset') or ''}"


def gens_and_tracks(spec: dict, pdir: Path, reasons: list, period: float, end_beats: float) -> tuple[list, dict]:
    ppq = K.beat_ticks(spec)
    gens, tracks = [], {}
    for t in spec["tracks"]:
        ids = {**{x["role"]: x["id"] for x in reversed(spec["tracks"])}, **{x["role"]: x["id"] for x in spec["tracks"] if t.get("turn") is not None and x.get("turn") == t["turn"]}}
        inst, program = resolve_instrument(pdir, t["instrument_ref"], t["role"], reasons, spec.get("sound") or "best")
        notes = [[_beats(n["start_tick"], ppq), _beats(n["duration_tick"], ppq), n["pitch"], n["velocity"]] for n in t["notes"]]
        gens.append({"id": t["id"], "name": t["name"], "color": t["color"], "role": t["role"], "is_drums": t["role"] in ("drums", "perc"),
                     "program": program, "notes": notes, "arr": {"role": t["role"], "locked": t["id"] == "arr_vocal", "ref": t["instrument_ref"], **({"phrase": t["phrase"]} if t.get("phrase") else {}), **({"spans": [[_beats(a, ppq), _beats(b, ppq)] for a, b in t["spans"]]} if t.get("spans") else {})},
                     "spec": {"type": "arr", "style": spec["genre"], "role": t["role"]}})
        tracks[t["id"]] = {"vol": t["mix"]["vol"], "pan": t["mix"]["pan"], "mute": False, "solo": False, "mode": "midi", "fx": _fx(_amp(t["instrument_ref"], inst) + list(t["fx"]), ids), "inst": inst,
                           "mfx": [{"type": "glide", "on": True, "time": 0.07}] if t.get("glide") else None, "source": None, "notes": None,
                           "sends": {k: v for k, v in t["sends"].items() if v > -59}, "auto": copy.deepcopy(t["automation"]),
                           "clips": [{"id": f"c_{t['id']}", "start": 0, "src": 0, "dur": round((end_beats + 16) * period, 4), "gain": 0, "fi": 5e-3, "fo": 5e-3, "mute": False}]}
        if t.get("cc"):
            tracks[t["id"]].update(cc=copy.deepcopy(t["cc"]), ccFor=inst_key(inst))
        if tracks[t["id"]]["mfx"] is None:
            del tracks[t["id"]]["mfx"]
    return gens, tracks


def spec_meta(spec: dict) -> dict:
    meta = {k: v for k, v in spec.items() if k not in ("tracks",)}
    meta["track_refs"] = {t["id"]: {"role": t["role"], "ref": t["instrument_ref"]} for t in spec["tracks"]}
    try:
        from . import profiles as PR

        meta["arch"] = PR.get(spec["genre"])["arch"]
    except Exception:
        meta["arch"] = "pop"
    return meta


def _unique_pid(title: str, bpm: float, bpb: int, tonic: int, mode: str, bars: int) -> str:
    from .. import extras as X

    return X.create_empty(title, bpm, bpb, tonic, mode, bars)


def commit(spec: dict, progress=None) -> dict:
    say = progress or (lambda f, m=None: None)
    bpb = spec["meter"]["numerator"]
    bars = spec["total_ticks"] // K.bar_ticks(spec)
    say(0.05, "Створюю проєкт…")
    pid = _unique_pid(spec["title"], K.app_bpm(spec), bpb, spec["key"]["tonic"], spec["key"]["mode"], bars)
    pdir = P.workspace() / pid
    try:
        p = P.load_project(pid)
        chords, sections = analysis_from_spec(spec)
        p["analysis"]["chords"] = chords
        p["analysis"]["sections"] = sections
        p["mode"] = "arranged"
        p["arranged"] = {"engine": spec["engine"], "genre": spec["genre"], "seed": spec["seed"]}
        write_json(pdir / "project.json", p)
        say(0.2, "Готую інструменти…")
        reasons = list(spec["provenance"].get("fallbacks") or [])
        b = P.build(pid)
        period = 60.0 / K.app_bpm(spec)
        end_beats = spec["total_ticks"] / K.beat_ticks(spec)
        if spec.get("balance") is None and (spec.get("auto_balance", True) or SP.wanted(spec)):
            say(0.3, "Вирівнюю гучність партій…")
            from . import audio_score as AS

            msg = ["Вирівнюю гучність партій…"]

            def stop():
                try:
                    say(0.3, msg[0])
                except BaseException:
                    return True
                return False

            def step(k):
                msg[0] = "Вирівнюю гучність партій: вимірюю звучання…"
                say(0.3, msg[0])

            try:
                AS.balance(spec, pdir, cancel=stop, step=step)
            except InterruptedError:
                say(0.3, msg[0])
            except Exception:
                pass
        gens, tracks = gens_and_tracks(spec, pdir, reasons, period, end_beats)
        say(0.85, "Записую мікс…")
        mix = {"v": 1, "timingKey": f"{b['timing']['bpm']:.4f}|{b['timing']['pad']:.4f}", "tracks": tracks, "clones": [], "gens": gens,
               "buses": [{**bb, "fx": _fx(bb["fx"])} for bb in spec["buses"]], "master": {"vol": float(spec.get("master_vol") or 0), "fx": _fx(spec["master_fx"])},
               "arr": {"meta": spec_meta(spec), "fallbacks": reasons, "version": 1}}
        if spec.get("syl"):
            mix["syl"] = spec["syl"]
        if spec.get("lyrics"):
            mix["lyrics"] = spec["lyrics"]["text"]
        write_json(pdir / "mix.json", mix, None)
        adir = pdir / "arrange"
        adir.mkdir(exist_ok=True)
        write_json(adir / "spec_v1.json", spec, None)
        say(1.0, "Готово")
        return {"pid": pid, "fallbacks": reasons, "warnings": spec.get("warnings", []), "report": spec.get("report", {})}
    except Exception:
        shutil.rmtree(pdir, ignore_errors=True)
        raise
