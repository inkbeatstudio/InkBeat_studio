from __future__ import annotations

import json
import re
import shutil
import threading
import time
import uuid
import zipfile
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .. import separation as SEP
from ..jsonio import read_json, write_json
from . import autorepair as AR
from . import detect as D
from . import dsp
from . import metrics as MT
from . import restore as R

AUDIO_EXT = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".aif", ".aiff", ".opus", ".wma"}
KINDS = ["mix", "vocals", "backing", "drums", "percussion", "bass", "guitar", "piano", "synth", "strings", "brass", "woodwinds", "pad", "fx", "other"]
KIND_UA = {"mix": "Фінальний мікс", "vocals": "Головний вокал", "backing": "Бек-вокал", "drums": "Барабани", "percussion": "Перкусія", "bass": "Бас",
           "guitar": "Гітара", "piano": "Клавішні", "synth": "Синтезатор", "strings": "Струнні", "brass": "Мідні духові", "woodwinds": "Дерев'яні духові",
           "pad": "Пад", "fx": "Ефекти", "other": "Інше / мелодія"}
COLORS = ["#f43f5e", "#f59e0b", "#8b5cf6", "#22c55e", "#3b82f6", "#06b6d4", "#14b8a6", "#eab308", "#84cc16", "#6366f1", "#fb7185", "#a855f7"]
_LOCKS: dict = {}
_GUARD = threading.Lock()
_AUDIO: OrderedDict = OrderedDict()
_AUDIO_MAX = 10


def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set, frozenset)):
        return [clean(v) for v in (sorted(o) if isinstance(o, (set, frozenset)) else o)]
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        v = float(o)
        return v if np.isfinite(v) else None
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, np.ndarray):
        return clean(o.tolist())
    return o


def root() -> Path:
    from ..project import workspace

    d = workspace() / "_forensic"
    d.mkdir(parents=True, exist_ok=True)
    return d


def sdir(sid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]{4,64}", sid or ""):
        raise ValueError("Невірний ідентифікатор сесії.")
    return root() / sid


def lock(sid):
    with _GUARD:
        return _LOCKS.setdefault(sid, threading.RLock())


def load(sid: str) -> dict:
    d = sdir(sid)
    s = read_json(d / "session.json")
    if s is None:
        s = read_json(d / "session.bak.json")
        if s is None:
            raise FileNotFoundError("Сесію не знайдено.")
        s["recovered"] = True
    return s


def save(s: dict):
    d = sdir(s["id"])
    s["updated"] = time.time()
    with lock(s["id"]):
        cur = d / "session.json"
        if cur.exists():
            try:
                shutil.copyfile(cur, d / "session.bak.json")
            except OSError:
                pass
        write_json(cur, s)


def create(title: str | None = None) -> dict:
    sid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    d = root() / sid
    for sub in ("orig", "work", "analysis", "preview", "exports", "reports", "cand"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    s = {"id": sid, "title": title or "Нова сесія", "created": time.time(), "updated": time.time(), "format": 1, "tracks": [], "history": [], "hpos": 0,
         "chains": {}, "settings": {"low_memory": False, "device": "auto", "sensitivity": 1.0, "workers": 0}}
    save(s)
    return s


def listing() -> list:
    out = []
    for d in sorted(root().iterdir(), reverse=True):
        f = d / "session.json"
        if not f.exists():
            continue
        s = read_json(f) or read_json(d / "session.bak.json")
        if not s:
            continue
        out.append({"id": s["id"], "title": s.get("title"), "created": s.get("created"), "updated": s.get("updated"), "tracks": len(s.get("tracks", []))})
    return out


def delete(sid: str):
    shutil.rmtree(sdir(sid), ignore_errors=True)


def track(s, tid):
    t = next((x for x in s["tracks"] if x["id"] == tid), None)
    if t is None:
        raise ValueError("Доріжку не знайдено.")
    return t


def vfile(s, t, v=None) -> Path:
    v = t["cur"] if v is None else int(v)
    ver = next((x for x in t["versions"] if x["v"] == v), None)
    if ver is None:
        raise ValueError("Версію не знайдено.")
    return sdir(s["id"]) / ver["file"]


def audio(s, t, v=None):
    f = vfile(s, t, v)
    key = (str(f), f.stat().st_mtime_ns if f.exists() else 0)
    if key in _AUDIO:
        _AUDIO.move_to_end(key)
        return _AUDIO[key]
    import soundfile as sf

    y, sr = sf.read(str(f), dtype="float32", always_2d=True)
    val = (np.ascontiguousarray(y.T), sr)
    _AUDIO[key] = val
    while len(_AUDIO) > _AUDIO_MAX:
        _AUDIO.popitem(last=False)
    return val


def _write(path: Path, y, sr):
    import soundfile as sf

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{uuid.uuid4().hex[:6]}.tmp.wav")
    sf.write(str(tmp), np.atleast_2d(y).T, sr, subtype="FLOAT")
    tmp.replace(path)


def _auto_kind(name, y, sr, single):
    nk = SEP.named_kind(name)
    if SEP.is_mix_name(name):
        return "mix"
    if nk and not SEP.is_beat_name(name):
        return nk
    if single:
        return "mix"
    try:
        k, _ = SEP.kind_from_features(SEP.audio_features(y, sr))
        return k
    except Exception:
        return nk or "other"


def add_files(sid: str, paths: list, kinds: dict | None = None, progress=None, cancel=None, names: dict | None = None, links: dict | None = None) -> dict:
    s = load(sid)
    d = sdir(sid)
    files = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            files += [f for f in sorted(p.rglob("*")) if f.is_file() and f.suffix.lower() in AUDIO_EXT][:1000]
        elif p.suffix.lower() == ".zip":
            files += _extract_zip(p, d / "orig" / ("zip_" + uuid.uuid4().hex[:6]))
        elif p.suffix.lower() in AUDIO_EXT:
            files.append(p)
    if not files:
        raise ValueError("Не знайдено жодного аудіофайлу (WAV, FLAC, MP3, OGG, M4A, AIFF).")
    single = len(files) == 1 and not s["tracks"]
    added, errors = [], []
    for i, f in enumerate(files):
        if cancel and cancel():
            break
        try:
            y, sr, info = dsp.load(f)
            if y.size == 0 or y.shape[1] < sr * 0.05:
                raise ValueError("файл порожній або закороткий")
        except Exception as e:
            errors.append(f"{f.name}: {e}")
            continue
        tid = uuid.uuid4().hex[:8]
        ext = f.suffix.lower()
        orig = d / "orig" / f"{tid}{ext}"
        try:
            shutil.copyfile(f, orig)
        except OSError:
            orig = None
        _write(d / "work" / tid / "v0.wav", y, sr)
        nm = (names or {}).get(str(f)) or f.stem
        kind = (kinds or {}).get(str(f)) or (kinds or {}).get(f.name) or _auto_kind(f.name, y, sr, single)
        t = {"id": tid, "name": nm, "src_name": f.name, "kind": kind, "kind_auto": kind, "sr": sr, "channels": int(y.shape[0]), "frames": int(y.shape[1]),
             "duration": y.shape[1] / sr, "subtype": info.get("subtype"), "bits": dsp.bit_depth_of(info.get("subtype")), "format": info.get("format"),
             "orig": f"orig/{orig.name}" if orig else None, "versions": [{"v": 0, "label": "Оригінал", "file": f"work/{tid}/v0.wav", "ops": [], "t": time.time()}],
             "cur": 0, "gain_db": 0.0, "pan": 0.0, "mute": False, "solo": False, "offset": 0, "fade_in": 0.0, "fade_out": 0.0,
             "color": COLORS[(len(s["tracks"]) + len(added)) % len(COLORS)], "pending": None, "link": (links or {}).get(str(f))}
        added.append(t)
        if progress:
            progress((i + 1) / len(files))
    with lock(sid):
        s = load(sid)
        s["tracks"] += added
        if s.get("title") in (None, "Нова сесія") and added:
            s["title"] = added[0]["name"] if len(added) == 1 else f"{added[0]['name']} та ще {len(added) - 1}"
        save(s)
    return {"added": [t["id"] for t in added], "errors": errors}


def _extract_zip(zp: Path, out: Path) -> list:
    out.mkdir(parents=True, exist_ok=True)
    res = []
    with zipfile.ZipFile(zp) as z:
        for info in z.infolist()[:2000]:
            if info.is_dir():
                continue
            name = Path(info.filename).name
            if Path(name).suffix.lower() not in AUDIO_EXT or name.startswith("._"):
                continue
            if info.file_size > 2_000_000_000:
                continue
            dst = out / name
            k = 2
            while dst.exists():
                dst = out / f"{Path(name).stem}_{k}{Path(name).suffix}"
                k += 1
            with z.open(info) as src, open(dst, "wb") as fo:
                shutil.copyfileobj(src, fo, 1 << 20)
            res.append(dst)
    return res


def add_project(sid: str, pid: str, sources: dict | None = None, only: list | None = None, progress=None, cancel=None):
    from ..processing import Versions
    from ..project import load_project, workspace

    p = load_project(pid)
    pdir = workspace() / pid
    mix = read_json(pdir / "mix.json", {}) or {}
    mtr = mix.get("tracks") or {}
    V = Versions(pdir)
    paths, kinds, names, links = [], {}, {}, {}
    for t in p["tracks"]:
        if only and t["id"] not in only:
            continue
        if (t.get("settings") or {}).get("removed"):
            continue
        src = (sources or {}).get(t["id"]) if sources and t["id"] in sources else (mtr.get(t["id"]) or {}).get("source")
        f = V.path(src) if src else pdir / "stems" / f"{t['id']}.wav"
        if not f.exists():
            src, f = None, pdir / "stems" / f"{t['id']}.wav"
        if f.exists():
            paths.append(f)
            kinds[str(f)] = t.get("kind") if t.get("kind") in KINDS else "other"
            names[str(f)] = t.get("name") or t["id"]
            links[str(f)] = {"pid": pid, "tid": t["id"], "source": src}
    if not paths:
        raise ValueError("У цьому проєкті немає аудіодоріжок.")
    res = add_files(sid, paths, kinds, progress, cancel, names, links)
    with lock(sid):
        s = load(sid)
        s["project"] = {"pid": pid, "title": p.get("title") or p.get("name")}
        save(s)
    return res


def patch_track(sid, tid, data):
    with lock(sid):
        s = load(sid)
        t = track(s, tid)
        for k in ("name", "kind", "gain_db", "pan", "mute", "solo", "offset", "fade_in", "fade_out", "color"):
            if k in data:
                t[k] = data[k]
        if "kind" in data and data["kind"] not in KINDS:
            t["kind"] = "other"
        save(s)
        return t


def remove_track(sid, tid):
    with lock(sid):
        s = load(sid)
        s["tracks"] = [t for t in s["tracks"] if t["id"] != tid]
        s["history"] = [h for h in s["history"] if h.get("tid") != tid]
        s["hpos"] = min(s["hpos"], len(s["history"]))
        save(s)
    shutil.rmtree(sdir(sid) / "work" / tid, ignore_errors=True)


def apath(sid, tid, v):
    return sdir(sid) / "analysis" / f"{tid}_v{v}.json"


def get_analysis(sid, tid, v=None):
    s = load(sid)
    t = track(s, tid)
    v = t["cur"] if v is None else int(v)
    return read_json(apath(sid, tid, v))


def _onsets(sid, s, t):
    f = sdir(sid) / "analysis" / f"{t['id']}_v{t['cur']}_onset.npy"
    if f.exists():
        try:
            return np.load(f)
        except Exception:
            pass
    y, sr = audio(s, t)
    e = D.onset_env(y, sr)
    np.save(f, e)
    return e


def analyze(sid, tids=None, progress=None, cancel=None, force=False):
    s = load(sid)
    st = s.get("settings", {})
    tracks = [t for t in s["tracks"] if not tids or t["id"] in tids]
    if not tracks:
        raise ValueError("Немає доріжок для аналізу.")
    low = bool(st.get("low_memory"))
    import os

    workers = int(st.get("workers") or 0) or (1 if low else max(1, min(4, (os.cpu_count() or 2) - 1)))
    stems = [t for t in s["tracks"] if t["kind"] != "mix"]
    oenv = {}
    if len(stems) > 1:
        for t in stems:
            try:
                oenv[t["id"]] = (t["name"], t["kind"], _onsets(sid, s, t))
            except Exception:
                pass
    prog = {t["id"]: 0.0 for t in tracks}
    lk = threading.Lock()

    def upd(tid, f):
        with lk:
            prog[tid] = f
            if progress:
                progress(sum(prog.values()) / len(prog))

    def one(t):
        if not force and apath(sid, t["id"], t["cur"]).exists():
            upd(t["id"], 1.0)
            return t["id"], None
        y, sr = audio(s, t)
        others = {k: v for k, v in oenv.items() if k != t["id"]} if t["kind"] != "mix" else None
        res = D.analyze(y, sr, t["kind"], t["name"], t["id"], t.get("bits"), others, cancel, lambda f: upd(t["id"], f),
                        float(st.get("sensitivity", 1.0)), low, origin=True)
        res["track"] = t["id"]
        res["version"] = t["cur"]
        res["analyzed_at"] = time.time()
        write_json(apath(sid, t["id"], t["cur"]), clean(res), None)
        return t["id"], res

    errors = []
    if workers > 1 and len(tracks) > 1:
        with ThreadPoolExecutor(workers) as ex:
            futs = [ex.submit(one, t) for t in tracks]
            for f in futs:
                try:
                    f.result()
                except D.Cancelled:
                    raise
                except Exception as e:
                    errors.append(str(e))
    else:
        for t in tracks:
            try:
                one(t)
            except D.Cancelled:
                raise
            except Exception as e:
                errors.append(f"{t['name']}: {e}")
    return {"tracks": [t["id"] for t in tracks], "errors": errors}


def _ctx_for(s, t, algo, params, sel=None):
    ctx = {"kind": t["kind"]}
    if algo == "debleed" and params.get("mode", "ref") == "ref":
        src = params.get("source")
        if src:
            st = track(s, src)
            ry, rsr = audio(s, st)
            ctx["ref_y"] = _resample(ry, rsr, t["sr"])
    if algo in ("denoise", "dehiss") and params.get("profile"):
        rng = params.get("profile_t") or ([sel["t0"], sel["t1"]] if sel and sel.get("t0") is not None else None)
        if rng:
            y, sr = audio(s, t)
            a, b = int(max(0, rng[0]) * sr), int(rng[1] * sr)
            if b - a > sr * 0.1:
                ctx["profile_y"] = y[:, a:b]
    an = get_analysis(s["id"], t["id"])
    if an:
        bw = (an.get("extras") or {}).get("bandwidth") or {}
        if bw.get("brickwall"):
            ctx["cutoff"] = bw.get("cutoff_hz")
        hum = [a for a in an["artifacts"] if a["type"] == "hum"]
        if hum:
            ctx["hum_base"] = hum[0]["f_c"]
    return ctx


def _resample(y, sr, target):
    if sr == target:
        return y
    import librosa

    return librosa.resample(np.atleast_2d(y), orig_sr=sr, target_sr=target, axis=-1)


def _render_chain(s, t, ops, base_y=None, progress=None, cancel=None):
    y, sr = (base_y, t["sr"]) if base_y is not None else audio(s, t, 0)
    for i, op in enumerate(ops):
        if cancel and cancel():
            raise D.Cancelled()
        ctx = _ctx_for(s, t, op["algo"], op["params"], op.get("sel"))
        y, _ = R.run(op["algo"], y, sr, op["params"], op.get("sel"), ctx)
        if progress:
            progress((i + 1) / max(1, len(ops)))
    return y


def _new_version(s, t, y, ops, label):
    v = max(x["v"] for x in t["versions"]) + 1
    rel = f"work/{t['id']}/v{v}.wav"
    _write(sdir(s["id"]) / rel, y, t["sr"])
    t["versions"].append({"v": v, "label": label, "file": rel, "ops": ops, "t": time.time(), "parent": t["cur"]})
    s["history"] = s["history"][: s["hpos"]]
    s["history"].append({"tid": t["id"], "from": t["cur"], "to": v, "label": label, "t": time.time()})
    s["hpos"] = len(s["history"])
    t["cur"] = v
    return v


def process(sid, tids, algo, params, sels=None, progress=None, cancel=None, label=None):
    s = load(sid)
    if algo not in R.ALGOS:
        raise ValueError("Невідомий алгоритм.")
    name = R.ALGOS[algo]["name"]
    done = []
    for i, tid in enumerate(tids):
        if cancel and cancel():
            raise D.Cancelled()
        t = track(s, tid)
        y, sr = audio(s, t)
        sel_list = sels or [None]
        cur_ops = next(x for x in t["versions"] if x["v"] == t["cur"])["ops"]
        new_ops = list(cur_ops)
        info = {}
        for sel in sel_list:
            ctx = _ctx_for(s, t, algo, params, sel)
            y, cx = R.run(algo, y, sr, params, sel, ctx)
            new_ops.append({"algo": algo, "params": params, "sel": sel})
            info = {k: v for k, v in cx.items() if k in ("fixed", "hum_hz", "repeat")}
        with lock(sid):
            s = load(sid)
            t = track(s, tid)
            lab = label or (name + (" (виділення)" if sels and sels[0] else ""))
            v = _new_version(s, t, y, new_ops, lab)
            save(s)
        done.append({"track": tid, "version": v, "info": info})
        if progress:
            progress((i + 1) / len(tids))
    return {"done": done}


def preview(sid, tid, algo, params, sel=None, t0=None, t1=None):
    s = load(sid)
    t = track(s, tid)
    y, sr = audio(s, t)
    if sel and sel.get("t0") is not None:
        a0, a1 = sel["t0"], sel["t1"]
    elif sel and sel.get("poly"):
        a0, a1 = min(p_[0] for p_ in sel["poly"]), max(p_[0] for p_ in sel["poly"])
    elif sel and sel.get("brush"):
        a0 = min(b_[0] - b_[2][0] for b_ in sel["brush"])
        a1 = max(b_[0] + b_[2][0] for b_ in sel["brush"])
    else:
        a0 = t0 if t0 is not None else 0
        a1 = t1 if t1 is not None else min(t["duration"], a0 + 10)
    pre = 1.0
    w0, w1 = max(0, a0 - pre), min(t["duration"], max(a1, a0 + 0.5) + pre)
    if w1 - w0 > 30:
        w1 = w0 + 30
    a, b = int(w0 * sr), int(w1 * sr)
    seg = y[:, a:b]
    sel2 = None
    if sel:
        sel2 = dict(sel)
        if sel2.get("t0") is not None:
            sel2["t0"], sel2["t1"] = sel2["t0"] - w0, sel2["t1"] - w0
        if sel2.get("poly"):
            sel2["poly"] = [[p_[0] - w0, p_[1]] for p_ in sel2["poly"]]
        if sel2.get("brush"):
            sel2["brush"] = [[b_[0] - w0, b_[1], b_[2]] for b_ in sel2["brush"]]
    ctx = _ctx_for(s, t, algo, params, sel)
    if "ref_y" in ctx:
        ctx["ref_y"] = np.atleast_2d(ctx["ref_y"])[:, a:b]
    if algo == "dropfill":
        full, cx = R.run(algo, y, sr, params, sel, ctx)
        out = full[:, a:b]
    else:
        out, cx = R.run(algo, seg, sr, params, sel2, ctx)
    pid = uuid.uuid4().hex[:8]
    d = sdir(sid) / "preview"
    for old in sorted(d.glob("*.wav"), key=lambda p_: p_.stat().st_mtime)[:-40]:
        old.unlink(missing_ok=True)
    _write(d / f"{pid}_a.wav", seg, sr)
    _write(d / f"{pid}_b.wav", out, sr)
    diff, dinfo = MT.difference(seg, out, sr)
    _write(d / f"{pid}_d.wav", diff, sr)
    La = dsp.loudness(seg, sr)["integrated"]
    Lb = dsp.loudness(out, sr)["integrated"]
    return {"id": pid, "t0": w0, "t1": w1, "lufs_a": La, "lufs_b": Lb, "diff": dinfo, "info": {k: v for k, v in cx.items() if k in ("fixed", "hum_hz", "repeat")}}


def undo(sid):
    with lock(sid):
        s = load(sid)
        if s["hpos"] <= 0:
            return {"ok": False}
        h = s["history"][s["hpos"] - 1]
        t = track(s, h["tid"])
        t["cur"] = h["from"]
        s["hpos"] -= 1
        save(s)
        return {"ok": True, "track": h["tid"], "label": h["label"]}


def redo(sid):
    with lock(sid):
        s = load(sid)
        if s["hpos"] >= len(s["history"]):
            return {"ok": False}
        h = s["history"][s["hpos"]]
        t = track(s, h["tid"])
        t["cur"] = h["to"]
        s["hpos"] += 1
        save(s)
        return {"ok": True, "track": h["tid"], "label": h["label"]}


def set_version(sid, tid, v):
    with lock(sid):
        s = load(sid)
        t = track(s, tid)
        if not any(x["v"] == int(v) for x in t["versions"]):
            raise ValueError("Версію не знайдено.")
        if t["cur"] != int(v):
            s["history"] = s["history"][: s["hpos"]]
            s["history"].append({"tid": tid, "from": t["cur"], "to": int(v), "label": f"Перехід до версії {v}", "t": time.time()})
            s["hpos"] = len(s["history"])
            t["cur"] = int(v)
        save(s)
        return t


def remove_op(sid, tid, index, progress=None, cancel=None):
    s = load(sid)
    t = track(s, tid)
    ops = list(next(x for x in t["versions"] if x["v"] == t["cur"])["ops"])
    if not 0 <= index < len(ops):
        raise ValueError("Операцію не знайдено.")
    removed = ops.pop(index)
    y = _render_chain(s, t, ops, progress=progress, cancel=cancel)
    with lock(sid):
        s = load(sid)
        t = track(s, tid)
        v = _new_version(s, t, y, ops, f"Без «{R.ALGOS[removed['algo']]['name']}»")
        save(s)
    return {"version": v}


def save_chain(sid, name, ops):
    with lock(sid):
        s = load(sid)
        s["chains"][name] = ops
        save(s)
    gl = _global_chains()
    gl[name] = ops
    write_json(root() / "chains.json", gl)
    return {"ok": True}


def _global_chains():
    return read_json(root() / "chains.json", {}) or {}


def chains(sid):
    s = load(sid)
    out = dict(_global_chains())
    out.update(s.get("chains", {}))
    return out


def apply_chain(sid, tids, name, progress=None, cancel=None):
    ops = chains(sid).get(name)
    if not ops:
        raise ValueError("Ланцюжок не знайдено.")
    res = []
    for i, tid in enumerate(tids):
        s = load(sid)
        t = track(s, tid)
        y, sr = audio(s, t)
        cur_ops = list(next(x for x in t["versions"] if x["v"] == t["cur"])["ops"])
        for op in ops:
            ctx = _ctx_for(s, t, op["algo"], op["params"], None)
            y, _ = R.run(op["algo"], y, sr, op["params"], None, ctx)
            cur_ops.append({"algo": op["algo"], "params": op["params"], "sel": None})
        with lock(sid):
            s = load(sid)
            t = track(s, tid)
            v = _new_version(s, t, y, cur_ops, f"Ланцюжок «{name}»")
            save(s)
        res.append({"track": tid, "version": v})
        if progress:
            progress((i + 1) / len(tids))
    return {"done": res}


def auto_plan(sid, tid, mode):
    s = load(sid)
    t = track(s, tid)
    an = get_analysis(sid, tid)
    if not an:
        raise ValueError("Спершу проаналізуйте доріжку.")
    return clean({"mode": mode, "mode_info": AR.MODES[mode], "steps": AR.plan(an, t["kind"], mode)})


def auto_run(sid, tids, mode, steps_override=None, progress=None, cancel=None):
    out = []
    for i, tid in enumerate(tids):
        s = load(sid)
        t = track(s, tid)
        an = get_analysis(sid, tid)
        if not an:
            y0, sr0 = audio(s, t)
            an = D.analyze(y0, sr0, t["kind"], t["name"], t["id"], t.get("bits"), None, cancel, None, 1.0, False, origin=False)
            write_json(apath(sid, tid, t["cur"]), clean(dict(an, track=tid, version=t["cur"])), None)
        steps = (steps_override or {}).get(tid) or AR.plan(an, t["kind"], mode)
        if not steps:
            out.append({"track": tid, "empty": True, "name": t["name"]})
            if progress:
                progress((i + 1) / len(tids))
            continue
        y, sr = audio(s, t)
        applied, skipped = [], []
        for k, st in enumerate(steps):
            if cancel and cancel():
                raise D.Cancelled()
            try:
                ctx = _ctx_for(s, t, st["algo"], st["params"], st.get("sel"))
                y2, cx = R.run(st["algo"], y, sr, st["params"], st.get("sel"), ctx)
                if not np.isfinite(y2).all():
                    raise ValueError("нечислові значення")
                y = y2
                applied.append(dict(st, info={k_: v for k_, v in cx.items() if k_ in ("fixed", "hum_hz", "repeat")}))
            except Exception as e:
                skipped.append(dict(st, error=str(e)))
            if progress:
                progress((i + 0.7 * (k + 1) / max(1, len(steps))) / len(tids))
        ops_cur = list(next(x for x in t["versions"] if x["v"] == t["cur"])["ops"])
        new_ops = ops_cur + [{"algo": st["algo"], "params": st["params"], "sel": st.get("sel")} for st in applied]
        ra = D.analyze(y, sr, t["kind"], t["name"], t["id"], t.get("bits"), None, cancel, None, 1.0, False, origin=False)
        y0, _ = audio(s, t)
        cmp_ = MT.compare(y0, y, sr, an["artifacts"], ra["artifacts"])
        for a in an["artifacts"]:
            same = [b for b in ra["artifacts"] if b["type"] == a["type"] and b["t0"] < a["t1"] + 0.05 and b["t1"] > a["t0"] - 0.05]
            a["recheck"] = "залишився" if same else "усунено"
        cand = sdir(sid) / "cand" / f"{tid}.wav"
        _write(cand, y, sr)
        rep = {"mode": mode, "applied": applied, "skipped": skipped, "compare": cmp_, "before": an["counts"], "after": ra["counts"],
               "artifacts_before": an["artifacts"], "artifacts_after": ra["artifacts"], "ops": new_ops, "t": time.time(), "analysis_after": ra}
        rep = clean(rep)
        write_json(sdir(sid) / "cand" / f"{tid}.json", rep, None)
        with lock(sid):
            s = load(sid)
            t = track(s, tid)
            t["pending"] = {"file": f"cand/{tid}.wav", "mode": mode, "t": time.time()}
            save(s)
        out.append({"track": tid, "report": {k: rep[k] for k in ("mode", "applied", "skipped", "compare", "before", "after", "artifacts_before", "artifacts_after")}})
        if progress:
            progress((i + 1) / len(tids))
    return {"done": out}


def pending_report(sid, tid):
    return read_json(sdir(sid) / "cand" / f"{tid}.json")


def accept(sid, tid):
    with lock(sid):
        s = load(sid)
        t = track(s, tid)
        if not t.get("pending"):
            raise ValueError("Немає результату для прийняття.")
        rep = pending_report(sid, tid) or {}
        import soundfile as sf

        y, sr = sf.read(str(sdir(sid) / t["pending"]["file"]), dtype="float32", always_2d=True)
        label = AR.MODES.get(rep.get("mode"), {}).get("name", "Автовідновлення")
        v = _new_version(s, t, y.T, rep.get("ops", []), label)
        t["pending"] = None
        save(s)
    write_json(apath(sid, tid, v), clean(dict(_reanalysis(rep), track=tid, version=v)), None)
    return {"version": v}


def reject(sid, tid):
    with lock(sid):
        s = load(sid)
        t = track(s, tid)
        if t.get("pending"):
            (sdir(sid) / t["pending"]["file"]).unlink(missing_ok=True)
        t["pending"] = None
        save(s)
    return {"ok": True}


def _reanalysis(rep):
    a = rep.get("analysis_after")
    if a:
        return a
    return {"artifacts": rep.get("artifacts_after", []), "counts": rep.get("after", {})}


def accept_all(sid, tids=None):
    s = load(sid)
    done, errors = [], []
    for t in s["tracks"]:
        if not t.get("pending") or (tids and t["id"] not in tids):
            continue
        try:
            r = accept(sid, t["id"])
            done.append({"track": t["id"], "name": t["name"], "version": r["version"]})
        except Exception as e:
            errors.append(f"{t['name']}: {e}")
    return {"done": done, "errors": errors}


def reject_all(sid, tids=None):
    s = load(sid)
    n = 0
    for t in s["tracks"]:
        if t.get("pending") and (not tids or t["id"] in tids):
            reject(sid, t["id"])
            n += 1
    return {"rejected": n}


def candidate_audio(s, t):
    import soundfile as sf

    y, sr = sf.read(str(sdir(s["id"]) / t["pending"]["file"]), dtype="float32", always_2d=True)
    return y.T, sr


def compare_versions(sid, tid, va, vb):
    s = load(sid)
    t = track(s, tid)
    ya, sr = audio(s, t, va) if va != "cand" else candidate_audio(s, t)
    yb, _ = audio(s, t, vb) if vb != "cand" else candidate_audio(s, t)
    aa = get_analysis(sid, tid, va) if va != "cand" else None
    ab = get_analysis(sid, tid, vb) if vb != "cand" else None
    return MT.compare(ya, yb, sr, aa and aa["artifacts"], ab and ab["artifacts"])


def diff_audio(sid, tid, va, vb):
    s = load(sid)
    t = track(s, tid)
    ya, sr = audio(s, t, va) if va != "cand" else candidate_audio(s, t)
    yb, _ = audio(s, t, vb) if vb != "cand" else candidate_audio(s, t)
    d, info = MT.difference(ya, yb, sr)
    return d, sr, info


def levels(sid, tid, v):
    s = load(sid)
    t = track(s, tid)
    y, sr = audio(s, t, v) if v != "cand" else candidate_audio(s, t)
    L = dsp.loudness(y, sr)
    return {"lufs": L["integrated"], "true_peak": dsp.true_peak(y, sr)["max_dbtp"], "rms": float(dsp.db(np.sqrt((y.astype(np.float64) ** 2).mean())))}


def settings_patch(sid, data):
    with lock(sid):
        s = load(sid)
        s.setdefault("settings", {}).update({k: data[k] for k in ("low_memory", "device", "sensitivity", "workers") if k in data})
        if "title" in data:
            s["title"] = str(data["title"])[:120]
        if isinstance(data.get("art_status"), dict):
            st = s.setdefault("art_status", {})
            for k, v in data["art_status"].items():
                if v in (None, "", "found"):
                    st.pop(str(k), None)
                elif v in ("dismissed", "accepted", "fixed", "review"):
                    st[str(k)] = v
        save(s)
        return s


def public(s):
    out = dict(s)
    out["kinds"] = [{"id": k, "name": KIND_UA[k]} for k in KINDS]
    for t in out["tracks"]:
        an = None
        f = apath(s["id"], t["id"], t["cur"])
        if f.exists():
            an = read_json(f)
        t["analysis"] = None if not an else {"counts": an.get("counts"), "n": len(an.get("artifacts", [])), "lufs": an.get("loudness", {}).get("integrated"),
                                             "true_peak": an.get("true_peak", {}).get("max_dbtp"), "elapsed": an.get("elapsed")}
    out["can_undo"] = s["hpos"] > 0
    out["can_redo"] = s["hpos"] < len(s["history"])
    return out
