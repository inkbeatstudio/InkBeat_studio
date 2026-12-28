from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path

from . import learn as LN
from . import registry as RG

_LOCK = threading.RLock()
_BUSY = threading.Lock()
FRESH = 12 * 3600
BATCH = 10
_NET = {"old": False, "error": False, "tried": 0.0}


def path() -> Path:
    return Path.home() / ".inkbeat" / "commons.json"


def load() -> dict:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except Exception:
        d = {}
    return {"on": d.get("on") is True, "sent": dict(d.get("sent") or {}), "at": float(d.get("at") or 0), "genres": dict(d.get("genres") or {})}


def _save(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def pack(genre: str, song: dict) -> dict | None:
    m = song.get("mel")
    if not m or not m.get("feat"):
        return None
    out = {"genre": genre, "bpm": round(float(song["bpm"])), "minor": int((song.get("key") or {}).get("mode") == "minor"), "feat": m["feat"]}
    for part in ("half", "ioi", "step"):
        out[part] = {a: {b: int(v) for b, v in r.items()} for a, r in m[part].items()}
    return out


def _post(p: str, data: dict) -> dict:
    return RG._post(p, data, 20.0)


def sync(force: bool = False) -> dict:
    d = load()
    if not d["on"] or not RG.config() or os.environ.get("INKBEAT_NO_FETCH") or not _BUSY.acquire(blocking=False):
        return status()
    _NET["tried"] = time.monotonic()
    try:
        with RG._LOCK:
            state = RG._load()
            RG._save(state)
        me = state["id"]
        todo = [(k, g, s) for g, songs in LN.load()["genres"].items() for k, s in songs.items() if k not in d["sent"]]
        items = [(k, {"uid": secrets.token_hex(16), **x}) for k, g, s in todo for x in [pack(g, s)] if x]
        for i in range(0, len(items), BATCH):
            part = items[i:i + BATCH]
            saved = set(_post("/v1/know/add", {"id": me, "items": [x for _, x in part]})["saved"])
            with _LOCK:
                d = load()
                d["sent"].update({k: x["uid"] for k, x in part if x["uid"] in saved})
                _save(d)
            if len(saved) < len(part):
                break
        if force or time.time() - d["at"] > FRESH:
            got = _post("/v1/know/model", {"id": me})["genres"]
            with _LOCK:
                d = load()
                d.update(at=time.time(), genres={str(k): v for k, v in got.items() if isinstance(v, dict) and v.get("step")})
                _save(d)
        _NET.update(old=False, error=False)
    except Exception as e:
        code = getattr(e, "code", None)
        _NET.update(old=code == 404, error=True)
    finally:
        _BUSY.release()
    return status()


def sync_soon(force: bool = False) -> None:
    if load()["on"]:
        threading.Thread(target=sync, args=(force,), daemon=True).start()


def genre(gid: str) -> dict | None:
    d = load()
    return d["genres"].get(gid) if d["on"] else None


def set_on(on: bool) -> dict:
    with _LOCK:
        d = load()
        d["on"] = bool(on)
        _save(d)
    sync_soon(True)
    return status()


def lost() -> None:
    with _LOCK:
        d = load()
        d["sent"] = {}
        _save(d)


def forget() -> None:
    with RG._LOCK:
        me = RG._load()["id"]
    _post("/v1/know/forget", {"id": me})
    with _LOCK:
        d = load()
        d.update(on=False, sent={}, genres={}, at=0)
        _save(d)


def status() -> dict:
    d = load()
    if d["on"] and not _BUSY.locked() and time.monotonic() - _NET["tried"] > 600:
        sync_soon()
    return {"ready": bool(RG.config()), "on": d["on"], "sent": len(d["sent"]), "genres": len(d["genres"]), "songs": sum(int(g.get("songs") or 0) for g in d["genres"].values()), "old": _NET["old"], "error": _NET["error"]}
