from __future__ import annotations

import copy
import tempfile
from pathlib import Path

from . import ear as EA

ROUNDS = {"fast": 0, "studio": 1, "ultimate": 2}
TRIES = {"studio": 6, "ultimate": 8}
FIRST = ("lead:voice", "chords:+", "pad:-", "lead:-", "chords:voice", "bass:+", "drums:+", "lead:+", "bass:-", "drums:-", "chords:-")
GAIN = 0.03
STEPS = [
    ("bass", 2.5, "Бас заслабкий", "підняти бас на 2,5 дБ"), ("bass", -2.5, "Бас гуде й закриває решту", "опустити бас на 2,5 дБ"),
    ("lead", -3.0, "Мелодія занадто випирає", "опустити мелодію на 3 дБ"), ("lead", 2.0, "Мелодію погано чути", "підняти мелодію на 2 дБ"),
    ("drums", 2.0, "Ударним бракує удару", "підняти ударні на 2 дБ"), ("drums", -2.0, "Ударні закривають музику", "опустити ударні на 2 дБ"),
    ("chords", 2.5, "Акорди затихі, звук порожній", "підняти акорди на 2,5 дБ"), ("chords", -2.5, "Акорди загромаджують середину", "опустити акорди на 2,5 дБ"),
    ("pad", -5.0, "Тло робить звук мутним", "опустити тло на 5 дБ"),
]
SWAPS = {"lead": "Тембр мелодії не пасує", "chords": "Тембр акордів не пасує"}
NAMES = {"lead": "мелодію", "chords": "акорди"}


def _shift(spec: dict, role: str, db: float) -> bool:
    hit = [t for t in spec["tracks"] if t["role"] == role]
    if not hit:
        return False
    from .arranger.mixplan import TARGET_DB

    goals = spec.setdefault("role_targets", {})
    goals[role] = round(goals.get(role, TARGET_DB.get(role, -8.0)) + db, 1)
    for t in hit:
        t["mix"]["vol"] = round(max(-40.0, min(12.0, t["mix"]["vol"] + db)), 1)
    if role == "chords" and any(t["role"] == "arp" and t["mix"].get("pan") == 0.8 for t in spec["tracks"]):
        _shift(spec, "arp", db)
    return True


def _voices(spec: dict, role: str) -> list[dict]:
    from .arranger import engine as E, fusion as FU

    t = next((t for t in spec["tracks"] if t["role"] == role), None)
    if t is None:
        return []
    now = E._voice_id(t["instrument_ref"])
    out = []
    for a in (FU.of(spec).get("alts") or {}).get(role) or []:
        if E._voice_id(a) != now and all(E._voice_id(a) != E._voice_id(b) for b in out):
            out.append(a)
    return out


def _swap(spec: dict, role: str, ref: dict) -> None:
    from .arranger import fusion as FU, mixplan as MP

    arch = FU.of(spec)["arch"]
    for t in spec["tracks"]:
        if t["role"] == role:
            t["instrument_ref"] = copy.deepcopy(ref)
            t["fx"] = MP.chain(role, arch, ref)


def ideas(spec: dict, done: set, locked: set) -> list[tuple]:
    from .arranger import ideas as ID

    out = []
    for role, db, why, what in STEPS:
        key = f"{role}:{'+' if db > 0 else '-'}"
        if key in done or f"{role}:{'-' if db > 0 else '+'}" in done:
            continue
        s = copy.deepcopy(spec)
        if _shift(s, role, db):
            out.append((key, why, what, s))
    for role in ("lead", "chords"):
        if spec.get("fusion_way") == "turns" or role in locked or f"{role}:voice" in done:
            continue
        for ref in _voices(spec, role)[:2]:
            s = copy.deepcopy(spec)
            _swap(s, role, ref)
            out.append((f"{role}:voice", SWAPS[role], f"зіграти {NAMES[role]} іншим інструментом: {ID._title(ref)}", s))
    return sorted(out, key=lambda x: FIRST.index(x[0]))


def _files(rows: list, folder: Path, cancel=None) -> list[Path]:
    from .arranger import ideas as ID

    out = []
    for i, s in enumerate(rows):
        f = folder / f"{len(list(folder.glob('*.wav')))}_{i}.wav"
        ID.preview(s, f, cancel)
        out.append(f)
    return out


def improve(spec: dict, quality: str = "studio", locked: set | None = None, progress=None, cancel=None) -> dict | None:
    rounds = ROUNDS.get(quality, 1)
    if not rounds or not EA.ready() or not spec.get("tracks"):
        return None
    from .arranger import ideas as ID

    if not ID.ready():
        return None
    say = progress or (lambda f, m=None: None)
    genres = [spec["genre"]] + list(spec.get("fusion") or [])
    work = copy.deepcopy(spec)
    done: set = set()
    steps = []
    try:
        with tempfile.TemporaryDirectory(prefix="inkbeat_prod_") as tmp:
            tmp = Path(tmp)
            say(0.0, "Автопродюсер слухає композицію…")
            ID.level(work, cancel)
            now = None
            first = None
            for k in range(rounds):
                rows = ideas(work, done, set(locked or ()))[: TRIES.get(quality, 6)]
                if not rows:
                    break
                batch = ([work] if now is None else []) + [r[3] for r in rows]
                got = EA.hear(_files(batch, tmp, cancel), genres)
                for f in tmp.glob("*.wav"):
                    f.unlink(missing_ok=True)
                if not got:
                    return None
                if now is None:
                    now = first = got.pop(0)
                best = max(range(len(rows)), key=lambda i: got[i]["score"])
                if got[best]["score"] < now["score"] + GAIN:
                    break
                key, why, what, work = rows[best]
                done.add(key)
                steps.append({"why": why, "what": what, "gain": round(got[best]["score"] - now["score"], 3)})
                now = got[best]
                say((k + 1) / rounds, "Автопродюсер виконує вказівки…")
    except InterruptedError:
        raise
    except Exception:
        return None
    if first is None:
        return None
    if steps:
        swapped = {t["id"]: t for t in work["tracks"]}
        for t in spec["tracks"]:
            w = swapped.get(t["id"])
            if w is not None and w["instrument_ref"] != t["instrument_ref"]:
                t["instrument_ref"], t["fx"] = w["instrument_ref"], w["fx"]
        spec["role_targets"] = work.get("role_targets")
        spec.pop("audio_probe", None)
    spec["producer"] = {"before": first, "after": now, "steps": steps}
    return spec["producer"]
