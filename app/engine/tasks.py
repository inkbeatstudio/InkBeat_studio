from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
from collections import deque
from pathlib import Path

ACTIVE = ("queued", "running")
FINAL = ("done", "error", "cancelled", "interrupted")
HISTORY_LIMIT = 80

TITLES = {
    "project_process": "Обробка доріжки",
    "project_lyrics_sync": "Синхронізація тексту",
    "project_slice": "Нарізка семплів",
    "project_to_notes": "Переведення аудіо в ноти",
    "content_install": "Встановлення пакета звуків",
    "soundbank_build": "Базовий набір звуків",
    "soundbank_sonicpi_install": "Встановлення бібліотеки звуків",
    "soundbank_genre_build": "Набір звуків жанру",
    "soundbank_import": "Імпорт звуків",
    "album_build": "Збірка альбому",
    "project_lyrics_hear": "Розпізнавання тексту",
    "project_piano_notes": "Ноти фортепіано",
    "project_accomp": "Супровід",
    "project_tags": "Аналіз звучання",
    "sound_search": "Пошук звуків",
    "song_plan": "План пісні",
    "song_generate": "Створення пісні",
    "voice_sing": "Спів голосом",
    "project_voice_track": "Вокальна доріжка",
    "arrange_generate": "Редагований проєкт",
    "arrange_vocal": "Вокал для аранжування",
    "project_video": "Відео",
    "project_record": "Запис",
    "project_regen_track": "Перегенерація партії",
    "project_pitchmap": "Карта висоти тону",
    "update_install": "Встановлення оновлення",
    "update_app": "Оновлення застосунку",
    "projects_import": "Імпорт проєктів",
    "vst_scan": "Пошук VST-плагінів",
    "vst_edit": "Редактор VST-плагіна",
    "vst_render": "Рендер через VST",
    "analysis": "Розбір пісні",
}

_lock = threading.Lock()
_listeners: list = []


def home() -> Path:
    return Path(os.path.expanduser("~")) / ".inkbeat"


def history_path() -> Path:
    return home() / "tasks.json"


def _read() -> dict:
    try:
        d = json.loads(history_path().read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {"active": {}, "history": []}


def _write(d: dict) -> None:
    p = history_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def public(job: dict) -> dict:
    out = {k: job.get(k) for k in ("id", "kind", "title", "pid", "status", "progress", "stage", "error", "created", "finished", "cancellable", "detail")}
    out["source"] = "proc"
    if job.get("status") in ACTIVE:
        out["idle"] = round(max(0.0, time.time() - float(job.get("moved") or job.get("created") or time.time())), 1)
    return out


EVENTS_KEEP = 3000
EVENTS_FILE_MAX = 1_000_000
_ev_lock = threading.Lock()
_events: deque = deque(maxlen=EVENTS_KEEP)
_ev_seq = [0]
_ev_queue: "queue.Queue[dict]" = queue.Queue()
_ev_writer: list = []
_HOME_RX = None


def events_path() -> Path:
    return home() / "events.jsonl"


def sanitize(text) -> str:
    global _HOME_RX
    s = str(text or "")
    if _HOME_RX is None:
        h = re.escape(str(Path(os.path.expanduser("~"))))
        _HOME_RX = re.compile(h, re.I)
    s = _HOME_RX.sub("~", s)
    s = re.sub(r"([A-Za-z]:\\(?:Users|Documents and Settings)\\)[^\\/\s]+", r"\1…", s, flags=re.I)
    s = re.sub(r"(/(?:home|Users)/)[^/\s]+", r"\1…", s)
    s = re.sub(r"(?i)(token|password|secret|api[_-]?key|authorization)\s*[=:]\s*\S+", r"\1=***", s)
    s = s.split("Traceback (most recent call last)")[0].strip()
    return s[:500]


def _writer():
    while True:
        ev = _ev_queue.get()
        batch = [ev]
        try:
            while len(batch) < 200:
                batch.append(_ev_queue.get_nowait())
        except queue.Empty:
            pass
        p = events_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists() and p.stat().st_size > EVENTS_FILE_MAX:
                os.replace(p, p.with_suffix(".1.jsonl"))
            with open(p, "a", encoding="utf-8") as fh:
                for e in batch:
                    fh.write(json.dumps(e, ensure_ascii=False) + "\n")
        except OSError:
            pass


def _ensure_writer():
    if not _ev_writer:
        t = threading.Thread(target=_writer, daemon=True, name="inkbeat-events")
        t.start()
        _ev_writer.append(t)


def load_events() -> None:
    p = events_path()
    rows = []
    for f in (p.with_suffix(".1.jsonl"), p):
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            continue
    with _ev_lock:
        _events.clear()
        for e in rows[-EVENTS_KEEP:]:
            e["old"] = True
            _events.append(e)
        _ev_seq[0] = max([_ev_seq[0]] + [int(e.get("seq") or 0) for e in rows])


def event(msg: str, sev: str = "info", job: dict | None = None, kind: str = "", code: str | None = None, pid: str | None = None, **extra) -> dict:
    with _ev_lock:
        _ev_seq[0] += 1
        ev = {"seq": _ev_seq[0], "t": time.time(), "sev": sev if sev in ("info", "success", "warning", "error") else "info",
              "msg": sanitize(msg), "kind": kind or (job.get("kind") if job else "") or "", "job": job.get("id") if job else None,
              "title": job.get("title") if job else None, "pid": pid or (job.get("pid") if job else None), "code": code}
        for k, v in extra.items():
            if isinstance(v, (int, float, str)) or v is None:
                ev[k] = v
        _events.append(ev)
    _ensure_writer()
    _ev_queue.put(ev)
    return ev


def events_since(seq: int = 0, limit: int = 1000) -> list[dict]:
    with _ev_lock:
        out = [e for e in _events if int(e.get("seq") or 0) > seq]
    return out[-limit:]


def report() -> str:
    lines = ["InkBeat Studio — журнал дій", time.strftime("%Y-%m-%d %H:%M:%S"), ""]
    for e in events_since(0, EVENTS_KEEP):
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e.get("t") or 0))
        parts = [ts, (e.get("sev") or "").upper(), e.get("title") or e.get("kind") or "", e.get("msg") or ""]
        if e.get("code"):
            parts.append(f"[{e['code']}]")
        if e.get("dur") is not None:
            parts.append(f"{e['dur']} с")
        if e.get("job"):
            parts.append(f"#{e['job']}")
        lines.append(" · ".join(p for p in parts if p))
    return sanitize_report("\n".join(lines))


def sanitize_report(text: str) -> str:
    return "\n".join(sanitize(l) if l else l for l in text.split("\n"))


class Task(dict):
    def __setitem__(self, key, value):
        prev = self.get(key)
        super().__setitem__(key, value)
        if key in ("progress", "stage") and value != prev:
            dict.__setitem__(self, "moved", time.time())
        if key == "status" and value != prev:
            _transition(self, prev, value)
        elif key == "error" and value and self.get("status") == "error" and self.get("_err_pending"):
            dict.__setitem__(self, "_err_pending", False)
            _persist_final(self)
            ev = event(f"Помилка: {value}", "error", self, code="E-TASK", dur=_dur(self))
            dict.__setitem__(self, "_err_ev", ev)
        elif key == "trace" and value and self.get("_err_ev"):
            m = re.search(r"^([A-Z][A-Za-z]+(?:Error|Exception))\b", str(value).strip().split("\n")[-1])
            if m:
                self["_err_ev"]["code"] = "E-" + m.group(1)
        elif key == "stage" and value and value != prev and self.get("status") in ACTIVE:
            now = time.time()
            if now - self.get("_ev_t", 0) >= 0.4 or not str(prev or "").split(":")[0] == str(value).split(":")[0]:
                dict.__setitem__(self, "_ev_t", now)
                event(str(value), "info", self, stage=str(value), progress=round(float(self.get("progress") or 0), 3))


def _result_project(res) -> tuple[str | None, str | None]:
    if not isinstance(res, dict):
        return None, None
    if isinstance(res.get("projects"), list) and res["projects"]:
        first = res["projects"][0]
        if isinstance(first, dict):
            return first.get("pid") or first.get("id"), first.get("name") or first.get("title")
    pid = res.get("pid") or res.get("project_id")
    return (pid if isinstance(pid, str) else None), res.get("name") if isinstance(res.get("name"), str) else None


def _dur(job) -> float:
    return round((job.get("finished") or time.time()) - (job.get("created") or time.time()), 1)


def _persist_final(job) -> None:
    with _lock:
        d = _read()
        d["active"].pop(job["id"], None)
        d["history"] = ([public(job)] + [h for h in d["history"] if h.get("id") != job["id"]])[:HISTORY_LIMIT]
        _write(d)


def _transition(job: Task, prev, status) -> None:
    if status == "done":
        pid, name = _result_project(job.get("result"))
        if pid and not job.get("pid"):
            dict.__setitem__(job, "pid", pid)
        if name and not job.get("detail"):
            dict.__setitem__(job, "detail", name)
    if status in FINAL and not job.get("finished"):
        dict.__setitem__(job, "finished", time.time())
        if status != "done":
            dict.__setitem__(job, "progress", job.get("progress") or 0.0)
    if status in ("running", "queued") and prev in (None, "new"):
        event("У черзі" if status == "queued" else "Почато", "info", job)
    elif status == "error" and not job.get("error"):
        dict.__setitem__(job, "_err_pending", True)
    elif status in FINAL:
        err = job.get("error")
        msg = {"done": "Готово", "cancelled": "Скасовано", "interrupted": "Перервано: застосунок закрився під час роботи"}.get(status) or f"Помилка: {err}"
        ev = event(msg, "success" if status == "done" else "warning" if status in ("cancelled", "interrupted") else "error", job, code="E-TASK" if status == "error" else None, dur=_dur(job))
        if status == "error":
            dict.__setitem__(job, "_err_ev", ev)
    with _lock:
        d = _read()
        if status in ACTIVE:
            d["active"][job["id"]] = public(job)
        else:
            d["active"].pop(job["id"], None)
            d["history"] = ([public(job)] + [h for h in d["history"] if h.get("id") != job["id"]])[:HISTORY_LIMIT]
        _write(d)
    for fn in list(_listeners):
        try:
            fn(job, prev, status)
        except Exception:
            pass


def new(jid: str, kind: str = "", title: str | None = None, pid: str | None = None, cancellable: bool = False, status: str = "running", **extra) -> Task:
    job = Task(id=jid, status="new", progress=0.0, result=None, error=None, cancel=False, kind=kind,
               title=title or TITLES.get(kind) or "Обробка", pid=pid, created=time.time(), finished=None,
               cancellable=cancellable)
    for k, v in extra.items():
        dict.__setitem__(job, k, v)
    job["status"] = status
    return job


def recover() -> list[dict]:
    load_events()
    lost = _recover()
    for j in lost:
        event("Перервано: застосунок закрився під час роботи", "warning", j)
    return lost


def _recover() -> list[dict]:
    with _lock:
        d = _read()
        lost = []
        for j in d.get("active", {}).values():
            j = dict(j, status="interrupted", finished=j.get("finished") or time.time(),
                     error="Застосунок закрився, поки задача виконувалася.")
            lost.append(j)
        if lost:
            ids = {j["id"] for j in lost}
            d["history"] = (lost + [h for h in d.get("history", []) if h.get("id") not in ids])[:HISTORY_LIMIT]
        d["active"] = {}
        _write(d)
        return lost


def history() -> list[dict]:
    with _lock:
        return list(_read().get("history", []))


def clear_history() -> None:
    with _lock:
        d = _read()
        d["history"] = []
        _write(d)


def on_change(fn) -> None:
    _listeners.append(fn)
