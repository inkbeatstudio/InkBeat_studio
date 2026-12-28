from __future__ import annotations

import json
import os
import threading
from pathlib import Path

EXT = {".mp3", ".wav", ".flac", ".ogg", ".aif", ".aiff"}
_LOCK = threading.RLock()


def path() -> Path:
    return Path.home() / ".inkbeat" / "watch.json"


def load() -> dict:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except Exception:
        d = {}
    return {"dir": str(d.get("dir") or ""), "on": d.get("on") is True, "seen": list(d.get("seen") or [])}


def _save(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def key(f: Path) -> str:
    return f"{f.name}|{f.stat().st_size}"


def files(folder: str, limit: int = 3000) -> list[Path]:
    root = Path(folder)
    if not folder or not root.is_dir():
        return []
    out = []
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "$")))
        out += [Path(base) / n for n in sorted(names) if Path(n).suffix.lower() in EXT and not n.startswith(".")]
        if len(out) >= limit:
            break
    return out[:limit]


def left(d: dict | None = None) -> list[Path]:
    d = d or load()
    seen, out = set(d["seen"]), []
    for f in files(d["dir"]):
        try:
            if f.stat().st_size > 200_000 and key(f) not in seen:
                out.append(f)
        except OSError:
            continue
    return out


def following() -> Path | None:
    d = load()
    return next(iter(left(d)), None) if d["on"] else None


def done(f: Path) -> None:
    with _LOCK:
        d = load()
        try:
            d["seen"] = (d["seen"] + [key(Path(f))])[-20000:]
        except OSError:
            return
        _save(d)


def owns(f: Path) -> bool:
    d = load()
    return bool(d["dir"]) and Path(d["dir"]) in Path(f).parents


def configure(folder: str | None = None, on: bool | None = None) -> dict:
    with _LOCK:
        d = load()
        if folder is not None:
            if folder and not Path(folder).is_dir():
                raise ValueError("Такої папки немає.")
            d["dir"] = str(folder)
        if on is not None:
            d["on"] = bool(on) and bool(d["dir"])
        _save(d)
    return status()


def status() -> dict:
    d = load()
    return {"dir": d["dir"], "on": d["on"], "left": len(left(d)) if d["dir"] else 0}
