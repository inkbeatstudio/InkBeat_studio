from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from . import adapter as AD
from . import audio_score as AS
from . import engine as E
from . import novelty as NV
from . import originality as OR
from . import registry as RG
from . import tone as TN

POOL = {"fast": 6, "studio": 14, "ultimate": 26}
REACH = 14.0
BARS = 8


def ready() -> bool:
    from .. import native_render as NR

    return bool(NR.binary())


def _name(spec: dict, role: str) -> str:
    r = next((t["instrument_ref"] for t in spec["tracks"] if t["role"] == role), {})
    return str(r.get("pack") or r.get("name") or r.get("preset") or "")


def _title(r: dict) -> str:
    if r.get("pack"):
        from .. import content as CT

        for p in CT.manifest()["packs"]:
            if p["id"] == r["pack"][0]:
                return next((i["name"] for i in p["instruments"] if i["id"] == r["pack"][1]), "") or str(r.get("preset") or "")
    return str(r.get("name") or r.get("preset") or "")


def flavored(req: dict, genre: str, flavor: str, shift: int = 0) -> dict:
    from . import engine as EN
    from . import fusion as FU
    from . import mood as MD
    from . import prompt as PP

    out = dict(req)
    said = PP.parse(str(req.get("prompt") or ""))
    base = float(req.get("energy") if req.get("energy") is not None else said.get("energy", 0.72))
    own = req.get("mood") or MD.parse(str(req.get("prompt") or ""))
    if flavor == "drive":
        out["energy"] = round(min(1.0, base + 0.2), 2)
        out["complexity"] = round(min(0.9, float(req.get("complexity") if req.get("complexity") is not None else 0.5) + 0.15), 2)
    elif flavor == "deep":
        out["energy"] = round(max(0.35, base - 0.2), 2)
        if not own:
            out["mood"] = "dark"
        elif own == "dark":
            out["complexity"] = 0.35
    if shift:
        prof = FU.profile(genre, FU.wanted(req)[1:], out.get("mood") or own)
        inst = dict(out.get("instruments") or {})
        for role in ("chords", "lead"):
            alts = (prof.get("alts") or {}).get(role) or []
            if role in inst or role == "lead" and said.get("voice") or len(alts) < 2:
                continue
            now = EN._pick_inst(prof, role, int(req["seed"]))
            at = next((i for i, x in enumerate(alts) if x == now), 0)
            inst[role] = dict(alts[(at + shift) % len(alts)])
        out["instruments"] = inst
    return out


def _pick(rows: list, out: list):
    def gain(x):
        sp, sc, _ = x
        near = max((NV.similarity(sc["sig"], o[1]["sig"]) for o in out), default=0.0)
        same = sum(_name(sp, r) == _name(o[0], r) for o in out for r in ("chords", "lead")) / (2 * len(out)) if out else 0.0
        return sc["total"] - 0.5 * near - 0.3 * same
    return max(rows, key=gain)


def span(spec: dict) -> tuple[float, float] | None:
    ppq, bar = spec["ppq"], AS.K.bar_ticks(spec)
    peaks = [s for s in spec["sections"] if s["kind"] in ("chorus", "drop")]
    if not peaks:
        return AS.excerpt(spec)
    s = max(peaks, key=lambda x: (min(BARS, x["bars"]), x["energy"], -x["start_tick"]))
    size = BARS if 60 / spec["bpm"] * spec["meter"]["numerator"] * BARS <= 26 else BARS // 2
    return s["start_tick"] / ppq, min(s["end_tick"], s["start_tick"] + size * bar) / ppq


def level(spec: dict, cancel=None) -> None:
    loud = AS._measure(spec, None, cancel, AS.BAL_BUDGET)
    if not loud:
        return
    loud.pop("__crest", None)
    from .mixplan import TARGET_DB

    for t in spec["tracks"]:
        lv = loud.get(str(t["id"]))
        if lv is None:
            continue
        want = AS.BAL_REF + (spec.get("role_targets") or {}).get(t["role"], TARGET_DB.get(t["role"], -8.0))
        t["mix"]["vol"] = round(max(-40.0, min(12.0, t["mix"]["vol"] + max(-REACH, min(REACH, want - lv)))), 1)


def preview(spec: dict, out: Path, cancel=None) -> float:
    import numpy as np
    import soundfile as sf

    from .. import native_render as NR

    with tempfile.TemporaryDirectory(prefix="inkbeat_idea_") as tmp:
        tmp = Path(tmp)
        plan, _ = AS.plan_from_spec(spec, tmp, 44100)
        AS._cut(plan, span(spec))
        rep = NR.render(plan, tmp, tmp / "a.wav", sr=44100, timeout=120.0, cancel=cancel)
        if rep.get("error"):
            raise RuntimeError(str(rep["error"]))
        y, sr = sf.read(str(tmp / "a.wav"), dtype="float32", always_2d=True)
    want = (spec.get("tone") or {}).get("curve") or TN.target(spec["arch"], spec.get("mood") == "dark")
    y = TN.match(y.T, sr, want).T
    lv = AS.loudness(y.T, sr)
    if lv is not None:
        y = y * 10 ** ((-13.0 - lv) / 20)
    y = np.tanh(y * 1.02) * 0.97
    f = min(len(y) // 4, int(0.6 * sr))
    y[-f:] *= np.linspace(1, 0, f, dtype=np.float32)[:, None]
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out), y, sr, subtype="PCM_16")
    return round(len(y) / sr, 1)


FLAVORS = ("main", "drive", "deep")
SEEN: dict = {}


def remember(spec: dict) -> None:
    from . import taste as TS

    from . import liking as LK

    SEEN[int(spec["seed"])] = dict(TS.features(spec), ear=LK.of_spec(spec))
    LK.hold(spec["seed"], spec.get("liking"))
    while len(SEEN) > 60:
        SEEN.pop(next(iter(SEEN)))


def picked(seed: int, others: list) -> bool:
    from . import taste as TS

    best = SEEN.get(int(seed))
    if best is None or not TS.load().get("on"):
        return False
    from . import liking as LK

    rest = [SEEN[int(s)] for s in others if int(s) in SEEN and int(s) != int(seed)]
    clean = lambda x: {k: v for k, v in x.items() if k != "ear"}
    TS.chosen(clean(best), [clean(x) for x in rest])
    for x in rest:
        if best.get("ear") and x.get("ear"):
            LK.vote(best["ear"], x["ear"], best["genre"], 0.3)
    return True


def make(req: dict, base: int, prepare, pool: list, folder: Path, n: int = 3, progress=None, cancel=None, taste=None) -> list[dict]:
    from . import manner as MN

    say = progress or (lambda f, m=None: None)
    k = max(2, POOL.get(str(req.get("quality") or "studio"), 14) // n)
    marks = lambda i: FLAVORS[i % len(FLAVORS)]

    def one(seed, flavor, shift=0):
        spec = E.generate(prepare(dict(req, seed=seed), flavor, shift))
        spec["originality"] = OR.check(spec)
        sc = NV.score(spec, pool)
        tot = sc["total"] - (0.5 if spec["originality"]["matches"] else 0.0) + E.FIT_WEIGHT * (MN.fit(spec) or 0.0)
        return spec, dict(sc, total=tot + (taste(spec) if taste is not None else 0.0)), shift

    slots = []
    for i in range(n):
        slots.append([one((base + (i * k + j) * 104729) & 0x7FFFFFFF, marks(i)) for j in range(k)])
        say(0.1 * (i + 1) / n, "Складаю варіанти…")
    flat = [x for rows in slots for x in rows]
    common = RG.shared([OR.fingerprint(x[0]) for x in flat]) or []
    hit = {id(flat[i][0]) for i, m in enumerate(common) if m}
    slots = [[(sp, dict(sc, total=sc["total"] - 0.5) if id(sp) in hit else sc, sh) for sp, sc, sh in rows] for rows in slots]
    best = []
    for i, rows in enumerate(slots):
        x = _pick(rows, best)
        for shift in range(1, 5):
            clash = [r for r in ("chords", "lead") if _name(x[0], r) and any(_name(x[0], r) == _name(o[0], r) for o in best)]
            if not clash:
                break
            y = one(int(x[0]["seed"]), marks(i), shift)
            if sum(_name(y[0], r) != _name(o[0], r) for o in best for r in ("chords", "lead")) > sum(_name(x[0], r) != _name(o[0], r) for o in best for r in ("chords", "lead")):
                x = y
        best.append(x)
    out = []
    for i, (spec, sc, shift) in enumerate(best):
        remember(spec)
        a, w = 0.12 + 0.88 * i / len(best), 0.88 / len(best)
        msg = f"Записую приспів {i + 1} з {len(best)}…"
        say(a, msg)
        AD.ensure_sounds(spec, lambda f, m=None: say(a + w * 0.4 * f, m or msg))
        try:
            level(spec, cancel)
        except Exception:
            pass
        say(a + w * 0.6, msg)
        f = folder / f"idea_{uuid.uuid4().hex[:10]}.wav"
        sec = preview(spec, f, cancel)
        names = {t["role"]: _title(t["instrument_ref"]) for t in spec["tracks"]}
        out.append({"seed": spec["seed"], "flavor": marks(i), "shift": shift, "file": f.name, "seconds": sec, "bpm": round(spec["bpm"]), "key": spec["key"]["name"], "genre": spec["genre_name"], "chords": names.get("chords", ""),
                    "lead": names.get("lead", "")})
    say(1.0, "Готово")
    return out
