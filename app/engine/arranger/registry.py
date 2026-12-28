from __future__ import annotations

import json
import os
import secrets
import ssl
import threading
import time
import urllib.request
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "data" / "registry.json"
KEEP = 1000
BATCH = 20
SAME = 3
PAUSE = 60.0
_LOCK = threading.RLock()
_SYNC = threading.Lock()
_PING = threading.Lock()
_NET = {"quiet_until": 0.0, "online": None, "songs": None}


def state_path() -> Path:
    return Path.home() / ".inkbeat" / "registry.json"


def config() -> dict:
    try:
        d = json.loads(CONFIG.read_text(encoding="utf-8"))
        return d if d.get("url") and d.get("cert") else {}
    except Exception:
        return {}


def _load() -> dict:
    try:
        d = json.loads(state_path().read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except Exception:
        d = {}
    return {"id": d.get("id") or secrets.token_hex(16), "on": d.get("on", True) is not False, "out": list(d.get("out") or []), "late": list(d.get("late") or []), "sent": int(d.get("sent") or 0)}


def _save(d: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def enabled() -> bool:
    if os.environ.get("INKBEAT_NO_FETCH") or not config():
        return False
    with _LOCK:
        return _load()["on"]


def _post(path: str, data: dict | None, timeout: float) -> dict:
    c = config()
    ctx = ssl.create_default_context(cadata=c["cert"])
    req = urllib.request.Request(c["url"].rstrip("/") + path, None if data is None else json.dumps(data).encode(), {"Content-Type": "application/json", "User-Agent": "InkBeat"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        got = json.loads(r.read(4_000_000))
    _NET.update(online=True, quiet_until=0.0, songs=got.get("songs", _NET["songs"]))
    return got


def _failed() -> None:
    _NET.update(online=False, quiet_until=time.monotonic() + PAUSE)


def shared(sets: list, timeout: float = 3.0) -> list | None:
    if not sets or not enabled() or time.monotonic() < _NET["quiet_until"]:
        return None
    try:
        with _LOCK:
            me = _load()["id"]
        got = _post("/v1/check", {"id": me, "sets": [sorted(set(s))[:1500] for s in sets[:40]]}, timeout)["matches"]
        return [int(x) if int(x) >= SAME else 0 for x in got] if len(got) == len(sets[:40]) else None
    except Exception:
        _failed()
        return None


def remember(grams: list, title: str = "", pid: str = "") -> None:
    g = sorted(set(grams))[:1500]
    if not g:
        return
    with _LOCK:
        d = _load()
        if not d["on"]:
            return
        d["out"] = (d["out"] + [{"uid": secrets.token_hex(16), "grams": g, "title": str(title)[:120], "pid": str(pid)[:200]}])[-KEEP:]
        _save(d)
    sync_soon()


def sync() -> int:
    if not enabled() or not _SYNC.acquire(blocking=False):
        return 0
    done = 0
    try:
        while True:
            with _LOCK:
                d = _load()
            part = d["out"][:BATCH]
            if not part or not d["on"]:
                return done
            try:
                saved = _post("/v1/add", {"id": d["id"], "items": [{"uid": x["uid"], "grams": x["grams"]} for x in part]}, 15.0)["saved"]
            except Exception:
                _failed()
                return done
            if not saved:
                _NET["quiet_until"] = time.monotonic() + 3600
                return done
            with _LOCK:
                d = _load()
                d["late"] = (d["late"] + [{"uid": x["uid"], "title": x["title"], "pid": x["pid"]} for x in part if int(saved.get(x["uid"], 0)) >= SAME])[-20:]
                d["out"] = [x for x in d["out"] if x["uid"] not in saved]
                d["sent"] += len(saved)
                _save(d)
            done += len(saved)
    finally:
        _SYNC.release()


def sync_soon() -> None:
    if enabled():
        threading.Thread(target=sync, daemon=True).start()


def _loop() -> None:
    while True:
        try:
            if time.monotonic() >= _NET["quiet_until"]:
                sync()
        except Exception:
            pass
        time.sleep(PAUSE)


def start() -> None:
    if config() and not os.environ.get("INKBEAT_NO_FETCH"):
        threading.Thread(target=_loop, daemon=True).start()


def ping() -> None:
    if not _PING.acquire(blocking=False):
        return
    try:
        _post("/v1/health", None, 6.0)
    except Exception:
        _failed()
    finally:
        _PING.release()


def status() -> dict:
    with _LOCK:
        d = _load()
    if d["on"] and _NET["online"] is None and enabled():
        threading.Thread(target=ping, daemon=True).start()
    return {"ready": bool(config()), "on": d["on"], "waiting": len(d["out"]), "sent": d["sent"], "online": _NET["online"], "songs": _NET["songs"], "late": d["late"]}


def switch(on: bool) -> None:
    with _LOCK:
        d = _load()
        d["on"] = bool(on)
        if not on:
            d["out"] = []
        _save(d)


def seen() -> None:
    with _LOCK:
        d = _load()
        d["late"] = []
        _save(d)


def forget() -> int:
    if not config():
        return 0
    with _LOCK:
        d = _load()
    n = int(_post("/v1/forget", {"id": d["id"]}, 15.0).get("removed") or 0)
    with _LOCK:
        d = _load()
        d.update(out=[], sent=0, late=[])
        _save(d)
    return n
