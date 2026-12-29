from __future__ import annotations

import hashlib
import json
import os
import random
import threading
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import midiread as MR
from . import profiles as PR
from . import tunemodel as TM

MIN_FILES = 3
MAX_FILES = 200
WINDOWS = 4
RIVALS = 3
PULL = 2.0
SOFT = 0.5
GAPS = 33
TONAL = [*range(47, 59), 62]
FIRST = "980c937ab0"
_LOCK = threading.RLock()


def path() -> Path:
    return Path.home() / ".inkbeat" / "midi.json"


def load() -> dict:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        return d if isinstance(d.get("genres"), dict) else {"genres": {}}
    except Exception:
        return {"genres": {}}


def _save(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, p)


@lru_cache(maxsize=1)
def judge() -> str:
    from . import tunecritic as TK

    try:
        return hashlib.sha256(TK.DATA.read_bytes()).hexdigest()[:10]
    except OSError:
        return ""


def step_of(genre: str) -> int:
    from . import tunes as TU

    p = PR.PROFILES[genre]

    class V:
        pass

    V.p, V.spec = p, {"bpm": sum(p["bpm"]) / 2}
    return TU.stretch(V)


def windows(song: dict) -> list:
    out = []
    for b0 in range(0, max(1, song["bars"] - 7), 8):
        w = [(a - b0 * 16, min(16, d), p) for a, d, p in song["mel"] if b0 * 16 <= a < (b0 + 8) * 16]
        if len(w) < 8 or len({x[0] // 16 for x in w}) < 4:
            continue
        sh = 12 * round((sorted(p for *_, p in w)[len(w) // 2] - 24) / 12)
        ch = (song["chords"][b0 * 2:b0 * 2 + 16] + [song["chords"][-1]] * 16)[:16]
        out.append(([[a, d, min(47, max(0, p - sh))] for a, d, p in w], [tuple(map(int, c)) for c in ch]))
    if len(out) > WINDOWS:
        out = [out[round(i * (len(out) - 1) / (WINDOWS - 1))] for i in range(WINDOWS)]
    return out


def tally(rows: list) -> dict:
    gap, iv = np.zeros((16, GAPS)), np.zeros(25)
    for o in rows:
        for a, b in zip(o, o[1:]):
            gap[a[0] % 16, min(32, b[0] - a[0])] += 1
            iv[max(-12, min(12, b[2] - a[2])) + 12] += 1
    return {"gap": gap, "iv": iv}


def study(song: dict, genre: str, seed: int) -> dict:
    from . import liking as LK

    minor = int(song["mode"])
    scale = {0, 2, 3, 5, 7, 8, 10} if minor else {0, 2, 4, 5, 7, 9, 11}
    ws = windows(song)
    if not ws:
        raise ValueError("У файлі замало нот.")
    rng = np.random.default_rng(seed)
    st = TM.styles().get(TM.group(genre, random.Random(seed))) or {}
    bank = st.get("ctrl") or [[1, [4, 2, 2, 3, 2, 2]]]
    p = np.array([r[0] for r in bank], float) ** 0.8
    p /= p.sum()
    marks, own, rivals, ctrls = [], [], [], []
    for o, ch in ws:
        ctrl = np.array([[x + 1 for x in bank[i][1]] + [minor + 1, 2] for i in rng.choice(len(bank), RIVALS, p=p)])
        made = [x for x, _ in TM.sample(ch, ctrl, rng, 6, 44, scale) if len(x) >= 6]
        marks.append([round(float(v), 2) for v in LK.scaled(o, ch, not minor)])
        own.append(o)
        rivals += made
        ctrls.append(TM.bins([tuple(x) for x in o]))
    a, b = tally(own), tally(rivals)
    pack = lambda t: [[int(i), int(v)] for i, v in enumerate(t.ravel()) if v]
    loops = []
    for i in range(0, len(song["chords"]) - 7, 8):
        k = [minor] + [[int(r), {1: 1, 4: 1, 6: 6}.get(int(q), 0)] for r, q in song["chords"][i:i + 8]]
        if len({tuple(x) for x in k[1:]}) >= 2 and k not in loops:
            loops.append(k)
    return {"marks": marks, "gap": pack(a["gap"]), "iv": pack(a["iv"]), "gap0": pack(b["gap"]), "iv0": pack(b["iv"]), "ctrls": ctrls, "loops": loops[:4], "bars": song["bars"], "notes": len(song["mel"]), "minor": minor, "net": TM.mark(), "judge": judge()}


def add(genre: str, file: Path, progress=None, name: str = "") -> dict:
    if genre not in PR.PROFILES:
        raise ValueError("Виберіть жанр: для MIDI його треба вказати самому.")
    say = progress or (lambda f, m=None: None)
    todo = MR.files(file)
    if not todo:
        raise ValueError("У файлі немає MIDI.")
    ok, same, bad = 0, 0, []
    step = step_of(genre)
    for i, (title, raw) in enumerate(todo):
        say(i / len(todo), "Вивчаю MIDI…")
        title = name or title
        key = hashlib.sha256(raw).hexdigest()[:16]
        have = load()["genres"].get(genre) or {}
        if key in have:
            same += 1
            continue
        try:
            got = study(MR.parse(raw, step), genre, int(key[:8], 16))
        except ValueError as e:
            bad.append({"title": title, "error": str(e)})
            continue
        except Exception:
            bad.append({"title": title, "error": "Файл пошкоджено або це не MIDI."})
            continue
        with _LOCK:
            d = load()
            rows = d["genres"].setdefault(genre, {})
            rows[key] = dict(got, title=title[:120], t=int(time.time()))
            while len(rows) > MAX_FILES:
                rows.pop(min(rows, key=lambda k: rows[k].get("t", 0)))
            _save(d)
        ok += 1
    if not ok and not same:
        raise ValueError(bad[0]["error"])
    return {"ok": ok, "same": same, "bad": bad}


def remove(genre: str, key: str | None = None) -> None:
    with _LOCK:
        d = load()
        if key is None:
            d["genres"].pop(genre, None)
        else:
            (d["genres"].get(genre) or {}).pop(key, None)
            if not d["genres"].get(genre):
                d["genres"].pop(genre, None)
        _save(d)


def status() -> list:
    return [{"id": g, "name": PR.PROFILES[g]["name"], "count": len(v), "active": len(v) >= MIN_FILES, "files": [{"id": k, "title": x.get("title") or k} for k, x in v.items()]} for g, v in sorted(load()["genres"].items()) if g in PR.PROFILES and v]


def _sum(rows: list, key: str, size: int) -> np.ndarray:
    out = np.zeros(size)
    for r in rows:
        for i, v in r[key]:
            out[i] += v
    return out


def _lean(a: np.ndarray, b: np.ndarray, k: float, top: float) -> np.ndarray:
    q = (b + 0.02 * b.sum(-1, keepdims=True) / b.shape[-1] + 1e-3)
    q = q / q.sum(-1, keepdims=True)
    p = (a + k * q) / (a.sum(-1, keepdims=True) + k)
    return np.clip(np.log(p / q), -top, top)


def build(rows: list) -> dict | None:
    n = len(rows)
    if n < MIN_FILES:
        return None
    out = {"n": n, "share": 0.8}
    rows = [r for r in rows if r.get("net") == TM.mark()]
    if len(rows) < MIN_FILES:
        return dict(out, gap=np.zeros((16, GAPS)).tolist(), iv=[0.0] * 25)
    n = len(rows)
    trust = n / (n + 3.0)
    gap = SOFT * trust * _lean(_sum(rows, "gap", 16 * GAPS).reshape(16, GAPS), _sum(rows, "gap0", 16 * GAPS).reshape(16, GAPS), 30.0, 1.4)
    iv = SOFT * trust * _lean(_sum(rows, "iv", 25)[None], _sum(rows, "iv0", 25)[None], 60.0, 1.2)[0]
    return {**out, "gap": np.round(gap, 2).tolist(), "iv": np.round(iv, 2).tolist()}


_C: dict = {}


def guide(genre: str, seed: int = 0) -> dict | None:
    from . import liking as LK

    rows = load()["genres"].get(genre)
    if not rows:
        return None
    key = (genre, tuple(sorted(rows)), TM.mark())
    if _C.get("key") != key:
        _C.update(key=key, got=build(list(rows.values())))
    if not _C["got"]:
        return None
    size = LK.size()
    fit = [k for k in sorted(rows) if rows[k].get("judge", FIRST) == judge() and rows[k].get("marks") and len(rows[k]["marks"][0]) == size]
    if not fit:
        return None
    rng = random.Random(f"{seed}:{genre}:midi")
    own = rng.random() < len(fit) / (len(fit) + 3.0)
    r = rows[rng.choice(fit)]
    if not own:
        return dict(_C["got"], aims=None)
    return dict(_C["got"], aims=[[list(c), m] for c, m in zip(r["ctrls"], r["marks"])])


def aim(g: dict, want: float) -> list:
    return min(g["aims"], key=lambda x: abs(x[0][0] - want))


def score(target: list, o: list, chords: list, major: bool, pull: float = PULL) -> float:
    from . import liking as LK

    if len(o) < 4:
        return -3.0 * pull
    goal = np.array(target[1], np.float32)
    gap = np.minimum(9.0, (LK.scaled(o, chords, major) - goal) ** 2)
    if (goal[TM.MODE] > 0) != major:
        gap = np.delete(gap, TONAL)
    return -pull * float(gap.mean())


def extras(genre: str) -> tuple[list, list]:
    rows = [r for r in (load()["genres"].get(genre) or {}).values()]
    if len(rows) < MIN_FILES:
        return [], []
    return [(3.0 / max(1, len(r["ctrls"])), tuple(k)) for r in rows for k in r["ctrls"]], [(0.25, k) for r in rows for k in r["loops"]]


