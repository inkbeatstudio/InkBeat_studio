from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from pathlib import Path

from .jsonio import read_json, write_json

PREV_EVERY = 60.0
EVENTS_KEEP = 30
SAVE_LOG_EVERY = 300.0
_save_log: dict = {}


def _log(msg, sev="info", pdir=None, kind="project"):
    try:
        from . import tasks as TM

        TM.event(msg, sev, kind=kind, pid=Path(pdir).name if pdir else None)
    except Exception:
        pass


def _dir(pdir: Path) -> Path:
    d = Path(pdir) / "recovery"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _parse(path: Path):
    try:
        raw = path.read_bytes()
    except OSError:
        return None, False
    if not raw.strip():
        return None, True
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return json.loads(raw.decode(enc)), False
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    return None, True


def events(pdir: Path) -> list[dict]:
    return read_json(Path(pdir) / "recovery" / "events.json", []) or []


def _event(pdir: Path, kind: str, **data) -> dict:
    ev = {"id": uuid.uuid4().hex[:10], "kind": kind, "time": time.time(), "acked": False, **data}
    lst = [ev] + events(pdir)
    write_json(_dir(pdir) / "events.json", lst[:EVENTS_KEEP])
    return ev


def ack(pdir: Path) -> None:
    lst = events(pdir)
    if lst:
        write_json(_dir(pdir) / "events.json", [dict(e, acked=True) for e in lst])


def _latest_snapshot(pdir: Path):
    d = Path(pdir) / "snapshots"
    if not d.exists():
        return None, None
    for f in sorted(d.glob("*.json"), reverse=True):
        j, bad = _parse(f)
        if isinstance(j, dict) and isinstance(j.get("mix"), dict):
            return j["mix"], j.get("label") or f.stem
    return None, None


def repair(pdir: Path) -> bool:
    pdir = Path(pdir)
    f = pdir / "mix.json"
    if not f.exists():
        return False
    mix, bad = _parse(f)
    if isinstance(mix, dict):
        return False
    stamp = time.strftime("%Y%m%d-%H%M%S")
    kept = _dir(pdir) / f"mix.damaged-{stamp}.json"
    try:
        shutil.copy2(f, kept)
    except OSError:
        kept = None
    prev, _ = _parse(pdir / "mix.prev.json")
    label = None
    if isinstance(prev, dict):
        mix, source = prev, "prev"
    else:
        mix, label = _latest_snapshot(pdir)
        source = "snapshot" if mix is not None else None
    if mix is None:
        if kept is not None:
            f.unlink(missing_ok=True)
    else:
        write_json(f, mix, None)
    _event(pdir, "damaged", source=source, label=label, kept=kept.name if kept else None)
    _log({"prev": "Файл проєкту пошкоджено — відновлено з попередньої версії", "snapshot": f"Файл проєкту пошкоджено — відновлено зі знімка «{label}»"}.get(source, "Файл проєкту пошкоджено — відновити автоматично не вдалося"), "error" if source is None else "warning", pdir)
    return True


def load_mix(pdir: Path):
    pdir = Path(pdir)
    repair(pdir)
    mix, bad = _parse(pdir / "mix.json")
    return mix if isinstance(mix, dict) else None


def save_mix(pdir: Path, mix: dict) -> None:
    pdir = Path(pdir)
    f = pdir / "mix.json"
    prev = pdir / "mix.prev.json"
    if f.exists():
        try:
            fresh = prev.exists() and time.time() - prev.stat().st_mtime < PREV_EVERY
        except OSError:
            fresh = False
        if not fresh:
            try:
                cur, bad = _parse(f)
                if isinstance(cur, dict):
                    write_json(prev, cur, None)
            except OSError as e:
                _log(f"Попередню версію проєкту не записано: {e}", "warn", pdir)
    write_json(f, mix, None)
    now = time.time()
    if now - _save_log.get(str(pdir), 0) >= SAVE_LOG_EVERY:
        _save_log[str(pdir)] = now
        _log("Проєкт збережено", "info", pdir)


def info(pdir: Path) -> dict:
    pdir = Path(pdir)
    prev = pdir / "mix.prev.json"
    out = {"prev": None, "events": [e for e in events(pdir) if not e.get("acked")], "damaged": []}
    if prev.exists():
        j, bad = _parse(prev)
        if isinstance(j, dict):
            out["prev"] = {"time": prev.stat().st_mtime, "tracks": len(j.get("tracks") or {}), "gens": len(j.get("gens") or [])}
    d = pdir / "recovery"
    names = [p.name for p in d.glob("mix.damaged-*.json")] if d.exists() else []
    names += [p.name for p in pdir.glob("mix.broken-*.json")]
    out["damaged"] = sorted(names, reverse=True)
    return out


def restore_prev(pdir: Path) -> bool:
    from . import extras as X

    pdir = Path(pdir)
    j, bad = _parse(pdir / "mix.prev.json")
    if not isinstance(j, dict):
        return False
    X.snapshot(pdir, "Перед відновленням")
    write_json(pdir / "mix.json", j, None)
    os.utime(pdir / "mix.prev.json", None)
    _log("Відновлено попередню версію проєкту", "info", pdir)
    return True


def remove_damaged(pdir: Path, name: str) -> bool:
    name = Path(name).name
    p = Path(pdir) / ("recovery" if name.startswith("mix.damaged-") else "") / name
    if (name.startswith("mix.damaged-") or name.startswith("mix.broken-")) and name.endswith(".json") and p.exists():
        p.unlink()
        return True
    return False
