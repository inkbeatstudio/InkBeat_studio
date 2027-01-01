from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path

import numpy as np

from . import vst as VST

HUB = "https://github.com/"
CATALOG = {
    "dragonfly": {"title": "Dragonfly Reverb", "what": "Чотири природні ревербератори: зал, кімната, пластина й ранні відбиття", "author": "Michael Willis, Rob vd Berg", "license": "GPL-3.0",
                  "page": HUB + "michaelwillis/dragonfly-reverb", "version": "3.2.10", "size": 22447365, "sha256": "ca5f35f9dcd9a33f06490d3c92f04061a1a798cb81257d5ca5851bdda0824c66",
                  "url": HUB + "michaelwillis/dragonfly-reverb/releases/download/3.2.10/dragonfly-reverb-3.2.10-win64.zip", "keep": (".vst3/",)},
    "surge": {"title": "Surge XT", "what": "Великий синтезатор із сотнями готових звуків: баси, ліди, пади, клавішні", "author": "Surge Synth Team", "license": "GPL-3.0",
              "page": HUB + "surge-synthesizer/surge", "version": "1.3.4", "size": 301759660, "sha256": "a5f2376702ad218c0382640ed0c7b9ebb222ba2410a210879899c0f726859d8e",
              "url": HUB + "surge-synthesizer/releases-xt/releases/download/1.3.4/surge-xt-win64-1.3.4-portable-install.zip", "keep": (".vst3/", "/SurgeXTData/")},
}
PACK = "plugins"
TABLE = b".ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
SR = 44100
HOLD, REST = 4.0, 1.4
STEP = 5
LAYERS = ((72, 0, 92), (112, 93, 127))
STATE: dict = {}
_LOCK = threading.Lock()


def supported() -> bool:
    return sys.platform == "win32" and VST.available()


def root() -> Path:
    return Path.home() / ".inkbeat" / "plugins"


def _mark(pid: str) -> Path:
    return root() / pid / "installed.json"


def _skipped() -> set:
    return set(VST.config().get("skip") or [])


def _skip(pid: str, on: bool) -> None:
    c = VST.config()
    have = set(c.get("skip") or [])
    c["skip"] = sorted(have | {pid} if on else have - {pid})
    VST.save_config(c)


def ready(pid: str) -> bool:
    return _mark(pid).exists()


def status() -> dict:
    rows = []
    for k, p in CATALOG.items():
        st = STATE.get(k) or {}
        rows.append({"id": k, **{x: p[x] for x in ("title", "what", "author", "license", "page", "version", "size")}, "installed": ready(k),
                     "running": bool(st.get("running")), "progress": st.get("progress", 0.0), "error": st.get("error")})
    return {"supported": supported(), "plugins": rows, "patches": bool(patches())}


def _download(p: dict, dest: Path, say) -> None:
    import urllib.request

    sha, got = hashlib.sha256(), 0
    req = urllib.request.Request(p["url"], headers={"User-Agent": "InkBeat"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while True:
            b = r.read(1 << 18)
            if not b:
                break
            f.write(b)
            sha.update(b)
            got += len(b)
            if got > p["size"] * 1.02 + 1024:
                raise RuntimeError("Файл плагіна не такий, як очікувалося. Встановлення зупинено.")
            say(0.8 * got / p["size"])
    if sha.hexdigest() != p["sha256"]:
        raise RuntimeError("Контрольна сума плагіна не збіглася. Встановлення зупинено, спробуйте пізніше.")


def _unpack(src: Path, out: Path, keep: tuple, say) -> int:
    base = out.resolve()
    n = 0
    with zipfile.ZipFile(src) as z:
        rows = [i for i in z.infolist() if not i.is_dir() and any(k in "/" + i.filename for k in keep)]
        for j, i in enumerate(rows):
            dst = (base / i.filename).resolve()
            if base not in dst.parents:
                raise RuntimeError("В архіві плагіна небезпечний шлях. Встановлення зупинено.")
            dst.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as a, open(dst, "wb") as b:
                shutil.copyfileobj(a, b, 1 << 18)
            n += 1
            if j % 50 == 0:
                say(0.8 + 0.12 * j / len(rows))
    return n


def install(pid: str, progress=None) -> dict:
    p = CATALOG.get(pid)
    if p is None:
        raise ValueError("Невідомий плагін.")
    with _LOCK:
        st = STATE.setdefault(pid, {})
        if st.get("running"):
            raise RuntimeError("Цей плагін уже встановлюється.")
        st.update(running=True, progress=0.0, error=None)

    def say(f):
        st["progress"] = round(float(f), 4)
        if progress:
            progress(f)

    home = root() / pid
    part = root() / f"{pid}.part"
    arc = root() / f"{pid}.zip.part"
    try:
        root().mkdir(parents=True, exist_ok=True)
        need = p["size"] * 3
        if shutil.disk_usage(root()).free < need:
            raise RuntimeError(f"Замало місця на диску: для «{p['title']}» потрібно близько {need / 1e9:.1f} ГБ.")
        shutil.rmtree(part, ignore_errors=True)
        _download(p, arc, say)
        if not _unpack(arc, part, p["keep"], say) or not any(part.rglob("*.vst3")):
            raise RuntimeError("В архіві не знайдено плагіна.")
        shutil.rmtree(home, ignore_errors=True)
        part.rename(home)
        c = VST.config()
        if str(home) not in c["folders"]:
            c["folders"].append(str(home))
            VST.save_config(c)
        _skip(pid, False)
        say(0.93)
        found = [x for x in VST.scan() if home in Path(x["path"]).parents]
        if found and all(x.get("error") for x in found):
            raise RuntimeError("Плагін завантажено, але він не відкрився на цьому комп'ютері.")
        _mark(pid).write_text(json.dumps({"version": p["version"], "at": time.time()}), encoding="utf-8")
        say(1.0)
        return {"plugin": pid}
    except Exception as e:
        st["error"] = str(e)[:300]
        raise
    finally:
        arc.unlink(missing_ok=True)
        shutil.rmtree(part, ignore_errors=True)
        st["running"] = False


def remove(pid: str) -> dict:
    if pid not in CATALOG:
        raise ValueError("Невідомий плагін.")
    if (STATE.get(pid) or {}).get("running"):
        raise RuntimeError("Зачекайте, поки плагін встановиться.")
    home = root() / pid
    shutil.rmtree(home, ignore_errors=True)
    c = VST.config()
    c["folders"] = [f for f in c["folders"] if f != str(home)]
    c["plugins"] = [x for x in c["plugins"] if home not in Path(x["path"]).parents]
    VST.save_config(c)
    _skip(pid, True)
    return {"ok": True}


def todo() -> list[str]:
    if not supported():
        return []
    skip = _skipped()
    return [k for k in CATALOG if not ready(k) and k not in skip]


def _base(b: bytes) -> bytes:
    a = np.frombuffer(b + b"\0" * (-len(b) % 3), np.uint8).reshape(-1, 3).astype(np.uint32)
    v = a[:, 0] | a[:, 1] << 8 | a[:, 2] << 16
    six = np.stack([v >> s & 63 for s in (0, 6, 12, 18)], 1).ravel()[: (len(b) * 8 + 5) // 6]
    return str(len(b)).encode() + b"." + np.frombuffer(TABLE, np.uint8)[six].tobytes()


def patch_state(data: bytes) -> str:
    import base64

    if data[:4] != b"CcnK" or data[8:12] != b"FPCh" or data[60:64] != b"sub3":
        raise ValueError("Це не звук синтезатора Surge XT.")
    xml = b'<?xml version="1.0" encoding="UTF-8"?> <VST3PluginState><IComponent>' + _base(data[60:]) + b"</IComponent></VST3PluginState>"
    return base64.b64encode(b"VC2!" + len(xml).to_bytes(4, "little") + xml + b"\0").decode("ascii")


def _synth() -> dict | None:
    return next((x for x in VST.config()["plugins"] if x.get("name") == "Surge XT" and x.get("instrument") and not x.get("error")), None)


def _bank() -> Path | None:
    s = _synth()
    for d in Path(s["path"]).parents if s else []:
        if (d / "SurgeXTData" / "patches_factory").is_dir():
            return d / "SurgeXTData" / "patches_factory"
    return None


def patches() -> dict:
    b = _bank()
    if b is None:
        return {}
    out: dict = {}
    for f in sorted(b.glob("*/*.fxp")):
        out.setdefault(f.parent.name, []).append(f.stem)
    return out


def _patch(ref: str) -> bytes:
    b = _bank()
    f = (b / f"{ref}.fxp").resolve() if b else None
    if f is None or b.resolve() not in f.parents or not f.is_file():
        raise ValueError("Цей звук не знайдено. Оновіть список плагінів.")
    return f.read_bytes()


def _loop(y: np.ndarray) -> tuple[np.ndarray, list | None]:
    rms = lambda a, b: float(np.sqrt((y[int(a * SR):int(b * SR)] ** 2).mean()) + 1e-9)
    if rms(HOLD - 0.5, HOLD - 0.1) < 0.35 * max(rms(0.1, 0.4), rms(1.0, 1.4)):
        return y, None
    a, b, k = int(1.5 * SR), int((HOLD - 0.1) * SR), int(0.4 * SR)
    t = np.linspace(0, np.pi / 2, k, dtype=np.float32)[:, None]
    out = y[: b + int(0.05 * SR)].copy()
    out[b - k:b] = y[b - k:b] * np.cos(t) + y[a - k:a] * np.sin(t)
    out[b:] = y[a:a + len(out) - b]
    return out, [a / SR, b / SR]


def octave(rows: list) -> int:
    import librosa

    got = []
    for note, y in rows:
        m = y[int(0.12 * SR):int(1.2 * SR)].mean(1)
        if len(m) < 16384 or float(np.abs(m).max()) < 1e-3:
            continue
        f = librosa.yin(m, fmin=24, fmax=2400, sr=SR, frame_length=8192, hop_length=4096)
        d = float(librosa.hz_to_midi(np.median(f))) - note
        k = round(d / 12)
        got.append(k if abs(d - 12 * k) < 0.7 else None)
    for k in {x for x in got if x is not None}:
        if len(got) >= 4 and got.count(k) >= 0.7 * len(got) and abs(k) <= 2:
            return 12 * k
    return 0


def sample(path: str, name: str | None, state: str | None, title: str, patch: str | None = None, progress=None) -> dict:
    import soundfile as sf

    from . import content as CT

    say = progress or (lambda f: None)
    if patch:
        s = _synth()
        if s is None:
            raise ValueError("Спершу встановіть Surge XT.")
        path, name, state = s["path"], s.get("name"), patch_state(_patch(patch))
        title = f"{patch.split('/')[-1]} (Surge XT)"
    known = next((x for x in VST.config()["plugins"] if x["path"] == path and x.get("instrument")), None)
    if known is None:
        raise ValueError("Плагін не знайдено. Натисніть «Знайти плагіни».")
    iid = hashlib.sha1(json.dumps([path, name, state, 1]).encode()).hexdigest()[:16]
    home = CT.pack_dir(PACK) / iid
    done = home / "zones.json"
    if done.exists():
        return json.loads(done.read_text(encoding="utf-8"))
    say(0.05)
    rows = [(p, v) for p in range(26, 98, STEP) for v, _, _ in LAYERS]
    gap = HOLD + REST
    y = VST.render_notes(path, name, state, [[0.05 + i * gap, HOLD, p, v] for i, (p, v) in enumerate(rows)], len(rows) * gap + 0.5, SR).T
    say(0.8)
    tmp = home.with_name(f"{iid}.{uuid.uuid4().hex[:6]}")
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        cuts = [y[int((0.05 + i * gap) * SR):int((0.05 + (i + 1) * gap) * SR) - 64] for i in range(len(rows))]
        loud = [float(np.abs(c).max()) if len(c) else 0.0 for c in cuts]
        top = float(np.median([x for x in loud if x > 1e-3] or [0.0]))
        if top <= 0:
            raise RuntimeError("Плагін не видав звуку. Відкрийте його вікно й виберіть інший звук.")
        shift = octave([(p, c) for (p, v), c in zip(rows, cuts) if v == LAYERS[1][0] and 41 <= p <= 76])
        zones = []
        same = {q for q, _ in rows}
        for i, ((p, v), c) in enumerate(zip(rows, cuts)):
            if loud[i] < 1e-3:
                continue
            _, lo, hi = LAYERS[i % len(LAYERS)]
            z, loop = _loop(c)
            if loop is None:
                end = np.flatnonzero(np.abs(z).max(1) > loud[i] * 0.002)
                z = z[: max(SR // 4, int(end[-1]) + 1)].copy()
                n = min(len(z) // 4, int(0.1 * SR))
                z[-n:] *= np.linspace(1, 0, n, dtype=np.float32)[:, None]
            z = z * min(1.0, 0.98 / max(loud[i], 1e-6))
            fn = f"z{len(zones)}.wav"
            sf.write(str(tmp / fn), z, SR, subtype="PCM_16")
            zones.append({"file": f"pack:{PACK}/{iid}/{fn}", "lo": 0 if p == min(same) else max(0, p + shift - 2), "hi": 127 if p == max(same) else min(127, p + shift + 2), "vlo": lo, "vhi": hi, "root": p + shift, "tune": 0,
                          "gain": round(float(np.clip(0.5 / top * max(1.0, loud[i] / 0.98), 0.1, 4.0)), 4), "pan": 0, "loop": loop, "a": 0.002, "h": 0, "d": 1, "s": 1, "r": 0.3, "fixed": False})
        res = {"src": {"kind": "pack", "pack": PACK, "inst": iid}, "name": str(title or name or "Плагін")[:80], "drums": False, "zones": zones}
        (tmp / "zones.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        shutil.rmtree(home, ignore_errors=True)
        tmp.rename(home)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    say(1.0)
    return res


def safe_title(x) -> str:
    return re.sub(r"\s+", " ", str(x or "")).strip()[:80]
