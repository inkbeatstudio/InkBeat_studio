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


def choose(rows: list, n: int) -> list:
    rows = sorted(rows, key=lambda x: -x[1]["total"])
    out = [rows.pop(0)]
    while rows and len(out) < n:
        def gain(x):
            sp, sc = x
            near = max(NV.similarity(sc["sig"], o[1]["sig"]) for o in out)
            inst = lambda s, r: next((str(t["instrument_ref"].get("pack") or t["instrument_ref"].get("name") or t["instrument_ref"].get("preset")) for t in s["tracks"] if t["role"] == r), "")
            same = sum(inst(sp, r) == inst(o[0], r) for o in out for r in ("chords", "lead")) / (2 * len(out))
            tempo = min(abs(sp["bpm"] - o[0]["bpm"]) for o in out)
            return sc["total"] - 0.5 * near - 0.12 * same + min(0.05, 0.01 * tempo)
        k = max(range(len(rows)), key=lambda i: gain(rows[i]))
        out.append(rows.pop(k))
    return out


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


def make(req: dict, base: int, prepare, pool: list, folder: Path, n: int = 3, progress=None, cancel=None, taste=None) -> list[dict]:
    say = progress or (lambda f, m=None: None)
    rows = []
    k = POOL.get(str(req.get("quality") or "studio"), 14)
    for i in range(k):
        seed = (base + i * 104729) & 0x7FFFFFFF
        spec = E.generate(prepare(dict(req, seed=seed)))
        spec["originality"] = OR.check(spec)
        sc = NV.score(spec, pool)
        if spec["originality"]["matches"]:
            sc = dict(sc, total=sc["total"] - 0.5)
        if taste is not None:
            sc = dict(sc, total=sc["total"] + taste(spec))
        rows.append((spec, sc))
        say(0.12 * (i + 1) / k, "Складаю варіанти…")
    for i, m in enumerate(RG.shared([OR.fingerprint(sp) for sp, _ in rows]) or []):
        if m:
            rows[i] = (rows[i][0], dict(rows[i][1], total=rows[i][1]["total"] - 0.5))
    out = []
    best = choose(rows, n)
    for i, (spec, sc) in enumerate(best):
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
        names = {t["role"]: (t["instrument_ref"].get("name") or t["instrument_ref"].get("preset") or "") for t in spec["tracks"]}
        out.append({"seed": spec["seed"], "file": f.name, "seconds": sec, "bpm": round(spec["bpm"]), "key": spec["key"]["name"], "genre": spec["genre_name"], "chords": names.get("chords", ""), "lead": names.get("lead", "")})
    say(1.0, "Готово")
    return out
