from __future__ import annotations

import os
import platform
import shutil
import sys
from importlib.util import find_spec
from pathlib import Path

from . import dsp

DEPS = [
    ("numpy", "numpy", "Обчислення з масивами — основа всього аналізу.", True, "BSD-3-Clause"),
    ("scipy", "scipy", "Фільтри, перетворення Фур'є, статистика.", True, "BSD-3-Clause"),
    ("soundfile", "soundfile", "Читання й запис WAV, FLAC, OGG, AIFF.", True, "BSD-3-Clause"),
    ("librosa", "librosa", "Аналіз висоти тону, ресемплінг, мел-шкала.", True, "ISC"),
    ("PIL", "Pillow", "Малювання спектрограм і PDF без додаткових бібліотек.", True, "HPND"),
    ("soxr", "soxr", "Високоякісна зміна частоти дискретизації.", False, "LGPL-2.1"),
    ("imageio_ffmpeg", "imageio-ffmpeg", "Кодування MP3, OGG, M4A і читання стиснених форматів.", False, "BSD-2-Clause (FFmpeg — LGPL/GPL)"),
    ("reportlab", "reportlab", "Якісніші PDF-звіти з таблицями та вбудованими шрифтами.", False, "BSD-3-Clause"),
    ("psutil", "psutil", "Визначення обсягу пам'яті для режиму економії.", False, "BSD-3-Clause"),
    ("torch", "torch", "Нейромережеве розділення та придушення протікання (необов'язково).", False, "BSD-3-Clause"),
]

MODEL_LABELS = {
    "htdemucs": ("Розділення на 4 стеми (швидке)", 80),
    "htdemucs_ft": ("Розділення на 4 стеми (максимальна якість)", 320),
    "htdemucs_6s": ("Розділення на 6 стемів", 55),
}


def deps():
    out = []
    for mod, pkg, desc, req, lic in DEPS:
        ok = find_spec(mod) is not None
        ver = None
        if ok:
            try:
                from importlib.metadata import version

                ver = version(pkg)
            except Exception:
                ver = None
        out.append({"module": mod, "package": pkg, "desc": desc, "required": req, "license": lic, "installed": ok, "version": ver})
    return out


def hub_dir() -> Path:
    th = os.environ.get("TORCH_HOME")
    base = Path(th) if th else Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "torch"
    return base / "hub" / "checkpoints"


def models():
    d = hub_dir()
    found = []
    if d.exists():
        for f in sorted(d.glob("*.th")):
            found.append({"file": f.name, "size_mb": round(f.stat().st_size / 1e6, 1)})
    out = []
    for key, (label, size) in MODEL_LABELS.items():
        out.append({"id": key, "label": label, "approx_mb": size})
    return {"folder": str(d), "files": found, "known": out, "total_mb": round(sum(x["size_mb"] for x in found), 1)}


def delete_model(fname: str):
    f = hub_dir() / Path(fname).name
    if f.suffix != ".th" or not f.exists():
        raise FileNotFoundError("Файл моделі не знайдено.")
    f.unlink()
    return {"ok": True}


def info(root: Path):
    hw = dsp.hardware()
    du = shutil.disk_usage(str(root))
    size = 0
    for p in root.rglob("*"):
        try:
            if p.is_file():
                size += p.stat().st_size
        except OSError:
            pass
    rec = "cpu"
    if hw.get("gpu"):
        rec = "gpu"
    if (hw.get("ram_gb") or 16) < 6:
        rec = "low"
    return {"hardware": hw, "python": sys.version.split()[0], "os": f"{platform.system()} {platform.release()}", "disk_free_gb": round(du.free / 1e9, 1),
            "sessions_mb": round(size / 1e6, 1), "folder": str(root), "recommended_mode": rec, "deps": deps(), "models": models()}
