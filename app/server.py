from __future__ import annotations

import os
import queue
import random
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file, send_from_directory

from .engine import storage as STO
from .engine import winfs as WFS

STO.apply()

WFS.install()
from .engine import care as CARE
from .engine import updater as UPD
from .engine import video as VID
from .engine import extras as X
from .engine import project as P

UI_DIR = Path(__file__).resolve().parent / "ui"
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 ** 3
app.config["MAX_FORM_MEMORY_SIZE"] = 512 * 1024 ** 2


class _BigFormRequest(app.request_class):
    max_form_memory_size = 512 * 1024 ** 2


app.request_class = _BigFormRequest

JOBS: dict[str, P.Job] = {}
QUEUE: "queue.Queue[P.Job]" = queue.Queue()


def _worker():
    while True:
        job = QUEUE.get()
        if job.cancel:
            job.status = "cancelled"
            _sync_analysis(job)
            _learn_done(job)
            continue
        _sync_analysis(job, "running")
        tmp = None
        try:
            if job.transform:
                job.status = "running"
                job.started = time.time()
                job.stage = "Зміна темпу і тональності"
                job.say("Перераховую доріжки під новий темп і тональність…")
                tmp = X.prepare_transform(job, job.say)
            P.analyze(job)
        except P.Cancelled:
            job.status = "cancelled"
            job.say("Скасовано.")
        except Exception as e:
            job.status = "error"
            job.error = _friendly(e)
            job.say("ПОМИЛКА: " + job.error)
            job.say(traceback.format_exc()[-1500:])
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            _sync_analysis(job)
            _learn_done(job)


def _learn_done(job):
    genre = getattr(job, "learn", None)
    if not genre:
        return
    from .engine.arranger import learn as LN

    try:
        if job.status == "done" and job.project_id:
            from .engine.arranger import commons as CO, passport as PS

            LN.add(genre, job.project_id, None, PS.tags(job.inputs[0]) if job.inputs else None)
            job.learn_song = job.project_id

            CO.sync_soon()
            if not getattr(job, "learn_keep", True):
                shutil.rmtree(P.workspace() / Path(job.project_id).name, ignore_errors=True)
                for f in job.inputs:
                    if Path(str(f)).parent.parent == P.workspace() / "_uploads":
                        shutil.rmtree(Path(str(f)).parent, ignore_errors=True)
    except Exception as e:
        job.say(f"Не вдалося додати пісню до вивчених: {_friendly(e)}")
    finally:
        from .engine.arranger import watch as WT

        for f in job.inputs:
            LN.unpend(str(f))
            if job.status in ("done", "error") and WT.owns(Path(str(f))):
                WT.done(Path(str(f)))
        job.learned = True


def _sync_analysis(job, status=None):
    t = ANALYSIS_TASKS.get(job.id)
    if t is None:
        return
    dict.__setitem__(t, "progress", float(job.progress or 0))
    dict.__setitem__(t, "stage", job.stage)
    dict.__setitem__(t, "error", job.error)
    dict.__setitem__(t, "pid", job.project_id if getattr(job, "learn_keep", True) else None)
    st = status or job.status
    if st == "done" and job.project_id:
        dict.__setitem__(t, "detail", job.title)
    t["status"] = st


def _friendly(e: Exception) -> str:
    s = str(e)
    if not isinstance(e, (ValueError, FileNotFoundError, PermissionError)) and "Скасовано" not in s:
        try:
            from .engine import reports as RP

            from flask import has_request_context

            RP.record_exception(e, request.path if has_request_context() else "background")
        except Exception:
            pass
    if "urlopen" in s or "HTTP Error" in s or "getaddrinfo" in s or "ConnectionError" in s:
        return ("Не вдалося завантажити модуль розділення. Перший запуск потребує інтернету "
                "(модуль завантажується один раз). Перевірте з'єднання і спробуйте ще раз.")
    if "CUDA out of memory" in s or "out of memory" in s.lower():
        return "Не вистачило пам'яті відеокарти. Закрийте інші програми або оберіть якість «4 · швидко»."
    if isinstance(e, ModuleNotFoundError):
        return f"Не встановлено модуль {e.name}. Запустіть інсталятор ще раз."
    busy = WFS.busy_message(e)
    if busy:
        return busy
    return s or e.__class__.__name__


threading.Thread(target=_worker, daemon=True).start()


def _registry_start():
    from .engine.arranger import registry as RG

    RG.start()


_registry_start()
TOUCH = {"at": time.time()}


def _watch_step() -> bool:
    from .engine.arranger import listens as LS, watch as WT

    LS.refresh()
    f = WT.following()
    if f is None or time.time() - TOUCH["at"] < 180:
        return False
    if any(j.status in ("queued", "running") for j in list(JOBS.values())) or any(j.get("status") in TM.ACTIVE for j in list(PROC_JOBS.values())):
        return False
    with app.app_context():
        _start([f], {"mode": "mix", "model": "6", "title": f.stem, "keep": "0"}, learn="auto")
    return True


def _watch_loop():
    while True:
        time.sleep(60)
        try:
            _watch_step()
        except Exception as e:
            print("watch", e)


if not os.environ.get("INKBEAT_NO_FETCH"):
    threading.Thread(target=_watch_loop, daemon=True).start()


@app.errorhandler(Exception)
def _unhandled(e):
    from werkzeug.exceptions import HTTPException

    if isinstance(e, HTTPException):
        return e
    try:
        from .engine import reports as RP

        RP.record_exception(e, request.method + " " + request.path)
    except Exception:
        pass
    busy = WFS.busy_message(e)
    if busy:
        return jsonify({"error": busy}), 409
    return jsonify({"error": str(e) or e.__class__.__name__}), 500


@app.get("/api/reports")
def reports_list():
    from .engine import reports as RP

    return jsonify({"items": RP.items()[:50], "report_url": RP.can_send()})


@app.post("/api/reports/log")
def reports_log():
    from .engine import reports as RP

    d = request.get_json(silent=True) or {}
    return jsonify(RP.record("ui", str(d.get("message", ""))[:600], str(d.get("stack", ""))[:6000], d.get("context") or {}))


@app.post("/api/reports/send")
def reports_send():
    from .engine import reports as RP

    d = request.get_json(silent=True) or {}
    return jsonify(RP.send(d.get("ids") or [], str(d.get("note") or "")))


@app.post("/api/reports/preview")
def reports_preview():
    from .engine import reports as RP

    d = request.get_json(silent=True) or {}
    return jsonify(RP.compose(d.get("ids") or [], str(d.get("note") or "")))


@app.post("/api/reports/clear")
def reports_clear():
    from .engine import reports as RP

    return jsonify(RP.clear())


@app.get("/api/settings")
def settings_get():
    from .engine import reports as RP

    return jsonify(RP.settings())


@app.post("/api/settings")
def settings_set():
    from .engine import reports as RP

    return jsonify(RP.save_settings(request.get_json(silent=True) or {}))


_GUARD = {"key": __import__("secrets").token_urlsafe(24)}
_LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _host_ok(h: str) -> bool:
    h = (h or "").strip().lower()
    if h.startswith("["):
        name = h[: h.find("]") + 1] if "]" in h else h
    else:
        name = h.rsplit(":", 1)[0] if h.count(":") == 1 else h
    return name in _LOOPBACK


def _origin_ok(o: str) -> bool:
    if not o or o == "null":
        return False
    from urllib.parse import urlsplit

    try:
        u = urlsplit(o)
        port = u.port or 80
    except ValueError:
        return False
    hp = request.host.rsplit(":", 1)
    own = int(hp[1]) if len(hp) == 2 and hp[1].isdigit() else 80
    return u.scheme == "http" and (u.hostname or "") in _LOOPBACK and port == own


@app.before_request
def _guard():
    if not _host_ok(request.host):
        return jsonify({"error": "Доступ дозволено лише з цього комп'ютера."}), 403
    site = request.headers.get("Sec-Fetch-Site")
    origin = request.headers.get("Origin")
    browser = site is not None or origin is not None
    if not browser:
        return None
    if site is not None and site not in ("same-origin", "none"):
        if request.path.startswith("/api/") or request.method not in _SAFE_METHODS:
            return jsonify({"error": "Запит з іншого сайту заблоковано."}), 403
    if origin is not None and not _origin_ok(origin) and (request.method not in _SAFE_METHODS or request.path.startswith("/api/")):
        return jsonify({"error": "Запит з іншого сайту заблоковано."}), 403
    if request.method not in _SAFE_METHODS and request.path != "/api/ping":
        TOUCH["at"] = time.time()
    if request.method not in _SAFE_METHODS and request.path != "/api/ping" and request.cookies.get("inkbeat_k") != _GUARD["key"]:
        return jsonify({"error": "Сеанс застарів — перезавантажте вікно програми (F5)."}), 403
    return None


@app.after_request
def _guard_cookie(resp):
    if request.cookies.get("inkbeat_k") != _GUARD["key"] and _host_ok(request.host):
        resp.set_cookie("inkbeat_k", _GUARD["key"], httponly=True, samesite="Strict", path="/")
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return resp


@app.get("/")
def index():
    return send_from_directory(UI_DIR, "index.html")


@app.get("/ui/<path:name>")
def ui_file(name):
    return send_from_directory(UI_DIR, name)


def _dir_size(p: Path) -> int:
    n = 0
    try:
        for f in p.rglob("*"):
            try:
                if f.is_file():
                    n += f.stat().st_size
            except OSError:
                pass
    except OSError:
        pass
    return n


def _storage_dirs() -> dict:
    ws = P.workspace()
    home = STO.models_base()
    lib = STO.library_base()
    return {"uploads": ws / "_uploads", "soundbank": lib / "soundbank", "packs": lib / "packs",
            "library": lib, "models": home, "workspace": ws, "config": Path.home() / ".inkbeat"}


@app.get("/api/storage")
def storage_info():
    d = _storage_dirs()
    ws = d["workspace"]
    projects = [x for x in ws.iterdir() if x.is_dir() and not x.name.startswith("_")] if ws.exists() else []
    lib = _dir_size(d["library"])
    sb, pk = _dir_size(d["soundbank"]), _dir_size(d["packs"])
    return jsonify({"workspace": str(ws), "projects": {"count": len(projects), "bytes": sum(_dir_size(x) for x in projects)},
                    "uploads": _dir_size(d["uploads"]), "soundbank": sb, "packs": pk, "library": max(0, lib - sb - pk),
                    "models": _dir_size(d["models"]), "busy": any(j.status in ("queued", "running") for j in JOBS.values())})


@app.post("/api/storage/clean")
def storage_clean():
    what = (request.get_json(silent=True) or {}).get("what")
    d = _storage_dirs()
    if what != "uploads":
        raise ValueError("Невідома дія")
    if any(j.status in ("queued", "running") for j in JOBS.values()):
        raise ValueError("Зараз триває обробка. Дочекайтеся її завершення і спробуйте ще раз.")
    freed = 0
    up = d["uploads"]
    if up.exists():
        cut = time.time() - 600
        for x in up.iterdir():
            try:
                if x.stat().st_mtime < cut:
                    n = _dir_size(x) if x.is_dir() else x.stat().st_size
                    if x.is_dir():
                        shutil.rmtree(x, ignore_errors=True)
                    else:
                        x.unlink()
                    freed += n
            except OSError:
                pass
    return jsonify({"ok": True, "freed": freed})


@app.post("/api/storage/open")
def storage_open():
    what = (request.get_json(silent=True) or {}).get("what", "workspace")
    d = _storage_dirs()
    if what not in d:
        raise ValueError("Невідома папка")
    d[what].mkdir(parents=True, exist_ok=True)
    _open_folder(d[what])
    return jsonify({"ok": True, "path": str(d[what])})


def _soundhub_index() -> list:
    from .engine import content as CT
    from .engine import extra_models as XM
    from .engine import genrebank as GB
    from .engine import soundbank as SB

    out = []
    sbr = SB.root()
    ess = SB._read_index("essentials")
    out.append({"id": "sb:essentials", "group": "sounds", "name": "Базові звуки InkBeat", "about": "Ударні, басові й мелодичні семпли та лупи, створені самою програмою.",
                "installed": bool(ess), "count": len(ess), "bytes": _dir_size(sbr / "essentials") if ess else 0, "license": "InkBeat"})
    sp = SB.sonicpi_status()
    out.append({"id": "sb:sonicpi", "group": "sounds", "name": "Семпли Sonic Pi", "about": "Бочки, малі, хети, лупи, атмосфери й ефекти з відкритої бібліотеки Sonic Pi.",
                "installed": sp["installed"], "count": sp["count"], "bytes": _dir_size(sbr / "sonicpi") if sp["installed"] else 0, "license": "CC0 / MIT"})
    for g in GB.status():
        out.append({"id": f"gb:{g['id']}", "group": "genres", "name": g["name"], "about": f"Жанровий набір: {g['bpm']} BPM, {g['key']}.", "installed": g["built"],
                    "count": g["count"], "bytes": _dir_size(sbr / GB.pack_id(g["id"])) if g["built"] else 0, "license": "InkBeat"})
    us = SB._read_index("user")
    out.append({"id": "sb:user", "group": "mine", "name": "Мої імпортовані семпли", "about": "Звуки, які ви імпортували з папок.",
                "installed": bool(us), "count": len(us), "bytes": _dir_size(sbr / "user") if us else 0, "license": ""})
    lib = X.library()
    out.append({"id": "lib:samples", "group": "mine", "name": "Мої семпли й пресети", "about": "Семпли, збережені з проєктів, і ваші пресети синтезаторів та ефектів.",
                "installed": bool(lib["samples"]), "count": len(lib["samples"]), "bytes": _dir_size(STO.library_base() / "samples"), "license": ""})
    for pk in CT.packs_status():
        on = [i for i in pk["instruments"] if i["installed"]]
        out.append({"id": f"pack:{pk['id']}", "group": "packs", "name": pk["name"], "about": pk.get("desc", ""), "installed": pk["installed"], "partial": pk["partial"],
                    "count": len(on), "total": len(pk["instruments"]), "bytes": _dir_size(CT.pack_dir(pk["id"])) if pk["partial"] else 0,
                    "approx": pk.get("size", 0), "license": pk.get("license", ""), "author": pk.get("author", "")})
    st = XM.status()
    for k in st["order"]:
        m = st["models"][k]
        size = 0
        if m["ready"] and XM.CATALOG[k]["file"]:
            mp = XM.path(k)
            try:
                size = _dir_size(mp) if mp and mp.is_dir() else (mp.stat().st_size if mp else 0)
            except OSError:
                size = 0
        out.append({"id": f"mod:{k}", "group": "modules", "name": m["title"], "about": m["about"], "installed": m["ready"], "approx": m["size"],
                    "bytes": size, "gpu": m["gpu"], "license": ""})
    return out


@app.get("/api/soundhub")
def soundhub():
    groups = [["sounds", "Вбудовані звуки"], ["genres", "Жанрові набори"], ["packs", "Пакети інструментів"], ["mine", "Мої звуки"], ["modules", "Модулі"]]
    return jsonify({"items": _soundhub_index(), "groups": groups, "storage": STO.status(), "drives": STO.drives(),
                    "busy": any(j.status in ("queued", "running") for j in JOBS.values())})


@app.post("/api/soundhub/check")
def soundhub_check():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(STO.check(str(data.get("kind")), str(data.get("dest") or "")))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.post("/api/soundhub/move")
def soundhub_move():
    data = request.get_json(silent=True) or {}
    kind, dest = str(data.get("kind")), str(data.get("dest") or "")
    if any(j.status in ("queued", "running") for j in JOBS.values()):
        return jsonify({"error": "Зараз триває обробка. Дочекайтеся її завершення і спробуйте ще раз."}), 400
    if kind == "models":
        from .engine import extra_models as XM
        from .engine import modules as MDL

        if XM.AUTO.get("running") or any(v.get("running") for v in XM.STATE.values()) or MDL.STATE.get("running"):
            return jsonify({"error": "Зараз встановлюються модулі. Дочекайтеся кінця встановлення й спробуйте ще раз."}), 400
    try:
        if not data.get("reset"):
            STO.check(kind, dest)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    def run(progress):
        if data.get("reset"):
            return STO.reset(kind, progress)
        return STO.move(kind, dest, progress)

    return _bg(run)


@app.post("/api/storage/keep")
def storage_keep():
    kind = str((request.get_json(silent=True) or {}).get("kind"))
    if kind not in STO.KINDS:
        return jsonify({"error": "Невідомий тип сховища."}), 400
    STO.keep(kind)
    return jsonify({"ok": True})


@app.get("/api/modules/separation")
def modules_separation():
    from .engine import modules as MD

    return jsonify(MD.status())


@app.post("/api/modules/separation/install")
def modules_separation_install():
    from .engine import modules as MD

    data = request.get_json(silent=True) or {}
    return jsonify(MD.start(data.get("gpu")))


@app.get("/api/modules/extra")
def modules_extra():
    from .engine import extra_models as XM

    return jsonify(XM.status())


@app.post("/api/modules/extra/<key>/<act>")
def modules_extra_act(key, act):
    from .engine import extra_models as XM

    try:
        if key == "auto":
            return jsonify(XM.set_auto(act == "on"))
        if act == "install":
            return jsonify(XM.start(key))
        if act == "remove":
            return jsonify(XM.remove(key))
        raise ValueError("Невідома дія")
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400


@app.get("/api/system")
def system():
    info = {"version": P.VERSION, "workspace": str(P.workspace()), "device": "cpu", "separator": False,
            "python": sys.version.split()[0]}
    try:
        from .engine import modules as MOD

        if MOD.engine_check(wait=False):
            ei = MOD.engine_info()
            info["device"] = "cuda" if ei.get("cuda") else ("mps" if ei.get("mps") else "cpu")
            if ei.get("cuda"):
                info["gpu"] = ei.get("name", "")
        info["separator"] = MOD.status()["ready"]
    except Exception:
        pass
    return jsonify(info)


def _start(inputs, form, batch=None, learn=None):
    job = P.Job(id=uuid.uuid4().hex[:10], inputs=[str(i) for i in inputs], mode=form.get("mode", "auto"),
                model=form.get("model", "best"), title=(form.get("title") or "").strip() or None, batch=batch)
    job.learn = learn
    job.learn_keep = str(form.get("keep", "1")) != "0"
    JOBS[job.id] = job
    ANALYSIS_TASKS[job.id] = TM.new(job.id, kind="analysis", title=job.title or None, status="queued", cancellable=True)
    job.say("У черзі…")
    QUEUE.put(job)
    return jsonify({"job_id": job.id})


@app.post("/api/upload")
def upload():
    files = request.files.getlist("files")
    if not files:
        abort(400, "no files")
    up = P.workspace() / "_uploads" / uuid.uuid4().hex[:10]
    up.mkdir(parents=True, exist_ok=True)
    saved = []
    for f in files:
        name = Path(f.filename or "audio.wav").name
        dest = up / name
        n = 2
        while dest.exists():
            dest = up / f"{Path(name).stem} ({n}){Path(name).suffix}"
            n += 1
        f.save(dest)
        saved.append(dest)
    form = dict(request.form)
    if form.get("batch") == "1" and len(saved) > 1:
        bid = uuid.uuid4().hex[:8]
        ids = []
        for f in saved:
            r = _start([f], {"mode": "mix", "model": form.get("model", "best"), "title": f.stem}, batch=bid)
            ids.append(r.get_json()["job_id"])
        return jsonify({"batch": bid, "jobs": ids})
    if not form.get("title"):
        rel = files[0].filename or ""
        if "/" in rel and form.get("mode") != "mix":
            form["title"] = rel.split("/")[0]
        elif len(saved) > 1:
            form["title"] = _common_title([x.stem for x in saved])
    inputs = [up] if len(saved) > 1 else saved
    return _start(inputs, form)


def _common_title(stems: list[str]) -> str:
    import os
    import re

    pre = os.path.commonprefix(stems)
    pre = re.sub(r"[\s(\[_\-–—.]+$", "", pre).strip()
    if len(pre) >= 3:
        return pre
    return re.sub(r"[\s(\[_\-–—]*(vocals?|drums?|bass|other|guitar|piano|keys?|stem.*)[)\]]*$", "", stems[0], flags=re.I).strip() or "Пісня"


@app.post("/api/analyze_path")
def analyze_path():
    data = request.get_json(force=True)
    paths = [Path(p.strip().strip('"')) for p in data.get("paths", []) if p.strip()]
    missing = [str(p) for p in paths if not p.exists()]
    if not paths or missing:
        return jsonify({"error": "Шлях не знайдено: " + ", ".join(missing or ["(порожньо)"])}), 400
    if data.get("batch") and len(paths) > 1:
        bid = uuid.uuid4().hex[:8]
        ids = [_start([x], {"mode": "mix", "model": data.get("model", "best"), "title": x.stem}, batch=bid).get_json()["job_id"]
               for x in paths]
        return jsonify({"batch": bid, "jobs": ids})
    return _start(paths, data)


@app.get("/api/job/<jid>")
def job_status(jid):
    j = JOBS.get(jid)
    if not j:
        abort(404)
    return jsonify(j.public())


@app.get("/api/jobs")
def jobs_list():
    b = request.args.get("batch")
    return jsonify([j.public() for j in JOBS.values() if not b or j.batch == b])


_PING = {"t": 0.0}


@app.post("/api/ping")
def ping():
    _PING["t"] = time.time()
    return jsonify({"ok": True})


@app.get("/api/busy")
def busy_get():
    return jsonify({"busy": busy()})


def busy() -> bool:
    return any(j.status in ("queued", "running") for j in JOBS.values()) or \
        any(j.get("status") == "running" for j in PROC_JOBS.values())


@app.post("/api/job/<jid>/cancel")
def job_cancel(jid):
    j = JOBS.get(jid)
    if j:
        j.cancel = True
    return jsonify({"ok": True})


def _pdir(pid):
    d = P.workspace() / Path(pid).name
    if not (d / "project.json").exists():
        abort(404)
    return d


@app.get("/api/projects")
def projects():
    return jsonify(P.list_projects())


@app.get("/api/project/<pid>")
def project_get(pid):
    try:
        CARE.recover_mix(P.workspace() / Path(pid).name)
    except Exception:
        pass
    _pdir(pid)
    return jsonify(P.build(pid))


@app.post("/api/project/<pid>/build")
def project_build(pid):
    _pdir(pid)
    patch = request.get_json(force=True) or {}
    return jsonify(P.build(pid, patch))


@app.post("/api/project/<pid>/rename")
def project_rename(pid):
    _pdir(pid)
    p = P.load_project(pid)
    title = P.slugify((request.get_json(force=True) or {}).get("title", "")) or p["title"]
    p["title"] = title
    P.save_project(p)
    return jsonify(P.build(pid))


@app.post("/api/project/<pid>/reset")
def project_reset(pid):
    _pdir(pid)
    p = P.load_project(pid)
    import json

    p["settings"] = json.loads(json.dumps(P.DEFAULT_SETTINGS))
    P.save_project(p)
    return jsonify(P.build(pid))


@app.post("/api/project/<pid>/export")
def project_export(pid):
    _pdir(pid)
    try:
        return jsonify(P.export(pid, request.get_json(silent=True) or {}))
    except Exception as e:
        return jsonify({"error": _friendly(e), "trace": traceback.format_exc()[-1200:]}), 500


@app.post("/api/project/<pid>/open")
def project_open(pid):
    d = _pdir(pid)
    target = d / "export"
    sub = [x for x in target.iterdir()] if target.exists() else []
    target = sub[0] if len(sub) == 1 else (target if target.exists() else d)
    _open_folder(target)
    return jsonify({"ok": True, "path": str(target)})


@app.post("/api/project/<pid>/reveal")
def project_reveal(pid):
    d = _pdir(pid)
    _open_folder(d)
    return jsonify({"ok": True})


def _open_folder(path: Path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


@app.delete("/api/project/<pid>")
def project_delete(pid):
    d = _pdir(pid)
    shutil.rmtree(d, ignore_errors=True)
    return jsonify({"ok": True})


@app.get("/api/project/<pid>/audio/<tid>")
def project_audio(pid, tid):
    d = _pdir(pid)
    f = d / "preview" / f"{Path(tid).name}.wav"
    if not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=3600, conditional=True)


from .engine import processing as PR

from .engine import tasks as TM

PROC_JOBS: dict[str, dict] = {}
ANALYSIS_TASKS: dict[str, dict] = {}
HIDDEN_TASKS: set[str] = set()


def _new_job(jid: str, cancellable: bool = False, title: str | None = None):
    from flask import has_request_context

    kind, pid = "", None
    if has_request_context():
        kind = request.endpoint or ""
        pid = (request.view_args or {}).get("pid")
    job = TM.new(jid, kind=kind, title=title, pid=pid, cancellable=cancellable)
    PROC_JOBS[jid] = job
    return job


@app.post("/api/project/<pid>/process")
def project_process(pid):
    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            p = P.load_project(pid)
            job["result"] = PR.run_op(d, p, data["base"], data.get("source"), data["op"], data.get("params", {}),
                                      progress=_prog(job))
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            if job["cancel"]:
                job["status"] = "cancelled"
                job["error"] = "Скасовано."
                return
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]
        finally:
            DUELS.pop(jid, None)

    tick.stopped = lambda: bool(job["cancel"])
    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/project/<pid>/lyrics_sync")
def project_lyrics_sync(pid):
    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    from .engine import lyricsync

    if not lyricsync.available():
        return jsonify({"error": "Потрібен модуль «Синхронізація тексту». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі."}), 400
    lines = [str(x) for x in data.get("lines") or []]
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            p = P.load_project(pid)
            base, source = data["base"], data.get("source")
            V = PR.Versions(d)
            y, sr = P.load_audio(V.path(source) if source else d / "stems" / f"{Path(base).name}.wav")
            rows = lyricsync.sync(y, sr, lines, data.get("lang") or None, _prog(job))
            tm = P.timing(p)
            for r in rows:
                if r["t0"] is not None:
                    r["b0"], r["b1"] = P.sec_to_beat(r["t0"], tm), P.sec_to_beat(r["t1"], tm)
                    r["wb"] = [[round(P.sec_to_beat(a, tm), 4), round(P.sec_to_beat(b, tm), 4)] for a, b in r["ws"]]
            job["result"] = {"lines": rows}
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/project/<pid>/preview")
def project_preview(pid):
    import io

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    try:
        wav = PR.preview_wav(d, P.load_project(pid), data["base"], data.get("source"), data.get("op", "none"),
                             data.get("params", {}), float(data.get("start", 0)), float(data.get("dur", 10)))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 500
    return send_file(io.BytesIO(wav), mimetype="audio/wav", max_age=0)


@app.get("/api/project/<pid>/soundfont")
def soundfont_list(pid):
    from .engine import soundfont as SFT

    return jsonify(SFT.list_libs(_pdir(pid)))


@app.post("/api/project/<pid>/soundfont")
def soundfont_add(pid):
    from .engine import soundfont as SFT

    d = _pdir(pid)
    tmp = None
    try:
        if request.files.get("file"):
            f = request.files["file"]
            tmpd = d / "cache" / "sf_upload"
            tmpd.mkdir(parents=True, exist_ok=True)
            suf = Path(f.filename or "x.sf2").suffix.lower()
            tmp = tmpd / (uuid.uuid4().hex[:8] + suf)
            f.save(tmp)
            meta = SFT.import_file(d, tmp, Path(f.filename or "SoundFont").stem)
        else:
            data = request.get_json(force=True) or {}
            if request.remote_addr not in ("127.0.0.1", "::1"):
                abort(403)
            meta = SFT.import_file(d, Path(data["path"]))
        return jsonify(meta)
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


@app.post("/api/project/<pid>/soundfont/<lid>/preset")
def soundfont_preset(pid, lid):
    from .engine import soundfont as SFT

    data = request.get_json(force=True) or {}
    try:
        return jsonify(SFT.load_preset(_pdir(pid), Path(lid).name, int(data.get("index", 0))))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400


def _slice_src_path(d: Path, data: dict) -> Path:
    spec = str(data.get("spec") or "")
    if spec.startswith("sb:"):
        from .engine import soundbank as SBK

        f = SBK.path(spec)
    elif spec.startswith("lib:"):
        f = X.sample_path(spec)
    elif spec.startswith("pack:"):
        from .engine import content as CT

        f = CT.file_path(spec)
    else:
        src = data.get("source")
        f = PR.Versions(d).path(src) if src else d / "stems" / f"{Path(str(data.get('base') or '')).name}.wav"
    if not f or not Path(f).exists():
        raise FileNotFoundError("Звук для нарізки не знайдено.")
    return Path(f)


@app.post("/api/project/<pid>/slice/detect")
def project_slice_detect(pid):
    from .engine import creative as CR
    from .engine.project import load_audio

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    try:
        y, sr = load_audio(_slice_src_path(d, data))
        a = max(0.0, float(data.get("from") or 0))
        b = float(data.get("to") or y.shape[1] / sr)
        y = y[:, int(a * sr): int(b * sr)]
        return jsonify(CR.detect_onsets(y, sr))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400


@app.post("/api/project/<pid>/slice")
def project_slice(pid):
    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            from .engine import creative as CR
            from .engine.project import load_audio
            from .engine.soundfont import lib_dir

            path = _slice_src_path(d, data)
            y, sr = load_audio(path)
            a = max(0.0, float(data.get("from") or 0))
            b = float(data.get("to") or y.shape[1] / sr)
            y = y[:, int(a * sr): int(b * sr)]
            sid = "slice" + uuid.uuid4().hex[:6]
            out = lib_dir(d) / sid
            sl = CR.slice_audio(y, sr, out, f"_instruments/{sid}", float(data.get("sensitivity", 0.5)), int(data.get("max", 32)),
                                _prog(job), cuts=data.get("cuts"))
            for s_ in sl:
                s_["start"] += a
            job["result"] = {"slices": sl}
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/project/<pid>/practice")
def project_practice(pid):
    import numpy as np
    import soundfile as sf

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    try:
        from .engine.creative import _stretch_hq
        from .engine.project import load_audio

        p = P.load_project(pid)
        srcs = data.get("sources") or {}
        excl = set(data.get("exclude") or [])
        a, b = max(0.0, float(data.get("from", 0))), float(data.get("to", 30))
        mix, sr = None, None
        for t in p["tracks"]:
            if t["id"] in excl or (t.get("settings") or {}).get("removed"):
                continue
            src = srcs.get(t["id"])
            path = PR.Versions(d).path(src) if src else d / "stems" / f"{t['id']}.wav"
            if not path.exists():
                continue
            y, sr = load_audio(path)
            y = y[:, int(a * sr): int(b * sr)]
            if mix is None:
                mix = y.copy()
            else:
                n = min(mix.shape[1], y.shape[1])
                mix = mix[:, :n] + y[:, :n]
        if mix is None:
            return jsonify({"error": "Немає звуку для цього фрагмента."}), 400
        speed = max(0.3, min(1.5, float(data.get("speed", 1.0))))
        if abs(speed - 1.0) > 1e-3:
            mix = _stretch_hq(mix, sr, 1.0 / speed)
        pk = float(np.abs(mix).max()) or 1.0
        if pk > 0.98:
            mix = mix * (0.98 / pk)
        out = d / "cache" / "practice.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), mix.T, sr, subtype="PCM_16")
        return jsonify({"url": f"/api/project/{pid}/practice.wav?t={uuid.uuid4().hex[:6]}", "duration": mix.shape[1] / sr})
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 500


@app.post("/api/project/<pid>/save_text")
def project_save_text(pid):
    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    name = Path(str(data.get("name") or "file.txt")).name
    if not name or Path(name).suffix.lower() not in (".musicxml", ".xml", ".txt", ".svg", ".html", ".srt", ".lrc", ".vtt"):
        return jsonify({"error": "Недозволений тип файлу."}), 400
    sub = Path(str(data.get("folder") or "")).name
    out = d / "export" / "Ноти" if not sub else d / "export" / sub
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(str(data.get("text") or ""), encoding="utf-8")
    return jsonify({"path": str(out / name)})


@app.post("/api/project/<pid>/save_bytes")
def project_save_bytes(pid):
    import base64

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    name = Path(str(data.get("name") or "file.bin")).name
    if not name or Path(name).suffix.lower() not in (".gp", ".txt", ".mid", ".musicxml"):
        return jsonify({"error": "Недозволений тип файлу."}), 400
    try:
        raw = base64.b64decode(str(data.get("b64") or ""), validate=True)
    except Exception:
        return jsonify({"error": "Пошкоджені дані файлу."}), 400
    if len(raw) > 50_000_000:
        return jsonify({"error": "Файл завеликий."}), 400
    out = d / "export" / "Ноти"
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_bytes(raw)
    return jsonify({"path": str(out / name)})


@app.post("/api/project/<pid>/open_path")
def project_open_path(pid):
    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    p = Path(str(data.get("path") or ""))
    try:
        p = p.resolve()
        if d.resolve() not in p.parents:
            abort(403)
    except Exception:
        abort(400)
    _open_folder(p if p.is_dir() else p.parent)
    return jsonify({"ok": True})


@app.get("/api/project/<pid>/practice.wav")
def project_practice_wav(pid):
    f = _pdir(pid) / "cache" / "practice.wav"
    if not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=0)


@app.post("/api/project/<pid>/to_notes")
def project_to_notes(pid):
    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            from .engine import creative as CR
            from .engine.project import load_audio

            path = _slice_src_path(d, data)
            y, sr = load_audio(path)
            a, b = data.get("from"), data.get("to")
            off = 0.0
            if a is not None and b is not None and float(b) > float(a):
                off = max(0.0, float(a))
                y = y[:, int(off * sr): int(float(b) * sr)]
            prog = _prog(job)
            if data.get("kind") == "drums":
                notes = CR.beatbox_notes(y, sr, float(data.get("sensitivity", 0.5)), prog)
            else:
                notes = CR.hum_notes(y, sr, prog)
            for n in notes:
                n[0] += off
            job["result"] = {"notes": notes, "bpm": CR.estimate_bpm(y, sr) if data.get("kind") == "drums" and len(notes) > 4 else None}
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


PHONE: dict = {"srv": None, "token": None, "port": None, "ip": None}
PHONE_PAGE = (Path(__file__).parent / "ui" / "phone.html")


def _phone_dir() -> Path:
    d = P.workspace() / "_phone_inbox"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _lan_ip() -> str:
    import socket

    s2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s2.connect(("10.255.255.255", 1))
        return s2.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s2.close()


FW_RULE = "InkBeat-Phone"


def _firewall() -> str:
    if sys.platform != "win32":
        return "n/a"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FW_RULE}"],
                           capture_output=True, timeout=15, creationflags=flags)
        if r.returncode == 0:
            return "ok"
    except Exception:
        return "unknown"
    args = (f'advfirewall firewall add rule name={FW_RULE} dir=in action=allow protocol=TCP '
            f'localport=47900-47919 remoteip=localsubnet profile=any enable=yes')
    ps = f"Start-Process -FilePath netsh -ArgumentList '{args}' -Verb RunAs -WindowStyle Hidden -Wait"
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, timeout=180, creationflags=flags)
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FW_RULE}"],
                           capture_output=True, timeout=15, creationflags=flags)
        return "added" if r.returncode == 0 else "declined"
    except Exception:
        return "declined"


def _phone_app():
    import json as _json
    import secrets

    from flask import Flask, Response

    papp = Flask("inkbeat_phone")
    papp.config["MAX_CONTENT_LENGTH"] = 80 * 1024 * 1024

    def ok():
        return request.args.get("k") and secrets.compare_digest(str(request.args.get("k")), str(PHONE["token"]))

    @papp.get("/")
    def ph_index():
        if not ok():
            return Response("InkBeat: open the address with the code shown in the app.", status=403, mimetype="text/plain; charset=utf-8")
        return Response(PHONE_PAGE.read_text(encoding="utf-8"), mimetype="text/html; charset=utf-8")

    @papp.post("/up")
    def ph_up():
        if not ok():
            abort(403)
        iid = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
        meta = {"id": iid, "name": (request.form.get("name") or "").strip()[:60], "text": (request.form.get("text") or "")[:4000], "kind": request.form.get("kind", "idea"), "time": time.time(), "file": None}
        f = request.files.get("file")
        if f and f.filename:
            ext = Path(f.filename).suffix.lower()
            if ext not in (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".webm", ".3gp", ".amr", ".flac", ".caf", ".mp4"):
                ext = ".m4a"
            dest = _phone_dir() / (iid + ext)
            f.save(dest)
            meta["file"] = dest.name
        (_phone_dir() / (iid + ".json")).write_text(_json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return jsonify({"ok": True})

    return papp


@app.get("/api/content/builtin")
def content_builtin():
    from .engine import content as CT

    return jsonify({"items": CT.builtin_list()})


@app.post("/api/project/<pid>/content/builtin")
def content_builtin_zones(pid):
    from .engine import content as CT

    data = request.get_json(force=True) or {}
    try:
        return jsonify(CT.builtin_zones(_pdir(pid), int(data.get("index", 0))))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400


@app.get("/api/content/packs")
def content_packs():
    from .engine import content as CT

    return jsonify({"packs": CT.packs_status()})


@app.get("/api/content/pack/<pack>/<inst>")
def content_pack_zones(pack, inst):
    from .engine import content as CT

    try:
        return jsonify(CT.pack_zones(pack, inst))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 404


@app.post("/api/content/install")
def content_install():
    from .engine import content as CT

    data = request.get_json(force=True) or {}
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            job["result"] = CT.install(str(data.get("pack")), progress=lambda x: job.__setitem__("progress", float(x)),
                                       cancel=lambda: job.get("cancel"), only=data.get("only") or None)
            job["status"] = "done"
        except Exception as e:
            job["status"] = "error"
            job["error"] = "Скасовано." if job.get("cancel") else _friendly(e)

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/content/cancel/<jid>")
def content_cancel(jid):
    job = PROC_JOBS.get(jid)
    if job:
        job["cancel"] = True
    return jsonify({"ok": True})


@app.post("/api/content/uninstall")
def content_uninstall():
    from .engine import content as CT

    data = request.get_json(force=True) or {}
    try:
        return jsonify(CT.uninstall(str(data.get("pack")), data.get("inst") or None))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400


def _sbk_job(fn):
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            fn(job)
            job["status"] = "done"
        except Exception as e:
            job["status"] = "error"
            job["error"] = "Скасовано." if job.get("cancel") else _friendly(e)

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.get("/api/soundbank")
def soundbank_list():
    from .engine import soundbank as SBK

    return jsonify(SBK.listing())


@app.post("/api/soundbank/build")
def soundbank_build():
    from .engine import soundbank as SBK

    return _sbk_job(lambda job: job.__setitem__("result", len(SBK.build_essentials(lambda x: job.__setitem__("progress", float(x))))))


@app.post("/api/soundbank/sonicpi/install")
def soundbank_sonicpi_install():
    from .engine import soundbank as SBK

    return _sbk_job(lambda job: job.__setitem__("result", len(SBK.install_sonicpi(lambda x: job.__setitem__("progress", float(x)), lambda: job.get("cancel")))))


@app.post("/api/soundbank/genre/build")
def soundbank_genre_build():
    from .engine import genrebank as GB

    gid = (request.get_json(silent=True) or {}).get("id") or "all"
    ids = [g["id"] for g in GB.GENRES] if gid == "all" else [gid]

    def run(job):
        total = 0
        for i, x in enumerate(ids):
            if job.get("cancel"):
                raise RuntimeError("Скасовано.")
            total += len(GB.build(x, lambda f, i=i: job.__setitem__("progress", (i + float(f)) / len(ids))))
        job["result"] = total

    return _sbk_job(run)


@app.post("/api/soundbank/genre/remove")
def soundbank_genre_remove():
    from .engine import genrebank as GB

    gid = (request.get_json(silent=True) or {}).get("id") or ""
    if gid == "all":
        for g in GB.GENRES:
            GB.remove(g["id"])
        return jsonify({"ok": True})
    return jsonify(GB.remove(gid))


@app.post("/api/soundbank/sonicpi/remove")
def soundbank_sonicpi_remove():
    from .engine import soundbank as SBK

    return jsonify(SBK.remove_sonicpi())


@app.post("/api/soundbank/import")
def soundbank_import():
    from .engine import soundbank as SBK

    if request.files:
        up = P.workspace() / "_uploads" / ("smp" + uuid.uuid4().hex[:8])
        files = []
        for f in request.files.getlist("files"):
            rel = Path((f.filename or "sample.wav").replace("\\", "/"))
            parts = [x for x in rel.parts if x not in ("", ".", "..")]
            if not parts or Path(parts[-1]).suffix.lower() not in SBK.AUDIO_EXT:
                continue
            dest = up / Path(*parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            f.save(dest)
            files.append((str(dest), " ".join(parts[:-1])))
    else:
        data = request.get_json(silent=True) or {}
        files = SBK.collect([str(p) for p in (data.get("paths") or [])])
    if not files:
        return jsonify({"error": "У вибраному місці немає аудіофайлів (WAV, MP3, FLAC, OGG, AIFF, M4A)."}), 400
    return _sbk_job(lambda job: job.__setitem__("result", SBK.import_files(files, lambda x: job.__setitem__("progress", float(x)), lambda: job.get("cancel"))))


@app.post("/api/soundbank/user/remove")
def soundbank_user_remove():
    from .engine import soundbank as SBK

    d = request.get_json(silent=True) or {}
    return jsonify(SBK.user_remove(d.get("id") or None))


@app.get("/api/soundbank/file")
def soundbank_file():
    from .engine import soundbank as SBK

    f = SBK.path(request.args.get("f", ""))
    if not f:
        abort(404)
    mt = {".flac": "audio/flac", ".mid": "audio/midi", ".ogg": "audio/ogg", ".mp3": "audio/mpeg"}.get(f.suffix.lower(), "audio/wav")
    return send_file(f, mimetype=mt, max_age=3600)


@app.get("/api/soundbank/notes")
def soundbank_notes():
    from .engine import genrebank as GB

    r = GB.notes(request.args.get("f", ""))
    if not r:
        abort(404)
    return jsonify(r)


@app.get("/api/soundbank/fit")
def soundbank_fit():
    import io

    from .engine import soundbank as SBK

    try:
        data = SBK.fit(request.args.get("f", ""), float(request.args.get("factor", 1)), float(request.args.get("semis", 0)))
    except FileNotFoundError:
        abort(404)
    return send_file(io.BytesIO(data), mimetype="audio/wav")


@app.post("/api/lyrics/stress")
def lyrics_stress():
    from .engine import stress as ST

    data = request.get_json(force=True) or {}
    words = [w for w in (data.get("words") or []) if isinstance(w, str)]
    return jsonify({"available": ST.available(), "stress": ST.lookup(words)})


@app.post("/api/phone/start")
def phone_start():
    import secrets

    from werkzeug.serving import make_server

    if not PHONE["srv"]:
        last = None
        for port in range(47900, 47920):
            try:
                srv = make_server("0.0.0.0", port, _phone_app(), threaded=True)
                break
            except OSError as e:
                last = e
        else:
            return jsonify({"error": _friendly(last)}), 500
        PHONE.update(srv=srv, port=port, token=secrets.token_urlsafe(5), ip=_lan_ip())
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    if not PHONE.get("fw") or PHONE.get("fw") == "declined" and (request.get_json(silent=True) or {}).get("retry_fw"):
        PHONE["fw"] = _firewall()
    return jsonify({"url": f"http://{PHONE['ip']}:{PHONE['port']}/?k={PHONE['token']}", "ip": PHONE["ip"], "port": PHONE["port"],
                    "token": PHONE["token"], "firewall": PHONE.get("fw"), "lan": not PHONE["ip"].startswith("127.")})


@app.post("/api/phone/stop")
def phone_stop():
    if PHONE["srv"]:
        threading.Thread(target=PHONE["srv"].shutdown, daemon=True).start()
    PHONE.update(srv=None, token=None, port=None)
    return jsonify({"ok": True})


@app.get("/api/phone/inbox")
def phone_inbox():
    import json as _json

    out = []
    for f in sorted(_phone_dir().glob("*.json"), reverse=True):
        try:
            out.append(_json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            pass
    return jsonify({"items": out, "on": bool(PHONE["srv"])})


@app.get("/api/phone/file/<name>")
def phone_file(name):
    f = (_phone_dir() / Path(name).name)
    if not f.exists():
        abort(404)
    return send_file(f, max_age=0)


@app.post("/api/phone/delete/<iid>")
def phone_delete(iid):
    for f in _phone_dir().glob(Path(iid).name + "*"):
        f.unlink(missing_ok=True)
    return jsonify({"ok": True})


LIVE_STATE: dict = {"t": 0}


@app.post("/api/live/state")
def live_state_set():
    LIVE_STATE.clear()
    LIVE_STATE.update(request.get_json(force=True) or {})
    LIVE_STATE["t"] = time.time()
    return jsonify({"ok": True})


@app.get("/api/live/state")
def live_state_get():
    return jsonify(LIVE_STATE)


@app.post("/api/album/status")
def album_status():
    from .engine import album as AL

    return jsonify(AL.status((request.get_json(force=True) or {}).get("pids") or []))


@app.post("/api/album/build")
def album_build():
    from .engine import album as AL

    data = request.get_json(force=True) or {}
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            job["result"] = AL.build(data.get("pids") or [], data, progress=_prog(job))
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/album/open")
def album_open():
    d = P.workspace() / "_albums"
    p = Path(str((request.get_json(force=True) or {}).get("path") or ""))
    try:
        p = p.resolve()
        if d.resolve() not in p.parents and p != d.resolve():
            abort(403)
    except Exception:
        abort(400)
    _open_folder(p if p.is_dir() else p.parent)
    return jsonify({"ok": True})


DUELS: dict = {}


class JobCancelled(Exception):
    pass


def _prog(job):
    def f(x):
        if job.get("cancel"):
            raise JobCancelled("Скасовано.")
        job["progress"] = float(x)
    return f


@app.post("/api/process/<jid>/cancel")
def process_cancel(jid):
    job = PROC_JOBS.get(jid)
    if job and job.get("status") == "running":
        job["cancel"] = True
    return jsonify({"ok": bool(job)})


class Busy(ValueError):
    pass


def _bg(fn, duel=False):
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)
    if duel:
        _duels_stop()
        DUELS[jid] = job

    def tick(f, m=None):
        if job["cancel"]:
            raise JobCancelled("Скасовано.")
        job["progress"] = float(f)
        if m:
            job["stage"] = str(m)

    def work():
        try:
            job["result"] = fn(tick)
            if job["cancel"]:
                raise JobCancelled("Скасовано.")
            job["progress"] = 1.0
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            if job["cancel"]:
                job["status"] = "cancelled"
                job["error"] = "Скасовано."
                return
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]
        finally:
            DUELS.pop(jid, None)

    tick.stopped = lambda: bool(job["cancel"])
    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


def _mix_full(d: Path) -> Path:
    import numpy as np

    out = d / "cache" / "_mixfull.wav"
    stems = sorted((d / "stems").glob("*.wav"))
    if not stems:
        raise ValueError("У проєкті немає аудіо.")
    if out.exists() and out.stat().st_mtime >= max(f.stat().st_mtime for f in stems):
        return out
    acc, sr = None, 44100
    for f in stems:
        y, sr = P.load_audio(f)
        y = np.atleast_2d(y)
        if y.shape[0] == 1:
            y = np.vstack([y, y])
        if acc is None:
            acc = y[:2].copy()
        else:
            n = max(acc.shape[1], y.shape[1])
            acc = np.pad(acc, ((0, 0), (0, n - acc.shape[1]))) + np.pad(y[:2], ((0, 0), (0, n - y.shape[1])))
    peak = float(np.max(np.abs(acc))) or 1.0
    out.parent.mkdir(parents=True, exist_ok=True)
    P.save_wav(out, acc / max(1.0, peak / 0.98), sr)
    return out


def _parts_to_beats(parts, tm):
    for g in parts:
        g["notes"] = [[round(P.sec_to_beat(s, tm), 5), round(dur / tm["period"], 5), pi, v] for s, dur, pi, v in g["notes"]]
    return parts


@app.post("/api/project/<pid>/lyrics_hear")
def project_lyrics_hear(pid):
    from .engine import lyricsync

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    if not lyricsync.available():
        return jsonify({"error": "Потрібен модуль «Розпізнавання співу» або «Синхронізація тексту». Вони встановлюються автоматично; стан видно в Налаштування → Додаткові модулі."}), 400

    def run(progress):
        p = P.load_project(pid)
        base, source = Path(str(data.get("base") or "")).name, data.get("source")
        src = PR.Versions(d).path(source) if source else (d / "stems" / f"{base}.wav" if base else _mix_full(d))
        if not Path(src).exists():
            raise ValueError("Не знайдено аудіо доріжки.")
        y, sr = P.load_audio(src)
        res = lyricsync.transcribe(y, sr, data.get("lang") or None, progress)
        try:
            secs = P._sections_sec(p)
        except Exception:
            secs = []
        st = lyricsync.structure(res["lines"], secs)
        tm = P.timing(p)
        for r in res["lines"]:
            r["b0"], r["b1"] = round(P.sec_to_beat(r["t0"], tm), 4), round(P.sec_to_beat(r["t1"], tm), 4)
            r["wb"] = [[round(P.sec_to_beat(a, tm), 4), round(P.sec_to_beat(b, tm), 4)] for a, b in r["ws"]]
        return {"lang": res["lang"], "lines": res["lines"], "text": st["text"], "blocks": st["blocks"], "model": lyricsync._best()}

    return _bg(run)


@app.post("/api/project/<pid>/piano_notes")
def project_piano_notes(pid):
    from .engine import compose as CM

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    if not CM.piano_available():
        return jsonify({"error": "Потрібен модуль «Точні ноти фортепіано». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі."}), 400

    def run(progress):
        p = P.load_project(pid)
        base, source = Path(str(data.get("base") or "")).name, data.get("source")
        src = PR.Versions(d).path(source) if source else d / "stems" / f"{base}.wav"
        if not Path(src).exists():
            raise ValueError("Не знайдено аудіо доріжки.")
        y, sr = P.load_audio(src)
        notes, pedal = CM.piano_notes(y, sr, progress)
        tm = P.timing(p)
        return {"notes": _parts_to_beats([{"notes": notes}], tm)[0]["notes"],
                "pedal": [[round(P.sec_to_beat(a, tm), 5), round(P.sec_to_beat(b, tm), 5)] for a, b in pedal]}

    return _bg(run)


@app.post("/api/project/<pid>/split_drums")
def project_split_drums(pid):
    from .engine import drumnet

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    if not drumnet.available():
        return jsonify({"error": "Потрібен модуль «Точні барабани». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі."}), 400
    tid = str(data.get("tid") or "")
    base, source = Path(str(data.get("base") or tid)).name, data.get("source")

    def run(progress):
        src = PR.Versions(d).path(source) if source else d / "stems" / f"{base}.wav"
        return X.split_drums(pid, base, src, progress)

    return _bg(run)


@app.post("/api/project/<pid>/accomp")
def project_accomp(pid):
    from .engine import compose as CM
    from .engine import extra_models as XM

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    if XM.path("accomp") is None:
        return jsonify({"error": "Потрібен модуль «Акомпанемент до мелодії». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі."}), 400
    raw = data.get("notes") or []
    if not raw:
        return jsonify({"error": "У мелодії немає нот."}), 400

    def run(progress):
        p = P.load_project(pid)
        tm = P.timing(p)
        a, b = float(data.get("from_beat") or 0), float(data.get("to_beat") or 0)
        notes = [[max(0.0, float(s) * tm["period"] - tm["pad"]), max(0.03, float(du) * tm["period"]), int(pi), int(v or 90)] for s, du, pi, v in raw]
        notes = [n for n in notes if n[0] >= 0]
        t0 = min(n[0] for n in notes)
        notes = [[n[0] - t0, n[1], n[2], n[3]] for n in notes]
        end = max(n[0] + n[1] for n in notes) + 0.5
        if b > a:
            end = min(end, (b - a) * tm["period"] + 0.5)
        end = min(end, 120.0)
        parts = CM.accompany([{"program": int(data.get("program") or 0), "notes": notes}], 0.0, end, d / "cache", tm["bpm"], progress)
        for g in parts:
            g["notes"] = [[s + t0, du, pi, v] for s, du, pi, v in g["notes"]]
        return {"parts": _parts_to_beats(parts, tm)}

    return _bg(run)


@app.post("/api/project/<pid>/coauthor")
def project_coauthor(pid):
    from .engine import coauthor as CO
    from .engine import extra_models as XM

    _pdir(pid)
    data = request.get_json(force=True, silent=True) or {}
    dst = XM.path("coauthor")
    if dst is None:
        return jsonify({"error": "Потрібен модуль «Співавтор: дописати ноти». Встановіть його в Налаштування → Додаткові модулі."}), 400
    tracks = []
    for t in (data.get("tracks") or [])[:24]:
        if not isinstance(t, dict) or t.get("id") in (None, ""):
            continue
        notes = []
        for n in (t.get("notes") or [])[:20000]:
            try:
                notes.append([float(n[0]), float(n[1]), int(n[2]), int(n[3] or 90)])
            except (TypeError, ValueError, IndexError):
                continue
        tracks.append({"id": str(t["id"]), "program": int(t.get("program") or 0), "drums": bool(t.get("drums")), "notes": notes})
    targets = [str(x) for x in data.get("targets") or [] if any(t["id"] == str(x) for t in tracks)]
    a, b = int(data.get("from_bar") or 0), int(data.get("to_bar") or 0)
    bpb = float(data.get("bpb") or 4)
    if not targets or b <= a or a < 0:
        return jsonify({"error": "Виберіть доріжку й такти."}), 400
    if b - a > 16:
        return jsonify({"error": "За один раз можна дописати до 16 тактів."}), 400
    seed = data.get("seed")
    seed = int(seed) if isinstance(seed, (int, float)) else None
    temp = max(0.5, min(1.6, float(data.get("temperature") or 1.0)))

    def run(progress):
        return {"tracks": CO.infill(dst, tracks, bpb, a, b, targets, seed=seed, temperature=temp, progress=progress)}

    return _bg(run)


@app.post("/api/project/<pid>/coauthor_melody")
def project_coauthor_melody(pid):
    from .engine import coauthor as CO
    from .engine import extra_models as XM

    _pdir(pid)
    data = request.get_json(force=True, silent=True) or {}
    dst = XM.path("coauthor")
    if dst is None:
        return jsonify({"error": "Потрібен модуль «Співавтор: дописати ноти». Встановіть його в Налаштування → Додаткові модулі."}), 400
    tracks = []
    for t in (data.get("tracks") or [])[:24]:
        if isinstance(t, dict) and t.get("id") not in (None, ""):
            ns = []
            for n in (t.get("notes") or [])[:20000]:
                try:
                    ns.append([float(n[0]), float(n[1]), int(n[2]), int(n[3] or 90)])
                except (TypeError, ValueError, IndexError):
                    continue
            tracks.append({"id": str(t["id"]), "program": int(t.get("program") or 0), "drums": bool(t.get("drums")), "notes": ns})
    lead = str(data.get("lead") or "")
    a, b = int(data.get("from_bar") or 0), int(data.get("to_bar") or 0)
    if not any(t["id"] == lead for t in tracks) or b <= a or b - a > 16:
        return jsonify({"error": "Не знайдено мелодії приспіву."}), 400

    def run(progress):
        return CO.improve_melody(dst, tracks, lead, float(data.get("bpb") or 4), a, b, int(data.get("tonic") or 0), str(data.get("mode") or "minor"),
                                 variants=max(1, min(3, int(data.get("variants") or 2))), progress=progress)

    return _bg(run)


@app.post("/api/project/<pid>/accomp_abc")
def project_accomp_abc(pid):
    from .engine.arranger import accomp as AC
    from .engine.arranger import contracts as AK

    _pdir(pid)
    data = request.get_json(force=True) or {}
    p = P.load_project(pid)
    tm = P.timing(p)
    try:
        res = AC.accompany(data.get("notes") or [], float(tm["bpm"]), int(tm["bpb"]), str(data.get("preset") or ""), int(data.get("seed") or 1),
                           str(data.get("key") or "") or None, int(data["per_bar"]) if data.get("per_bar") in (1, 2, "1", "2") else None,
                           (int(data["hint"]["tonic"]), str(data["hint"].get("mode") or "major")) if isinstance(data.get("hint"), dict) and data["hint"].get("tonic") is not None else None)
    except AK.SpecError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(res)


@app.post("/api/project/<pid>/tags")
def project_tags(pid):
    from .engine import compose as CM
    from .engine import extra_models as XM

    d = _pdir(pid)
    if XM.path("clap") is None:
        return jsonify({"error": "Потрібен модуль «Пошук звуків за описом». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі."}), 400

    def run(progress):
        tags = CM.tags(_mix_full(d), progress)
        p = P.load_project(pid)
        p["tags"] = tags
        P.save_project(p)
        return {"tags": tags}

    return _bg(run)


def _search_files(scope: str) -> list[tuple[Path, dict]]:
    out = []
    if scope in ("all", "samples"):
        lib = X.libdir() / "samples"
        for f in sorted(lib.glob("*.wav")) if lib.exists() else []:
            out.append((f, {"type": "sample", "label": f.stem, "id": "lib:" + f.name}))
    if scope in ("all", "stems"):
        for pj in P.list_projects():
            pd = P.workspace() / pj["id"]
            for f in sorted((pd / "stems").glob("*.wav")):
                out.append((f, {"type": "stem", "label": f"{pj.get('title', pj['id'])} → {f.stem}", "pid": pj["id"], "tid": f.stem}))
    return out


@app.post("/api/sound_search")
def sound_search():
    from .engine import compose as CM
    from .engine import extra_models as XM

    data = request.get_json(force=True) or {}
    text = str(data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "Опишіть, що шукати."}), 400
    if XM.path("clap") is None:
        return jsonify({"error": "Потрібен модуль «Пошук звуків за описом». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі."}), 400
    scope = data.get("scope") if data.get("scope") in ("all", "samples", "stems") else "all"

    def run(progress):
        files = _search_files(scope)
        meta = {str(f): m for f, m in files}
        hits = CM.search(text, [f for f, _ in files], int(data.get("top") or 30), progress)
        return {"hits": [{**h, **meta.get(h["path"], {})} for h in hits]}

    return _bg(run)


@app.get("/api/song/options")
def song_options():
    from .engine import compose as CM
    from .engine import extra_models as XM

    from .engine import device as DV
    from .engine import sidework as SW

    pst = XM.STATE.get("song_plan") or {}
    dev = DV.analyze(force=request.args.get("fresh") == "1")
    planners = {k: {"ready": XM.path(k) is not None, "running": bool((XM.STATE.get(k) or {}).get("running")),
                    "progress": (XM.STATE.get(k) or {}).get("progress", 0.0), "error": (XM.STATE.get(k) or {}).get("error"),
                    "size": XM.CATALOG[k]["approx"], "b": DV.PLANNERS[k]} for k in DV.PLANNERS}
    return jsonify({"ready": XM.path("song") is not None, "gpu": XM.gpu_ok(), "langs": CM.LANGS,
                    "running": bool((XM.STATE.get("song") or {}).get("running")), "progress": (XM.STATE.get("song") or {}).get("progress", 0.0),
                    "plan_ready": XM.path("song_plan") is not None, "plan_running": bool(pst.get("running")), "plan_progress": pst.get("progress", 0.0),
                    "plan_error": pst.get("error"), "plan_size": XM.CATALOG["song_plan"]["approx"], "ram": round(SW.sys_memory()[1] / 2 ** 30, 1),
                    "device": dev, "planners": planners, "warns": {t: DV.tier_check(t, dev)["warn"] for t in DV.TIERS},
                    "voice": _voice_state()})


def _voice_state() -> dict:
    from .engine import extra_models as XM

    st = XM.STATE.get("voice") or {}
    return {"ready": XM.path("voice") is not None, "running": bool(st.get("running")), "progress": st.get("progress", 0.0),
            "error": st.get("error"), "size": XM.CATALOG["voice"]["approx"]}


def _voice_ref(data) -> Path | None:
    if data.get("voice_id"):
        from .engine import voices as VO

        return VO.audio(str(data["voice_id"]))
    v = Path(str(data.get("ref_id") or "")).name
    p = P.workspace() / "_generated" / "_src" / v
    return p if v and p.exists() else None


@app.post("/api/song/plan")
def song_plan():
    from .engine import compose as CM
    from .engine import extra_models as XM

    data = request.get_json(force=True) or {}
    if XM.path("song_plan") is None:
        return jsonify({"error": "Потрібен модуль «Пісня з одного рядка». Встановіть його в Студії пісень або в Налаштування → Додаткові модулі."}), 400
    args = {k: data.get(k) for k in ("query", "instrumental", "duration", "lang", "seed", "temperature", "planner")}
    if data.get("tier") and not args.get("planner"):
        from .engine import device as DV

        args["planner"] = DV.tier_check(str(data["tier"]))["planner"]
    return _bg(lambda progress: CM.plan_song(args, lambda f: progress(0.99 * f)))


@app.post("/api/song/generate")
def song_generate():
    from .engine import compose as CM
    from .engine import extra_models as XM

    data = request.get_json(force=True) or {}
    if XM.path("song") is None:
        return jsonify({"error": "Потрібен модуль «Створення пісень». Встановіть його: Налаштування → Додаткові модулі."}), 400
    args = {k: data.get(k) for k in ("task", "title", "prompt", "lyrics", "duration", "bpm", "key", "ts", "lang", "seed", "steps", "cfg", "instrumental", "strength", "form")}
    if data.get("tier"):
        from .engine import device as DV

        args["plan"] = DV.tier_check(str(data["tier"]))["plan"]
    pid = data.get("pid")
    up = P.workspace() / "_generated" / "_src"
    for key, field in (("src_id", "src"), ("ref_id", "ref")):
        v = Path(str(data.get(key) or "")).name
        if v and (up / v).exists():
            args[field] = str(up / v)
    if data.get("ref_id") and not args.get("ref"):
        return jsonify({"error": "Запис голосу не знайдено. Запишіть його ще раз."}), 400
    if args.get("task") == "cover" and args.get("src"):
        pid = None
    elif args.get("task") in ("cover", "repaint"):
        if not pid:
            return jsonify({"error": "Відкрийте проєкт, з яким працювати."}), 400
        d = _pdir(pid)
        args["src"] = None
        if args["task"] == "repaint":
            p = P.load_project(pid)
            tm = P.timing(p)
            a, b = (float(x) for x in (data.get("region") or [0, 0]))
            args["ranges"] = [[max(0.0, a * tm["period"] - tm["pad"]), max(0.0, b * tm["period"] - tm["pad"])]]

    mine = bool(data.get("my_voice")) and args.get("ref")
    if data.get("my_voice") and XM.path("voice") is None:
        return jsonify({"error": "Потрібен модуль «Мій голос». Встановіть його в Студії пісень."}), 400
    if data.get("my_voice") and not data.get("consent"):
        return jsonify({"error": "Підтвердьте, що це ваш голос або що власник голосу дав згоду."}), 400

    want_enrich = bool(data.get("enrich")) and args.get("task") in ("text2music", "cover") and CM.planner_ready() is not None
    if want_enrich and data.get("tier"):
        from .engine import device as DV

        args["planner"] = DV.tier_check(str(data["tier"]))["planner"]

    def run(progress):
        if args.get("task") in ("cover", "repaint") and pid:
            args["src"] = str(_mix_full(_pdir(pid)))
        lo = 0.0
        used = None
        if want_enrich:
            extra = CM.enrich(args, lambda f: progress(0.2 * f))
            if extra:
                args.update(extra)
                used = extra
            lo = 0.2
        span = (0.5 if mine else 0.98) - lo
        out = CM.song(args, P.workspace() / "_generated", lambda f: progress(lo + span * f))
        orig = None
        if mine:
            r = CM.sing_as_me(out, Path(args["ref"]), int(data.get("voice_steps") or 25),
                              None if data.get("voice_shift") in (None, "", "auto") else int(data["voice_shift"]), lambda f: progress(0.5 + 0.48 * f))
            orig, out = out, Path(r["path"])
        res = {"path": str(out), "name": out.stem, "url": "/api/song/file/" + out.name}
        if used:
            res["enriched"] = used
        if orig is not None:
            res.update(orig_url="/api/song/file/" + orig.name, orig_name=orig.stem)
        if data.get("analyze", True):
            res["analysis_job"] = _start([out], {"mode": "mix", "model": data.get("model") or "best", "title": out.stem}).get_json()["job_id"]
        return res

    return _bg(run)


@app.post("/api/voice/sing")
def voice_sing():
    from .engine import compose as CM
    from .engine import extra_models as XM

    data = request.get_json(force=True) or {}
    if XM.path("voice") is None:
        return jsonify({"error": "Потрібен модуль «Мій голос». Встановіть його в Студії пісень."}), 400
    if not data.get("consent"):
        return jsonify({"error": "Підтвердьте, що це ваш голос або що власник голосу дав згоду."}), 400
    ref = _voice_ref(data)
    if ref is None:
        return jsonify({"error": "Запис голосу не знайдено. Запишіть його ще раз."}), 400
    song = P.workspace() / "_generated" / Path(str(data.get("name") or "")).name
    if song.suffix.lower() != ".wav" or not song.exists():
        return jsonify({"error": "Пісню не знайдено. Створіть її ще раз."}), 400
    shift = None if data.get("shift") in (None, "", "auto") else int(data["shift"])

    def run(progress):
        r = CM.sing_as_me(song, ref, int(data.get("steps") or 25), shift, lambda f: progress(0.99 * f))
        out = Path(r["path"])
        return {"path": str(out), "name": out.stem, "url": "/api/song/file/" + out.name, "shift": r["shift"]}

    return _bg(run)


@app.post("/api/project/<pid>/voice_track")
def project_voice_track(pid):
    from .engine import compose as CM
    from .engine import extra_models as XM

    d = _pdir(pid)
    if XM.path("voice") is None:
        return jsonify({"error": "Потрібен модуль «Мій голос». Встановіть його в Студії пісень."}), 400
    form = request.form
    if not form.get("consent") and not form.get("voice_id"):
        return jsonify({"error": "Підтвердьте, що це ваш голос або що власник голосу дав згоду."}), 400
    ref = _voice_ref(form)
    f = request.files.get("file")
    if ref is None or f is None:
        return jsonify({"error": "Потрібні вокальна доріжка і запис вашого голосу."}), 400
    tmpd = d / "cache" / "voice"
    tmpd.mkdir(parents=True, exist_ok=True)
    src = tmpd / (uuid.uuid4().hex[:8] + ".wav")
    f.save(src)
    shift = None if form.get("shift") in (None, "", "auto") else int(form["shift"])
    start = float(form.get("start") or 0)
    name = (form.get("name") or "Мій голос").strip()[:60]
    steps = int(form.get("steps") or 25)

    def run(progress):
        out = tmpd / (uuid.uuid4().hex[:8] + "_mine.wav")
        try:
            r = CM.voice_convert(src, ref, out, steps, shift, lambda x: progress(0.9 * x))
            res = X.add_recording(pid, out, start, name, "vocals", True, progress=lambda x: progress(0.9 + 0.1 * x))
            return {**res, "shift": r["shift"]}
        finally:
            src.unlink(missing_ok=True)
            out.unlink(missing_ok=True)

    return _bg(run)


@app.get("/api/voices")
def voices_get():
    from .engine import voices as VO

    out = {"voices": VO.items(), "module": _voice_state(), "sung": []}
    pid = request.args.get("pid")
    if pid:
        _pdir(pid)
        out["sung"] = [t["id"] for t in P.load_project(pid)["tracks"] if t.get("sung")]
    return jsonify(out)


@app.get("/api/voices/<vid>/audio")
def voices_audio(vid):
    from .engine import voices as VO

    f = VO.audio(vid)
    if f is None:
        abort(404)
    return send_file(f, mimetype="audio/wav", conditional=True)


@app.post("/api/voices")
def voices_add():
    import soundfile as sf

    from .engine import compose as CM, voices as VO

    form = request.form
    made = False
    if form.get("pid") and form.get("track"):
        d = _pdir(form["pid"])
        t = next((x for x in P.load_project(d.name)["tracks"] if x["id"] == form["track"]), None)
        f = d / "stems" / f"{Path(form['track']).name}.wav"
        if t is None or not f.exists():
            return jsonify({"error": "На цій доріжці немає запису голосу."}), 400
        made = bool(t.get("sung"))
    else:
        f = _voice_ref(form)
        if f is None:
            return jsonify({"error": "Запис голосу не знайдено. Запишіть його ще раз."}), 400
    if not made and not form.get("consent"):
        return jsonify({"error": "Підтвердьте, що це ваш голос або що власник голосу дав згоду."}), 400

    split = bool(form.get("split"))
    name = form.get("name") or ""

    def run(progress):
        y, sr = P.load_audio(f)
        if split:
            y, _, sr = CM.split_vocals(np_stereo(y), sr, lambda x: progress(0.9 * x, "Відділяю голос від музики…"))
        return {"voice": VO.add(y, sr, name, "made" if made else "own")}

    return _bg(run)


def np_stereo(y):
    import numpy as np

    return y if y.shape[0] == 2 else np.repeat(y[:1], 2, 0)


@app.post("/api/voices/<vid>")
def voices_edit(vid):
    from .engine import voices as VO

    data = request.get_json(silent=True) or {}
    if VO.audio(vid) is None:
        return jsonify({"error": "Такого голосу вже немає."}), 404
    if data.get("remove"):
        VO.remove(vid)
    elif data.get("name"):
        VO.rename(vid, str(data["name"]))
    return jsonify({"voices": VO.items()})


@app.post("/api/song/upload")
def song_upload():
    import soundfile as sf

    f = request.files.get("file")
    if f is None:
        return jsonify({"error": "Файл не отримано."}), 400
    up = P.workspace() / "_generated" / "_src"
    up.mkdir(parents=True, exist_ok=True)
    for old in up.glob("*"):
        try:
            if time.time() - old.stat().st_mtime > 7 * 86400:
                old.unlink()
        except OSError:
            pass
    suf = Path(f.filename or "voice.wav").suffix.lower()
    name = uuid.uuid4().hex[:12] + (suf if suf in (".wav", ".mp3", ".flac", ".ogg", ".m4a") else ".wav")
    dst = up / name
    f.save(dst)
    try:
        info = sf.info(str(dst))
        secs = info.frames / max(1, info.samplerate)
    except Exception:
        try:
            y, sr = P.load_audio(dst)
            secs = y.shape[-1] / sr
        except Exception:
            dst.unlink(missing_ok=True)
            return jsonify({"error": "Не вдалося прочитати запис. Спробуйте WAV або MP3."}), 400
    if secs < 3:
        dst.unlink(missing_ok=True)
        return jsonify({"error": "Запис закороткий — потрібно щонайменше 3 секунди."}), 400
    return jsonify({"id": name, "seconds": round(secs, 2)})


@app.get("/api/song/src/<name>")
def song_src(name):
    f = P.workspace() / "_generated" / "_src" / Path(name).name
    if not f.exists() or f.suffix.lower() != ".wav":
        abort(404)
    return send_file(f, mimetype="audio/wav", conditional=True)


@app.post("/api/project/<pid>/living")
def project_living(pid):
    from .engine import compose as CM
    from .engine import extra_models as XM
    from .engine import living as LV

    _pdir(pid)
    data = request.get_json(force=True, silent=True) or {}
    if XM.path("song") is None:
        return jsonify({"error": "Потрібен модуль «Створення пісень». Встановіть його в цьому вікні або в Налаштування → Додаткові модулі."}), 400
    v = Path(str(data.get("src_id") or "")).name
    src = P.workspace() / "_generated" / "_src" / v
    if not v or not src.exists():
        return jsonify({"error": "Звук пісні не отримано. Спробуйте ще раз."}), 400
    beds = {}
    for name, x in (data.get("beds") or {}).items() if isinstance(data.get("beds"), dict) else []:
        p = P.workspace() / "_generated" / "_src" / Path(str(x)).name
        if name in ("whole", "music", "rhythm", "notes") and p.is_file():
            beds[name] = str(p)
    if data.get("beds") and not {b for g in [str(data.get("genre") or "")] + list((data.get("meta") or {}).get("fusion") or []) for b in LV.BEDS[LV.mode(g, data.get("rhythm"), data.get("level"))]} <= set(beds) | {"whole"}:
        return jsonify({"error": "Звук пісні не отримано. Спробуйте ще раз."}), 400
    args = dict(LV.request(data, dict(data.get("meta") or {})), title=str(data.get("title") or "Живе звучання"), src=str(src), beds=beds)
    if not beds:
        args["mode"] = "full"
        for t in args.get("turns") or []:
            t["mode"] = "full"
    folder = P.workspace() / "_generated"

    def run(progress):
        rows = []
        for x in LV.create(args, folder, src, CM.song, progress, data.get("takes")):
            out = x["path"]
            rows.append({"path": str(out), "name": out.stem, "url": "/api/song/file/" + out.name, "level": args["level"], "like": x["like"], "ear": x["ear"], **LV.finish(out, src, args.get("arc"))})
        return dict(rows[0], takes=rows)

    return _bg(run)


@app.get("/api/living/needs")
def living_needs():
    from .engine import living as LV

    genres = [g for g in str(request.args.get("genres") or "").split(",") if g][:3] or [""]
    return jsonify({"beds": LV.needs(genres, request.args.get("rhythm") or None, request.args.get("level"))})


@app.post("/api/project/<pid>/living/track")
def project_living_track(pid):
    from .engine import extras as X

    _pdir(pid)
    data = request.get_json(force=True, silent=True) or {}
    src = P.workspace() / "_generated" / Path(str(data.get("name") or "")).name
    if src.suffix.lower() != ".wav" or not src.exists():
        return jsonify({"error": "Готовий звук не знайдено. Створіть його ще раз."}), 400
    tm = P.timing(P.load_project(pid))
    return jsonify(X.add_recording(pid, src, -float(tm.get("pad") or 0), "Живе звучання", "other", False))


@app.post("/api/song/reveal")
def song_reveal():
    import shutil

    data = request.get_json(force=True, silent=True) or {}
    src = P.workspace() / "_generated" / Path(str(data.get("name") or "")).name
    if src.suffix.lower() != ".wav" or not src.exists():
        return jsonify({"error": "Готовий звук не знайдено. Створіть його ще раз."}), 404
    folder = P.workspace().parent / "InkBeat Музика"
    folder.mkdir(parents=True, exist_ok=True)
    out, n = folder / src.name, 2
    while out.exists():
        out = folder / f"{src.stem} ({n}).wav"
        n += 1
    shutil.copyfile(src, out)
    if data.get("open", True):
        _open_folder(folder)
    return jsonify({"ok": True, "path": str(out)})


@app.get("/api/song/file/<path:name>")
def song_file(name):
    f = P.workspace() / "_generated" / Path(name).name
    if not f.exists() or f.suffix.lower() != ".wav":
        abort(404)
    return send_file(f, mimetype="audio/wav", conditional=True)


ARR_LOCK = threading.Semaphore(1)
ARR_WAIT = 240.0


def _duels_stop():
    for job in list(DUELS.values()):
        if job.get("status") == "running":
            job["cancel"] = True


def _arr_turn(progress, duel=False):
    if not duel:
        _duels_stop()
    if ARR_LOCK.acquire(timeout=0.3):
        return
    t0 = time.monotonic()
    while time.monotonic() - t0 < ARR_WAIT * (4 if duel else 1):
        progress(0.01, "Чекаю, поки завершиться попереднє створення…")
        if ARR_LOCK.acquire(timeout=0.5):
            return
    raise Busy("Уже створюється інший проєкт. Дочекайтеся завершення.")


@app.post("/api/arrange/sound_needs")
def arrange_sound_needs():
    from .engine import content as CT
    from .engine.arranger import adapter as AD, profiles as APR

    data = request.get_json(force=True, silent=True) or {}
    preset = str(data.get("preset") or "")[:120]
    names = {(p["id"], i["id"]): i["name"] for p in CT.manifest()["packs"] for i in p["instruments"]}
    sizes = {(p["id"], i["id"]): i.get("size", 0) for p in CT.manifest()["packs"] for i in p["instruments"]}
    def genre_items(prof):
        plan = AD.sound_plan(prof, [r for r in prof["inst"] if r != "fx"], alts=True)
        return {(it["pack"], it["inst"]) for x in plan for it in x["items"]}

    every = set(AD.CORE_SOUNDS)
    for pr in APR.PROFILES.values():
        every |= genre_items(pr)
    if preset == "my_style":
        from .engine.arranger import learn as LN

        items = set().union(*[genre_items(APR.PROFILES[g]) for g in {g for g, _ in LN.every()}]) or set(AD.CORE_SOUNDS)
    elif data.get("all"):
        items = every
    elif preset:
        items = genre_items(APR.get(APR.match(None, preset)))
    else:
        items = set(AD.CORE_SOUNDS)
    rest = [x for x in every if not AD._installed(*x)]
    old = {x for x in items if AD._installed(*x) and CT.outdated(x[0])}
    need = sorted(x for x in items if not AD._installed(*x) or x in old)
    return jsonify({"genre": preset, "total": len(items), "need": [{"pack": p, "inst": i, "name": names.get((p, i), i), "size": sizes.get((p, i), 0), "update": (p, i) in old} for p, i in need],
                    "size": sum(sizes.get(x, 0) for x in need), "all_size": sum(sizes.get(x, 0) for x in rest), "all_count": len(rest)})


def _arr_req(data: dict) -> dict:
    keys = ("prompt", "preset", "title", "bpm", "key", "meter", "seconds", "energy", "complexity", "humanize", "seed", "exclude", "pump", "sound", "surprise", "quality", "form_variant", "modulate", "postchorus", "taste", "voice", "default_seconds", "genres", "mix_way", "mix_roles")
    req = {k: data.get(k) for k in keys if data.get(k) not in (None, "")}
    if "genres" in req:
        req["genres"] = [str(x)[:80] for x in req["genres"]][:3] if isinstance(req["genres"], list) else []
    if "taste" in req:
        req["taste"] = bool(req["taste"])
    if isinstance(req.get("exclude"), list):
        req["exclude"] = [str(x) for x in req["exclude"]][:9]
    for k in ("prompt", "title", "preset", "key"):
        if k in req:
            req[k] = str(req[k])[:600]
    if data.get("soft_preset") and req.get("preset"):
        from .engine.arranger import profiles as APR

        if APR.has_genre(req.get("prompt")):
            req.pop("preset")
    return req


@app.post("/api/arrange/plan")
def arrange_plan():
    from .engine import arranger as AR
    from .engine.arranger import engine as AE, profiles as APR

    data = request.get_json(force=True) or {}
    try:
        spec = AR.plan(_arr_req(data))
    except AR.SpecError as e:
        return jsonify({"error": str(e)}), 400
    prof = APR.get(spec["genre"])
    act = AE.active_roles(spec, prof)
    roles = [r for r in AR.ROLES if any(r in v for v in act.values())]
    from .engine.arranger import contracts as AK

    kits = {"808": "808 (синтез)", "909": "909 (синтез)", "trap": "Трап (синтез)", "electro": "Електро (синтез)", "perc": "Перкусія (синтез)",
            "lofi": "Лоу-фай (синтез)", "rock": "Рок (синтез)", "acoustic": "Акустичний (синтез)"}
    inst = {r: (prof["inst"][r].get("name") or prof["inst"][r].get("preset") or kits.get(prof["inst"][r].get("kit"), prof["inst"][r].get("kit"))) for r in roles}
    from .engine.arranger import adapter as AD

    sounds = AD.sound_plan(prof, roles)
    if spec.get("sound") != "light":
        for x in sounds:
            if x["installed"]:
                inst[x["role"]] = x["items"][0]["name"] if len(x["items"]) == 1 else "Оркестрові струнні — секція"
    bar = AK.bar_ticks(spec)
    return jsonify({"genre": spec["genre"], "genre_name": spec["genre_name"], "bpm": spec["bpm"], "pulse": spec.get("pulse_bpm"), "key": spec["key"]["name"], "meter": spec["meter"],
                    "seconds": spec["actual_seconds"], "target": spec["target_seconds"], "seed": spec["seed"],
                    "sections": [{"name": s["name_ua"], "kind": s["kind"], "bars": (s["end_tick"] - s["start_tick"]) // bar, "energy": s["energy"], "color": s["color"],
                                  "roles": act[s["id"]]} for s in spec["sections"]],
                    "chords": [c["label"] for c in spec["chords"][:16]], "modulation": spec.get("modulation"), "roles": [{"role": r, "name": AK.ROLE_NAMES[r], "inst": inst[r]} for r in roles], "sounds": sounds, "sound": spec.get("sound")})


@app.post("/api/arrange/understand")
def arrange_understand():
    from .engine.arranger import fusion as FU, profiles as PR, prompt as PP

    data = request.get_json(force=True, silent=True) or {}
    text = str(data.get("prompt") or "")[:600]
    known = PR.has_genre(text)
    out = PP.parse(text)
    if data.get("preset") == "my_style" and not (known and data.get("soft_preset")):
        out.update(genre="Мій стиль", genre_id="my_style")
        return jsonify(out)
    preset = None if known and data.get("soft_preset") else str(data.get("preset") or "") or None
    ids = FU.wanted({"genres": data.get("genres"), "preset": preset, "prompt": text})
    pid = ids[0] if ids else PR.match(text, preset) if known or preset else None
    out["genre"] = PR.PROFILES[pid]["name"] if pid else None
    how = FU.way({"mix_way": data.get("mix_way"), "prompt": text})
    out["fusion"] = FU.parts(ids, how, FU.roles({"mix_roles": data.get("mix_roles")}, ids))
    out["fusion_way"] = how if ids else None
    out["genre_id"] = pid
    return jsonify(out)


def _style(req: dict) -> tuple[dict, bool]:
    from .engine.arranger import learn as LN, listens as LS, profiles as APR

    if len(req.get("genres") or []) > 1:
        return req, False
    if req.get("surprise") and not req.get("preset") and not APR.has_genre(req.get("prompt")):
        seed = int(req["seed"]) if req.get("seed") not in (None, "") else random.randrange(1, 2 ** 31 - 1)
        genre = LS.pick(seed)
        return (dict(req, seed=seed, preset=genre), False) if genre else (dict(req, seed=seed), False)
    if req.get("preset") != "my_style":
        return req, False
    seed = int(req["seed"]) if req.get("seed") not in (None, "") else random.randrange(1, 2 ** 31 - 1)
    genre = LN.pick(seed)
    out = dict(req, seed=seed)
    out.pop("preset")
    return (dict(out, preset=genre), True) if genre else (dict(out, surprise=True), False)


@app.post("/api/arrange/ideas")
def arrange_ideas():
    from .engine import arranger as AR
    from .engine.arranger import ideas as ID, learn as LN, novelty as NV, taste as TS

    data = request.get_json(force=True) or {}
    req = _arr_req(data)
    if not ID.ready():
        return jsonify({"error": "Попереднє прослуховування недоступне.", "skip": True}), 409
    try:
        first = AR.plan(_style(req)[0])
    except AR.SpecError as e:
        return jsonify({"error": str(e)}), 400
    folder = P.workspace() / "_generated"
    for f in folder.glob("idea_*.wav") if folder.exists() else []:
        if time.time() - f.stat().st_mtime > 6 * 3600:
            f.unlink(missing_ok=True)

    from .engine.arranger import liking as LK

    liked = LK.weights()

    def prepare(r, flavor="main", shift=0):
        r, mine = _style(dict(r, liking=liked))
        genre = AR.plan(r)["genre"]
        r = LN.enrich(r, genre, r["seed"], mine) if data.get("learned", True) is not False else r
        return ID.flavored(r, genre, flavor, shift)

    def run(progress):
        _arr_turn(progress)
        try:
            prof = TS.load() if req.get("taste", True) else None
            return {"ideas": ID.make(req, first["seed"], prepare, NV.load(), folder, max(2, min(4, int(data.get("count") or 3))), progress,
                                     taste=(lambda sp: TS.WEIGHT * (TS.score(sp, prof) or 0.0)) if prof else None)}
        finally:
            ARR_LOCK.release()

    return _bg(run)


@app.post("/api/arrange/ideas/pick")
def arrange_ideas_pick():
    from .engine.arranger import ideas as ID

    data = request.get_json(force=True) or {}
    return jsonify({"ok": ID.picked(int(data.get("seed") or 0), [int(x) for x in (data.get("others") or [])[:3]])})


@app.post("/api/arrange/duel")
def arrange_duel():
    from .engine import arranger as AR
    from .engine.arranger import ideas as ID, learn as LN, liking as LK

    data = request.get_json(force=True, silent=True) or {}
    if not ID.ready():
        return jsonify({"error": "Попереднє прослуховування недоступне."}), 409
    folder = P.workspace() / "_generated"
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("idea_*.wav"):
        if time.time() - f.stat().st_mtime > 6 * 3600:
            f.unlink(missing_ok=True)
    seed = int(time.time() * 1000) & 0x7FFFFFFF

    def prepare(r):
        return LN.enrich(r, AR.plan(r)["genre"], r["seed"], False)

    def run(progress):
        _arr_turn(progress, True)
        try:
            return LK.make(str(data.get("genre") or "") or None, seed, prepare, folder, progress, progress.stopped)
        finally:
            ARR_LOCK.release()

    return _bg(run, True)


@app.post("/api/arrange/duel/pick")
def arrange_duel_pick():
    from .engine.arranger import liking as LK

    data = request.get_json(force=True, silent=True) or {}
    w = data.get("win")
    try:
        return jsonify(LK.choose(str(data.get("id") or ""), int(w) if w in (0, 1) else None))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/arrange/liking", methods=["GET", "POST"])
def arrange_liking():
    from .engine.arranger import liking as LK, profiles as APR

    if request.method == "POST":
        data = request.get_json(force=True, silent=True) or {}
        if data.get("reset"):
            LK.reset()
        if "on" in data:
            LK.set_on(bool(data["on"]))
    st = LK.status()
    st["genres"] = [{"name": APR.get(g)["name"], "n": n} for g, n in sorted(st["genres"].items(), key=lambda x: -x[1]) if g in APR.PROFILES]
    st["all"] = [{"id": k, "name": v["name"]} for k, v in APR.PROFILES.items()]
    return jsonify(st)


@app.post("/api/arrange/generate")
def arrange_generate():
    from .engine import arranger as AR
    from .engine.arranger import adapter as AD, learn as LN

    data = request.get_json(force=True) or {}
    req, mine = _style(_arr_req(data))
    n = max(1, min(3, int(data.get("variants") or 1)))
    try:
        first = AR.plan(req)
    except AR.SpecError as e:
        return jsonify({"error": str(e)}), 400
    req["seed"] = first["seed"]
    exact = bool(data.get("exact"))
    from .engine.arranger import liking as LK

    req["liking"] = LK.HELD.get(int(first["seed"])) if data.get("idea") else None if exact else LK.weights()
    composer = str(data.get("composer") or "")
    module = None
    if composer in ("module", "best"):
        from .engine import extra_models as XM

        module = XM.path("coauthor")
        if module is None:
            return jsonify({"error": "Потрібен модуль «Співавтор: дописати ноти». Встановіть його в Налаштування → Додаткові модулі."}), 400
    use_hist = data.get("history", True) is not False

    def run(progress):
        from .engine.arranger import novelty as NV

        _arr_turn(progress)
        out, sigs, marks, heard, plain = [], [], [], [], []
        try:
            pool = NV.load() if use_hist else []
            for i in range(n):
                r = dict(req, seed=(req["seed"] + i * 7919) & 0x7FFFFFFF)
                if data.get("learned", True) is not False and (not exact or data.get("idea")):
                    r = LN.enrich(r, first["genre"], r["seed"], mine)
                if data.get("idea"):
                    from .engine.arranger import ideas as ID

                    r = ID.flavored(r, first["genre"], str(data.get("flavor") or "main"), max(0, min(9, int(data.get("shift") or 0))))
                if n > 1:
                    r["title"] = f"{req.get('title') or first['title']} · варіант {i + 1}"
                base = i / n
                pre = f"Варіант {i + 1} з {n}: " if n > 1 else ""
                cand = 1 if exact and i == 0 else None
                k = cand or AR.engine.CANDIDATES.get(str(req.get("quality") or "studio"), 4)
                progress(base + 0.02 / n, pre + (f"Складаю й порівнюю {k} варіанти композиції…" if k > 1 else "Складаю форму, гармонію й партії…"))
                lively = None
                if data.get("way") == "phrases":
                    from .engine.arranger import phrase as PX

                    try:
                        progress(base + 0.03 / n, pre + "Шукаю живу фразу…")
                        lively = PX.prepare(dict(r, authors=data.get("authors")), heard)
                        spec = AR.generate(lively)
                        PX.dress(spec, lambda f, m=None, b=base, p=pre: progress(b + (0.04 + 0.1 * f) / n, p + (m or "")))
                        spec["signature"] = NV.signature(spec)
                        heard.append(lively["phrase"]["id"])
                    except RuntimeError as e:
                        lively = None
                        plain.append(str(e))
                if lively is None:
                    spec = AR.generate_best(r, pool + sigs, cand, progress=lambda f, m, b=base, p=pre: progress(b + (0.02 + 0.12 * f) / n, p + m))
                    if plain:
                        spec["provenance"]["fallbacks"] = list(spec["provenance"].get("fallbacks") or []) + [f"Живі фрази не вдалося взяти: {plain[-1]}"]
                if module is not None and lively is None and spec.get("fusion_way") != "turns":
                    from .engine.arranger import cowrite as CW

                    say = lambda f, b=base, p=pre: progress(b + (0.02 + 0.13 * f) / n, p + "Модуль пише мелодію й бас, програма розставляє партії…")
                    say(0.0)
                    spec["cowrite"] = CW.write(spec, module, say, better=composer == "best")
                    from .engine.arranger import originality as OR

                    spec["originality"] = OR.check(spec)
                sigs.append(spec["signature"])
                progress(base + 0.15 / n, pre + "Партії готові, перевіряю ноти…")
                if data.get("auto_balance") is False:
                    spec["auto_balance"] = False
                    spec["soundprint"] = data.get("soundprint") is True
                if data.get("fetch_sounds", True) is not False:
                    got = AD.ensure_sounds(spec, lambda f, m=None, b=base, p=pre: progress(b + (0.15 + 0.1 * f) / n, p + (m or "")))
                    if got:
                        spec["provenance"]["fallbacks"] = list(spec["provenance"].get("fallbacks") or []) + got
                res = AD.commit(spec, lambda f, m=None: progress(base + (0.25 + 0.75 * f) / n, pre + (m or "")))
                sel = spec.get("selection") or {}
                res.update(title=spec["title"], seed=spec["seed"], genre=spec["genre_name"], bpm=spec["bpm"], key=spec["key"]["name"], seconds=spec["actual_seconds"],
                           candidates=len(sel.get("candidates") or []), hook=sel.get("hook"), novelty=sel.get("novelty"), heard=len(sel.get("audio") or []), cowrite=(spec.get("cowrite") or {}).get("parts"), originality=spec.get("originality"))
                out.append(res)
                marks.append((spec, res))
            if use_hist:
                NV.remember(sigs)
            _reg_remember(marks)
            progress(1.0, "Готово")
            return {"projects": out}
        except BaseException:
            for r in out:
                shutil.rmtree(P.workspace() / r["pid"], ignore_errors=True)
            raise
        finally:
            ARR_LOCK.release()

    return _bg(run)


@app.get("/api/make/options")
def make_options():
    from .engine import extra_models as XM
    from .engine import maker as MK

    out = {"ready": MK.ready(), "need": []}
    for k in ("song", "song_plan_17"):
        if k == "song_plan_17" and MK.composer() is not None:
            continue
        if XM.path(k) is None:
            st = XM.STATE.get(k) or {}
            out["need"].append({"key": k, "size": XM.CATALOG[k]["approx"], "title": XM.CATALOG[k]["title"], "running": bool(st.get("running")), "progress": st.get("progress", 0.0), "error": st.get("error")})
    return jsonify(out)


@app.post("/api/make")
def make_song():
    from .engine import maker as MK

    if not MK.ready():
        return jsonify({"error": "Потрібні модулі «Створення пісень» і «Пісня з одного рядка». Встановіть їх: Налаштування → Додаткові модулі."}), 400
    req = _arr_req(request.get_json(force=True) or {})
    return _bg(lambda progress: {"projects": [MK.make(req, progress)]})


def _reg_remember(rows: list) -> None:
    from .engine.arranger import originality as OR, registry as RG

    for spec, res in rows:
        try:
            RG.remember(OR.fingerprint(spec), spec.get("title") or "", res.get("pid") or "")
        except Exception as e:
            print("registry", e)


@app.get("/api/registry")
def registry_get():
    from .engine.arranger import registry as RG

    return jsonify(RG.status())


@app.post("/api/registry")
def registry_set():
    from .engine.arranger import registry as RG

    data = request.get_json(force=True, silent=True) or {}
    if "on" in data:
        RG.switch(bool(data["on"]))
    if data.get("seen"):
        RG.seen()
    if data.get("sync"):
        RG._NET["quiet_until"] = 0.0
        RG.sync()
    if data.get("forget"):
        try:
            RG.forget()
            from .engine.arranger import commons as CO

            CO.lost()
        except Exception:
            return jsonify({"error": "Сервер зараз недоступний. Спробуйте, коли буде інтернет."}), 502
    return jsonify(RG.status())


@app.post("/api/arrange/originality")
def arrange_originality():
    from .engine.arranger import originality as OR

    data = request.get_json(force=True, silent=True) or {}
    lines = [[[float(n[0]), int(n[1])] for n in x[:20000] if isinstance(n, list) and len(n) >= 2] for x in (data.get("lines") or [])[:60] if isinstance(x, list)]
    from .engine.arranger import registry as RG

    common = RG.shared([OR.grams(x) for x in lines[:40]])
    got = [OR.matches(x) for x in lines]
    for i, m in enumerate(common or []):
        got[i] = max(got[i], m)
    return jsonify({"matches": got, "songs": OR.index()[1], "shared": common is not None})


@app.get("/api/doctor/refs")
def doctor_refs():
    from .engine import mixrefs as MR

    r = MR.ready()
    arch = str(request.args.get("arch") or "")[:40] or None
    return jsonify({"pending": r["pending"], "count": len(r["songs"]), "target": MR.targets(arch, r["songs"])})


@app.get("/api/arrange/reference/<pid>")
def arrange_reference_info(pid):
    from .engine.arranger import profiles as APR, reference as REF

    _pdir(pid)
    try:
        ref = REF.analyse(pid)
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 400
    names = {"intro": "Інтро", "verse": "Куплет", "prechorus": "Пре-приспів", "chorus": "Приспів", "postchorus": "Після приспіву", "build": "Наростання",
             "drop": "Дроп", "breakdown": "Брейкдаун", "bridge": "Брідж", "outro": "Кінцівка"}
    return jsonify({"title": ref["title"], "bpm": ref["bpm"], "bpb": ref["bpb"], "key": ref["key"], "mood": REF.register(ref), "seconds": ref["seconds"], "kinds": ref["kinds"],
                    "form": [names.get(s["kind"], s["kind"]) for s in ref["sections"]], "chords": len(ref["chords"]),
                    "drums": any(ref["drums"]), "genres": [{"id": g, "name": APR.get(g)["name"]} for g in REF.guess_genres(ref, 6)],
                    "all": sorted(({"id": k, "name": v["name"]} for k, v in APR.PROFILES.items()), key=lambda x: x["name"])})


@app.post("/api/arrange/reference")
def arrange_reference():
    from .engine import arranger as AR
    from .engine.arranger import adapter as AD, reference as REF

    data = request.get_json(force=True) or {}
    pid = str(data.get("pid") or "")
    _pdir(pid)
    flags = {k: data.get(k, True) is not False for k in ("keep_chords", "keep_drums", "keep_tempo", "keep_key", "melody", "keep_bass", "keep_feel")}

    def run(progress):
        from .engine.arranger import novelty as NV

        _arr_turn(progress)
        try:
            progress(0.02, "Слухаю пісню-зразок: темп, форма, акорди, ударні…")
            ref = REF.analyse(pid)
            req = REF.request(ref, data.get("genre") or None, data.get("seed"), quality=str(data.get("quality") or "studio"), exact=bool(data.get("exact")), **flags)
            req["quality"] = "fast" if data.get("exact") else req["quality"]
            if data.get("voice"):
                req["voice"] = str(data["voice"])[:20]
            req["reference"]["title"] = ref["title"]
            if data.get("prompt"):
                req["prompt"] = str(data["prompt"])[:600]
            if data.get("exact") or data.get("match_sounds"):
                from .engine.arranger import soundmatch as SM

                progress(0.04, "Добираю чисті звуки, схожі на звуки пісні…")
                try:
                    found = SM.from_project(pid)
                    req["instruments"] = {**SM.instruments(found, req["profile"], req.pop("lead_kind", None)), **(req.get("instruments") or {})}
                except Exception:
                    pass
            if not data.get("exact") and not req.get("mood"):
                req["mood"] = REF.register(ref)
            AR.plan(req)
            pool = NV.load()
            progress(0.05, "Пишу нові партії за планом зразка…")
            spec = AR.generate_best(req, pool, None, progress=lambda f, m: progress(0.05 + 0.1 * f, m))
            if not data.get("exact"):
                for i in range(4):
                    if REF.copied(spec, ref) < 2:
                        break
                    spec = AR.generate_best({**req, "seed": (int(spec["seed"]) + 15485863 * (i + 1)) & 0x7FFFFFFF}, pool, None, progress=lambda f, m: progress(0.05 + 0.1 * f, m))
            progress(0.15, "Партії готові, перевіряю ноти…")
            if data.get("fetch_sounds", True) is not False:
                got = AD.ensure_sounds(spec, lambda f, m=None: progress(0.15 + 0.1 * f, m or ""))
                if got:
                    spec["provenance"]["fallbacks"] = list(spec["provenance"].get("fallbacks") or []) + got
            res = AD.commit(spec, lambda f, m=None: progress(0.25 + 0.75 * f, m or ""))
            NV.remember([spec["signature"]])
            from .engine.arranger import originality as OR

            res["originality"] = OR.check(spec)
            _reg_remember([(spec, res)])
            res.update(title=spec["title"], seed=spec["seed"], genre=spec["genre_name"], bpm=spec["bpm"], key=spec["key"]["name"], seconds=spec["actual_seconds"], exact=spec.get("exact"))
            progress(1.0, "Готово")
            return {"projects": [res]}
        finally:
            ARR_LOCK.release()

    return _bg(run)


def _arr_meta(d: Path) -> tuple[dict, dict]:
    from .engine.jsonio import read_json

    mix = read_json(d / "mix.json", {}) or {}
    meta = (mix.get("arr") or {}).get("meta")
    return mix, meta


def _sb_parse(text: str):
    from .engine import stress as ST
    from .engine.arranger import songbuilder as SB

    table = ST.lookup(SB.stress_words(text)) if ST.available() else {}
    return SB.parse(text, table), table


@app.post("/api/arrange/songbuilder/plan")
def songbuilder_plan():
    from .engine.arranger import songbuilder as SB

    data = request.get_json(force=True) or {}
    text = str(data.get("text") or "")[:20000]
    secs, _ = _sb_parse(text)
    if not secs:
        return jsonify({"error": "У тексті немає рядків, з яких можна скласти пісню."}), 400
    items = SB.form(secs, 8)
    return jsonify({"sections": [{"kind": x["kind"], "bars": x["bars"], "lines": [{"text": l["text"], "syl": l["syl"], "stress": l["stress"]} for l in x.get("lines") or []]} for x in items],
                    "voices": [{"id": k, "name": v, "range": SB.RANGES[k]} for k, v in SB.RANGE_NAMES.items()]})


@app.post("/api/arrange/songbuilder")
def songbuilder_generate():
    from .engine import arranger as AR
    from .engine.arranger import adapter as AD, songbuilder as SB

    data = request.get_json(force=True) or {}
    text = str(data.get("text") or "")[:20000]
    req = _arr_req(data)
    req["voice"] = str(data.get("voice") or "male")
    req["harmony"] = data.get("harmony") is not False
    try:
        AR.plan(dict(req, seconds=60))
    except AR.SpecError as e:
        return jsonify({"error": str(e)}), 400

    def run(progress):
        _arr_turn(progress)
        try:
            progress(0.05, "Розбираю текст: секції, склади, наголоси…")
            _, table = _sb_parse(text)
            progress(0.15, "Складаю інструментал під форму тексту…")
            spec = SB.build(text, req, table)
            progress(0.4, "Мелодія для голосу готова, створюю проєкт…")
            if data.get("auto_balance") is False:
                spec["auto_balance"] = False
                spec["soundprint"] = data.get("soundprint") is True
            if data.get("fetch_sounds", True) is not False:
                got = AD.ensure_sounds(spec, lambda f, m=None: progress(0.4 + 0.1 * f, m or ""))
                if got:
                    spec["provenance"]["fallbacks"] = list(spec["provenance"].get("fallbacks") or []) + got
            res = AD.commit(spec, lambda f, m=None: progress(0.5 + 0.5 * f, m or ""))
            res.update(title=spec["title"], seed=spec["seed"], genre=spec["genre_name"], bpm=spec["bpm"], key=spec["key"]["name"], seconds=spec["actual_seconds"],
                       syllables=len(next(iter(spec["syl"].values()))))
            progress(1.0, "Готово")
            return {"projects": [res]}
        finally:
            ARR_LOCK.release()

    return _bg(run)


def _learn_jobs() -> list:
    return [j for j in JOBS.values() if getattr(j, "learn", None)]


def _learn_auto(progress):
    from .engine.arranger import learn as LN, reference as REF

    have = {s["pid"] for g in LN.status()["genres"] for s in g["songs"]}
    todo = [p for p in P.list_projects() if p.get("kind") == "audio" and p.get("mode") in ("mix", "stems") and p["id"] not in have]
    bad, added = [], {}
    for i, p in enumerate(todo):
        progress(i / len(todo), f"Вивчаю пісню {i + 1} з {len(todo)}…")
        try:
            ref = REF.analyse(p["id"])
            now = LN.add("auto", p["id"], ref)
            g = next((x["id"] for x in now["genres"] if any(s["pid"] == p["id"] for s in x["songs"])), "auto")
            added[g] = added.get(g, 0) + 1
        except Exception as e:
            bad.append({"pid": p["id"], "error": _friendly(e)})
    return dict(LN.status(), failed=bad, added=added)


def _learn_stopped() -> list[dict]:
    from .engine.arranger import learn as LN

    live = {str(f) for j in _learn_jobs() if not getattr(j, "learned", False) for f in j.inputs}
    return [x for x in LN.pending() if x["file"] not in live]


@app.get("/api/arrange/sources")
def sources_get():
    from .engine.arranger import commons as CO, listens as LS, watch as WT

    return jsonify({"commons": CO.status(), "listens": LS.status(), "watch": WT.status()})


@app.post("/api/arrange/sources")
def sources_set():
    from .engine.arranger import commons as CO, listens as LS, watch as WT

    data = request.get_json(silent=True) or {}
    try:
        if "share" in data:
            CO.set_on(bool(data["share"]))
        if "teacher" in data:
            CO.teach(str(data["teacher"] or ""))
        if data.get("sync"):
            CO.sync(True)
        if data.get("forget"):
            CO.forget()
        if "listens" in data:
            LS.connect(data["listens"]) if data["listens"] else LS.disconnect()
        if data.get("history") is False:
            LS.drop_file()
        if "folder" in data or "watch" in data:
            WT.configure(data.get("folder"), data.get("watch"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except OSError:
        return jsonify({"error": "Немає зв'язку зі спільною базою. Спробуйте пізніше."}), 400
    return sources_get()


@app.post("/api/arrange/history")
def history_take():
    from .engine.arranger import listens as LS

    f = request.files.get("file")
    if f is None or not f.filename:
        return jsonify({"error": "Файл не вибрано."}), 400
    folder = P.workspace() / "_generated"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"history_{uuid.uuid4().hex[:10]}.tmp"
    f.save(str(tmp))

    def run(progress):
        try:
            return LS.take(tmp, progress)
        finally:
            tmp.unlink(missing_ok=True)

    return _bg(run)


@app.get("/api/arrange/learn")
def learn_get():
    from .engine.arranger import learn as LN, midilearn as ML, profiles as APR

    jobs = [{"title": j.title, "genre": j.learn, "status": j.status, "progress": float(j.progress or 0), "stage": j.stage, "error": j.error, "song": getattr(j, "learn_song", None)} for j in _learn_jobs()]
    return jsonify(dict(LN.status(), midi=ML.status(), jobs=jobs, stopped=len(_learn_stopped()),
                        all=sorted(({"id": k, "name": v["name"]} for k, v in APR.PROFILES.items()), key=lambda x: x["name"])))


@app.post("/api/arrange/learn")
def learn_post():
    from .engine.arranger import learn as LN, profiles as APR

    data = request.get_json(silent=True) or {}
    if "on" in data:
        return jsonify(LN.set_on(bool(data["on"])))
    if data.get("resume"):
        todo = _learn_stopped()
        for x in todo:
            _start([Path(x["file"])], {"mode": "mix", "model": str(data.get("model") or "best"), "title": Path(x["file"]).stem, "keep": "1" if x.get("keep", True) else "0"}, learn=x["genre"])
        return jsonify({"ok": True, "started": len(todo)})
    genre = str(data.get("genre") or "")
    if data.get("auto"):
        return _bg(_learn_auto)
    if genre not in APR.PROFILES and genre != "auto":
        return jsonify({"error": "Виберіть жанр."}), 400
    if data.get("midi"):
        from .engine.arranger import midilearn as ML

        ML.remove(genre, None if data["midi"] is True else str(data["midi"]))
        return jsonify(dict(LN.status(), midi=ML.status()))
    if data.get("move"):
        try:
            return jsonify(LN.move(str(data["move"]), genre))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    if data.get("remove"):
        return jsonify(LN.remove(genre, None if data["remove"] is True else str(data["remove"])))
    pids = [Path(str(x)).name for x in data.get("pids") or []][:LN.MAX_SONGS]
    if not pids:
        return jsonify({"error": "Виберіть хоча б одну пісню."}), 400
    for pid in pids:
        _pdir(pid)

    def run(progress):
        bad = []
        for i, pid in enumerate(pids):
            progress(i / len(pids), f"Вивчаю пісню {i + 1} з {len(pids)}…")
            try:
                LN.add(genre, pid)
            except Exception as e:
                bad.append({"pid": pid, "error": _friendly(e)})
        if len(bad) == len(pids):
            raise ValueError(bad[0]["error"])
        return dict(LN.status(), failed=bad)

    return _bg(run)


@app.post("/api/arrange/learn/midi")
def learn_midi():
    from .engine.arranger import midilearn as ML, midiread as MR, profiles as APR

    genre = str(request.form.get("genre") or "")
    files = [f for f in request.files.getlist("files") if f.filename and Path(f.filename).suffix.lower() in MR.SUFFIX + (".zip",)]
    if genre not in APR.PROFILES:
        return jsonify({"error": "Виберіть жанр: для MIDI його треба вказати самому."}), 400
    if not files:
        return jsonify({"error": "Виберіть файли MIDI."}), 400
    folder = P.workspace() / "_uploads" / uuid.uuid4().hex[:10]
    folder.mkdir(parents=True, exist_ok=True)
    todo = []
    for i, f in enumerate(files[:ML.MAX_FILES]):
        name = Path(f.filename.replace("\\", "/")).name
        dest = folder / f"{i}{Path(name).suffix.lower()}"
        f.save(str(dest))
        todo.append((dest, Path(name).stem))

    def run(progress):
        got = {"ok": 0, "same": 0, "bad": []}
        try:
            for i, (dest, name) in enumerate(todo):
                try:
                    r = ML.add(genre, dest, lambda f, m=None, i=i: progress((i + f) / len(todo), m), "" if dest.suffix == ".zip" else name)
                    got["ok"] += r["ok"]
                    got["same"] += r["same"]
                    got["bad"] += r["bad"]
                except ValueError as e:
                    got["bad"].append({"title": name, "error": str(e)})
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return dict(got, bad=got["bad"][:40], failed=len(got["bad"]), midi=ML.status())

    return _bg(run)


@app.post("/api/arrange/learn/files")
def learn_files():
    from .engine.arranger import learn as LN, profiles as APR

    genre = str(request.form.get("genre") or "")
    files = [f for f in request.files.getlist("files") if f.filename]
    if genre not in APR.PROFILES and genre != "auto":
        return jsonify({"error": "Виберіть жанр."}), 400
    if not files:
        return jsonify({"error": "Виберіть хоча б одну пісню."}), 400
    ids, keep = [], request.form.get("keep") or "1"
    for f in files[:LN.MAX_SONGS]:
        up = P.workspace() / "_uploads" / uuid.uuid4().hex[:10]
        up.mkdir(parents=True, exist_ok=True)
        dest = up / Path(f.filename).name
        f.save(dest)
        LN.pend(genre, str(dest), keep != "0")
        ids.append(_start([dest], {"mode": "mix", "model": request.form.get("model") or "best", "title": dest.stem, "keep": keep}, learn=genre).get_json()["job_id"])
    return jsonify({"jobs": ids})


@app.get("/api/taste")
def taste_get():
    from .engine.arranger import taste as TS

    return jsonify(TS.summary())


@app.post("/api/taste")
def taste_set():
    from .engine.arranger import taste as TS

    data = request.get_json(silent=True) or {}
    if data.get("reset"):
        return jsonify(TS.reset())
    if "on" in data:
        return jsonify(TS.set_on(bool(data["on"])))
    return jsonify(TS.summary())


@app.post("/api/project/<pid>/taste")
def taste_rate(pid):
    from .engine.arranger import taste as TS
    from .engine.jsonio import read_json as _rj

    d = _pdir(pid)
    spec = _rj(d / "arrange" / "spec_v1.json", None)
    if not spec:
        return jsonify({"error": "Оцінювати можна лише проєкти, створені програмою."}), 400
    data = request.get_json(silent=True) or {}
    r = int(data.get("rating") or 0)
    return jsonify(dict(TS.rate(Path(pid).name, spec, max(-1, min(1, r))), rating=max(-1, min(1, r))))


@app.post("/api/arrange/history/clear")
def arrange_history_clear():
    from .engine.arranger import novelty as NV

    return jsonify({"ok": True, "removed": NV.clear()})


@app.get("/api/native/status")
def native_status():
    from .engine import native_render as NR

    return jsonify(NR.status())


@app.post("/api/project/<pid>/native/check")
def native_check(pid):
    import json as _json
    import tempfile

    import numpy as np
    import soundfile as sf

    from .engine import native_render as NR

    d = _pdir(pid)
    if not NR.binary():
        return jsonify({"error": "Нативне ядро не встановлено."}), 400
    try:
        plan = _json.loads(request.form.get("plan") or "{}")
    except ValueError:
        return jsonify({"error": "Неправильний план рендеру."}), 400
    f = request.files.get("file")
    if not f or not isinstance(plan.get("tracks"), list):
        return jsonify({"error": "Немає даних для перевірки."}), 400
    web, sr = sf.read(f.stream, dtype="float32", always_2d=True)
    with tempfile.TemporaryDirectory(prefix="inkbeat_check_") as tmp:
        out = Path(tmp) / "native.wav"
        try:
            rep = NR.render(plan, d, out, sr=sr)
        except Exception as e:
            return jsonify({"error": str(e)}), 500
        nat, _ = sf.read(str(out), dtype="float32", always_2d=True)
    res = NR.compare(web.T, nat.T, sr, NR.RANDOM_BALANCE_TOL if NR.has_random_fx(plan) else 0.5)
    res["native_seconds"] = rep.get("seconds")
    res["warnings"] = list(dict.fromkeys(rep.get("warnings") or [])) if request.form.get("lang") == "en" else NR.humanize(rep.get("warnings") or [], {str(t.get("id")): str(t.get("name") or t.get("id")) for t in plan["tracks"] if isinstance(t, dict)})
    res["notes"] = rep.get("notes")
    res["tracks"] = rep.get("tracks")
    return jsonify(res)


@app.post("/api/project/<pid>/native/export")
def native_export(pid):
    from .engine import native_render as NR

    d = _pdir(pid)
    if not NR.binary():
        return jsonify({"ok": False, "fallback": True, "warnings": [], "error": "Нативне ядро не встановлено."})
    data = request.get_json(force=True, silent=True) or {}
    plan = data.get("plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("tracks"), list):
        return jsonify({"error": "Неправильний план рендеру."}), 400
    names = {str(k): str(v) for k, v in (data.get("names") or {}).items()}
    bus_names = {str(k): str(v) for k, v in (data.get("bus_names") or {}).items()}
    try:
        res = NR.export_stems(plan, d, names, bus_names, sr=int(data.get("sr") or 44100))
    except Exception as e:
        return jsonify({"ok": False, "fallback": True, "warnings": [], "error": str(e)})
    return jsonify(res)


@app.post("/api/project/<pid>/native/quick")
def native_quick(pid):
    import io
    import tempfile

    from .engine import native_render as NR

    d = _pdir(pid)
    if not NR.binary():
        return jsonify({"error": "Нативне ядро не встановлено."}), 409
    data = request.get_json(force=True, silent=True) or {}
    plan = data.get("plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("tracks"), list):
        return jsonify({"error": "Неправильний план рендеру."}), 400
    sr = max(8000, min(96000, int(data.get("sr") or 44100)))
    with tempfile.TemporaryDirectory(prefix="inkbeat_quick_") as tmp:
        out = Path(tmp) / "quick.wav"
        try:
            rep = NR.render(plan, d, out, sr=sr, timeout=300)
        except Exception as e:
            return jsonify({"error": str(e)}), 500
        warn = list(dict.fromkeys(rep.get("warnings") or []))
        if warn:
            return jsonify({"error": "warnings", "warnings": warn[:5]}), 409
        body = io.BytesIO(out.read_bytes())
    resp = send_file(body, mimetype="audio/wav", max_age=0)
    resp.headers["X-Render-Seconds"] = str(rep.get("seconds") or "")
    return resp


@app.post("/api/project/<pid>/native/freeze")
def native_freeze(pid):
    from .engine import native_render as NR

    d = _pdir(pid)
    if not NR.binary():
        return jsonify({"ok": False, "fallback": True, "warnings": [], "error": "Нативне ядро не встановлено."})
    data = request.get_json(force=True, silent=True) or {}
    plan = data.get("plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("tracks"), list):
        return jsonify({"error": "Неправильний план рендеру."}), 400
    try:
        res = NR.freeze_stems(plan, d, sr=int(data.get("sr") or 44100))
    except Exception as e:
        return jsonify({"ok": False, "fallback": True, "warnings": [], "error": str(e)})
    return jsonify(res)


@app.get("/api/project/<pid>/native/freeze/<name>")
def native_freeze_file(pid, name):
    f = _pdir(pid) / "cache" / "freeze" / Path(name).name
    if not f.exists() or f.suffix != ".wav":
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=0)


@app.get("/api/native/play/status")
def native_play_status():
    from .engine import native_play as NP

    return jsonify({**NP.status(), **NP.PLAYER.status()})


@app.post("/api/project/<pid>/native/play")
def native_play(pid):
    from .engine import content as CT, native_play as NP, native_render as NR

    d = _pdir(pid)
    if not NP.binary():
        return jsonify({"ok": False, "fallback": True, "warnings": [], "error": "Нативний програвач не встановлено."})
    data = request.get_json(force=True, silent=True) or {}
    plan = data.get("plan")
    if not isinstance(plan, dict) or not isinstance(plan.get("tracks"), list):
        return jsonify({"error": "Неправильний план рендеру."}), 400
    try:
        ev = NP.PLAYER.play(plan, d, float(data.get("from") or 0), int(data.get("sr") or 44100), CT.library_root())
    except Exception as e:
        return jsonify({"ok": False, "fallback": True, "warnings": [], "error": str(e)})
    names = {str(t.get("id")): str(t.get("name") or t.get("id")) for t in plan["tracks"] if isinstance(t, dict)}
    warns = NR.humanize(ev.get("warnings") or [], names)
    if warns:
        NP.PLAYER.stop()
        return jsonify({"ok": False, "fallback": True, "warnings": warns})
    return jsonify({"ok": True, "sr": ev.get("sr"), "from": ev.get("from"), "startup_ms": ev.get("startup_ms"), "buffer_ms": ev.get("buffer_ms"), "device": NP.PLAYER.device.get("name", "")})


@app.post("/api/native/play/stop")
def native_play_stop():
    from .engine import native_play as NP

    return jsonify(NP.PLAYER.stop())


@app.post("/api/native/play/mix")
def native_play_mix():
    from .engine import native_play as NP

    data = request.get_json(force=True, silent=True) or {}
    tracks = [t for t in data.get("tracks") or [] if isinstance(t, dict)]
    m = data.get("master")
    try:
        NP.PLAYER.mix(tracks, float(m) if isinstance(m, (int, float)) else None)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/arrange/regen")
def arrange_regen(pid):
    from .engine.arranger import contracts as AK, engine as AE

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    mix, meta = _arr_meta(d)
    if not meta:
        return jsonify({"error": "Цей проєкт створено не генератором партій. Скористайтеся «Додати партії»."}), 400
    role = str(data.get("role") or "")
    roles = [r for r in (data.get("roles") or [role]) if r]
    secs = data.get("sections") or None
    seed = int(data.get("seed") or 0) or None
    spec = dict(meta)
    spec["exclude"] = []
    if isinstance(data.get("complexity"), (int, float)):
        spec["complexity"] = max(0.0, min(1.0, float(data["complexity"])))
    kicks = None
    drums = next((g for g in mix.get("gens") or [] if (g.get("arr") or {}).get("role") == "drums"), None)
    if "drums" not in roles and isinstance(data.get("kicks"), list):
        kicks = [round(float(x) * AK.beat_ticks(spec)) for x in data["kicks"][:20000] if isinstance(x, (int, float))]
    elif drums and "drums" not in roles:
        kicks = [round(float(n[0]) * AK.beat_ticks(spec)) for n in drums.get("notes") or [] if len(n) >= 3 and int(n[2]) in (35, 36)]
    tries = max(1, min(12, int(data.get("tries") or 1)))
    avoid = [x for x in data.get("avoid") or [] if isinstance(x, list)][:8]
    try:
        if tries > 1:
            from .engine.arranger import variants as AV

            parts = AV.best(spec, roles, secs, seed or int(time.time()), kicks, tries, avoid)
        else:
            sung = next((g for g in mix.get("gens") or [] if (g.get("arr") or {}).get("role") == "lead"), None)
            unit = AK.beat_ticks(spec)
            heard = [[round(n[0] * unit), max(1, round(n[1] * unit)), int(n[2]), int(n[3])] for n in (sung or {}).get("notes") or [] if len(n) >= 4] if "lead" not in roles else None
            parts = AE.compose(spec, roles=roles, section_ids=secs, seed=seed, kicks=kicks, heard=heard)
    except Exception as e:
        return jsonify({"error": f"Не вдалося перегенерувати: {e}"}), 400
    ppq = AK.beat_ticks(spec)
    ranges = [[s["start_tick"] / ppq, s["end_tick"] / ppq] for s in spec["sections"] if not secs or s["id"] in secs]
    from .engine.arranger import perform as PF

    hands = {}
    for p in parts:
        ref = next((v.get("ref") for v in (meta.get("track_refs") or {}).values() if v.get("role") == p["role"]), None)
        if ref and p["role"] in ("lead", "bass", "counter"):
            ns, hands[p["role"]] = PF.play([[n[0] / ppq, n[1] / ppq, n[2], n[3]] for n in p["notes"]], ref, p["role"], AK.app_bpm(spec), seed or int(spec["seed"]), float(spec.get("humanize", 0.5)))
            p["notes"] = [[a * ppq, d * ppq, q, v] for a, d, q, v in ns]
    return jsonify({"parts": [{"role": p["role"], "cc": hands.get(p["role"]) or {}, "notes": [[round(n[0] / ppq, 5), round(n[1] / ppq, 5), n[2], n[3]] for n in p["notes"]]} for p in parts],
                    "ranges": ranges})


@app.post("/api/project/<pid>/arrange/command")
def arrange_command(pid):
    from .engine.arranger import command as CMD

    _pdir(pid)
    data = request.get_json(force=True, silent=True) or {}
    tracks = [t for t in data.get("tracks") or [] if isinstance(t, dict) and t.get("id")][:200]
    secs = [s for s in data.get("sections") or [] if isinstance(s, dict) and isinstance(s.get("i"), int)][:200]
    scope = [i for i in data.get("scope") or [] if isinstance(i, int)] or None
    return jsonify(CMD.parse(str(data.get("text") or ""), tracks, secs, scope))


@app.post("/api/project/<pid>/arrange/voice")
def arrange_voice(pid):
    from .engine.arranger import adapter as AD, profiles as APR, variants as AV

    d = _pdir(pid)
    data = request.get_json(force=True, silent=True) or {}
    role = str(data.get("role") or "lead")
    ref = AV.voice_ref(str(data.get("voice") or ""), str(data.get("genre") or ""), int(data.get("seed") or 0))
    if ref is None:
        return jsonify({"error": "Такого інструмента немає. Виберіть його в «Браузері звуків»."}), 400

    def run(progress):
        reasons = AD.ensure_sounds({"sound": "best", "tracks": [{"role": role, "instrument_ref": ref}]}, lambda f, m=None: progress(0.9 * f, m or "Готую інструмент…"))
        inst, program = AD.resolve_instrument(d, ref, role, reasons)
        if inst.get("type") == "synth" and not inst.get("params"):
            inst = dict(inst)
        progress(1.0, "Готово")
        return {"inst": inst, "program": program, "name": inst.get("name") or inst.get("preset") or "", "fallbacks": reasons}

    return _bg(run)


@app.post("/api/project/<pid>/arrange/add")
def arrange_add(pid):
    from .engine.arranger import adapter as AD, engine as AE, mixplan as AMP, profiles as APR, contracts as AK
    from .engine.arranger import theory as ATH

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    b = P.build(Path(pid).name)
    tm = b["timing"]
    roles = [r for r in (data.get("roles") or []) if r in AK.ROLES][:9]
    if not roles:
        return jsonify({"error": "Виберіть, які партії додати."}), 400
    chords = [c for c in b["chords"] if c.get("label") != "N" and c["end"] > c["start"]]
    if not chords:
        return jsonify({"error": "У проєкті немає акордів. Додайте акорди на доріжці акордів або створіть проєкт генератором."}), 400
    pid_prof = APR.match(str(data.get("prompt") or ""), data.get("preset"))
    prof = APR.get(pid_prof)
    ppq = AK.PPQ
    bpb = int(tm["bpb"])
    den = 8 if bpb in AK.COMPOUND else 4
    bt = ppq * 4 // den
    padb = float(tm.get("pad") or 0) / float(tm["period"])
    chords = [{**c, "start": max(0.0, c["start"] - padb), "end": max(0.0, c["end"] - padb)} for c in chords]
    end_beat = max(float(b.get("end_beat") or 0) - padb, max(c["end"] for c in chords))
    bars = max(1, int(-(-end_beat // bpb)))
    total = bars * bpb * bt
    secs_src = [{**s0, "start": max(0.0, s0["start"] - padb), "end": max(0.0, s0["end"] - padb)} for s0 in (b.get("sections") or [])] or [{"start": 0, "end": bars * bpb, "kind": "verse", "name_ua": "Пісня"}]
    sections, pos = [], 0
    for i, s0 in enumerate(secs_src):
        st = int(round(s0["start"] / bpb)) * bpb * bt
        en = int(round(s0["end"] / bpb)) * bpb * bt if i < len(secs_src) - 1 else total
        st, en = max(pos, st), max(max(pos, st) + bpb * bt, min(total, en))
        if st > pos:
            sections.append({"id": f"g{i}", "kind": "verse", "start_tick": pos, "end_tick": st, "energy": 0.6})
        k = s0.get("arr_kind") or {"chorus": "chorus", "prechorus": "prechorus", "bridge": "bridge", "intro": "intro", "outro": "outro"}.get(s0.get("kind"), "verse")
        sections.append({"id": f"s{i}", "kind": k, "start_tick": st, "end_tick": en, "energy": float(s0.get("energy") or {"chorus": 0.95, "intro": 0.35, "outro": 0.35, "bridge": 0.55}.get(k, 0.65))})
        pos = en
        if pos >= total:
            break
    if pos < total:
        sections.append({"id": "tail", "kind": "outro", "start_tick": pos, "end_tick": total, "energy": 0.35})
    for s in sections:
        s["start_bar"] = s["start_tick"] // (bpb * bt)
        s["bars"] = max(1, (s["end_tick"] - s["start_tick"]) // (bpb * bt))
    cl, cpos = [], 0
    for c in chords:
        st = max(cpos, int(round(c["start"] * bt)))
        en = int(round(c["end"] * bt))
        if en <= st:
            continue
        if st > cpos and cl:
            cl[-1]["end_tick"] = st
        elif st > cpos:
            st = cpos
        q = c["kind"] if c["kind"] in ATH.QUALITY else ""
        cl.append({"start_tick": st, "end_tick": en, "root": int(c["root"]) % 12, "quality": q, "label": c["label"], "kind": c["kind"]})
        cpos = en
    if cl:
        cl[-1]["end_tick"] = max(cl[-1]["end_tick"], total)
        cl[0]["start_tick"] = 0
    key = b.get("key") or {}
    spec = {"schema_version": AK.SCHEMA_VERSION, "ppq": ppq, "bpm": tm["bpm"] * 4 / den, "meter": {"numerator": bpb, "denominator": den},
            "key": {"tonic": int(key.get("tonic", 0)), "mode": "minor" if key.get("mode") == "minor" else "major"}, "total_ticks": total,
            "sections": sections, "chords": cl, "genre": pid_prof, "seed": int(data.get("seed") or 0) or int(time.time()) & 0xFFFFFF,
            "complexity": 0.55, "humanize": 0.5, "exclude": [], "pump": False}
    try:
        parts = AE.compose(spec, roles=roles)
    except Exception as e:
        return jsonify({"error": f"Не вдалося скласти партії: {e}"}), 400
    reasons = []
    out = []
    for p in parts:
        if not p["notes"]:
            continue
        r = p["role"]
        inst, program = AD.resolve_instrument(d, prof["inst"][r], r, reasons)
        mixd = AMP.ROLE_MIX[r]
        out.append({"role": r, "name": AK.ROLE_NAMES[r], "color": AK.ROLE_COLORS[r], "program": program, "is_drums": r in ("drums", "perc"),
                    "notes": [[round(n[0] / bt + padb, 5), round(n[1] / bt, 5), n[2], n[3]] for n in p["notes"]],
                    "inst": inst, "fx": AD._fx(AMP.chain(r, prof["arch"], prof["inst"][r])), "vol": mixd["vol"], "pan": mixd["pan"],
                    "glide": r == "bass" and str(prof["bass"]).startswith("808")})
    return jsonify({"parts": out, "fallbacks": reasons, "genre": prof["name"]})


def _align_lag(ref, y, sr, max_s=0.75) -> int:
    import numpy as np

    hop = 512
    def env(x):
        m = np.asarray(x, np.float32)
        m = m.mean(axis=0) if m.ndim > 1 else m
        n = len(m) // hop
        if n < 8:
            return None
        e = np.sqrt((m[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
        d = np.maximum(0.0, np.diff(np.log(e + 1e-6), prepend=np.log(e[0] + 1e-6)))
        return (d - d.mean()) / (d.std() + 1e-9)
    a, b = env(ref), env(y)
    if a is None or b is None:
        return 0
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    k = int(max_s * sr / hop)
    best, lag = -1e18, 0
    for L in range(-k, k + 1):
        v = float(np.dot(a[max(0, L): n + min(0, L)], b[max(0, -L): n - max(0, L)]))
        if v > best:
            best, lag = v, L
    return -lag * hop


@app.post("/api/project/<pid>/arrange/vocal")
def arrange_vocal(pid):
    from .engine import compose as CM
    from .engine import extra_models as XM

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    if XM.path("song") is None:
        return jsonify({"error": "Потрібен модуль «Створення пісень». Встановіть його: Налаштування → Додаткові модулі."}), 400
    up = P.workspace() / "_generated" / "_src"
    sid = Path(str(data.get("src_id") or "")).name
    src = up / sid
    if not sid or not src.exists():
        return jsonify({"error": "Не вдалося передати звук аранжування. Спробуйте ще раз."}), 400
    lyrics = str(data.get("lyrics") or "").strip()
    if len(lyrics) < 4:
        return jsonify({"error": "Напишіть текст пісні — без нього вокалу не буде."}), 400
    secs = CM._src_seconds(src)
    if secs > 285.5:
        return jsonify({"error": "Проєкт довший за 4 хвилини 45 секунд: стільки модуль не заспіває за один раз. Скоротіть пісню."}), 400
    b = P.build(Path(pid).name)
    tm = b["timing"]
    bpb = int(tm["bpb"])
    qbpm = float(tm["bpm"]) / (2 if bpb in (6, 12) else 1)
    key = (b.get("key") or {}).get("name")
    args = {"task": "cover", "src": str(src), "title": f"{b['project'].get('title') or 'InkBeat'} — вокал",
            "prompt": str(data.get("prompt") or "")[:1200], "lyrics": lyrics[:6000], "lang": data.get("lang") or "uk",
            "bpm": int(round(qbpm)), "key": key, "ts": "6" if bpb == 6 else "3" if bpb == 3 else "4", "steps": int(data.get("steps") or 8),
            "seed": data.get("seed"), "strength": max(0.25, min(0.85, float(data.get("strength") or 0.55)))}
    if data.get("tier"):
        from .engine import device as DV

        args["plan"] = DV.tier_check(str(data["tier"]))["plan"]
    from .engine.arranger import singing as SI, theory as T

    per = float(tm["period"])
    args["lyrics"] = SI.lay(lyrics, b.get("sections") or [])[:6000]
    takes = max(1, min(4, int(data.get("takes") or 1)))
    vref = None
    if data.get("voice_id"):
        vref = _voice_ref(data)
        if vref is None:
            return jsonify({"error": "Такого голосу вже немає. Виберіть інший."}), 400
        args["ref"] = str(vref)
    exact_voice = vref is not None and XM.path("voice") is not None
    vsteps = max(4, min(50, int(data.get("voice_steps") or 25)))
    kinfo = b.get("key") or {"tonic": 9, "mode": "minor"}
    chords = [{"start": c["start"] * per, "end": c["end"] * per, "root": int(c["root"]) % 12, "quality": str(c.get("kind") or "")} for c in b.get("chords") or [] if c.get("root") is not None]
    sung = [(x["start"] * per, x["end"] * per) for x in b.get("sections") or [] if SI.SUNG.get(str(x.get("kind")))]
    name = str(data.get("name") or "Вокал (аудіо)").strip()[:60]

    def run(progress):
        import numpy as np
        import soundfile as sf

        outs = []
        try:
            progress(0.01, "Готую модуль створення пісень…")
            best = None
            for i in range(takes):
                base, part = 0.02 + 0.9 * i / takes, 0.9 / takes
                pre = f"Спроба {i + 1} з {takes}: " if takes > 1 else ""
                one = dict(args, seed=(int(args["seed"]) + i * 7919) % (2 ** 31) if args.get("seed") not in (None, "") else random.randrange(1, 2 ** 31 - 1))
                try:
                    got = CM.song(one, P.workspace() / "_generated", lambda f: progress(base + part * 0.82 * f, pre + "співаю ваш текст під цю музику…"))
                except Exception:
                    if best is None:
                        raise
                    break
                outs.append(got)
                y, sr = sf.read(str(got), dtype="float32", always_2d=True)
                voc, inst, sr = CM.split_vocals(y.T, sr, lambda f: progress(base + part * (0.82 + 0.15 * f), pre + "відокремлюю голос від музики…"))
                rms = float(np.sqrt(np.mean(voc ** 2)) + 1e-12)
                if rms < 3e-4:
                    continue
                r = SI.rate(voc, sr, chords, T.scale_pcs(int(kinfo["tonic"]) % 12, kinfo["mode"] if kinfo.get("mode") in ("major", "minor") else "minor"), sung)
                if best is None or r["total"] > best[0]["total"]:
                    best = (r, got, voc, inst, sr, rms)
            if best is None:
                raise ValueError("У створеній пісні не знайшлося вокалу. Спробуйте інший текст, опис голосу або менше значення «Близькість до аранжування».")
            score, out, voc, inst, sr, rms = best
            for f in outs:
                if f != out:
                    f.unlink(missing_ok=True)
                    f.with_suffix(".json").unlink(missing_ok=True)
            progress(0.94, "Вирівнюю вокал за тактами…")
            ref, rsr = sf.read(str(src), dtype="float32", always_2d=True)
            if rsr != sr:
                import librosa

                ref = librosa.resample(ref.T, orig_sr=rsr, target_sr=sr, axis=-1).T
            lag = _align_lag(ref.T, inst, sr, min(0.75, 0.45 * 60.0 / qbpm))
            if lag > 0:
                voc = voc[:, lag:]
            elif lag < 0:
                voc = np.pad(voc, ((0, 0), (-lag, 0)))
            if exact_voice:
                vt = P.workspace() / "_generated" / f"_voice_{uuid.uuid4().hex[:8]}"
                vt.mkdir(parents=True, exist_ok=True)
                try:
                    sf.write(str(vt / "in.wav"), voc.T, sr)
                    got = CM.voice_convert(vt / "in.wav", vref, vt / "out.wav", vsteps, None, lambda f: progress(0.95 + 0.04 * f, "Співаю вибраним голосом…"))
                    y, vsr = P.load_audio(Path(got["path"]), sr)
                    voc = np_stereo(y)
                    rms = float(np.sqrt(np.mean(voc ** 2)) + 1e-12)
                finally:
                    shutil.rmtree(vt, ignore_errors=True)
            voc = voc * min(4.0, 0.1 / rms)
            pk = float(np.max(np.abs(voc)))
            if pk > 0.95:
                voc *= 0.95 / pk
            tmp = d / "cache" / f"hybrid_{uuid.uuid4().hex[:6]}.wav"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(tmp), voc.T, sr)
            try:
                res = X.add_recording(Path(pid).name, tmp, -float(tm.get("pad") or 0), name, "vocals", False)
                pr = P.load_project(Path(pid).name)
                for t in pr["tracks"]:
                    if t["id"] == res["track"]:
                        t["sung"] = True
                P.save_project(pr)
            finally:
                tmp.unlink(missing_ok=True)
            progress(1.0, "Готово")
            return {**res, "song_url": "/api/song/file/" + out.name, "song_name": out.stem, "shift_ms": round(1000 * lag / sr), "score": score, "takes": len(outs), "lyrics": args["lyrics"]}
        finally:
            src.unlink(missing_ok=True)

    return _bg(run)


def _task_list() -> list[dict]:
    out = []
    for j in list(JOBS.values()):
        if j.id in HIDDEN_TASKS:
            continue
        t = ANALYSIS_TASKS.get(j.id)
        d = TM.public(t) if t is not None else {"id": j.id, "kind": "analysis", "title": TM.TITLES["analysis"], "created": j.started or time.time(), "cancellable": True}
        d.update(status=j.status, progress=round(j.progress, 4), stage=j.stage, error=j.error, pid=j.project_id, source="analysis")
        if j.title:
            d["detail"] = j.title
        out.append(d)
    for j in list(PROC_JOBS.values()):
        if isinstance(j, TM.Task) and not j.get("hidden"):
            out.append(TM.public(j))
    seen = {d["id"] for d in out}
    out += [dict(h, source="history") for h in TM.history() if h.get("id") not in seen]
    out.sort(key=lambda d: (d.get("status") not in TM.ACTIVE, -(d.get("created") or 0)))
    return out


@app.get("/api/tasks")
def tasks_list():
    items = _task_list()
    return jsonify({"tasks": items, "active": sum(1 for d in items if d.get("status") in TM.ACTIVE)})


@app.post("/api/tasks/<jid>/cancel")
def tasks_cancel(jid):
    j = JOBS.get(jid)
    if j is not None:
        j.cancel = True
        return jsonify({"ok": True})
    job = PROC_JOBS.get(jid)
    if not job or job.get("status") not in TM.ACTIVE:
        return jsonify({"ok": False, "error": "Задача вже завершилася."}), 404
    if not job.get("cancellable"):
        return jsonify({"ok": False, "error": "Цю задачу не можна скасувати."}), 400
    job["cancel"] = True
    dict.__setitem__(job, "stage", "Скасовую…")
    return jsonify({"ok": True})


@app.get("/api/events")
def events_list():
    try:
        since = int(request.args.get("since") or 0)
        limit = max(1, min(3000, int(request.args.get("limit") or 1000)))
    except ValueError:
        return jsonify({"error": "bad request"}), 400
    ev = TM.events_since(since, limit)
    return jsonify({"events": ev, "last": ev[-1]["seq"] if ev else since})


@app.get("/api/events/report")
def events_report():
    from flask import Response

    name = time.strftime("inkbeat-journal-%Y%m%d-%H%M%S.txt")
    return Response(TM.report(), mimetype="text/plain; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/tasks/clear")
def tasks_clear():
    TM.clear_history()
    for j in PROC_JOBS.values():
        if j.get("status") in TM.FINAL:
            dict.__setitem__(j, "hidden", True)
    for j in JOBS.values():
        if j.status in TM.FINAL:
            HIDDEN_TASKS.add(j.id)
    return jsonify({"ok": True})


@app.get("/api/process/<jid>")
def process_status(jid):
    j = PROC_JOBS.get(jid)
    if not j:
        abort(404)
    return jsonify(j)


@app.get("/api/project/<pid>/versions")
def project_versions(pid):
    return jsonify(PR.Versions(_pdir(pid)).meta)


@app.delete("/api/project/<pid>/version/<vid>")
def project_version_delete(pid, vid):
    PR.Versions(_pdir(pid)).delete(Path(vid).name)
    return jsonify({"ok": True})


@app.get("/api/project/<pid>/vpreview/<vid>")
def project_version_preview(pid, vid):
    f = _pdir(pid) / "versions" / f"{Path(vid).name}_preview.wav"
    if not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=3600)


@app.get("/api/project/<pid>/full/<sid>")
def project_full_audio(pid, sid):
    d = _pdir(pid)
    sid = Path(sid).name
    f = d / "versions" / f"{sid}.wav"
    if not f.exists():
        f = d / "stems" / f"{sid}.wav"
    if not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=0)


@app.get("/api/project/<pid>/mix")
def project_mix_get(pid):
    from .engine import recovery as RC

    from .engine import content as CT

    d = _pdir(pid)
    mix = RC.load_mix(d)
    try:
        if isinstance(mix, dict) and CT.refresh_mix(mix):
            RC.save_mix(d, mix)
    except Exception:
        pass
    return jsonify(mix)


@app.post("/api/project/<pid>/mix")
def project_mix_save(pid):
    d = _pdir(pid)
    from .engine import recovery as RC

    mix = request.get_json(force=True, silent=True)
    if not isinstance(mix, dict):
        return jsonify({"error": "Неправильні дані проєкту — зміни не записано."}), 400
    try:
        RC.save_mix(d, mix)
    except OSError as e:
        return jsonify({"error": f"Файл проєкту зайнятий або недоступний для запису ({e.__class__.__name__}: {e}). Можливо, його саме перевіряє антивірус або диск переповнений."}), 503
    try:
        X.maybe_auto_snapshot(d)
    except Exception:
        pass
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/render/clear")
def project_render_clear(pid):
    d = _pdir(pid) / "render"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/render")
def project_render_upload(pid):
    d = _pdir(pid) / "render"
    d.mkdir(parents=True, exist_ok=True)
    f = request.files["file"]
    name = P.slugify(request.form.get("name", "render")) + ".wav"
    f.save(d / name)
    return jsonify({"ok": True, "file": name})


def _lufs(y, sr):
    import numpy as np
    from scipy.signal import lfilter

    y = np.atleast_2d(y).astype(np.float64)
    if y.shape[0] == 1:
        y = np.vstack([y, y])
    f0, G, Q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    K = np.tan(np.pi * f0 / sr)
    Vh, Vb = 10 ** (G / 20), (10 ** (G / 20)) ** 0.4996667741545416
    a0 = 1 + K / Q + K * K
    b1 = [(Vh + Vb * K / Q + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q + K * K) / a0]
    a1 = [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    f0, Q = 38.13547087602444, 0.5003270373238773
    K = np.tan(np.pi * f0 / sr)
    a0 = 1 + K / Q + K * K
    b2, a2 = [1, -2, 1], [1, 2 * (K * K - 1) / a0, (1 - K / Q + K * K) / a0]
    z = lfilter(b2, a2, lfilter(b1, a1, y[:2], axis=1), axis=1) ** 2
    blk, hop = int(0.4 * sr), int(0.1 * sr)
    zs = np.array([z[:, s:s + blk].mean(axis=1).sum() for s in range(0, z.shape[1] - blk, hop)])
    if not len(zs):
        return -70.0
    L = lambda v: -0.691 + 10 * np.log10(v + 1e-12)
    g = zs[L(zs) > -70]
    if not len(g):
        return -70.0
    g = g[L(g) > L(g.mean()) - 10]
    return float(L(g.mean()))


@app.post("/api/project/<pid>/reference")
def project_reference_upload(pid):
    from .engine.jsonio import write_json

    d = _pdir(pid)
    f = request.files["file"]
    tmp = d / ("_ref_upload" + Path(f.filename or "ref.wav").suffix)
    f.save(tmp)
    try:
        y, sr = P.load_audio(tmp, 32000)
    finally:
        tmp.unlink(missing_ok=True)
    if y.shape[0] == 1:
        import numpy as np

        y = np.vstack([y, y])
    P.save_wav(d / "reference.wav", y[:2], sr, "PCM_16")
    info = {"name": Path(f.filename or "reference").stem, "lufs": round(_lufs(y, sr), 2), "duration": round(y.shape[1] / sr, 2)}
    write_json(d / "reference.json", info)
    return jsonify(info)


@app.get("/api/project/<pid>/reference")
def project_reference_info(pid):
    from .engine.jsonio import read_json

    return jsonify(read_json(_pdir(pid) / "reference.json") or {})


@app.get("/api/project/<pid>/reference/audio")
def project_reference_audio(pid):
    f = _pdir(pid) / "reference.wav"
    if not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=0)


@app.get("/api/project/<pid>/kit")
def project_kit(pid):
    _pdir(pid)
    try:
        return jsonify(P.get_kit(pid))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 500


@app.get("/api/project/<pid>/sample")
def project_sample(pid):
    if request.args.get("f", "").startswith("sb:"):
        from .engine import soundbank as SBK

        f = SBK.path(request.args["f"])
        if not f:
            abort(404)
        return send_file(f, mimetype="audio/wav", max_age=3600)
    if request.args.get("f", "").startswith("pack:"):
        from .engine import content as CT

        f = CT.file_path(request.args["f"])
        if not f:
            abort(404)
        return send_file(f, mimetype="audio/wav", max_age=3600)
    if request.args.get("f", "").startswith("lib:"):
        f = X.sample_path(request.args["f"])
        if not f:
            abort(404)
        return send_file(f, mimetype="audio/wav", max_age=3600)
    d = (_pdir(pid) / "samples").resolve()
    f = (d / request.args.get("f", "")).resolve()
    if d not in f.parents or not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=3600)


@app.get("/api/project/<pid>/guide")
def project_guide(pid):
    d = _pdir(pid)
    g = sorted((d / "export").rglob("*.html")) if (d / "export").exists() else []
    if not g:
        P.export(pid)
        g = sorted((d / "export").rglob("*.html"))
    if request.args.get("lang") == "en":
        from .engine import i18n as I18

        try:
            pj = P.load_project(pid)
            keep = I18.keep_names(pj, P.build(pid).get("tracks")) + [P.slugify(pj.get("title") or "")]
        except Exception:
            keep = []
        html = I18.tr_html(g[0].read_text(encoding="utf-8"), keep).replace('lang="uk"', 'lang="en"')
        return app.response_class(html, mimetype="text/html")
    return send_file(g[0], mimetype="text/html", max_age=0)


@app.get("/api/project/<pid>/mixdown/<fmt>")
def project_mixdown(pid, fmt):
    d = _pdir(pid)
    ex = d / "export"
    hits = sorted(ex.rglob(f"* - mix.{Path(fmt).name}")) if ex.exists() else []
    if not hits:
        abort(404)
    return send_file(hits[0], as_attachment=True, download_name=hits[0].name)


@app.get("/api/project/<pid>/midi")
def project_midi(pid):
    d = _pdir(pid)
    ex = d / "export"
    mids = sorted(ex.rglob("* - all tracks.mid")) if ex.exists() else []
    mix = d / "mix.json"
    if mids and mix.exists() and mix.stat().st_mtime > mids[0].stat().st_mtime:
        mids = []
    if not mids:
        P.export(pid)
        mids = sorted(ex.rglob("* - all tracks.mid"))
    return send_file(mids[0], as_attachment=True, download_name=mids[0].name)


@app.get("/api/library")
def library_get():
    return jsonify(X.library())


@app.post("/api/library/sample")
def library_sample_add():
    out, errs = [], []
    tmp = P.workspace() / "_uploads" / ("lib-" + uuid.uuid4().hex[:8])
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        for f in request.files.getlist("files"):
            name = Path(f.filename or "sample.wav").name
            dest = tmp / name
            f.save(dest)
            try:
                out.append(X.add_sample(dest, Path(name).stem))
            except Exception as e:
                errs.append(f"{name}: {_friendly(e)}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return jsonify({"added": out, "errors": errs, "library": X.library()})


@app.post("/api/library/analyze")
def library_analyze():
    try:
        return jsonify(X.analyze_library())
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 500


@app.get("/api/library/fit")
def library_fit():
    import io

    try:
        data = X.fit_sample(request.args.get("f", ""), float(request.args.get("factor", 1) or 1), float(request.args.get("semis", 0) or 0))
    except FileNotFoundError:
        abort(404)
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 500
    return send_file(io.BytesIO(data), mimetype="audio/wav", max_age=0)


@app.get("/api/library/sample/<path:name>")
def library_sample_get(name):
    f = X.sample_path("lib:" + Path(name).name)
    if not f:
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=3600)


@app.delete("/api/library/sample/<path:name>")
def library_sample_del(name):
    X.delete_sample(Path(name).name)
    return jsonify(X.library())


@app.post("/api/library/preset")
def library_preset_save():
    j = request.get_json(force=True)
    if not (j.get("name") or "").strip() or j.get("kind") not in ("synth", "fx", "chain", "template"):
        return jsonify({"error": "Потрібна назва пресету."}), 400
    X.save_preset(j["kind"], j["name"], j.get("data"))
    return jsonify(X.library())


@app.post("/api/library/preset/delete")
def library_preset_del():
    j = request.get_json(force=True)
    X.delete_preset(j.get("kind", ""), j.get("name", ""))
    return jsonify(X.library())


@app.get("/api/project/<pid>/recovery")
def recovery_info(pid):
    from .engine import recovery as RC

    return jsonify(RC.info(_pdir(pid)))


@app.post("/api/project/<pid>/recovery/ack")
def recovery_ack(pid):
    from .engine import recovery as RC

    RC.ack(_pdir(pid))
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/recovery/restore-prev")
def recovery_restore_prev(pid):
    from .engine import recovery as RC

    if not RC.restore_prev(_pdir(pid)):
        return jsonify({"error": "Попередньої версії немає."}), 404
    return jsonify({"ok": True})


@app.delete("/api/project/<pid>/recovery/damaged/<name>")
def recovery_damaged_del(pid, name):
    from .engine import recovery as RC

    return jsonify({"ok": RC.remove_damaged(_pdir(pid), name)})


@app.get("/api/project/<pid>/snapshots")
def snapshots_list(pid):
    return jsonify(X.snapshots(_pdir(pid)))


@app.post("/api/project/<pid>/snapshots")
def snapshots_add(pid):
    j = request.get_json(force=True) or {}
    r = X.snapshot(_pdir(pid), (j.get("label") or "").strip() or "Знімок", mix=j.get("mix") if isinstance(j.get("mix"), dict) else None)
    if not r:
        return jsonify({"error": "Ще немає змін, які можна зберегти."}), 400
    return jsonify(r)


@app.post("/api/project/<pid>/snapshots/<sid>/restore")
def snapshots_restore(pid, sid):
    if not X.restore_snapshot(_pdir(pid), sid):
        abort(404)
    P.build(pid)
    return jsonify({"ok": True})


@app.delete("/api/project/<pid>/snapshots/<sid>")
def snapshots_del(pid, sid):
    X.delete_snapshot(_pdir(pid), sid)
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/video")
def project_video(pid):
    d = _pdir(pid)
    f = request.files["file"]
    form = request.form
    tmpd = d / "cache" / "video_upload"
    tmpd.mkdir(parents=True, exist_ok=True)
    vc = form.get("vcodec", "")
    suf = {"h264": ".h264", "ivf": ".ivf"}.get(vc) or (".mp4" if "mp4" in (f.mimetype or "") or (f.filename or "").endswith(".mp4") else ".webm")
    tag = uuid.uuid4().hex[:8]
    src = tmpd / (tag + suf)
    f.save(src)
    af = None
    if request.files.get("audio"):
        af = tmpd / (tag + "_a.wav")
        request.files["audio"].save(af)
    num = lambda k, dv=0.0: float(form.get(k) or dv)

    def fn(prog):
        try:
            return VID.finish(pid, src, form.get("title") or "InkBeat", form.get("label") or "video", form.get("audio", "video"), af,
                              num("audio_start"), num("lead"), num("duration"), int(num("fps", 30)),
                              form.get("fade_in", "1") == "1", form.get("fade_out", "1") == "1", vc, prog)
        finally:
            src.unlink(missing_ok=True)
            if af is not None:
                af.unlink(missing_ok=True)

    return _job_thread(fn)


@app.post("/api/project/<pid>/cover")
def project_cover_upload(pid):
    d = _pdir(pid)
    f = request.files["file"]
    tmp = d / "cache" / ("cover-" + uuid.uuid4().hex[:6])
    f.save(tmp)
    try:
        return jsonify(VID.save_cover(Path(d).name, tmp))
    except Exception:
        return jsonify({"error": "Не вдалося відкрити зображення. Підійде JPG або PNG."}), 400
    finally:
        tmp.unlink(missing_ok=True)


@app.get("/api/project/<pid>/cover")
def project_cover_get(pid):
    f = VID.cover_path(Path(_pdir(pid)).name)
    if not f.exists():
        abort(404)
    return send_file(f, max_age=0)


@app.delete("/api/project/<pid>/cover")
def project_cover_del(pid):
    VID.cover_path(Path(_pdir(pid)).name).unlink(missing_ok=True)
    return jsonify({"ok": True})


@app.get("/api/project/<pid>/video/edit")
def project_video_edit_get(pid):
    return jsonify(VID.load_edit(Path(_pdir(pid)).name))


@app.post("/api/project/<pid>/video/edit")
def project_video_edit_save(pid):
    doc = request.get_json(silent=True)
    if not isinstance(doc, dict):
        raise ValueError("Некоректні дані відео")
    VID.save_edit(Path(_pdir(pid)).name, doc)
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/video/media")
def project_video_media_upload(pid):
    d = _pdir(pid)
    f = request.files["file"]
    tmp = d / "cache" / ("vm-" + uuid.uuid4().hex[:8])
    tmp.parent.mkdir(parents=True, exist_ok=True)
    f.save(tmp)
    try:
        return jsonify(VID.save_media(Path(d).name, tmp, f.filename or "file"))
    finally:
        tmp.unlink(missing_ok=True)


@app.get("/api/project/<pid>/video/media/<name>")
def project_video_media_get(pid, name):
    f = VID.media_dir(Path(_pdir(pid)).name) / Path(name).name
    if not f.exists():
        abort(404)
    return send_file(f, max_age=3600)


@app.get("/api/project/<pid>/video/file/<name>")
def project_video_file(pid, name):
    f = VID.out_dir(Path(_pdir(pid)).name) / Path(name).name
    if not f.exists():
        abort(404)
    return send_file(f, conditional=True)


@app.post("/api/project/<pid>/video/open")
def project_video_open(pid):
    _open_folder(VID.out_dir(Path(_pdir(pid)).name))
    return jsonify({"ok": True})


@app.get("/api/video/support")
def video_support():
    return jsonify({"ffmpeg": bool(VID.ffmpeg_exe())})


@app.get("/api/localfile")
def local_file():
    pth = Path(request.args.get("path", ""))
    ok = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aif", ".aiff", ".opus", ".jpg", ".jpeg", ".png", ".webp", ".zip", ".gif", ".mp4", ".webm", ".mov", ".m4v", ".ttf", ".otf", ".woff", ".woff2"}
    if request.remote_addr not in ("127.0.0.1", "::1") or pth.suffix.lower() not in ok or not pth.is_file():
        abort(404)
    return send_file(pth, conditional=True)


@app.get("/api/localdir")
def local_dir():
    d = Path(request.args.get("path", ""))
    if request.remote_addr not in ("127.0.0.1", "::1") or not d.is_dir():
        abort(404)
    ok = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aif", ".aiff", ".opus"}
    files = []
    for f in sorted(d.rglob("*")):
        if len(f.relative_to(d).parts) <= 3 and f.is_file() and f.suffix.lower() in ok and not f.name.startswith("."):
            files.append(str(f))
        if len(files) >= 64:
            break
    return jsonify({"files": files})


@app.post("/api/projects/new")
def projects_new():
    j = request.get_json(force=True, silent=True) or {}
    try:
        pid = X.create_empty(j.get("title", ""), float(j.get("bpm") or 120), int(j.get("bpb") or 4),
                             int(j.get("tonic") or 0), j.get("mode", "major"), int(j.get("bars") or 64))
    except Exception as e:
        return jsonify({"error": _friendly(e)}), 500
    return jsonify({"pid": pid})


@app.post("/api/project/<pid>/record")
def project_record(pid):
    d = _pdir(pid)
    f = request.files["file"]
    tmpd = d / "cache" / "rec_upload"
    tmpd.mkdir(parents=True, exist_ok=True)
    suf = Path(f.filename or "take.wav").suffix.lower()
    src = tmpd / (uuid.uuid4().hex[:8] + (suf if suf in (".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aif", ".aiff", ".opus") else ".wav"))
    f.save(src)
    form = request.form
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid)

    def work():
        try:
            job["result"] = X.add_recording(pid, src, float(form.get("start", 0)), form.get("name", ""),
                                            form.get("kind", "vocals"), form.get("transcribe", "1") == "1",
                                            progress=lambda x: job.__setitem__("progress", float(x)))
            job["status"] = "done"
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]
        finally:
            src.unlink(missing_ok=True)

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/project/<pid>/regen_track")
def project_regen_track(pid):
    from .engine import compose as CM
    from .engine import device as DV
    from .engine import extra_models as XM

    d = _pdir(pid)
    if XM.path("song") is None:
        return jsonify({"error": "Потрібен модуль «Створення пісень». Встановіть його: Налаштування → Додаткові модулі."}), 400
    f = request.files.get("file")
    if f is None:
        return jsonify({"error": "Не вдалося підготувати звук пісні для нової доріжки."}), 400
    tmpd = d / "cache" / "regen"
    tmpd.mkdir(parents=True, exist_ok=True)
    src = tmpd / (uuid.uuid4().hex[:8] + ".wav")
    f.save(src)
    form = request.form
    args = {k: form.get(k) for k in ("role", "desc", "style", "lyrics", "lang", "key", "seed", "steps", "strength")}
    args["bpm"] = float(form["bpm"]) if form.get("bpm") else None
    if form.get("tier"):
        tc = DV.tier_check(form["tier"])
        args["plan"] = tc["plan"]
        args["steps"] = args.get("steps") or tc["steps"]
    start = float(form.get("start") or 0)
    name = (form.get("name") or "").strip()[:60]

    def run(progress):
        try:
            r = CM.regen_track(args, src, tmpd, lambda x: progress(0.9 * x))
            out = Path(r["path"])
            try:
                res = X.add_recording(pid, out, start, name or r["role"], r["kind"], r["kind"] not in ("drums", "percussion"),
                                      progress=lambda x: progress(0.9 + 0.1 * x))
            finally:
                out.unlink(missing_ok=True)
            return {**res, "role": r["role"], "prompt": r["prompt"]}
        finally:
            src.unlink(missing_ok=True)

    return _bg(run)


@app.delete("/api/project/<pid>/track/<tid>")
def project_track_delete(pid, tid):
    _pdir(pid)
    if not X.delete_recording(pid, tid):
        return jsonify({"error": "Видаляти можна лише власні записи."}), 400
    return jsonify({"ok": True})


@app.post("/api/project/<pid>/transform")
def project_transform(pid):
    _pdir(pid)
    j = request.get_json(force=True) or {}
    job = P.Job(id=uuid.uuid4().hex[:10], inputs=[], mode="stems", model="6", title=None,
                transform={"pid": pid, "bpm": j.get("bpm"), "semis": int(j.get("semis", 0)),
                           "key_name": j.get("key_name"), "use_edits": bool(j.get("use_edits", True))})
    JOBS[job.id] = job
    ANALYSIS_TASKS[job.id] = TM.new(job.id, kind="analysis", title=job.title or None, status="queued", cancellable=True)
    job.say("У черзі…")
    QUEUE.put(job)
    return jsonify({"job_id": job.id})


@app.post("/api/project/<pid>/pitchmap")
def project_pitchmap(pid):
    from .engine import vocal as VO

    d = _pdir(pid)
    data = request.get_json(force=True) or {}
    V = PR.Versions(d)
    src = V.path(data.get("source")) if data.get("source") else d / "stems" / f"{data['base']}.wav"
    if not src.exists():
        abort(404)
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            job["result"] = VO.pitch_map(d, src, progress=_prog(job))
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@app.post("/api/report")
def make_report():
    j = request.get_json(force=True) or {}
    jobs = [x.public() for x in JOBS.values()] + [{k: v for k, v in x.items() if k != "result"} for x in PROC_JOBS.values()]
    dest = CARE.report(j.get("ui_errors") or [], jobs, j.get("note", ""))
    try:
        _open_folder(dest.parent)
    except Exception:
        pass
    return jsonify({"path": str(dest)})


def _job_thread(fn):
    jid = uuid.uuid4().hex[:10]
    job = _new_job(jid, cancellable=True)

    def work():
        try:
            job["result"] = fn(_prog(job))
            job["status"] = "done"
        except JobCancelled:
            job["status"] = "cancelled"
            job["error"] = "Скасовано."
        except Exception as e:
            job["status"] = "error"
            job["error"] = _friendly(e) if not isinstance(e, (ValueError, RuntimeError)) else str(e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


def _incoming_file(kind):
    if request.files.get("file"):
        f = request.files["file"]
        tmpd = P.workspace() / "_uploads"
        tmpd.mkdir(parents=True, exist_ok=True)
        dest = tmpd / f"{kind}-{uuid.uuid4().hex[:8]}.zip"
        f.save(dest)
        return dest, True
    j = request.get_json(force=True, silent=True) or {}
    pth = Path(j.get("path", ""))
    if not pth.is_file():
        abort(400)
    return pth, False


@app.get("/api/update/info")
def update_info():
    return jsonify({"current": P.VERSION, "prefs": UPD.prefs(), "repo": UPD.source()["repo"], "platform": sys.platform})


@app.post("/api/update/check")
def update_check():
    j = request.get_json(force=True, silent=True) or {}
    return jsonify(UPD.check(force=bool(j.get("force"))))


@app.post("/api/update/prefs")
def update_prefs():
    j = request.get_json(force=True, silent=True) or {}
    p = UPD.save_prefs(j)
    return jsonify({"prefs": p, "repo": UPD.source()["repo"]})


@app.post("/api/update/install")
def update_install():
    return _job_thread(UPD.install)


UI_STATE = Path.home() / ".inkbeat" / "ui.json"


@app.get("/api/ui_state")
def ui_state_get():
    from .engine.jsonio import read_json

    d = read_json(UI_STATE, None)
    return jsonify(d if isinstance(d, dict) and isinstance(d.get("keys"), dict) else {"stamp": 0, "keys": {}})


@app.post("/api/ui_state")
def ui_state_set():
    from .engine.jsonio import write_json

    data = request.get_json(force=True, silent=True) or {}
    keys = data.get("keys")
    if not isinstance(keys, dict):
        return jsonify({"error": "Неправильні налаштування."}), 400
    clean = {str(k): v for k, v in keys.items() if str(k).startswith("inkbeat.") and isinstance(v, str) and len(v) < 400000}
    UI_STATE.parent.mkdir(parents=True, exist_ok=True)
    write_json(UI_STATE, {"stamp": float(data.get("stamp") or 0), "keys": clean})
    return jsonify({"ok": True})


@app.get("/api/integrity")
def integrity_check():
    from .engine import integrity

    return jsonify(integrity.check(deep=request.args.get("deep") == "1"))


@app.post("/api/integrity/repair")
def integrity_repair():
    return _job_thread(lambda prog: UPD.install(prog, repair=True))


@app.post("/api/update")
def update_app():
    src, tmp = _incoming_file("upd")

    def fn(prog):
        try:
            return CARE.update_from_zip(src, prog)
        finally:
            if tmp:
                src.unlink(missing_ok=True)

    return _job_thread(fn)


@app.get("/api/project/<pid>/archive")
def project_archive(pid):
    d = _pdir(pid)
    p = P.load_project(pid)
    tmpd = P.workspace() / "_uploads"
    tmpd.mkdir(parents=True, exist_ok=True)
    for old in tmpd.glob("arc-*.zip"):
        old.unlink(missing_ok=True)
    dest = tmpd / f"arc-{uuid.uuid4().hex[:6]}.zip"
    CARE.archive(d.name, dest)
    return send_file(dest, as_attachment=True, download_name=f"{P.slugify(p['title'])}.inkbeat.zip", mimetype="application/zip")


@app.post("/api/projects/import")
def projects_import():
    src, tmp = _incoming_file("imp")

    def fn(prog):
        try:
            pid = CARE.import_archive(src)
            P.build(pid)
            return {"pid": pid}
        finally:
            if tmp:
                src.unlink(missing_ok=True)

    return _job_thread(fn)


@app.post("/api/project/<pid>/duplicate")
def project_duplicate(pid):
    d = _pdir(pid)
    j = request.get_json(force=True, silent=True) or {}
    npid = CARE.duplicate(d.name, j.get("title"))
    P.build(npid)
    return jsonify({"pid": npid})



@app.get("/api/vst")
def vst_list():
    from .engine import vst as VST

    return jsonify(VST.plugins())


@app.post("/api/vst/scan")
def vst_scan():
    from .engine import vst as VST

    force = bool((request.get_json(force=True, silent=True) or {}).get("force"))
    return _job_thread(lambda prog: VST.scan(prog, force))


@app.post("/api/vst/folders")
def vst_folders():
    from .engine import vst as VST

    j = request.get_json(force=True) or {}
    c = VST.config()
    f = (j.get("folder") or "").strip()
    if j.get("remove"):
        c["folders"] = [x for x in c["folders"] if x != f]
    elif f and f not in c["folders"]:
        if not Path(f).exists():
            return jsonify({"error": "Папку не знайдено."}), 400
        c["folders"].append(f)
    VST.save_config(c)
    return jsonify(VST.plugins())


@app.get("/api/phrases")
def phrases_status():
    from .engine import phrases as PH

    return jsonify(PH.status())


@app.post("/api/phrases/line")
def phrases_line():
    from .engine.arranger import phrase as PX

    data = request.get_json(force=True, silent=True) or {}
    try:
        float(data["bpm"]), int(data["key"]), str(data["id"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Немає даних про фразу."}), 400
    return _job_thread(lambda prog: PX.line(data))


@app.post("/api/phrases/match")
def phrases_match():
    from .engine import phrases as PH

    data = request.get_json(force=True, silent=True) or {}
    rows = PH.rows()
    try:
        hero, bpm, seed = rows[str(data["hero"])], float(data["bpm"]), int(data.get("seed") or 1)
        ids = [str(g) for g in data.get("genres") or []][:3]
        got = PH.beats_for(ids, bpm, seed, bool(data.get("authors"))) if data.get("drums") else PH.match(hero, bpm, int(data["key"]) % 12, str(data.get("mode")), seed, ids, bool(data.get("authors")), True)
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Немає даних про фразу."}), 400
    return jsonify({"rows": [{"id": i, "name": rows[i]["name"], "user": rows[i]["user"], "inst": PH.INST[rows[i]["inst"]][0], "need": rows[i]["lic"] == "by"} for i in got if i not in set(map(str, data.get("skip") or []))]})


@app.post("/api/phrases/credits")
def phrases_credits():
    from .engine import phrases as PH

    rows = PH.rows()
    got = [PH.credit(str(i)) for i in dict.fromkeys((request.get_json(force=True, silent=True) or {}).get("ids") or []) if str(i) in rows]
    return jsonify({"rows": got, "text": PH.credits_text(got)})


@app.post("/api/phrases/mine")
def phrases_mine():
    from .engine import phrases as PH

    data = request.get_json(force=True, silent=True) or {}
    have = list(PH.mine()["folders"])
    f = str(data.get("folder") or "").strip()
    if data.get("remove"):
        have = [x for x in have if x != f]
    elif f:
        if not Path(f).is_dir():
            return jsonify({"error": "Папку не знайдено."}), 400
        have = list(dict.fromkeys(have + [f]))
    return _job_thread(lambda prog: PH.learn(have, prog))


@app.post("/api/phrases/all")
def phrases_all():
    from .engine import phrases as PH

    def work(prog):
        rows = list(PH.catalog()["rows"])
        bad = 0
        for k, i in enumerate(rows):
            prog(k / max(1, len(rows)))
            try:
                PH.raw(i)
            except RuntimeError:
                bad += 1
                if bad > 8:
                    raise
        return PH.status()

    return _job_thread(work)


@app.get("/api/plugins/free")
def plugins_free():
    from .engine import plugstore as PS

    return jsonify(PS.status())


@app.post("/api/plugins/free/<key>/<act>")
def plugins_free_act(key, act):
    from .engine import plugstore as PS

    if key not in PS.CATALOG or act not in ("install", "remove"):
        abort(404)
    if act == "remove":
        try:
            return jsonify(PS.remove(key))
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 400
    if not PS.supported():
        return jsonify({"error": "Автоматичне встановлення плагінів працює лише у Windows."}), 400
    return _job_thread(lambda prog: PS.install(key, prog))


@app.get("/api/plugins/patches")
def plugins_patches():
    from .engine import plugstore as PS

    return jsonify({"groups": PS.patches()})


@app.post("/api/plugins/sample")
def plugins_sample():
    from .engine import plugstore as PS

    j = request.get_json(force=True, silent=True) or {}
    return _job_thread(lambda prog: PS.sample(str(j.get("path") or ""), j.get("name"), j.get("state"), PS.safe_title(j.get("title")), j.get("patch"), prog))


@app.post("/api/vst/edit")
def vst_edit():
    from .engine import vst as VST

    j = request.get_json(force=True) or {}
    return _job_thread(lambda prog: VST.edit(j["path"], j.get("name"), j.get("state")))


@app.post("/api/project/<pid>/vstrender")
def vst_render(pid):
    from .engine import vst as VST

    d = _pdir(pid)
    j = request.get_json(force=True) or {}

    def fn(prog):
        import soundfile as sf

        prog(0.1)
        notes = [n for n in j.get("notes", []) if n[0] + n[1] > 0]
        shift = min([0.0] + [n[0] for n in notes])
        notes = [[n[0] - shift, n[1], n[2], n[3]] for n in notes]
        y = VST.render_notes(j["path"], j.get("name"), j.get("state"), notes, float(j.get("duration", 60)) - shift)
        prog(0.7)
        tmpf = d / "cache" / f"vst_{uuid.uuid4().hex[:6]}.wav"
        sf.write(str(tmpf), y.T, 44100, subtype="FLOAT")
        try:
            return X.add_recording(pid, tmpf, shift, j.get("track_name") or "VST", j.get("kind") or "other", False)
        finally:
            tmpf.unlink(missing_ok=True)

    return _job_thread(fn)


from .forensic_api import register as _forensic_register

_forensic_register(app, _friendly, _open_folder)
