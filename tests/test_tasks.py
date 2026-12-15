import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
if not os.environ.get("INKBEAT_TEST_HOME"):
    import atexit
    import shutil

    _TMP_HOME = tempfile.mkdtemp(prefix="inkbeat_tasks_")
    atexit.register(shutil.rmtree, _TMP_HOME, True)
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or _TMP_HOME
os.environ["USERPROFILE"] = os.environ["HOME"]

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def _wait(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_task_lifecycle_history_and_recovery(tmp_path, monkeypatch):
    from app.engine import tasks as TM

    monkeypatch.setattr(TM, "home", lambda: tmp_path)
    seen = []
    TM.on_change(lambda job, prev, st: seen.append((job["id"], prev, st)))
    a = TM.new("a1", kind="project_accomp", pid="p1", cancellable=True)
    assert a["title"] == "Супровід" and a["status"] == "running" and a["created"] and a["finished"] is None
    d = json.loads(TM.history_path().read_text(encoding="utf-8"))
    assert "a1" in d["active"] and d["history"] == []
    a["progress"] = 1.0
    a["status"] = "done"
    assert a["finished"] and ("a1", "running", "done") in seen
    d = json.loads(TM.history_path().read_text(encoding="utf-8"))
    assert d["active"] == {} and d["history"][0]["id"] == "a1" and d["history"][0]["pid"] == "p1"
    assert "result" not in d["history"][0]
    TM.new("b2", kind="arrange_generate")
    lost = TM.recover()
    assert [x["id"] for x in lost] == ["b2"]
    h = TM.history()
    assert h[0]["id"] == "b2" and h[0]["status"] == "interrupted" and h[0]["error"]
    assert TM.recover() == []
    for i in range(TM.HISTORY_LIMIT + 5):
        TM.new(f"x{i}")["status"] = "error"
    assert len(TM.history()) == TM.HISTORY_LIMIT
    TM.clear_history()
    assert TM.history() == []
    unknown = TM.new("u1", kind="something_new")
    assert unknown["title"] == "Обробка"


def test_task_api_cancel_and_clear(tmp_path, monkeypatch):
    from app.engine import tasks as TM

    monkeypatch.setattr(TM, "home", lambda: tmp_path)
    import app.server as S

    gate = threading.Event()

    def slow(tick):
        while not gate.is_set():
            tick(0.4, "Працюю")
            time.sleep(0.01)
        return 1

    with S.app.test_request_context("/api/project/proj42/accomp", method="POST"):
        r = S._bg(slow)
        jid = r.get_json()["job"]
    with S.app.test_request_context("/api/project/proj42/slice", method="POST"):
        plain = S._new_job("plain1")
    c = S.app.test_client()
    c.get("/", headers=HOST)
    j = c.get("/api/tasks", headers=OWN).get_json()
    ids = {d["id"]: d for d in j["tasks"]}
    assert j["active"] >= 2
    t = ids[jid]
    assert t["title"] == "Супровід" and t["pid"] == "proj42" and t["cancellable"] is True and t["status"] == "running"
    assert _wait(lambda: S.PROC_JOBS[jid].get("stage") == "Працюю")
    assert ids["plain1"]["title"] == "Нарізка семплів" and ids["plain1"]["cancellable"] is False
    assert c.post("/api/tasks/plain1/cancel", headers=OWN).status_code == 400
    assert c.post(f"/api/tasks/{jid}/cancel", headers=OWN).get_json()["ok"] is True
    assert _wait(lambda: S.PROC_JOBS[jid]["status"] == "cancelled")
    assert c.post(f"/api/tasks/{jid}/cancel", headers=OWN).status_code == 404
    plain["status"] = "done"
    h = {d["id"] for d in TM.history()}
    assert {jid, "plain1"} <= h
    j = c.get("/api/tasks", headers=OWN).get_json()
    st = {d["id"]: d["status"] for d in j["tasks"]}
    assert st[jid] == "cancelled" and st["plain1"] == "done"
    assert c.post("/api/tasks/clear", headers=OWN).get_json()["ok"]
    j = c.get("/api/tasks", headers=OWN).get_json()
    left = {d["id"] for d in j["tasks"]}
    assert jid not in left and "plain1" not in left
    assert S.PROC_JOBS[jid]["status"] == "cancelled"
    assert c.get(f"/api/process/{jid}", headers=OWN).status_code == 200
    gate.set()


def test_ui_wiring():
    ui = ROOT / "app" / "ui"
    idx = (ui / "index.html").read_text(encoding="utf-8")
    assert idx.index("/ui/app.js") < idx.index("/ui/tasks.js")
    js = (ui / "tasks.js").read_text(encoding="utf-8")
    assert "/api/tasks" in js and "//" not in js.replace("://", "") and "/*" not in js
    run = (ROOT / "run.py").read_text(encoding="utf-8")
    assert run.count("    recover_tasks(server_mod)\n    app.run(") == 2


def test_formerly_blocking_jobs_are_cancellable(monkeypatch):
    from app.engine import album as AL
    from app.server import app

    def slow(pids, data, progress):
        for i in range(400):
            progress(i / 400)
            time.sleep(0.01)
        return {"ok": True}

    monkeypatch.setattr(AL, "build", slow)
    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.post("/api/album/build", json={"pids": []}, headers=OWN)
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    jid = r.get_json()["job"]
    assert _wait(lambda: c.get(f"/api/process/{jid}", headers=OWN).get_json()["progress"] > 0)
    lst = c.get("/api/tasks", headers=OWN).get_json()["tasks"]
    me = next(d for d in lst if d["id"] == jid)
    assert me["cancellable"] is True and me["idle"] < 5
    assert c.post(f"/api/tasks/{jid}/cancel", headers=OWN).get_json()["ok"]
    assert _wait(lambda: c.get(f"/api/process/{jid}", headers=OWN).get_json()["status"] == "cancelled")


def test_task_idle_tracks_progress(tmp_path, monkeypatch):
    from app.engine import tasks as TM

    monkeypatch.setattr(TM, "home", lambda: tmp_path)
    t = TM.new("idle1", kind="x", cancellable=True)
    dict.__setitem__(t, "moved", time.time() - 300)
    assert TM.public(t)["idle"] >= 299
    t["progress"] = 0.5
    assert TM.public(t)["idle"] < 2
    t["status"] = "done"
    assert "idle" not in TM.public(t)
