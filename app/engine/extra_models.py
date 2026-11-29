from __future__ import annotations

import os
import ssl
import threading
import time
import urllib.request
from pathlib import Path

GH = "https://github.com"
CATALOG = {
    "vocal": {
        "title": "Студійний вокал",
        "about": "Найчистіше відділення голосу від музики. Використовується в режимі розбору «Студія» і для очищення вокалу.",
        "url": f"{GH}/TRvlvr/model_repo/releases/download/all_public_uvr_models/model_bs_roformer_ep_317_sdr_12.9755.ckpt",
        "file": "ib_vocal_a.ckpt", "size": 639331213,
    },
    "denoise": {
        "title": "Музичне шумоочищення",
        "about": "Прибирає шипіння, фон і шум із музики та співу, не зачіпаючи тембр. Метод «Нейромережа» в реставрації та шумоприбиранні.",
        "url": f"{GH}/ZFTurbo/Music-Source-Separation-Training/releases/download/v.1.0.7/denoise_mel_band_roformer_aufr33_sdr_27.9959.ckpt",
        "file": "ib_denoise_a.ckpt", "size": 913097300,
    },
    "dereverb": {
        "title": "Прибирання реверберації",
        "about": "Робить запис «сухим»: прибирає відлуння кімнати. Метод «Нейромережа» у прибиранні реверберації.",
        "url": "https://huggingface.co/anvuew/dereverb_mel_band_roformer/resolve/main/dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt",
        "file": "ib_dereverb_a.ckpt", "size": 0,
    },
    "beats": {
        "title": "Точний ритм",
        "about": "Точніше знаходить долі, сильні долі й темп під час розбору — особливо в піснях зі складним ритмом, синкопами й паузами.",
        "url": "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt",
        "file": "ib_beats_a.ckpt", "size": 0, "approx": 110000000, "pip": ["beat-this==1.1.0", "soxr>=0.3"], "module": "beat_this",
    },
    "pitch": {
        "title": "Точна висота голосу",
        "about": "Точніше відстежує мелодію вокалу й сольних інструментів: для автотюну, зміни висоти, вокалу в MIDI та караоке.",
        "url": "", "file": "", "size": 75000000, "pip": ["torchcrepe==0.0.24"], "module": "torchcrepe",
    },
}
STATE: dict = {}
_LOCK = threading.Lock()


def folder() -> Path:
    d = Path(os.environ.get("TORCH_HOME") or (Path.home() / ".cache" / "torch")) / "inkbeat"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _has_module(it: dict) -> bool:
    import importlib
    from importlib.util import find_spec

    if not it.get("module"):
        return True
    importlib.invalidate_caches()
    try:
        return find_spec(it["module"]) is not None
    except Exception:
        return False


def path(key: str) -> Path | None:
    it = CATALOG.get(key)
    if not it:
        return None
    if not it["file"]:
        return folder() if _has_module(it) else None
    p = folder() / it["file"]
    return p if p.exists() and p.stat().st_size > 1_000_000 and _has_module(it) else None


def _pip(specs: list):
    import subprocess
    import sys

    from .modules import _installer

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ, PYTHONUTF8="1", PIP_DEFAULT_TIMEOUT="120")
    for base in (_installer(), [sys.executable, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]):
        r = subprocess.run(base + specs, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=flags, env=env)
        if r.returncode == 0:
            return
    raise RuntimeError((r.stdout + r.stderr).strip().splitlines()[-1][-300:] if (r.stdout + r.stderr).strip() else "pip")


def has_engine() -> bool:
    from importlib.util import find_spec

    return find_spec("torch") is not None


def status() -> dict:
    out = {}
    for k, it in CATALOG.items():
        st = STATE.get(k) or {}
        out[k] = {"title": it["title"], "about": it["about"], "size": it["size"] or it.get("approx", 0), "ready": path(k) is not None, "removable": bool(it["file"]),
                  "running": bool(st.get("running")), "progress": st.get("progress", 0.0), "error": st.get("error")}
    return {"models": out, "order": list(CATALOG), "engine": has_engine()}


def _ctx():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def download(key: str, progress=None):
    it = CATALOG[key]
    if it.get("pip") and not _has_module(it):
        if progress:
            progress(0.02)
        _pip(it["pip"])
        if not _has_module(it):
            raise RuntimeError("Пакет не встановився. Перевірте інтернет і спробуйте ще раз.")
    if not it["file"]:
        return folder()
    dst = folder() / it["file"]
    tmp = dst.with_suffix(".part")
    have = tmp.stat().st_size if tmp.exists() else 0
    req = urllib.request.Request(it["url"], headers={"User-Agent": "InkBeat", **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(req, context=_ctx(), timeout=60) as r:
        if have and r.status != 206:
            have = 0
        total = int(r.headers.get("Content-Length") or 0) + have or it["size"]
        done = have
        last = 0.0
        with open(tmp, "ab" if have else "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress and time.time() - last > 0.3:
                    last = time.time()
                    progress(done / total if total else 0.0)
    if it["size"] and tmp.stat().st_size != it["size"]:
        raise RuntimeError("Файл завантажився не повністю. Спробуйте ще раз — завантаження продовжиться з місця зупинки.")
    tmp.replace(dst)
    return dst


def _worker(key: str):
    st = STATE[key]
    try:
        download(key, lambda f: st.update(progress=round(f, 4)))
        st.update(progress=1.0, error=None)
    except Exception as e:
        st["error"] = str(e)[-300:]
    finally:
        st["running"] = False


def start(key: str) -> dict:
    if key not in CATALOG:
        raise ValueError("Невідомий модуль")
    with _LOCK:
        st = STATE.setdefault(key, {})
        if not st.get("running") and path(key) is None:
            st.update(running=True, progress=0.0, error=None)
            threading.Thread(target=_worker, args=(key,), daemon=True).start()
    return status()


def remove(key: str) -> dict:
    if not CATALOG[key]["file"]:
        return status()
    p = path(key)
    if p:
        p.unlink()
    part = folder() / (CATALOG[key]["file"].rsplit(".", 1)[0] + ".part")
    if part.exists():
        part.unlink()
    return status()


def device() -> str:
    from .separation import device_name

    return device_name()


def apply(key: str, y, sr: int, progress=None, overlap: float | None = None):
    import numpy as np

    from . import bandnet

    p = path(key)
    if p is None:
        raise ValueError(f"Спершу встановіть модуль «{CATALOG[key]['title']}»: Налаштування → Додаткові модулі.")
    if not has_engine():
        raise ValueError("Потрібен модуль розбору пісні (обчислювальний рушій). Встановіть його в «Налаштування» → «Розбір пісні».")
    dev = device()
    net = bandnet.load(p, dev)
    if overlap is None:
        overlap = 2 if dev != "cpu" else 1.25
    out = bandnet.run(net, np.atleast_2d(y), sr, dev, overlap=overlap, progress=progress)
    return out[0]
