import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_console_")
os.environ["USERPROFILE"] = os.environ["HOME"]

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}
UI = ROOT / "app" / "ui"


def _wait(cond, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_sanitize_hides_user_paths_and_secrets():
    from app.engine import tasks as TM

    home = str(Path(os.path.expanduser("~")))
    s = TM.sanitize(f"Не знайдено {home}/Music/пісня.wav; C:\\Users\\Yura\\Desktop\\x.wav /home/yura/a token=abc123 password: qwerty")
    assert home not in s and "Yura" not in s and "yura" not in s and "abc123" not in s and "qwerty" not in s
    assert "~/Music/пісня.wav" in s and "C:\\Users\\…" in s and "token=***" in s
    assert TM.sanitize("Помилка\nTraceback (most recent call last):\n  File x") == "Помилка"
    assert len(TM.sanitize("x" * 2000)) == 500


def test_task_lifecycle_events_and_report(tmp_path, monkeypatch):
    from app.engine import tasks as TM

    monkeypatch.setattr(TM, "home", lambda: tmp_path)
    start = TM.events_since(0)[-1]["seq"] if TM.events_since(0) else 0
    j = TM.new("evt1", kind="project_accomp", pid="p9", cancellable=True)
    j["stage"] = "Аналіз нот: 1/6"
    j["stage"] = "Аналіз нот: 1/6"
    time.sleep(0.45)
    j["stage"] = "Аналіз нот: 2/6"
    j["stage"] = "Підбір тембрів: 12 кандидатів"
    j["status"] = "error"
    j["error"] = "Не вистачило пам'яті"
    j["trace"] = "Traceback...\nMemoryError: boom"
    ev = [e for e in TM.events_since(start) if e.get("job") == "evt1"]
    msgs = [e["msg"] for e in ev]
    assert msgs[0] == "Почато" and msgs.count("Аналіз нот: 1/6") == 1
    assert "Аналіз нот: 2/6" in msgs and "Підбір тембрів: 12 кандидатів" in msgs
    last = ev[-1]
    assert last["sev"] == "error" and last["msg"] == "Помилка: Не вистачило пам'яті" and last["code"] == "E-MemoryError"
    assert last["title"] == "Супровід" and last["pid"] == "p9" and last["dur"] >= 0
    assert [h for h in TM.history() if h["id"] == "evt1"][0]["error"] == "Не вистачило пам'яті"
    k = TM.new("evt2", kind="arrange_generate")
    k["status"] = "done"
    assert [e for e in TM.events_since(start) if e.get("job") == "evt2"][-1]["sev"] == "success"
    rep = TM.report()
    assert "Помилка: Не вистачило пам'яті" in rep and "[E-MemoryError]" in rep and str(Path(os.path.expanduser("~"))) not in rep
    assert _wait(lambda: TM.events_path().exists() and "evt2" in TM.events_path().read_text(encoding="utf-8"))
    TM.load_events()
    assert any(e.get("job") == "evt2" and e.get("old") for e in TM.events_since(0))
    TM.new("evt3", kind="song_generate")
    lost = TM.recover()
    assert [x["id"] for x in lost] == ["evt3"]
    assert any(e.get("job") == "evt3" and e["sev"] == "warning" for e in TM.events_since(0))


def test_events_api_and_bg_job(tmp_path, monkeypatch):
    from app.engine import tasks as TM

    monkeypatch.setattr(TM, "home", lambda: tmp_path)
    import app.server as S

    gate = threading.Event()

    def work(tick):
        tick(0.5, "Імпортовано 6 доріжок")
        gate.wait(3)
        return 1

    since = TM.events_since(0)[-1]["seq"] if TM.events_since(0) else 0
    with S.app.test_request_context("/api/project/pp1/accomp", method="POST"):
        jid = S._bg(work).get_json()["job"]
    c = S.app.test_client()
    c.get("/", headers=HOST)
    assert _wait(lambda: any(e["msg"] == "Імпортовано 6 доріжок" for e in c.get(f"/api/events?since={since}", headers=OWN).get_json()["events"]))
    gate.set()
    assert _wait(lambda: S.PROC_JOBS[jid]["status"] == "done")
    r = c.get(f"/api/events?since={since}", headers=OWN).get_json()
    mine = [e for e in r["events"] if e.get("job") == jid]
    assert [e["msg"] for e in mine] == ["Почато", "Імпортовано 6 доріжок", "Готово"]
    assert mine[1]["progress"] == 0.5 and r["last"] >= mine[-1]["seq"]
    assert c.get(f"/api/events?since={r['last']}", headers=OWN).get_json()["events"] == []
    assert c.get("/api/events?since=x", headers=OWN).status_code == 400
    rep = c.get("/api/events/report", headers=OWN)
    assert rep.status_code == 200 and "attachment" in rep.headers["Content-Disposition"] and "Імпортовано 6 доріжок" in rep.get_data(as_text=True)


def test_ui_wiring():
    idx = (UI / "index.html").read_text(encoding="utf-8")
    assert idx.index("/ui/tasks.js") < idx.index("/ui/console.js")
    js = (UI / "console.js").read_text(encoding="utf-8")
    assert "//" not in js.replace("://", "") and "/*" not in js
    assert 'e.code === "KeyL"' in js and "/api/events?since=" in js and "/api/events/report" in js
    assert "eval(" not in js and "Function(" not in js
    en = (UI / "i18n_en.js").read_text(encoding="utf-8")
    missing = [t for t in set(re.findall(r'tr\("([^"]+)"\)', js)) if f'"{t}":' not in en]
    assert missing == []
