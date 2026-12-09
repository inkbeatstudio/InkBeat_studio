from __future__ import annotations

import math

SCHEMA_VERSION = 1
ENGINE_VERSION = "1.0.0"
PPQ = 960
ROLES = ("drums", "perc", "bass", "chords", "pad", "arp", "lead", "counter", "fx")
ROLE_NAMES = {"drums": "Барабани", "perc": "Перкусія", "bass": "Бас", "chords": "Акорди", "pad": "Пад", "arp": "Арпеджіо",
              "lead": "Мелодія", "counter": "Контрмелодія", "fx": "Переходи (FX)"}
ROLE_COLORS = {"drums": "#f59e0b", "perc": "#fb923c", "bass": "#8b5cf6", "chords": "#22c55e", "pad": "#6366f1", "arp": "#06b6d4",
               "lead": "#f43f5e", "counter": "#14b8a6", "fx": "#94a3b8"}
METERS = (2, 3, 4, 5, 7)
COMPOUND = (6, 12)
LIMITS = {"bpm": (40, 260), "seconds": (8, 600), "prompt": 600, "title": 80, "bars": (4, 512)}


class SpecError(ValueError):
    pass


def beat_ticks(spec: dict) -> int:
    return spec["ppq"] * 4 // spec["meter"]["denominator"]


def bar_ticks(spec: dict) -> int:
    return spec["meter"]["numerator"] * beat_ticks(spec)


def app_bpm(spec: dict) -> float:
    return spec["bpm"] * spec["meter"]["denominator"] / 4


def compound(spec: dict) -> bool:
    return spec["meter"].get("denominator") == 8


def _num(x, name):
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(float(x)):
        raise SpecError(f"{name}: не число")
    return x


def validate(spec: dict) -> list[str]:
    warn = []
    if spec.get("schema_version") != SCHEMA_VERSION:
        raise SpecError("schema_version")
    ppq = spec.get("ppq")
    if ppq != PPQ:
        raise SpecError("ppq")
    bpm = _num(spec.get("bpm"), "bpm")
    if not LIMITS["bpm"][0] <= bpm <= LIMITS["bpm"][1]:
        raise SpecError("bpm поза межами 40–260")
    m = spec.get("meter") or {}
    if not ((m.get("denominator") == 4 and m.get("numerator") in METERS) or (m.get("denominator") == 8 and m.get("numerator") in COMPOUND)):
        raise SpecError("Підтримуються розміри 2/4, 3/4, 4/4, 5/4, 7/4, 6/8 і 12/8")
    key = spec.get("key") or {}
    if not isinstance(key.get("tonic"), int) or not 0 <= key["tonic"] < 12 or key.get("mode") not in ("major", "minor"):
        raise SpecError("key")
    total = spec.get("total_ticks")
    _num(total, "total_ticks")
    bar = bar_ticks(spec)
    secs = spec.get("sections") or []
    if not secs:
        raise SpecError("немає секцій")
    pos = 0
    ids = set()
    for s in secs:
        if s["id"] in ids:
            raise SpecError("повторний id секції")
        ids.add(s["id"])
        if s["start_tick"] != pos or s["end_tick"] <= s["start_tick"]:
            raise SpecError("секції мають іти підряд без проміжків")
        if (s["end_tick"] - s["start_tick"]) % bar:
            raise SpecError("секція не кратна такту")
        if not 0 <= s["energy"] <= 1:
            raise SpecError("energy")
        pos = s["end_tick"]
    if pos != total:
        raise SpecError("секції не покривають усю пісню")
    cpos = 0
    for c in spec.get("chords") or []:
        if c["start_tick"] != cpos or c["end_tick"] <= c["start_tick"]:
            raise SpecError("акорди мають іти підряд")
        if not 0 <= c["root"] < 12:
            raise SpecError("корінь акорду")
        cpos = c["end_tick"]
    if spec.get("chords") and cpos != total:
        raise SpecError("акорди не покривають пісню")
    tids = set()
    for t in spec.get("tracks") or []:
        if t["id"] in tids:
            raise SpecError("повторний id доріжки")
        tids.add(t["id"])
        if t["role"] not in ROLES:
            raise SpecError("невідома роль")
        nids = set()
        for n in t["notes"]:
            nid, st, du, p, v = n["id"], n["start_tick"], n["duration_tick"], n["pitch"], n["velocity"]
            if nid in nids:
                raise SpecError("повторний id ноти")
            nids.add(nid)
            if not (isinstance(st, int) and isinstance(du, int) and st >= 0 and du > 0):
                raise SpecError("час ноти")
            if st >= total:
                raise SpecError(f"нота за межами пісні ({t['id']})")
            if not (0 <= p <= 127 and 1 <= v <= 127):
                raise SpecError("висота або гучність ноти")
            if st + du > total + bar:
                warn.append(f"{t['id']}: хвіст ноти за межами пісні")
        if not t["notes"]:
            warn.append(f"{t['id']}: порожня партія")
    return warn
