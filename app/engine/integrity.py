from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "manifest.json"
ROOTS = ("app", "run.py", "requirements.txt")
SKIP = {"__pycache__", "data", ".backup"}


def _files(root: Path) -> list[Path]:
    out = []
    for it in ROOTS:
        p = root / it
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            out += [f for f in sorted(p.rglob("*")) if f.is_file() and not (set(f.relative_to(root).parts) & SKIP) and f.suffix != ".pyc" and f.name != NAME]
    return out


def _sha(f: Path) -> str:
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:20]


def build(root: Path, version: str) -> dict:
    return {"version": version, "files": {f.relative_to(root).as_posix(): [f.stat().st_size, _sha(f)] for f in _files(root)}}


def write(root: Path, version: str) -> Path:
    dst = root / "app" / NAME
    dst.write_text(json.dumps(build(root, version), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return dst


def check(root: Path = ROOT, deep: bool = False) -> dict:
    mf = root / "app" / NAME
    if not mf.exists():
        return {"ok": True, "known": False, "missing": [], "changed": []}
    try:
        m = json.loads(mf.read_text(encoding="utf-8"))
    except Exception:
        return {"ok": False, "known": True, "missing": [], "changed": [NAME], "version": None}
    missing, changed = [], []
    for rel, (size, sha) in (m.get("files") or {}).items():
        f = root / rel
        if not f.is_file():
            missing.append(rel)
        elif f.stat().st_size != size or (deep and _sha(f) != sha):
            changed.append(rel)
    return {"ok": not missing and not changed, "known": True, "missing": missing[:50], "changed": changed[:50],
            "count": len(missing) + len(changed), "version": m.get("version")}
