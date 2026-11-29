from __future__ import annotations

import io
import threading
import time
import traceback
import uuid
from pathlib import Path

from flask import Blueprint, abort, jsonify, request, send_file

bp = Blueprint("forensic", __name__, url_prefix="/api/forensic")
JOBS: dict = {}
_ENV = {"friendly": str, "open_folder": None}


def _S():
    from .engine.forensic import session as S

    return S


def _err(e, code=400):
    return jsonify({"error": _ENV["friendly"](e)}), code


def _body():
    return request.get_json(force=True, silent=True) or {}


def _job(fn, kind="", sid=None):
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "kind": kind, "sid": sid, "status": "running", "progress": 0.0, "stage": "", "result": None, "error": None, "cancel": False,
           "started": time.time()}
    JOBS[jid] = job
    for k in [k for k, v in JOBS.items() if v["status"] != "running" and time.time() - v["started"] > 3600]:
        JOBS.pop(k, None)

    def prog(f, stage=None):
        job["progress"] = float(max(0.0, min(1.0, f)))
        if stage:
            job["stage"] = stage

    def work():
        from .engine.forensic.detect import Cancelled

        try:
            job["result"] = _S().clean(fn(prog, lambda: job["cancel"]))
            job["status"] = "done"
            job["progress"] = 1.0
        except Cancelled:
            job["status"] = "cancelled"
        except Exception as e:
            job["status"] = "error"
            job["error"] = _ENV["friendly"](e)
            job["trace"] = traceback.format_exc()[-1500:]

    threading.Thread(target=work, daemon=True).start()
    return jsonify({"job": jid})


@bp.get("/job/<jid>")
def job_get(jid):
    j = JOBS.get(jid)
    if not j:
        abort(404)
    return jsonify({k: v for k, v in j.items() if k != "trace"})


@bp.post("/job/<jid>/cancel")
def job_cancel(jid):
    j = JOBS.get(jid)
    if j:
        j["cancel"] = True
    return jsonify({"ok": True})


@bp.get("/sessions")
def sessions():
    return jsonify(_S().listing())


@bp.post("/sessions")
def session_new():
    S = _S()
    return jsonify(S.public(S.create(_body().get("title"))))


@bp.get("/s/<sid>")
def session_get(sid):
    S = _S()
    try:
        return jsonify(S.public(S.load(sid)))
    except Exception as e:
        return _err(e, 404)


@bp.patch("/s/<sid>")
def session_patch(sid):
    S = _S()
    try:
        return jsonify(S.public(S.settings_patch(sid, _body())))
    except Exception as e:
        return _err(e)


@bp.delete("/s/<sid>")
def session_delete(sid):
    _S().delete(sid)
    return jsonify({"ok": True})


@bp.post("/s/<sid>/add")
def session_add(sid):
    S = _S()
    if request.files:
        up = S.sdir(sid) / "uploads" / uuid.uuid4().hex[:8]
        up.mkdir(parents=True, exist_ok=True)
        paths = []
        for f in request.files.getlist("files"):
            name = Path(f.filename or "audio.wav").name
            dst = up / name
            f.save(dst)
            paths.append(str(dst))
        data = {"paths": paths}
    else:
        data = _body()
    if data.get("project"):
        return _job(lambda prog, cancel: S.add_project(sid, data["project"], data.get("sources"), data.get("only"), prog, cancel), "add", sid)
    paths = [p for p in data.get("paths") or [] if p]
    if not paths:
        return jsonify({"error": "Не вибрано файлів."}), 400
    return _job(lambda prog, cancel: S.add_files(sid, paths, data.get("kinds"), prog, cancel), "add", sid)


@bp.patch("/s/<sid>/t/<tid>")
def track_patch(sid, tid):
    try:
        return jsonify(_S().patch_track(sid, tid, _body()))
    except Exception as e:
        return _err(e)


@bp.delete("/s/<sid>/t/<tid>")
def track_delete(sid, tid):
    _S().remove_track(sid, tid)
    return jsonify({"ok": True})


@bp.post("/s/<sid>/analyze")
def analyze(sid):
    d = _body()
    return _job(lambda prog, cancel: _S().analyze(sid, d.get("tracks"), prog, cancel, bool(d.get("force"))), "analyze", sid)


@bp.get("/s/<sid>/t/<tid>/analysis")
def analysis(sid, tid):
    try:
        v = request.args.get("v")
        a = _S().get_analysis(sid, tid, int(v) if v not in (None, "") else None)
        return jsonify(a or {})
    except Exception as e:
        return _err(e)


def _audio_for(S, s, t, v):
    if v == "cand":
        if not t.get("pending"):
            raise ValueError("Немає кандидата автовідновлення.")
        return S.candidate_audio(s, t)
    return S.audio(s, t, None if v in (None, "", "cur") else int(v))


@bp.get("/s/<sid>/t/<tid>/audio")
def audio(sid, tid):
    S = _S()
    try:
        s = S.load(sid)
        t = S.track(s, tid)
        v = request.args.get("v")
        if v == "orig" and t.get("orig"):
            f = S.sdir(sid) / t["orig"]
            if f.exists():
                return send_file(f, max_age=0, conditional=True)
        if v == "cand":
            if not t.get("pending"):
                abort(404)
            return send_file(S.sdir(sid) / t["pending"]["file"], mimetype="audio/wav", max_age=0, conditional=True)
        f = S.vfile(s, t, None if v in (None, "", "cur") else int(v))
        return send_file(f, mimetype="audio/wav", max_age=0, conditional=True)
    except ValueError as e:
        return _err(e, 404)


@bp.get("/s/<sid>/t/<tid>/diff")
def diff(sid, tid):
    S = _S()
    try:
        import soundfile as sf

        a, b = request.args.get("a", "0"), request.args.get("b", "cur")
        s = S.load(sid)
        t = S.track(s, tid)
        a = a if a == "cand" else (t["cur"] if a == "cur" else int(a))
        b = b if b == "cand" else (t["cur"] if b == "cur" else int(b))
        d, sr, info = S.diff_audio(sid, tid, a, b)
        buf = io.BytesIO()
        sf.write(buf, d.T, sr, subtype="FLOAT", format="WAV")
        buf.seek(0)
        r = send_file(buf, mimetype="audio/wav", max_age=0)
        r.headers["X-Diff-Residual-Db"] = f"{info.get('residual_db', 0):.2f}"
        return r
    except Exception as e:
        return _err(e)


@bp.get("/s/<sid>/preview/<pid>/<which>")
def preview_audio(sid, pid, which):
    S = _S()
    if which not in ("a", "b", "d"):
        abort(404)
    f = S.sdir(sid) / "preview" / f"{Path(pid).name}_{which}.wav"
    if not f.exists():
        abort(404)
    return send_file(f, mimetype="audio/wav", max_age=0)


@bp.get("/s/<sid>/t/<tid>/spec")
def spec(sid, tid):
    S = _S()
    from .engine.forensic import spectro as SP

    a = request.args
    try:
        s = S.load(sid)
        t = S.track(s, tid)
        v = a.get("v", "cur")
        y, sr = _audio_for(S, s, t, v)
        mode = a.get("mode", "spec")
        yb = None
        if mode == "diff":
            vb = a.get("vb", "0")
            yb, _ = _audio_for(S, s, t, vb)
        t0 = float(a.get("t0", 0))
        t1 = float(a.get("t1", t["duration"]))
        w, h = int(float(a.get("w", 1200))), int(float(a.get("h", 400)))
        scale = a.get("scale", "log")
        fmin = float(a["fmin"]) if a.get("fmin") else None
        fmax = float(a["fmax"]) if a.get("fmax") else None
        ch = a.get("ch", "mix")
        rng = float(a.get("rng", 100))
        ver = t["cur"] if v in ("cur", "", None) else v
        key = f"{sid}:{tid}:{ver}:{a.get('vb', '')}:{t0:.4f}:{t1:.4f}:{w}:{h}:{scale}:{mode}:{fmin}:{fmax}:{ch}:{rng}:{t.get('pending', {}) and t['pending'].get('t')}"
        png = SP.render(key, y, sr, t0, t1, w, h, scale, mode, fmin, fmax, ch, rng, yb)
        return send_file(io.BytesIO(png), mimetype="image/png", max_age=0)
    except Exception as e:
        return _err(e)


@bp.get("/s/<sid>/t/<tid>/wave")
def wave(sid, tid):
    S = _S()
    from .engine.forensic import spectro as SP

    a = request.args
    try:
        s = S.load(sid)
        t = S.track(s, tid)
        y, sr = _audio_for(S, s, t, a.get("v", "cur"))
        return jsonify(SP.wave(y, sr, float(a.get("t0", 0)), float(a.get("t1", t["duration"])), int(float(a.get("w", 1200)))))
    except Exception as e:
        return _err(e)


@bp.get("/s/<sid>/t/<tid>/probe")
def probe(sid, tid):
    S = _S()
    from .engine.forensic import spectro as SP

    a = request.args
    try:
        s = S.load(sid)
        t = S.track(s, tid)
        y, sr = _audio_for(S, s, t, a.get("v", "cur"))
        return jsonify(SP.probe(y, sr, float(a.get("t", 0)), float(a.get("f", 1000)), a.get("ch", "mix")))
    except Exception as e:
        return _err(e)


@bp.get("/s/<sid>/t/<tid>/overview")
def overview(sid, tid):
    S = _S()
    from .engine.forensic import spectro as SP

    try:
        s = S.load(sid)
        t = S.track(s, tid)
        y, sr = _audio_for(S, s, t, request.args.get("v", "cur"))
        png = SP.overview_png(y, sr, int(float(request.args.get("w", 800))), int(float(request.args.get("h", 60))))
        return send_file(io.BytesIO(png), mimetype="image/png", max_age=0)
    except Exception as e:
        return _err(e)


@bp.get("/algos")
def algos():
    from .engine.forensic import autorepair as AR
    from .engine.forensic import restore as R

    return jsonify(_S().clean({"algos": R.public_list(), "modes": AR.MODES}))


@bp.post("/s/<sid>/process")
def process(sid):
    d = _body()
    tids = d.get("tracks") or []
    if not tids:
        return jsonify({"error": "Не вибрано доріжку."}), 400
    return _job(lambda prog, cancel: _S().process(sid, tids, d["algo"], d.get("params") or {}, d.get("sels"), prog, cancel, d.get("label")), "process", sid)


@bp.post("/s/<sid>/preview")
def preview(sid):
    d = _body()
    return _job(lambda prog, cancel: _S().preview(sid, d["track"], d["algo"], d.get("params") or {}, d.get("sel"), d.get("t0"), d.get("t1")), "preview", sid)


@bp.post("/s/<sid>/undo")
def undo(sid):
    return jsonify(_S().undo(sid))


@bp.post("/s/<sid>/redo")
def redo(sid):
    return jsonify(_S().redo(sid))


@bp.post("/s/<sid>/t/<tid>/version")
def version(sid, tid):
    try:
        return jsonify(_S().set_version(sid, tid, int(_body().get("v", 0))))
    except Exception as e:
        return _err(e)


@bp.post("/s/<sid>/t/<tid>/remove_op")
def remove_op(sid, tid):
    i = int(_body().get("index", -1))
    return _job(lambda prog, cancel: _S().remove_op(sid, tid, i, prog, cancel), "remove_op", sid)


@bp.get("/s/<sid>/chains")
def chains(sid):
    return jsonify(_S().chains(sid))


@bp.post("/s/<sid>/chains")
def chain_save(sid):
    d = _body()
    S = _S()
    try:
        ops = d.get("ops")
        if ops is None and d.get("track"):
            s = S.load(sid)
            t = S.track(s, d["track"])
            ops = [dict(o, sel=None) for o in next(x for x in t["versions"] if x["v"] == t["cur"])["ops"] if not o.get("sel")]
        if not ops:
            return jsonify({"error": "Ланцюжок порожній: застосуйте хоча б одну обробку до всієї доріжки."}), 400
        return jsonify(S.save_chain(sid, str(d.get("name") or "Ланцюжок")[:60], ops))
    except Exception as e:
        return _err(e)


@bp.post("/s/<sid>/chains/apply")
def chain_apply(sid):
    d = _body()
    return _job(lambda prog, cancel: _S().apply_chain(sid, d.get("tracks") or [], d["name"], prog, cancel), "chain", sid)


@bp.post("/s/<sid>/auto/plan")
def auto_plan(sid):
    d = _body()
    try:
        return jsonify(_S().auto_plan(sid, d["track"], d.get("mode", "gentle")))
    except Exception as e:
        return _err(e)


@bp.post("/s/<sid>/auto/run")
def auto_run(sid):
    d = _body()
    return _job(lambda prog, cancel: _S().auto_run(sid, d.get("tracks") or [], d.get("mode", "gentle"), d.get("steps"), prog, cancel), "auto", sid)


@bp.get("/s/<sid>/t/<tid>/pending")
def pending(sid, tid):
    return jsonify(_S().pending_report(sid, tid) or {})


@bp.post("/s/<sid>/t/<tid>/accept")
def accept(sid, tid):
    try:
        return jsonify(_S().accept(sid, tid))
    except Exception as e:
        return _err(e)


@bp.post("/s/<sid>/t/<tid>/reject")
def reject(sid, tid):
    return jsonify(_S().reject(sid, tid))


@bp.post("/s/<sid>/accept_all")
def accept_all(sid):
    d = _body()
    return _job(lambda prog, cancel: _S().accept_all(sid, d.get("tracks")), "accept_all", sid)


@bp.post("/s/<sid>/reject_all")
def reject_all(sid):
    try:
        return jsonify(_S().reject_all(sid, _body().get("tracks")))
    except Exception as e:
        return _err(e)


@bp.post("/s/<sid>/t/<tid>/compare")
def compare(sid, tid):
    d = _body()
    S = _S()

    def fn(prog, cancel):
        s = S.load(sid)
        t = S.track(s, tid)
        a = d.get("a", 0)
        b = d.get("b", "cur")
        a = t["cur"] if a == "cur" else a
        b = t["cur"] if b == "cur" else b
        return S.compare_versions(sid, tid, a if a == "cand" else int(a), b if b == "cand" else int(b))

    return _job(fn, "compare", sid)


@bp.get("/s/<sid>/t/<tid>/levels")
def levels(sid, tid):
    S = _S()
    try:
        v = request.args.get("v", "cur")
        s = S.load(sid)
        t = S.track(s, tid)
        v = v if v == "cand" else (t["cur"] if v == "cur" else int(v))
        return jsonify(S.levels(sid, tid, v))
    except Exception as e:
        return _err(e)


@bp.post("/s/<sid>/export")
def export(sid):
    d = _body()
    from .engine.forensic import export as EX

    return _job(lambda prog, cancel: EX.export(sid, d, prog, cancel), "export", sid)


@bp.post("/s/<sid>/to_project")
def to_project(sid):
    d = _body()
    from .engine.forensic import export as EX

    return _job(lambda prog, cancel: EX.to_project(sid, d.get("tracks"), prog), "to_project", sid)


@bp.post("/s/<sid>/report")
def report(sid):
    d = _body()
    from .engine.forensic import report as RP

    return _job(lambda prog, cancel: RP.build(sid, d.get("format", "html"), d.get("tracks"), d.get("folder"), d.get("lang")), "report", sid)


@bp.get("/s/<sid>/file")
def session_file(sid):
    S = _S()
    p = Path(request.args.get("path", ""))
    try:
        p = p.resolve()
        root = S.sdir(sid).resolve()
        if root not in p.parents:
            abort(403)
    except (OSError, ValueError):
        abort(400)
    if not p.exists():
        abort(404)
    return send_file(p, as_attachment=request.args.get("dl") == "1", max_age=0)


@bp.post("/s/<sid>/open")
def open_folder(sid):
    S = _S()
    d = _body()
    p = Path(d.get("path") or S.sdir(sid))
    try:
        p = p.resolve()
    except OSError:
        abort(400)
    if not p.exists():
        return jsonify({"error": "Папку не знайдено."}), 404
    if _ENV["open_folder"]:
        _ENV["open_folder"](p if p.is_dir() else p.parent)
    return jsonify({"ok": True})


@bp.get("/system")
def system():
    S = _S()
    from .engine.forensic import system as SY

    try:
        return jsonify(SY.info(S.root()))
    except Exception as e:
        return _err(e, 500)


@bp.delete("/models/<name>")
def model_delete(name):
    from .engine.forensic import system as SY

    try:
        return jsonify(SY.delete_model(name))
    except Exception as e:
        return _err(e)


def register(app, friendly, open_folder):
    _ENV["friendly"] = friendly
    _ENV["open_folder"] = open_folder
    app.register_blueprint(bp)
