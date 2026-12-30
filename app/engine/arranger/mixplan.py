from __future__ import annotations

ELECTRONIC = {"house", "techno", "trance", "dnb", "dubstep", "trap", "pop", "latin", "afro"}
PUMP = {"house", "techno", "trance", "dubstep", "dnb"}

ROLE_MIX = {
    "drums": {"vol": -2.0, "pan": 0.0, "rev": -60, "dly": -60},
    "perc": {"vol": -10.0, "pan": 0.3, "rev": -24, "dly": -60},
    "bass": {"vol": -3.0, "pan": 0.0, "rev": -60, "dly": -60},
    "chords": {"vol": -7.0, "pan": -0.12, "rev": -18, "dly": -60},
    "pad": {"vol": -11.0, "pan": 0.0, "rev": -13, "dly": -60},
    "arp": {"vol": -12.0, "pan": 0.35, "rev": -18, "dly": -17},
    "lead": {"vol": -5.0, "pan": 0.0, "rev": -14, "dly": -16},
    "counter": {"vol": -10.0, "pan": -0.3, "rev": -15, "dly": -60},
    "fx": {"vol": -13.0, "pan": 0.0, "rev": -20, "dly": -60},
}
ROOM_ARCH = {"rock", "folk", "ballad", "pop", "rnb", "lofi", "latin", "afro", "cine"}
ROOM = {"drums": -20, "perc": -15, "chords": -24, "counter": -22, "lead": -27, "bass": -60, "pad": -60, "arp": -60, "fx": -60}


def room_send(role: str, arch: str) -> float:
    v = ROOM.get(role, -60)
    if v <= -59:
        return -60
    return v if arch in ROOM_ARCH else v - 6


TARGET_DB = {"drums": 0.0, "bass": -1.5, "chords": -7.0, "pad": -11.0, "lead": -4.0, "arp": -10.0, "counter": -10.0, "perc": -11.0, "fx": -12.0}


BED = {"pop": 3.0, "rnb": -2.0, "lofi": 0.0, "rock": 6.0, "folk": 5.0, "ballad": 4.0, "cine": 2.0, "house": -5.5, "techno": -4.0, "trance": -1.0, "dnb": 0.0, "dubstep": 0.5, "trap": 0.5, "latin": 0.5, "afro": 0.5}


def targets(arch: str, riff: bool = False) -> dict:
    b = BED.get(arch, -0.5)
    out = {"chords": b - 2.5, "pad": b - 6.5, "arp": b - 9.0, "counter": b - 9.5, "lead": max(-4.5, min(-1.5, b - 2.0))}
    if riff:
        out.update(chords=b - 1.0, pad=b - 8.5, lead=-6.0)
    elif arch in ("house", "techno"):
        out["lead"] = -5.5
    return {k: round(v, 1) for k, v in out.items()}


DULL = (0, 4, 26, 42, 60)


def chain(role: str, arch: str, inst: dict) -> list:
    acoustic = inst.get("engine") in ("gm", "gmkit")
    if role == "drums":
        dense = {"threshold": -30 if arch == "trap" else -27, "ratio": 5, "makeup": 6, "attack": 8, "release": 110}
        live = acoustic and arch in ("ballad", "folk", "cine", "lofi")
        c = [["transient", "Панчеві барабани", {"attack": 0.1, "sustain": 0.25, "out": -2}], ["eq", "Барабани: чисто"], ["comp", "Барабани: удар", dense]]
        if arch != "trap":
            c.append(["drive", "Барабани: агресія", {"drive": 5 if live else 7, "mix": 0.3 if live else 0.4, "output": -2}])
        return c + [["reverb", "Кімната HD", {"mix": 0.18 if live else 0.14, "decay": 0.7 if live else 0.55}]]
    if role == "perc":
        return [["eq", "Барабани: чисто"]]
    if role == "bass":
        c = [["eq", "Бас: тіло"], ["comp", "Бас: рівний"]]
        if arch in ("trap", "dubstep", "dnb", "techno") and not acoustic:
            c.append(["drive", "Теплий бас"])
        return c + [["stereo", "Моно"], ["duck", "Бас під бочку", "@drums"]]
    if role == "chords":
        c = [["eq", "Гармонія: тіло"]] + ([["duck", "Пади: дихання", "@drums"]] if arch in PUMP else [])
        if not acoustic:
            c.append(["chorus", "Легкий"])
        if inst.get("program") in (4, 5) or "Rhodes" in str(inst.get("preset", "")):
            c.append(["tremolo", "Rhodes"])
        return c + ([["stereo", "Широко"]] if not acoustic else [])
    if role == "pad":
        return [["eq", "Гармонія: тіло"], ["chorus", "Широкий пад"], ["stereo", "Широко"]] + ([["duck", "EDM-помпа" if arch in ("house", "trance", "dubstep") else "Пади: дихання", "@drums"]] if arch in PUMP else [])
    if role == "arp":
        return [["filter", "Тонкий (HP)", {"cutoff": 240}], ["stereo", "Широко"]]
    if role == "lead":
        return [["eq", "Яскравіше" if inst.get("program") in DULL else "Гармонія: тіло"]] + ([["chorus", "Легкий"]] if not acoustic else [])
    if role == "counter":
        return [["eq", "Гармонія: тіло"]]
    return []


def buses(arch: str) -> list:
    rev = "Кімната HD" if arch in ("trap", "techno", "latin", "afro") else "Собор HD" if arch == "cine" else "Плейт HD" if arch in ("pop", "rnb", "house", "lofi") else "Зал HD"
    wet = {"mix": 1}
    return [{"id": "bus_rev", "name": "Ревер", "color": "#38bdf8", "kind": "reverb", "fx": [["reverb", rev, wet], ["eq", "Шина: чисто"]], "vol": 0.0, "pan": 0.0, "mute": False},
            {"id": "bus_room", "name": "Кімната", "color": "#22d3ee", "kind": "reverb", "fx": [["reverb", "Кімната HD", {"mix": 1, "decay": 0.55, "predelay": 4}], ["eq", "Шина: чисто"]], "vol": 0.0, "pan": 0.0, "mute": False},
            {"id": "bus_dly", "name": "Дилей", "color": "#a78bfa", "kind": "delay", "fx": [["delay", "Ефірний", wet], ["eq", "Шина: чисто"]], "vol": -2.0, "pan": 0.0, "mute": False}]


def master() -> list:
    return [["eq", "Тепліше"], ["drive", "Master: плівка"], ["mbcomp", "Master: склеїти"], ["limiter", "Master: делікатно"]]


def _lift(e: float, role: str) -> float:
    f = 0.45 if role in ("drums", "perc") else 1.0
    return round(-6.5 * f * max(0.0, 1.0 - e) ** 1.4, 2)


WOBBLE_RATES = [0.5, 0.25, 0.5, 1 / 3]


def _wobble(spec: dict, bpb: int) -> list:
    pts = []
    for s in spec["sections"]:
        if s["kind"] not in ("drop", "chorus"):
            continue
        for b in range(s["bars"]):
            rate = WOBBLE_RATES[(b // 2 + s.get("index", 1)) % len(WOBBLE_RATES)]
            if b % 4 == 3:
                rate = 0.25 if rate != 0.25 else 0.125
            t = (s["start_bar"] + b) * bpb
            end = t + bpb
            lo, hi = (180.0, 2600.0) if b % 8 < 6 else (260.0, 4200.0)
            k = 0
            while t < end - 1e-6:
                pts.append([round(t, 4), lo if k % 2 == 0 else hi])
                t += rate
                k += 1
        a = (s["start_bar"] + s["bars"]) * bpb
        pts.append([round(a - 0.01, 4), 20000.0])
    return pts


def automation(spec: dict, role: str, arch: str, style: str | None = None) -> dict:
    bpb = spec["meter"]["numerator"]
    secs = spec["sections"]
    auto = {"vol": [], "cut": []}
    vol = []
    prev = None
    for i, s in enumerate(secs):
        a = s["start_bar"] * bpb
        b = (s["start_bar"] + s["bars"]) * bpb
        o = 0.0 if role == "fx" else _lift(s["energy"], role)
        if s["kind"] in ("build", "prechorus") and role in ("chords", "pad", "arp", "lead") and s["bars"] >= 4:
            auto["cut"] += ([[a - 0.01, 20000.0]] if a > 0 else []) + [[a, 1500.0], [b - 0.25, 16000.0], [b, 20000.0]]
        elif s["bars"] >= 8 and (s["kind"] in ("verse", "bridge", "breakdown") and role == "pad" or s["kind"] in ("verse", "breakdown") and role == "arp" and arch in ("house", "techno", "trance", "dnb", "dubstep")):
            lo, hi = (2400.0, 9000.0) if role == "pad" else (1800.0, 12000.0)
            auto["cut"] += ([[a - 0.01, 20000.0]] if a > 0 else []) + [[a, lo], [b - 0.25, hi], [b, 20000.0]]
        if prev is not None and prev != o and a > 0:
            vol.append([a - 0.25, prev])
        if s["kind"] == "intro" and i == 0 and role in ("pad", "chords", "arp") and s["bars"] >= 2:
            vol += [[0.0, -30.0], [min(b, 2 * bpb), o]]
        else:
            vol.append([a, o])
        end = o
        if s["kind"] in ("build", "prechorus") and role != "fx" and i + 1 < len(secs):
            end = _lift(secs[i + 1]["energy"], role)
            vol.append([b - 0.25, end])
        elif role in ("pad", "arp", "chords") and s["kind"] in ("verse", "bridge", "breakdown") and s["bars"] >= 4 and i + 1 < len(secs) and secs[i + 1]["kind"] in ("chorus", "drop"):
            end = max(o, _lift(secs[i + 1]["energy"], role)) + (1.0 if role != "chords" else 0.0)
            if end - o >= 0.5:
                vol += [[b - 2 * bpb, o], [b - 0.25, end]]
            else:
                end = o
        if s["kind"] == "outro" and i == len(secs) - 1 and s["bars"] >= 2:
            fade = min(4, s["bars"]) * bpb
            vol += [[b - fade, o], [b, -40.0]]
        prev = end
    auto["vol"] = vol if any(abs(v) > 0.01 for _, v in vol) else []
    from .candy import dives

    d = dives(spec, role, arch)
    if d:
        auto["cut"] = [p for p in auto["cut"] if not any(d[i][0] <= p[0] <= d[i + 2][0] for i in range(0, len(d), 3))] + d
    from .chops import muffle

    m = muffle(spec, role)
    if m:
        auto["cut"] = m + [p for p in auto["cut"] if any(s["kind"] in ("build", "prechorus") and s["start_bar"] * bpb <= p[0] <= (s["start_bar"] + s["bars"]) * bpb for s in secs)]
    if role == "bass" and style == "wobble":
        w = _wobble(spec, bpb)
        if w:
            first = w[0][0]
            auto["cut"] = sorted([p for p in auto["cut"] if not (first <= p[0])] + ([[first - 0.01, 20000.0]] if first > 0 else []) + w)
    for k in auto:
        auto[k].sort(key=lambda x: x[0])
        dedup = []
        for p in auto[k]:
            if dedup and abs(dedup[-1][0] - p[0]) < 1e-6:
                dedup[-1] = p
            else:
                dedup.append(p)
        auto[k] = dedup
        if auto[k] and k == "cut":
            last = auto[k][-1]
            if last[1] < 20000:
                auto[k].append([last[0] + 0.01, 20000.0])
    return {k: v for k, v in auto.items() if v}
