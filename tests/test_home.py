import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_home_")
os.environ["USERPROFILE"] = os.environ["HOME"]

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}
UI = ROOT / "app" / "ui"


def test_projects_list_has_recent_fields(monkeypatch):
    from app.engine import extras as X
    from app.server import app
    import app.server as S

    opened = []
    monkeypatch.setattr(S, "_open_folder", lambda p: opened.append(p))
    a = X.create_empty("Перший", 120, 4, 0, "major", 4)
    time.sleep(0.02)
    b = X.create_empty("Другий", 90, 4, 9, "minor", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    lst = {p["id"]: p for p in c.get("/api/projects", headers=OWN).get_json()}
    assert {a, b} <= set(lst)
    for pid in (a, b):
        assert lst[pid]["kind"] == "midi" and lst[pid]["modified"] > 0
    assert c.post(f"/api/project/{a}/reveal", headers=OWN).get_json()["ok"]
    assert opened and opened[-1].name == a
    assert c.post("/api/project/..%2Fetc/reveal", headers=OWN).status_code in (400, 403, 404)


def test_home_wiring_and_levels():
    idx = (UI / "index.html").read_text(encoding="utf-8")
    order = [idx.index(f"/ui/{f}") for f in ("app.js", "wizard.js", "settings.js", "recovery.js", "home.js")]
    assert order == sorted(order)
    js = (UI / "home.js").read_text(encoding="utf-8")
    assert "//" not in js.replace("://", "") and "/*" not in js
    for k in ("create", "analyze", "voice", "new", "open", "demo"):
        assert f'data-k="{k}"' in js
    assert re.findall(r'^  \["(beginner|assisted|pro)", "', js, re.M) == ["beginner", "assisted", "pro"]
    css = (UI / "style.css").read_text(encoding="utf-8")
    for sel in ("#mode-new", "#mode-song", "#mode-pad", "#mode-beatbox"):
        assert sel in css and f'id="{sel[1:]}"' in idx
    assert "data-notr" in js


def test_i18n_covers_home_strings():
    js = (UI / "home.js").read_text(encoding="utf-8")
    en = (UI / "i18n_en.js").read_text(encoding="utf-8")
    texts = set(re.findall(r'tr\("([^"]+)"\)', js))
    for a, b in re.findall(r'^  \["(?:beginner|assisted|pro)", "([^"]+)", "([^"]+)"\]', js, re.M):
        texts |= {a, b}
    missing = [t for t in texts if f'"{t}":' not in en]
    assert missing == []


def test_beginner_editor_hides_only_existing_controls():
    css = (UI / "style.css").read_text(encoding="utf-8")
    idx = (UI / "index.html").read_text(encoding="utf-8")
    js = "".join(f.read_text(encoding="utf-8") for f in UI.glob("*.js") if not f.name.startswith("i18n"))
    rules = [l for l in css.splitlines() if l.startswith(".lvl-beginner #") or ".lvl-beginner #tab-project" in l]
    ids = set()
    for l in rules:
        ids |= set(re.findall(r"#([a-z][a-z0-9-]+)", l))
    ids.discard("tab-project")
    assert {"t-forensic", "dl-midi", "t-mck", "t-ana", "mx-addbus", "s-db", "s-off", "s-qends", "eq-bands", "tf-minlen-row", "tf-prog-row"} <= ids
    assert '[data-dt="pitch"]' in css and '[data-dt="ver"]' in css
    for i in ids:
        assert f'id="{i}"' in idx or f'"{i}"' in js or f"'{i}'" in js, i
    home = (UI / "home.js").read_text(encoding="utf-8")
    assert '"Темп (BPM)", "Швидкість музики (BPM)"' in home and 'setLevel("assisted")' in home
    assert 'MENUS["Вигляд"]' in home
