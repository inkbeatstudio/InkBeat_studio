from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path

_LOCKS: dict = {}
_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    key = str(Path(path).resolve()).lower()
    with _GUARD:
        lk = _LOCKS.get(key)
        if lk is None:
            lk = _LOCKS[key] = threading.Lock()
        return lk


def read_json(path: Path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    raw = path.read_bytes()
    if not raw.strip():
        return default
    for enc in ("utf-8-sig", "cp1251", "cp1252"):
        try:
            return json.loads(raw.decode(enc))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    return default


def _replace(tmp: Path, path: Path, data: str) -> None:
    import time

    for i in range(12):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (i + 1))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(data)
        fh.flush()


def write_json(path: Path, obj, indent: int | None = 1):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(obj, ensure_ascii=False, indent=indent)
    with _lock_for(path):
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(data)
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError:
                    pass
            _replace(tmp, path, data)
        finally:
            if tmp.exists():
                try:
                    os.remove(tmp)
                except OSError:
                    pass
