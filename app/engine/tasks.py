from __future__ import annotations

import json
import os
import threading
import time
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
    return out


class Task(dict):
    def __setitem__(self, key, value):
        prev = self.get(key)
        super().__setitem__(key, value)
        if key == "status" and value != prev:
            _transition(self, prev, value)


def _result_project(res) -> tuple[str | None, str | None]:
    if not isinstance(res, dict):
        return None, None
    if isinstance(res.get("projects"), list) and res["projects"]:
        first = res["projects"][0]
        if isinstance(first, dict):
            return first.get("pid") or first.get("id"), first.get("name") or first.get("title")
    pid = res.get("pid") or res.get("project_id")
    return (pid if isinstance(pid, str) else None), res.get("name") if isinstance(res.get("name"), str) else None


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
