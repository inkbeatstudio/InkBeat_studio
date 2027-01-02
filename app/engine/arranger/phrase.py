from __future__ import annotations

import random

from .. import phrases as PH
from . import contracts as K
from . import fusion as FU
from . import mood as MD
from . import profiles as PR
from . import prompt as PP

QUIET = ("intro", "bridge", "breakdown", "outro")
LOUD = ("chorus", "drop", "postchorus")
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
PLAIN = ("as", "turn", "breath")
LEVEL = {"lead": -7.5, "perc": -11.0}


def genres(req: dict) -> list:
    text = str(req.get("prompt") or "")
    mixed = FU.wanted(req)
    return mixed or [PR.match(text, req.get("preset") or req.get("profile"))]


def prepare(req: dict, skip=()) -> dict:
    if not PH.rows():
        raise RuntimeError("Бібліотеку живих фраз не знайдено. Оновіть програму.")
    req = dict(req)
    text = str(req.get("prompt") or "")
    said = PP.parse(text)
    if req.get("surprise") and not text and not req.get("preset"):
        req["preset"] = random.Random(f"{req['seed']}:any").choice(sorted(PR.PROFILES))
        req["surprise"] = False
    ids = genres(req)
    seed, authors = int(req["seed"]), bool(req.get("authors"))
    mood = req.get("mood") if req.get("mood") in ("dark", "low", "bright") else MD.parse(text)
    given = req.get("bpm") or said.get("bpm")
    lo, hi = (float(given), float(given)) if given else FU.fuse(ids[0], ids[1:])["bpm"]
    got = req.get("hero") and [str(req["hero"])] or PH.heroes(ids, float(lo), float(hi), seed, mood, authors, skip)
    if not got:
        raise RuntimeError("Для цього темпу немає живих фраз. Змініть темп або дозвольте фрази з авторами.")
    hero = None
    for pid in got[:6]:
        try:
            PH.raw(pid)
            hero = PH.rows()[pid]
            break
        except RuntimeError as e:
            last = e
    if hero is None:
        raise last
    near = hero["bpm"] * PH.pace(hero["bpm"], (lo * hi) ** 0.5)[1]
    bpm = float(given) if given else round(max(float(lo), min(float(hi), near)), 2)
    key, mode = hero["key"], hero["mode"]
    asked = req.get("key") or said.get("key")
    if asked not in (None, "", "auto"):
        from . import theory as T

        k, m = T.parse_key(str(asked), (key, mode))
        semi = PH.shift(hero, k, m)
        if abs(semi) <= 4 and (m == "minor") == (mode == "minor"):
            key, mode = k, m
    beats = int(round(hero["beats"] / PH.pace(hero["bpm"], bpm)[1]))
    loop = PH.chords(hero, bpm, key, mode, beats)
    rows = [[a + t, e + t, r, q] for t in range(0, 1600, beats) for a, e, r, q in loop]
    req.update(bpm=bpm, key=f"{NAMES[key]} {mode}", modulate=False, meter=[4, 4], reference={"title": "", "chords": rows, "melody": True},
               exclude=sorted(set(req.get("exclude") or []) | {"counter", "arp"}), phrase={"id": hero["id"], "beats": beats, "authors": authors, "genres": ids})
    return req


def _ticks(t: dict, rows: list, ppq: int) -> list:
    return [{"id": f"{t['id']}_{i}", "start_tick": int(round(a * ppq)), "duration_tick": max(20, int(round(d * ppq))), "pitch": int(p), "velocity": int(v)} for i, (a, d, p, v) in enumerate(sorted(rows))]


def _ref(z: dict) -> dict:
    return {"engine": "gm", "program": 25, "bank": 0, "name": z["name"], "phrase": z["src"]["inst"]}


def _track(spec: dict, role: str, name: str, z: dict, rows: list, pan: float = 0.0, info: dict | None = None) -> dict:
    from . import mixplan as MP

    tid = f"arr_{role}"
    fx = [["eq", "Гармонія: тіло"], ["duck", "Пади: дихання", "@drums"]] if role == "chords" else [["eq", "Гармонія: тіло"], ["stereo", "Широко"]] if role == "lead" else [["filter", "Тонкий (HP)", {"cutoff": 240}]]
    t = {"id": tid, "role": role, "name": name, "color": K.ROLE_COLORS[role], "instrument_ref": _ref(z), "fx": fx, "mix": {"vol": MP.ROLE_MIX[role]["vol"], "pan": pan},
         "sends": {"bus_rev": -19 if role == "lead" else -24, "bus_room": -60, "bus_dly": -22 if role == "lead" else -60}, "automation": {"vol": [], "cut": []}, "phrase": info or {}}
    t["notes"] = _ticks(t, rows, spec["ppq"])
    return t


def _sweep(spec: dict) -> list:
    pts = []
    for s in spec["sections"]:
        a, z = s["start_bar"] * 4.0, (s["start_bar"] + s["bars"]) * 4.0
        if s["kind"] == "intro":
            pts += [[a, 700.0], [z - 0.3, 9000.0], [z, 20000.0]]
        elif s["kind"] in ("bridge", "breakdown"):
            pts += [[a, 1400.0], [z - 0.3, 12000.0], [z, 20000.0]]
        elif s["kind"] == "outro":
            pts += [[a, 20000.0], [z, 900.0]]
    return [p for i, p in enumerate(pts) if i == 0 or p[0] > pts[i - 1][0] - 1e-6]


def rows_for(way: str, z: dict, loop: list, a: float, e: float, seed: int) -> list:
    beats = int(z["beats"])
    if way == "turn":
        return PH.turned(beats, a, e, seed, loop)
    rows = PH.straight(beats, a, e)
    return PH.breathing(rows, seed) if way == "breath" else rows


def dress(spec: dict, progress=None) -> dict:
    say = progress or (lambda f, m=None: None)
    info = spec["phrase"]
    hero = PH.rows()[info["id"]]
    bpm, key, mode, seed, ids, authors = float(spec["bpm"]), spec["key"]["tonic"], spec["key"]["mode"], int(spec["seed"]), info["genres"], info["authors"]
    say(0.1, "Готую живу фразу…")
    semi = PH.shift(hero, key, mode)
    z = PH.cut(hero["id"], bpm, semi)
    loop = PH.chords(hero, bpm, key, mode, int(z["beats"]))
    rows: list = []
    for s in spec["sections"]:
        a, e = s["start_bar"] * 4.0, (s["start_bar"] + s["bars"]) * 4.0
        rows += rows_for("breath" if s["kind"] not in QUIET and s["kind"] not in LOUD else "as", z, loop, a, e, seed)
    main = _track(spec, "chords", PH.INST[hero["inst"]][0], z, rows, 0.0, {"id": hero["id"], "semi": semi, "way": "as"})
    main["automation"]["cut"] = _sweep(spec)
    used, tracks = [hero["id"]], [main]
    say(0.45, "Добираю другу живу фразу…")
    big_s = [s for s in spec["sections"] if s["kind"] in LOUD] or [s for s in spec["sections"] if s["kind"] not in QUIET]
    for pid in PH.match(hero, bpm, key, mode, seed, ids, authors)[:4]:
        try:
            row = PH.rows()[pid]
            y = PH.cut(pid, bpm, PH.shift(row, key, mode))
            got = [n for s in big_s for n in PH.straight(int(y["beats"]), s["start_bar"] * 4.0, (s["start_bar"] + s["bars"]) * 4.0)]
            tracks.append(_track(spec, "lead", f"Друга фраза: {PH.INST[row['inst']][0].lower()}", y, got, 0.18, {"id": pid, "semi": y["semi"], "way": "as"}))
            used.append(pid)
            break
        except (RuntimeError, ValueError, OSError):
            continue
    say(0.7, "Додаю живий ритм…")
    lively = [s for s in spec["sections"] if s["kind"] not in ("intro", "bridge", "outro")]
    for pid in PH.beats_for(ids, bpm, seed, authors)[:3]:
        try:
            y = PH.cut(pid, bpm, 0)
            got = [n for s in lively for n in PH.straight(int(y["beats"]), s["start_bar"] * 4.0, (s["start_bar"] + s["bars"]) * 4.0)]
            tracks.append(_track(spec, "perc", "Живий ритм", y, got, 0.0, {"id": pid, "semi": 0, "way": "as"}))
            used.append(pid)
            break
        except (RuntimeError, ValueError, OSError):
            continue
    mine = {t["role"] for t in tracks}
    spec["tracks"] = [t for t in spec["tracks"] if t["role"] not in mine | {"lead", "pad", "arp", "counter"}] + tracks
    spec["role_targets"] = {**(spec.get("role_targets") or {}), "chords": max(-3.5, float((spec.get("role_targets") or {}).get("chords", -4))), **LEVEL}
    spec["credits"] = [PH.credit(x) for x in used]
    spec["warnings"] = K.validate(spec)
    say(1.0, "Фрази готові")
    return spec


def line(data: dict) -> dict:
    pid = str(data["id"])
    rows = PH.rows()
    if pid not in rows:
        raise ValueError("Цю фразу не знайдено в бібліотеці.")
    bpm, key, mode = float(data["bpm"]), int(data["key"]) % 12, "major" if data.get("mode") == "major" else "minor"
    way = data.get("way") if data.get("way") in PLAIN else "as"
    seed, drums = int(data.get("seed") or 1), rows[pid]["kind"] == "drums"
    semi = 0 if drums else PH.shift(rows[pid], key, mode)
    z = PH.cut(pid, bpm, semi)
    loop = PH.chords(rows[pid], bpm, key, mode, int(z["beats"]))
    notes: list = []
    for s in (data.get("sections") or [])[:60]:
        kind, a = str(s["kind"]), float(s["start_bar"]) * 4
        part = str(data.get("where") or "all")
        if part == "loud" and kind not in LOUD or part == "lively" and kind in ("intro", "bridge", "outro"):
            continue
        notes += rows_for("as" if drums and way == "turn" else way, z, loop, a, a + float(s["bars"]) * 4, seed)
    return {"inst": PH.instrument(z["src"]["inst"]), "ref": _ref(z), "notes": [[round(a, 5), round(d, 5), int(p), int(v)] for a, d, p, v in sorted(notes)], "phrase": {"id": pid, "semi": semi, "way": way}, "name": z["name"], "credit": PH.credit(pid)}
