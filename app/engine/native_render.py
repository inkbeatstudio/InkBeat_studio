from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

APP = Path(__file__).resolve().parent.parent
BANDS = [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
SUPPORTED = {"synth", "multi", "drums"}
SUPPORTED_FX = {"eq", "filter", "drive", "delay", "reverb", "comp", "limiter", "gate", "deess", "dyneq", "transient", "duck", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "lofi", "tune", "harm"}
FX_NAMES = {"eq": "Еквалайзер", "comp": "Компресор", "gate": "Гейт", "limiter": "Лімітер", "drive": "Сатурація / Дисторшн", "filter": "Фільтр",
            "chorus": "Хорус / Розширення", "tune": "Автотюн", "harm": "Гармонайзер", "deess": "Де-есер", "pitchfx": "Дабл (подвоєння)",
            "delay": "Дилей (ехо)", "reverb": "Ревербератор", "stereo": "Стерео / Панорама", "tremolo": "Тремоло / Автопан", "lofi": "Lo-Fi / Вініл",
            "duck": "Сайдчейн", "mbcomp": "Багатосмуговий компресор", "dyneq": "Динамічний EQ", "transient": "Транзієнт-шейпер"}


def binary() -> Path | None:
    env = os.environ.get("INKBEAT_NATIVE_BIN")
    names = ["inkbeat-render.exe", "inkbeat-render"] if sys.platform == "win32" else ["inkbeat-render"]
    cands = [Path(env)] if env else []
    cands += [APP / "bin" / n for n in names]
    for c in cands:
        if c.is_file() and os.access(c, os.X_OK):
            return c
    return None


def status() -> dict:
    b = binary()
    return {"available": bool(b), "supported": sorted(SUPPORTED), "fx": sorted(SUPPORTED_FX)}


_FOUND: dict = {}
_FOUND_TTL = 20.0


def _resolve_sample(spec: str, project_dir: Path) -> str:
    key, now = (spec, str(project_dir)), time.monotonic()
    hit = _FOUND.get(key)
    if hit and now - hit[1] < _FOUND_TTL:
        return hit[0]
    path = _find_sample(spec, project_dir)
    if len(_FOUND) > 20000:
        _FOUND.clear()
    if path:
        _FOUND[key] = (path, now)
    return path


def _find_sample(spec: str, project_dir: Path) -> str:
    f = None
    if spec.startswith("sb:"):
        from . import soundbank as SBK

        f = SBK.path(spec)
    elif spec.startswith("lib:"):
        from . import extras as X

        f = X.sample_path(spec)
    elif spec.startswith("pack:"):
        from . import content as CT

        f = CT.file_path(spec)
    else:
        d = (project_dir / "samples").resolve()
        p = (d / spec).resolve()
        f = p if d in p.parents and p.exists() else None
    return str(f) if f else ""


def _wav_path(path: str) -> str:
    if not path or path.lower().endswith(".wav"):
        return path
    import hashlib

    src = Path(path)
    try:
        st = src.stat()
    except OSError:
        return ""
    from . import project as P

    cache = P.workspace() / "_native_cache"
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / (hashlib.sha1(f"{src.resolve()}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:20] + ".wav")
    if not out.exists():
        import soundfile as sf

        try:
            x, sr = sf.read(str(src), dtype="float32", always_2d=True)
        except Exception:
            return ""
        tmp = out.with_suffix(".tmp")
        sf.write(str(tmp), x, sr, subtype="FLOAT", format="WAV")
        tmp.replace(out)
    return str(out)


def _resolve_audio(key: str, project_dir: Path, full: bool = False) -> str:
    name = Path(key).name
    if not name:
        return ""
    if full:
        for f in (project_dir / "versions" / f"{name}.wav", project_dir / "stems" / f"{name}.wav"):
            if f.exists():
                return str(f)
    if name.startswith("v"):
        f = project_dir / "versions" / f"{name}_preview.wav"
        if f.exists():
            return str(f)
    f = project_dir / "preview" / f"{name}.wav"
    return str(f) if f.exists() else ""


def prepare(plan: dict, project_dir: Path) -> dict:
    out = dict(plan)
    out["format"] = "inkbeat-render-plan"
    out["version"] = 1
    out["project_dir"] = str(project_dir)
    tracks = []
    for t in plan.get("tracks") or []:
        t = dict(t)
        inst = t.get("inst")
        if isinstance(inst, dict) and inst.get("type") == "multi":
            inst = dict(inst)
            inst["zones"] = [dict(z, path=_wav_path(_resolve_sample(str(z.get("file") or ""), project_dir))) for z in inst.get("zones") or []]
            t["inst"] = inst
        if isinstance(t.get("voices"), list):
            cache: dict[str, str] = {}
            voices = []
            for v in t["voices"]:
                v = dict(v)
                nodes = []
                for nd in v.get("nodes") or []:
                    b = nd.get("buf")
                    if isinstance(b, dict) and b.get("spec"):
                        sp = str(b["spec"])
                        if sp not in cache:
                            cache[sp] = _wav_path(_resolve_sample(sp, project_dir))
                        nd = dict(nd, buf=dict(b, path=cache[sp]))
                    nodes.append(nd)
                v["nodes"] = nodes
                voices.append(v)
            t["voices"] = voices
        a = t.get("audio")
        if isinstance(a, dict):
            a = dict(a)
            a["path"] = _resolve_audio(str(a.get("key") or ""), project_dir, bool(plan.get("full_audio")))
            t["audio"] = a
        tracks.append(t)
    out["tracks"] = tracks
    return out


def render(plan: dict, project_dir: Path, out_wav: Path, sr: int = 44100, cancel=None, timeout: float = 600.0, stems_dir: Path | None = None, freeze: bool = False) -> dict:
    b = binary()
    if not b:
        raise RuntimeError("native renderer is not installed")
    p = prepare(plan, project_dir)
    with tempfile.TemporaryDirectory(prefix="inkbeat_native_") as tmp:
        pf = Path(tmp) / "plan.json"
        pf.write_text(json.dumps(p), encoding="utf-8")
        args = [str(b), "--plan", str(pf), "--out", str(out_wav), "--sr", str(int(sr)), "--report", str(Path(tmp) / "report.json")]
        from . import content as CT

        args += ["--library", str(CT.library_root())]
        if stems_dir is not None:
            args += ["--stems", str(stems_dir)]
            if freeze:
                args.append("--freeze")
        flags = 0x08004000 if sys.platform == "win32" else 0
        t0 = time.perf_counter()
        err_file = Path(tmp) / "stderr.txt"
        with open(err_file, "wb") as ef:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=ef, creationflags=flags)
            _wait(proc, t0, cancel, timeout)
        rep_file = Path(tmp) / "report.json"
        rep = json.loads(rep_file.read_text(encoding="utf-8")) if rep_file.exists() else {"ok": False, "error": err_file.read_text(encoding="utf-8", errors="replace")}
    rep["wall_seconds"] = round(time.perf_counter() - t0, 3)
    if not rep.get("ok"):
        raise RuntimeError(rep.get("error") or "native render failed")
    return rep


def _wait(proc, t0, cancel, timeout):
    try:
        while proc.poll() is None:
            if cancel and cancel():
                raise InterruptedError("cancelled")
            if time.perf_counter() - t0 > timeout:
                raise TimeoutError("native render timed out")
            try:
                proc.wait(timeout=0.05)
            except subprocess.TimeoutExpired:
                pass
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


_UA = [
    (r"^sample unreadable: (.*)$", "Не вдалося прочитати семпл: {0}"),
    (r"^sample not found: (.*)$", "Семпл не знайдено: {0}"),
    (r"^(.+): no instrument$", "«{n}»: інструмент не вибрано"),
    (r"^(.+): synth preset without parameters$", "«{n}»: у синтезатора немає параметрів"),
    (r"^(.+): custom drum pad samples are rendered with the synthesized kit$", "«{n}»: власні семпли ударних поки замінено синтезованими"),
    (r"^(.+): drum kit '(.*)' is rendered with the synthesized acoustic kit$", "«{n}»: набір ударних «{1}» поки замінено синтезованим акустичним"),
    (r"^(.+): song drum kit is rendered with the synthesized acoustic kit$", "«{n}»: ударні з пісні поки замінено синтезованим акустичним набором"),
    (r"^(.+): instrument type '(.*)' is not supported by the native renderer yet$", "«{n}»: тип інструмента «{1}» нативне ядро ще не підтримує"),
    (r"^(.+): synth LFO and custom waveforms are not rendered natively yet$", "«{n}»: LFO і власну форму хвилі синтезатора поки не враховано"),
    (r"^(.+): some notes use sound nodes the native renderer cannot reproduce yet$", "«{n}»: частину нот нове ядро поки не вміє відтворити"),
    (r"^(.+): pitch bend and modulation are not rendered natively yet$", "«{n}»: зсув висоти й модуляцію поки не враховано"),
    (r"^(.+): audio clips without a source file$", "«{n}»: не знайдено аудіофайл кліпів"),
    (r"^audio clip source unreadable: (.*)$", "Не вдалося прочитати аудіо кліпу: {0}"),
    (r"^effect '(.*)' is bypassed by the native renderer$", "Ефект «{fx}» поки пропущено"),
    (r"^master effects are bypassed by the native renderer$", "Ефекти Master поки пропущено"),
    (r"^bus effects are bypassed by the native renderer$", "Ефекти шин поки пропущено"),
    (r"^track effects are bypassed by the native renderer$", "Ефекти доріжок поки пропущено"),
]


def humanize(warnings: list[str], names: dict[str, str] | None = None) -> list[str]:
    import re

    names = names or {}
    out = []
    for w in warnings:
        for pat, tpl in _UA:
            m = re.match(pat, w)
            if m:
                g = m.groups()
                out.append(tpl.format(*g, n=names.get(g[0], g[0]) if g else "", fx=FX_NAMES.get(g[0], g[0]) if g else ""))
                break
        else:
            out.append(w)
    return list(dict.fromkeys(out))


def _band_db(x: np.ndarray, sr: int) -> list[float]:
    if len(x) < 16:
        return [-200.0] * len(BANDS)
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / sr)
    res = []
    for c in BANDS:
        m = (freqs >= c / math.sqrt(2)) & (freqs < c * math.sqrt(2))
        res.append(10 * math.log10(float(spec[m].sum()) + 1e-20))
    return res


def _level_db(x: np.ndarray) -> float:
    return 20 * math.log10(math.sqrt(float(np.mean(np.square(x.astype(np.float64))))) + 1e-12)


RANDOM_BALANCE_TOL = 1.5


def has_random_fx(plan: dict) -> bool:
    chains = [plan.get("master") or {}] + list(plan.get("buses") or []) + list(plan.get("tracks") or [])
    for c in chains:
        for f in (c.get("fx") or []) if isinstance(c, dict) else []:
            if isinstance(f, dict) and f.get("on", True) and f.get("type") == "reverb" and int((f.get("params") or {}).get("model") or 0) != 1:
                return True
    for t in plan.get("tracks") or []:
        g = ((t.get("inst") or {}).get("params") or {}).get("grain") if isinstance(t, dict) else None
        if isinstance(g, dict) and g.get("on") and float(g.get("width") or 0) > 0:
            return True
    return False


def compare(web: np.ndarray, nat: np.ndarray, sr: int, balance_tol: float = 0.5) -> dict:
    n = min(web.shape[-1], nat.shape[-1])
    web, nat = web[..., :n], nat[..., :n]
    if web.ndim == 1:
        web = np.stack([web, web])
    if nat.ndim == 1:
        nat = np.stack([nat, nat])
    lw, ln = _level_db(web), _level_db(nat)
    res = {"level_web_db": round(lw, 2), "level_native_db": round(ln, 2), "level_diff_db": round(ln - lw, 2)}
    bw, bn = _band_db(web.mean(0), sr), _band_db(nat.mean(0), sr)
    top = max(bw)
    bands = {str(c): round(b - a, 2) for c, a, b in zip(BANDS, bw, bn) if a > top - 30}
    res["band_diff_db"] = bands
    res["band_max_abs_db"] = round(max((abs(v) for v in bands.values()), default=0.0), 2)
    res["balance_diff_db"] = round((_level_db(nat[0]) - _level_db(nat[1])) - (_level_db(web[0]) - _level_db(web[1])), 2)
    a, b = web.mean(0).astype(np.float64), nat.mean(0).astype(np.float64)
    res["correlation"] = round(float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12)), 4)
    res["silent"] = lw < -100
    res["balance_tol_db"] = balance_tol
    res["pass"] = not res["silent"] and abs(res["level_diff_db"]) <= 1.0 and res["band_max_abs_db"] <= 3.0 and abs(res["balance_diff_db"]) <= balance_tol
    return res


def export_stems(plan: dict, project_dir: Path, names: dict, bus_names: dict, sr: int = 44100) -> dict:
    import numpy as np
    import soundfile as sf

    from . import project as P

    plan = dict(plan, full_audio=True)
    with tempfile.TemporaryDirectory(prefix="inkbeat_nexport_") as tmp:
        tmp = Path(tmp)
        mix = tmp / "mix.wav"
        rep = render(plan, project_dir, mix, sr=sr, stems_dir=tmp / "stems")
        warns = humanize(rep.get("warnings") or [], {str(t.get("id")): str(t.get("name") or t.get("id")) for t in plan.get("tracks") or [] if isinstance(t, dict)})
        if warns or rep.get("non_finite"):
            return {"ok": False, "fallback": True, "warnings": warns}
        has = {str(t.get("id")) for t in plan.get("tracks") or [] if isinstance(t, dict) and (t.get("notes") or ((t.get("audio") or {}).get("clips")))}
        out_dir = project_dir / "render"
        import shutil

        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for st in rep.get("stems") or []:
            sid = str(st.get("id"))
            if st.get("kind") == "track":
                if sid not in has or sid not in names:
                    continue
                name = names[sid]
            else:
                if sid not in bus_names:
                    continue
                name = "Bus - " + bus_names[sid]
            x, _ = sf.read(st["file"], dtype="float32", always_2d=True)
            target = out_dir / (P.slugify(name) + ".wav")
            sf.write(str(target), x, sr, subtype="PCM_24")
            files.append(target.name)
        y, _ = sf.read(str(mix), dtype="float32", always_2d=True)
        pk = float(np.max(np.abs(y))) if y.size else 0.0
        fix = 0.0
        if pk > 0.98:
            y = y * (0.89 / pk)
            fix = round(20 * np.log10(pk), 1)
        target = out_dir / (P.slugify("00 Full mix (InkBeat master)") + ".wav")
        sf.write(str(target), y, sr, subtype="PCM_24")
        files.append(target.name)
    return {"ok": True, "files": files, "peak_fix_db": fix, "seconds": rep.get("seconds"), "notes": rep.get("notes")}


def freeze_stems(plan: dict, project_dir: Path, sr: int = 44100, cancel=None) -> dict:
    import shutil

    plan = dict(plan, full_audio=True)
    out_dir = project_dir / "cache" / "freeze"
    with tempfile.TemporaryDirectory(prefix="inkbeat_freeze_") as tmp:
        tmp = Path(tmp)
        rep = render(plan, project_dir, tmp / "none.wav", sr=sr, cancel=cancel, stems_dir=tmp / "stems", freeze=True)
        names = {str(t.get("id")): str(t.get("name") or t.get("id")) for t in plan.get("tracks") or [] if isinstance(t, dict)}
        warns = humanize(rep.get("warnings") or [], names)
        if warns or rep.get("non_finite"):
            return {"ok": False, "fallback": True, "warnings": warns}
        shutil.rmtree(out_dir, ignore_errors=True)
        out_dir.mkdir(parents=True, exist_ok=True)
        tracks = {}
        for i, st in enumerate(rep.get("stems") or []):
            if st.get("kind") != "track":
                continue
            name = f"t{i:03d}.wav"
            shutil.move(st["file"], out_dir / name)
            tracks[str(st.get("id"))] = name
    return {"ok": True, "tracks": tracks, "sr": sr, "seconds": rep.get("seconds"), "notes": rep.get("notes")}
