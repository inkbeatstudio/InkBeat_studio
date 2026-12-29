from __future__ import annotations

import json
import os
import random
import statistics
import threading
import time
from collections import Counter
from pathlib import Path

from . import contracts as K
from . import profiles as PR

VERSION = 1
MIN_SONGS = 3
MAX_SONGS = 60
_LOCK = threading.RLock()


def path() -> Path:
    return Path.home() / ".inkbeat" / "learned.json"


def load() -> dict:
    data = None
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except Exception:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("genres"), dict):
        data = {"v": VERSION, "on": True, "genres": {}}
    data.setdefault("on", True)
    if not isinstance(data.get("pending"), list):
        data["pending"] = []
    return data


def _save(data: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def _compact(ref: dict) -> dict:
    keep = ("title", "bpm", "bpb", "sections", "roles", "kinds", "beat", "bass", "groove", "levels", "seconds", "height", "key", "tone", "kit", "comp", "ear", "ear_v", "info", "sure")
    from . import manner as MN

    mel = ref.get("mel") or MN.of_lead((ref.get("lines") or {}).get("lead") or [], ref.get("sections") or [], ref.get("key") or {}, int(ref.get("bpb") or 4))
    return dict({k: ref.get(k) for k in keep}, loops=loops(ref), cycles=cycles(ref), mel=mel, t=int(time.time()))


def loops(ref: dict) -> dict:
    raw, key = ref.get("chords") or [], ref.get("key") or {}
    bpb = int(ref.get("bpb") or 4)
    if len(raw) < 3 or "tonic" not in key:
        return {}
    out, at = {}, 0
    for s in ref.get("sections") or []:
        kind = {"drop": "chorus", "postchorus": "chorus"}.get(s["kind"], s["kind"])
        n = 8 if s["bars"] >= 8 else 4 if s["bars"] >= 4 else 0
        if kind in ("verse", "chorus") and kind not in out and n:
            row = []
            for b in range(n):
                a, z = (at + b) * bpb, (at + b + 1) * bpb
                c = max(raw, key=lambda c: min(z, c[1]) - max(a, c[0]))
                if min(z, c[1]) - max(a, c[0]) < 0.4 * bpb:
                    row = []
                    break
                row.append([(int(c[2]) - int(key["tonic"])) % 12, "m" if str(c[3]).startswith("m") and not str(c[3]).startswith("maj") else ""])
            if len({tuple(x) for x in row}) >= 2:
                out[kind] = row
        at += s["bars"]
    return out


def cycles(ref: dict) -> list:
    raw, key = ref.get("chords") or [], ref.get("key") or {}
    if int(ref.get("bpb") or 4) != 4 or len(raw) < 4 or "tonic" not in key:
        return []
    bars = sum(int(s["bars"]) for s in ref.get("sections") or [])
    half = []
    for i in range(bars * 2):
        a, z = i * 2, i * 2 + 2
        c = max(raw, key=lambda c: min(z, c[1]) - max(a, c[0]))
        q = str(c[3])
        half.append([(int(c[2]) - int(key["tonic"])) % 12, 6 if q.startswith("dim") else 1 if q.startswith("m") and not q.startswith("maj") else 0] if min(z, c[1]) - max(a, c[0]) >= 1 else None)
    seen: Counter = Counter()
    for b in range(0, len(half) - 7, 8):
        w = half[b:b + 8]
        if None not in w and len({tuple(x) for x in w}) >= 2:
            seen[tuple(map(tuple, w))] += 1
    minor = int(key.get("mode") == "minor")
    return [[minor] + [list(x) for x in k] for k, _ in seen.most_common(4)]


def listen(pid: str) -> dict:
    from . import soundmatch as SM
    from . import tone as TN

    out = {}
    try:
        out["tone"] = TN.of_project(pid)
    except Exception:
        pass
    try:
        from . import genreid as GI

        got = GI.of_project(pid)
        if got:
            out.update(ear=got["ear"], ear_v=got["ear_v"], ear_p=got["p"])
    except Exception:
        pass
    try:
        got = SM.from_project(pid)
        out.update(kit=got.get("kit"), comp=got.get("comp"))
    except Exception:
        pass
    return out


def known(v: int = 2) -> list:
    return [(g, s["ear"]) for g, songs in load()["genres"].items() if g in PR.PROFILES for s in songs.values() if s.get("ear") and s.get("sure") and int(s.get("ear_v") or 1) == v]


def guess(ref: dict, tag: dict | None = None) -> list:
    from . import commons as CO
    from . import genreid as GI
    from . import listens as LS

    ear = {"p": ref.get("ear_p") or {}, "ear": ref.get("ear") or []}
    v = int(ref.get("ear_v") or 1)
    rows = GI.rank(ref, ear, known(v), CO.ears() if v == 2 else {})
    said = LS.of_tag((tag or {}).get("genre"))
    if said:
        rows = sorted(((g, round(s + (1.2 if g == said else 0.4 if PR.PROFILES[g]["arch"] == PR.PROFILES[said]["arch"] else 0), 3)) for g, s in rows), key=lambda x: (-x[1], x[0]))
    return rows


def move(pid: str, genre: str) -> dict:
    from . import commons as CO

    if genre not in PR.PROFILES:
        raise ValueError("Невідомий жанр.")
    with _LOCK:
        data = load()
        src = next((g for g, s in data["genres"].items() if pid in s), None)
        if src is None:
            raise ValueError("Такої вивченої пісні вже немає.")
        song = data["genres"][src].pop(pid)
        if not data["genres"][src]:
            data["genres"].pop(src)
        song["sure"] = True
        data["genres"].setdefault(genre, {})[pid] = song
        _save(data)
    if src != genre:
        CO.resend([pid])
    return status()


def add(genre: str, pid: str, ref: dict | None = None, tag: dict | None = None) -> dict:
    if genre not in PR.PROFILES and genre != "auto":
        raise ValueError("Невідомий жанр.")
    if ref is None:
        from . import reference as REF

        ref = REF.analyse(pid)
    if not ref.get("tone"):
        ref = dict(ref, **listen(pid))
    from . import passport as PS

    rows = guess(ref, tag)
    ref = dict(ref, sure=genre != "auto")
    if genre == "auto":
        genre = rows[0][0]
    short = _compact(ref)
    short["info"] = PS.build(dict(ref, loops=short["loops"], mel=short["mel"]), rows, tag)
    short["title"] = " — ".join(x for x in (short["info"]["artist"], short["info"]["title"]) if x) or short["title"]
    with _LOCK:
        data = load()
        name = str(short.get("title") or "").strip().lower()
        for g, have in list(data["genres"].items()):
            for k in [k for k, s in have.items() if k != pid and name and str(s.get("title") or "").strip().lower() == name and abs(float(s.get("seconds") or 0) - float(ref.get("seconds") or 0)) < 2]:
                have.pop(k)
            if not have:
                data["genres"].pop(g)
        songs = data["genres"].setdefault(genre, {})
        songs[pid] = short
        while len(songs) > MAX_SONGS:
            songs.pop(min(songs, key=lambda k: songs[k].get("t", 0)))
        _save(data)
    return status()


def remove(genre: str, pid: str | None = None) -> dict:
    with _LOCK:
        data = load()
        if pid is None:
            data["genres"].pop(genre, None)
        elif genre in data["genres"]:
            data["genres"][genre].pop(pid, None)
            if not data["genres"][genre]:
                data["genres"].pop(genre)
        _save(data)
    return status()


def set_on(on: bool) -> dict:
    with _LOCK:
        data = load()
        data["on"] = bool(on)
        _save(data)
    return status()


def pend(genre: str, file: str, keep: bool = True) -> None:
    with _LOCK:
        data = load()
        if not any(x.get("file") == file for x in data["pending"]):
            data["pending"].append({"genre": genre, "file": file, "keep": bool(keep)})
            _save(data)


def unpend(file: str) -> None:
    with _LOCK:
        data = load()
        left = [x for x in data["pending"] if x.get("file") != file]
        if len(left) != len(data["pending"]):
            data["pending"] = left
            _save(data)


def pending() -> list[dict]:
    return [x for x in load()["pending"] if isinstance(x, dict) and (x.get("genre") in PR.PROFILES or x.get("genre") == "auto") and Path(str(x.get("file"))).is_file()]


def status() -> dict:
    data = load()
    out = []
    for g, songs in data["genres"].items():
        if g not in PR.PROFILES or not songs:
            continue
        out.append({"id": g, "name": PR.PROFILES[g]["name"], "count": len(songs), "active": bool(data["on"]) and len(songs) >= MIN_SONGS,
                    "bpm": round(statistics.median(float(s["bpm"]) for s in songs.values())),
                    "songs": [{"pid": k, "title": s.get("title") or k, "bpm": round(float(s["bpm"])), "sure": bool(s.get("sure")), "info": s.get("info") or None} for k, s in songs.items()]})
    return {"on": bool(data["on"]), "need": MIN_SONGS, "style": len(every()), "style_ready": len(every()) >= MIN_SONGS, "genres": sorted(out, key=lambda x: x["name"])}


def every() -> list[tuple[str, dict]]:
    data = load()
    return [(g, s[k]) for g, s in sorted(data["genres"].items()) if g in PR.PROFILES for k in sorted(s)] if data["on"] else []


def pick(seed: int) -> str | None:
    rows = every()
    return random.Random(int(seed) ^ 0x57A1E).choice(rows)[0] if len(rows) >= MIN_SONGS else None


def _kin(genre: str) -> list[dict]:
    arch = PR.PROFILES[genre]["arch"]
    own = [s for g, s in every() if g == genre]
    return own + [s for g, s in every() if g != genre and PR.PROFILES[g]["arch"] == arch]


def songs(genre: str) -> list[dict]:
    data = load()
    if not data["on"]:
        return []
    s = data["genres"].get(genre) or {}
    return [s[k] for k in sorted(s)] if len(s) >= MIN_SONGS else []


def _fit_bpm(bpm: float, lo: float, hi: float) -> tuple[float, int]:
    for m in (1, 2, 0.5):
        if lo - 6 <= bpm * m <= hi + 6:
            return bpm * m, int(m == 1)
    return min(hi, max(lo, bpm)), 0


def _by_kind(song: dict, key: str) -> dict:
    out = {}
    for s, pat in zip(song.get("sections") or [], song.get(key) or []):
        if pat and len(pat) > len(out.get(s["kind"]) or []):
            out[s["kind"]] = pat
    return out


def _form(song: dict, seconds: float, bpm: float, bpb: int) -> list | None:
    secs = [{"kind": s["kind"], "bars": max(4, int(round(s["bars"] / 4)) * 4), "energy": s["energy"]} for s in song.get("sections") or []]
    kinds = {s["kind"] for s in secs}
    if len(secs) < 4 or statistics.median(s["bars"] for s in secs) < 8 or not kinds & {"chorus", "drop"} or len(kinds) < 3 or len(secs) > 16:
        return None
    total = sum(s["bars"] for s in secs) * bpb * 60.0 / bpm
    return secs if abs(total - seconds) <= 0.25 * seconds else None


def enrich(req: dict, genre: str, seed: int, style: bool = False) -> dict:
    out = _enrich(req, genre, seed, style)
    extra = manner(genre, style)
    if load()["on"]:
        from . import midilearn as ML

        g = ML.guide(genre, seed)
        if g:
            extra = dict(extra or {}, midi=g)
    return dict(out, **extra) if extra else out


def manner(genre: str, style: bool = False) -> dict:
    from . import commons as CO
    from . import genremodel as GM
    from . import manner as MN
    from . import popmodel as PM

    pool = _kin(genre) if style else songs(genre)
    mine = [s["mel"] for s in pool if s.get("mel")]
    common = CO.genre(genre)
    base = GM.melody_table(genre) or PM.model()
    out = {}
    if not base:
        return out
    table = base
    if common:
        table = MN.blend(table, common, 0.6 * MN.share(int(common.get("songs") or 0)))
    if mine:
        table = MN.blend(table, MN.total(mine), MN.share(len(mine)))
    if table is not base:
        out["manner"] = table
    songs_ = [s for s in pool if s.get("mel")]
    ctrls: Counter = Counter()
    for s in songs_:
        rows = s["mel"].get("ctrls") or []
        for n, k in rows:
            ctrls[tuple(k)] += 3.0 * n / max(1, sum(r[0] for r in rows))
    for n, k in (common or {}).get("ctrls") or []:
        ctrls[tuple(k)] += float(n)
    from . import midilearn as ML

    exact, turns = ML.extras(genre) if load()["on"] else ([], [])
    for n, k in exact:
        ctrls[k] += n
    if len(ctrls) >= 4:
        out["ctrls"] = [[round(n, 3), list(k)] for k, n in sorted(ctrls.items(), key=lambda kv: (-kv[1], kv[0]))[:200]]
    cyc: Counter = Counter()
    for s in pool:
        for k in s.get("cycles") or []:
            cyc[json.dumps(k)] += 0.12
    for n, k in (common or {}).get("loops") or []:
        cyc[json.dumps(k)] += 0.04 * min(4.0, float(n))
    for n, k in turns:
        cyc[json.dumps(k)] += n
    if cyc:
        out["cycles"] = [[round(n, 3), json.loads(k)] for k, n in sorted(cyc.items(), key=lambda kv: (-kv[1], kv[0]))[:160]]
    want = MN.target([m.get("feat") for m in mine]) or (common or {}).get("feat")
    if want:
        out["fit"] = want
    return out


def _enrich(req: dict, genre: str, seed: int, style: bool = False) -> dict:
    pool = _kin(genre) if style else songs(genre)
    need = 1 if style else MIN_SONGS
    if not pool:
        return req
    rng = random.Random(int(seed) ^ 0x1EA27)
    prof = PR.get(genre)
    lo, hi = prof["bpm"]
    meter = req.get("meter")
    bpb = int(meter[0]) if isinstance(meter, (list, tuple)) and meter else 4
    same = [s for s in pool if int(s.get("bpb") or 4) == bpb and (not meter or int(meter[1]) == 4)]
    if len(same) < need:
        return req
    out = dict(req)
    fits = [_fit_bpm(float(s["bpm"]), lo, hi) for s in same]
    if not out.get("bpm"):
        out["bpm"] = round(max(K.LIMITS["bpm"][0], min(K.LIMITS["bpm"][1], rng.choice(fits)[0])), 1)
    donors = [s for s, (_, direct) in zip(same, fits) if direct]
    if not out.get("sections_exact") and not out.get("form_variant"):
        forms = [f for f in (_form(s, float(out.get("seconds") or 120), float(out["bpm"]), bpb) for s in same) if f]
        if forms and rng.random() < 0.7:
            out["sections_exact"] = rng.choice(forms)
    known = [r for r in K.ROLES if sum(r in (s.get("roles") or []) for s in same) >= max(2, 0.5 * len(same))]
    seen, act = Counter(), {}
    for s in same:
        for sec in s.get("sections") or []:
            seen[sec["kind"]] += 1
            act.setdefault(sec["kind"], Counter()).update(set(sec.get("roles") or []))
    roles = {k: sorted(r for r, n in c.items() if n >= 0.5 * seen[k]) for k, c in act.items() if seen[k] >= 2}
    for k in ("verse", "chorus", "drop", "postchorus"):
        if k in roles:
            roles[k] = sorted(set(roles[k]) | ({"bass", "chords"} & set(known)))
    pairs = [(d, b) for d, b in ((_by_kind(s, "beat"), _by_kind(s, "bass")) for s in donors) if d and b]
    drums, bass = rng.choice(pairs) if pairs else ({}, {})
    if bass:
        rest = max(bass.values(), key=len)
        bass = {**{k: rest for k in drums}, **bass}
    grooves = [s["groove"] for s in same if s.get("groove")]
    groove = {}
    for st in {k for g in grooves for k in g}:
        v = [float(g[st]) for g in grooves if st in g]
        if len(v) >= 2:
            groove[st] = round(statistics.median(v), 4)
    levels = {}
    for r in {k for s in same for k in (s.get("levels") or {})}:
        v = [float(s["levels"][r]) for s in same if r in (s.get("levels") or {})]
        if len(v) >= 2:
            levels[r] = round(statistics.median(v), 1)
    out["reference"] = {"title": "", "learned": len(same), "roles": sorted(known), "by_kind": {"roles": roles, "drums": drums, "bass": bass},
                        "core": "beat", **_sound(same, rng), "pat_bars": 2, "groove": groove, "levels": levels, "melody": True, "keep_lead": True}
    _taste(out, same, prof, genre, rng)
    return out


def _sound(same: list, rng: random.Random) -> dict:
    out = {}
    tones = [s["tone"] for s in same if s.get("tone")]
    if tones:
        n = min(len(t["curve"]) for t in tones)
        out["tone"] = {"curve": [round(statistics.median(t["curve"][i] for t in tones), 2) for i in range(n)], "lufs": round(statistics.median(t["lufs"] for t in tones), 1)}
    rows = [s for s in same if s.get("loops") and (s.get("key") or {}).get("mode")]
    if rows and rng.random() < 0.65:
        s = rng.choice(rows)
        out["loops"], out["loops_mode"] = s["loops"], s["key"]["mode"]
    return out


def _taste(out: dict, same: list, prof: dict, genre: str, rng: random.Random) -> None:
    from . import mood as MD
    from . import soundmatch as SM

    rf = out["reference"]
    if rf.get("loops") and not out.get("key"):
        out.setdefault("mode", rf["loops_mode"])
    hs = [float(s["height"]) for s in same if s.get("height")]
    if hs and not out.get("mood") and MD.parse(str(out.get("prompt") or "")) is None:
        mid = statistics.median(hs)
        minor = sum((s.get("key") or {}).get("mode") == "minor" for s in same) * 2 >= len(same)
        if mid < 60.5:
            out["mood"] = "dark" if minor else "low"
    kits = [s["kit"] for s in same if s.get("kit")]
    comps = [s["comp"] for s in same if s.get("comp")]
    found = {"kit": rng.choice(kits) if kits else None, "comp": rng.choice(comps) if comps and rng.random() < 0.6 else None}
    out["instruments"] = {**SM.instruments(found, genre, None), **(out.get("instruments") or {})}
