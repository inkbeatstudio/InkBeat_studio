from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

import numpy as np

from . import dsp
from . import session as S

FORMATS = {
    "wav16": {"ext": "wav", "name": "WAV 16 біт", "subtype": "PCM_16", "bits": 16},
    "wav24": {"ext": "wav", "name": "WAV 24 біт", "subtype": "PCM_24", "bits": 24},
    "wav32f": {"ext": "wav", "name": "WAV 32 біт float", "subtype": "FLOAT", "bits": 32},
    "flac16": {"ext": "flac", "name": "FLAC 16 біт", "subtype": "PCM_16", "bits": 16},
    "flac24": {"ext": "flac", "name": "FLAC 24 біт", "subtype": "PCM_24", "bits": 24},
    "mp3": {"ext": "mp3", "name": "MP3", "codec": ["-c:a", "libmp3lame"], "rate_opt": "-b:a"},
    "ogg": {"ext": "ogg", "name": "OGG Vorbis", "codec": ["-c:a", "libvorbis"], "rate_opt": "-b:a"},
    "m4a": {"ext": "m4a", "name": "M4A (AAC)", "codec": ["-c:a", "aac"], "rate_opt": "-b:a"},
}


def safe_name(s: str) -> str:
    s = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", s or "track").strip(" .")
    return s[:80] or "track"


def resample(y, sr, target, quality="high"):
    if not target or int(target) == sr:
        return y
    import librosa

    rt = "soxr_vhq" if quality == "high" else "soxr_mq"
    try:
        return librosa.resample(y, orig_sr=sr, target_sr=int(target), res_type=rt, axis=-1).astype(np.float32)
    except Exception:
        return librosa.resample(y, orig_sr=sr, target_sr=int(target), axis=-1).astype(np.float32)


def fades(y, sr, fin, fout):
    n = y.shape[-1]
    if fin and fin > 0:
        k = min(n, int(fin * sr))
        y[..., :k] *= (np.sin(np.linspace(0, np.pi / 2, k)) ** 2).astype(np.float32)
    if fout and fout > 0:
        k = min(n, int(fout * sr))
        y[..., n - k:] *= (np.cos(np.linspace(0, np.pi / 2, k)) ** 2).astype(np.float32)
    return y


def pan_gain(y, pan, gain_db):
    g = 10 ** (float(gain_db or 0) / 20)
    if y.shape[0] == 1:
        y = np.vstack([y, y])
    p = float(np.clip(pan or 0, -1, 1))
    l = np.cos(max(p, 0.0) * np.pi / 2)
    r = np.cos(max(-p, 0.0) * np.pi / 2)
    return np.vstack([y[0] * l * g, y[1] * r * g]).astype(np.float32)


def dither_tpdf(y, bits, shaped=False, seed=0):
    if bits >= 32:
        return y
    q = 2.0 ** -(bits - 1)
    rng = np.random.default_rng(seed)
    d = (rng.random(y.shape) - rng.random(y.shape)) * q
    if shaped:
        d = np.concatenate([d[..., :1], np.diff(d, axis=-1)], axis=-1) * 0.7 + d * 0.3
    return (y + d).astype(np.float32)


def headroom(y, target_tp=-1.0, mode="limit", sr=48000):
    tp = dsp.true_peak(y, sr)["max_dbtp"]
    info = {"tp_before": tp, "action": "none"}
    if tp <= target_tp:
        return y, info
    if mode == "normalize":
        g = 10 ** ((target_tp - tp) / 20)
        y = y * g
        info["action"] = "gain"
        info["gain_db"] = target_tp - tp
    elif mode == "limit":
        from . import restore as R

        y, _ = R.run("tplimit", y, sr, {"ceiling": target_tp, "release": 80}, None, {})
        info["action"] = "limit"
    info["tp_after"] = dsp.true_peak(y, sr)["max_dbtp"]
    return y, info


def mixdown(s, tids=None, use="cur", target_sr=None, apply_mix=True, cancel=None, progress=None):
    tracks = [t for t in s["tracks"] if (not tids or t["id"] in tids)]
    solo = any(t.get("solo") for t in tracks)
    act = [t for t in tracks if not t.get("mute") and (not solo or t.get("solo"))] if apply_mix else tracks
    act = [t for t in act if t["kind"] != "mix" or len(act) == 1] or act
    if not act:
        raise ValueError("Немає активних доріжок для зведення (усі вимкнені).")
    sr = int(target_sr or max(t["sr"] for t in act))
    bufs, n = [], 0
    for i, t in enumerate(act):
        if cancel and cancel():
            raise S.D.Cancelled()
        if use == "orig":
            y, tsr = S.audio(s, t, 0)
        elif use == "cand" and t.get("pending"):
            y, tsr = S.candidate_audio(s, t)
        else:
            y, tsr = S.audio(s, t)
        y = resample(y.copy(), tsr, sr)
        if apply_mix:
            y = fades(y, sr, t.get("fade_in"), t.get("fade_out"))
            y = pan_gain(y, t.get("pan", 0), t.get("gain_db", 0))
        elif y.shape[0] == 1:
            y = np.vstack([y, y])
        off = int(round(float(t.get("offset") or 0) * sr))
        bufs.append((off, y))
        n = max(n, off + y.shape[1])
        if progress:
            progress((i + 1) / len(act) * 0.8)
    out = np.zeros((2, max(1, n)), np.float32)
    for off, y in bufs:
        if off >= 0:
            out[:, off:off + y.shape[1]] += y
        else:
            out[:, : y.shape[1] + off] += y[:, -off:]
    return out, sr, [t["id"] for t in act]


def encode(y, sr, path: Path, fmt: str, bitrate="320k", dither=True, shaped=False):
    F = FORMATS[fmt]
    path.parent.mkdir(parents=True, exist_ok=True)
    y = np.nan_to_num(y)
    if "subtype" in F:
        import soundfile as sf

        if dither and F["bits"] < 32:
            y = dither_tpdf(y, F["bits"], shaped)
        if F["bits"] < 32:
            y = np.clip(y, -1.0, 1.0 - 2.0 ** -(F["bits"] - 1))
        sf.write(str(path), y.T, sr, subtype=F["subtype"], format=F["ext"].upper())
        return path
    from ..video import ffmpeg_exe

    ff = ffmpeg_exe()
    if not ff:
        raise RuntimeError(f"Для формату {F['name']} потрібен FFmpeg, але його не знайдено. Встановіть пакет imageio-ffmpeg (Менеджер залежностей) або оберіть WAV/FLAC.")
    import soundfile as sf

    tmp = path.with_suffix(".tmp.wav")
    sf.write(str(tmp), np.clip(y, -1, 1).T, sr, subtype="FLOAT")
    cmd = [ff, "-y", "-loglevel", "error", "-i", str(tmp)] + F["codec"]
    if fmt == "ogg":
        cmd += ["-q:a", "8"]
    else:
        cmd += [F["rate_opt"], bitrate]
    if fmt == "mp3" and sr > 48000:
        cmd += ["-ar", "48000"]
    cmd.append(str(path))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
        if r.returncode != 0:
            raise RuntimeError("Помилка кодування: " + (r.stderr or "").strip()[-300:])
    finally:
        tmp.unlink(missing_ok=True)
    return path


def export(sid, opts: dict, progress=None, cancel=None) -> dict:
    s = S.load(sid)
    fmt = opts.get("format", "wav24")
    if fmt not in FORMATS:
        raise ValueError("Невідомий формат експорту.")
    what = opts.get("what", "mix")
    use = opts.get("source", "cur")
    tsr = int(opts["sr"]) if opts.get("sr") else None
    tp = float(opts.get("ceiling", -1.0))
    hmode = opts.get("headroom", "limit")
    dith = bool(opts.get("dither", True))
    shaped = bool(opts.get("shaped", False))
    br = opts.get("bitrate", "320k")
    tids = opts.get("tracks") or None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    folder = Path(opts["folder"]) if opts.get("folder") else S.sdir(sid) / "exports" / stamp
    folder.mkdir(parents=True, exist_ok=True)
    ext = FORMATS[fmt]["ext"]
    files, notes = [], []
    title = safe_name(s.get("title") or "mix")
    if what in ("mix", "all"):
        y, sr, used = mixdown(s, tids, use, tsr, True, cancel, progress)
        y, hi = headroom(y, tp, hmode, sr)
        if hi["action"] != "none":
            notes.append(f"Мікс: пікове значення {hi['tp_before']:.1f} dBTP → {hi.get('tp_after', tp):.1f} dBTP ({'лімітер' if hi['action'] == 'limit' else 'зниження гучності'}).")
        f = _unique(folder / f"{title}_mix.{ext}", opts.get("overwrite"))
        encode(y, sr, f, fmt, br, dith, shaped)
        files.append(str(f))
    if what in ("stems", "all"):
        tr = [t for t in s["tracks"] if not tids or t["id"] in tids]
        for i, t in enumerate(tr):
            if cancel and cancel():
                raise S.D.Cancelled()
            y, sr0 = (S.audio(s, t, 0) if use == "orig" else (S.candidate_audio(s, t) if use == "cand" and t.get("pending") else S.audio(s, t)))
            y = resample(y.copy(), sr0, tsr or sr0)
            sr = tsr or sr0
            if opts.get("stem_mix"):
                y = fades(y, sr, t.get("fade_in"), t.get("fade_out"))
                y = pan_gain(y, t.get("pan", 0), t.get("gain_db", 0))
            y, hi = headroom(y, tp, hmode, sr)
            if hi["action"] != "none":
                notes.append(f"{t['name']}: пікове значення знижено до {tp:.1f} dBTP.")
            f = _unique(folder / f"{safe_name(t['name'])}.{ext}", opts.get("overwrite"))
            encode(y, sr, f, fmt, br, dith, shaped)
            files.append(str(f))
            if progress:
                progress(0.8 + 0.2 * (i + 1) / len(tr))
    if what in ("diff", "all"):
        tr = [t for t in s["tracks"] if (not tids or t["id"] in tids) and t["cur"] != 0]
        from . import metrics as MT

        for t in tr:
            y0, sr = S.audio(s, t, 0)
            y1, _ = S.audio(s, t)
            d, info = MT.difference(y0, y1, sr)
            d = resample(d, sr, tsr or sr)
            f = _unique(folder / f"{safe_name(t['name'])}_різниця.{ext}", opts.get("overwrite"))
            encode(d, tsr or sr, f, fmt, br, False)
            files.append(str(f))
        if not tr:
            notes.append("Різницю не експортовано: жодна доріжка ще не змінювалась.")
    return {"folder": str(folder), "files": files, "notes": notes}


def _unique(p: Path, overwrite=False) -> Path:
    if overwrite or not p.exists():
        return p
    k = 2
    while True:
        q = p.with_name(f"{p.stem} ({k}){p.suffix}")
        if not q.exists():
            return q
        k += 1


def to_project(sid, tids=None, progress=None):
    from ..processing import Versions
    from ..project import workspace

    s = S.load(sid)
    tr = [t for t in s["tracks"] if (not tids or t["id"] in tids)]
    done, skipped = [], []
    touched = {}
    for i, t in enumerate(tr):
        ln = t.get("link")
        if not ln:
            skipped.append({"track": t["id"], "name": t["name"], "reason": "Доріжку додано не з проєкту."})
            continue
        if t["cur"] == 0:
            skipped.append({"track": t["id"], "name": t["name"], "reason": "Змін немає."})
            continue
        pdir = workspace() / ln["pid"]
        if not (pdir / "project.json").exists():
            skipped.append({"track": t["id"], "name": t["name"], "reason": "Проєкт не знайдено."})
            continue
        y, sr = S.audio(s, t)
        V = Versions(pdir)
        ops = next(x for x in t["versions"] if x["v"] == t["cur"])["ops"]
        names = []
        for op in ops:
            nm = S.R.ALGOS.get(op["algo"], {}).get("name", op["algo"])
            if nm not in names:
                names.append(nm)
        meta = V.add(ln["tid"], ln.get("source"), "forensic", {"session": sid, "version": t["cur"], "ops": names}, y, sr,
                     {"ops": len(ops)})
        meta["label"] = "Реставрація: " + ", ".join(names[:4]) + ("…" if len(names) > 4 else "")
        meta["chain"] = (V.meta.get(ln.get("source"), {}).get("chain", []) if ln.get("source") else []) + [meta["label"]]
        V.save_meta()
        touched.setdefault(ln["pid"], {})[ln["tid"]] = {"vid": meta["vid"], "old": ln.get("source")}
        done.append({"track": t["id"], "name": t["name"], "pid": ln["pid"], "base": ln["tid"], "vid": meta["vid"], "old": ln.get("source")})
        if progress:
            progress((i + 1) / max(1, len(tr)))
    from ..jsonio import read_json, write_json

    for pid, m in touched.items():
        pdir = workspace() / pid
        mix = read_json(pdir / "mix.json", None)
        if mix and isinstance(mix.get("tracks"), dict):
            of = {c.get("id"): c.get("of") for c in (mix.get("clones") or []) if isinstance(c, dict)}
            for mid, mtr in mix["tracks"].items():
                b = of.get(mid) or mid
                info = m.get(b)
                if info and isinstance(mtr, dict) and (mtr.get("source") or None) == (info["old"] or None):
                    mtr["source"] = info["vid"]
            write_json(pdir / "mix.json", mix, None)
    with S.lock(sid):
        s2 = S.load(sid)
        for d_ in done:
            t = S.track(s2, d_["track"])
            t["link"]["source"] = d_["vid"]
            t["applied"] = {"v": t["cur"], "vid": d_["vid"], "t": time.time()}
        S.save(s2)
    return {"done": done, "skipped": skipped}
