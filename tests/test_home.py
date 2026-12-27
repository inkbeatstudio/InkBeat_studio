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
    for k in ("surprise", "sbuild", "analyze", "voice", "new", "open", "demo", "tools"):
        assert f'data-k="{k}"' in js or f'card("{k}"' in js
    for k in ("inst-go", "inst-adv"):
        assert f'data-k="{k}"' in js or f'"{k}"' in js
    assert idx.index("/ui/home.js") < idx.index("/ui/songflow.js")
    lv = js[js.index("HOME_LEVELS"):]
    lv = lv[:lv.index("];")]
    assert re.findall(r'^  \["(beginner|assisted|pro)", "', lv, re.M) == ["beginner", "assisted", "pro"]
    assert "function firstRun" in js and "WELCOME" not in js
    for k in ("hm-q", "hm-modes", "hm-adv", "hm-know", "hm-genre", "hm-dur", "hm-seed"):
        assert f'id="{k}"' in js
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


def test_welcome_flow_and_postcreate_wiring():
    home = (UI / "home.js").read_text(encoding="utf-8")
    flow = (UI / "songflow.js").read_text(encoding="utf-8")
    wiz = (UI / "wizard.js").read_text(encoding="utf-8")
    mods = (UI / "modules.js").read_text(encoding="utf-8")
    for code in (home, flow):
        assert "//" not in code.replace("://", "") and "/*" not in code
    assert "firstRun" in wiz and "openWizard" in wiz and "homeFocus()" in wiz
    assert "xmmStart" in mods
    for k in ("music", "voice", "sound", "export"):
        assert f'"{k}"' in flow
    for fn in ("function flowStart", "function postCreateBar", "function flowRender", "function flowLayout"):
        assert fn in flow
    assert "/api/arrange/generate" in home and "/api/process/" in home
    en = (UI / "i18n_en.js").read_text(encoding="utf-8")
    texts = set(re.findall(r'tr\("([^"]+)"\)', flow))
    assert [t for t in texts if f'"{t}":' not in en] == []


def test_context_menus_and_keyboard_wiring():
    notes = (UI / "notes.js").read_text(encoding="utf-8")
    for k in ("PR_CLIP", "pasteAt", "dupSel", "nudge", "noteMenu", "redo()"):
        assert k in notes
    ed = (UI / "editor.js").read_text(encoding="utf-8")
    for k in ("function fxSlotMenu", "function fxSlotOp", 'setAttribute("role", "menu")', 'setAttribute("role", "menuitem")'):
        assert k in ed
    assert "box.oncontextmenu" in (UI / "mixing.js").read_text(encoding="utf-8")
    app = (UI / "app.js").read_text(encoding="utf-8")
    assert "c.oncontextmenu" in app and "c.tabIndex = 0" in app
    assert 'sec.addEventListener("contextmenu"' in (UI / "home.js").read_text(encoding="utf-8")
    mods = (UI / "modules.js").read_text(encoding="utf-8")
    start = mods[mods.index("async function xmmStart"):mods.index("function xmmShow")]
    assert "xmChipWatch()" in start and "xmmShow()" not in start


def test_small_screen_guards():
    lay = (UI / "layout.js").read_text(encoding="utf-8")
    assert "menubar-more" in lay and "hiddenMenus" in lay
    flow = (UI / "songflow.js").read_text(encoding="utf-8")
    assert "FLOW.laid = true" in flow and "if (FLOW.laid" in flow
    css = (UI / "style.css").read_text(encoding="utf-8")
    assert "@media (max-height: 620px) { .tips-bar { display: none; }" in css
    assert (ROOT / "tools" / "ui_responsive.py").exists()


def test_track_multiselect_wiring():
    ed = (UI / "editor.js").read_text(encoding="utf-8")
    for k in ("function selMulti", "function selPick", "function multiTrackMenu", "msel", "S.selTracks.clear()"):
        assert k in ed
    assert "S.selTracks = new Set()" in (UI / "app.js").read_text(encoding="utf-8")
    assert "tk-stall" in (UI / "tasks.js").read_text(encoding="utf-8")


def test_l10n_tool_and_menu_labels():
    assert (ROOT / "tools" / "ui_l10n.py").exists()
    lay = (UI / "layout.js").read_text(encoding="utf-8")
    assert '"Вигляд": "View"' in lay and "b.textContent + \" ›\"" in lay
    i18n = (UI / "i18n.js").read_text(encoding="utf-8")
    assert '"ГБ": "GB"' in i18n and "ГБ|МБ|КБ" in i18n


def test_design_tokens_in_css():
    css = (UI / "style.css").read_text(encoding="utf-8")
    root_end = css.index("}")
    body = [l for l in css[root_end:].split("\n") if "body.theme-" not in l and ".look-" not in l and "@keyframes" not in l]
    lits = ("#8b91a3", "#e9ebf1", "#15171d", "#1a1d25", "#242833", "#2f3442", "#ffb547", "#4fd1c5", "#4ade80", "#1a1205", "#c7cbd6")
    bad = [l for l in body if any(re.search(re.escape(x) + r"(?![0-9a-fA-F])", l, re.I) and (", " + x) not in l for x in lits)]
    assert bad == []
    assert not re.search(r"border-radius: ?(5|7|9|11)px", css[root_end:])
    for v in ("--amber-rgb", "--on-accent", "--warn", "--r-md", "--fs-md"):
        assert v + ":" in css[:root_end]
    lay = (UI / "layout.js").read_text(encoding="utf-8")
    assert '"--amber-rgb"' in lay
    assert (ROOT / "docs" / "DESIGN_SYSTEM.md").exists()


def test_installer_elevation_and_unelevated_launch():
    nsi = (ROOT / "installer" / "setup.nsi").read_text(encoding="utf-8")
    assert "RequestExecutionLevel admin" in nsi and "RequestExecutionLevel user" not in nsi
    assert "MUI_FINISHPAGE_RUN_FUNCTION RunAsUser" in nsi and '"$WINDIR\\explorer.exe" "$INSTDIR\\InkBeat.exe"' in nsi
    assert "WTSQuerySessionInformationW" in nsi and "UserInfo::GetAccountType" in nsi
    assert "RequestExecutionLevel user" in (ROOT / "installer" / "launcher.nsi").read_text(encoding="utf-8")


def test_understand_endpoint():
    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.post("/api/arrange/understand", json={"prompt": "спокійний лоу-фай, фортепіано, 1:30"}, headers=OWN).get_json()
    assert r["genre_id"] == "lofi" and r["voice"] == "piano" and r["seconds"] == 90
    assert c.post("/api/arrange/understand", json={"prompt": "щось"}, headers=OWN).get_json()["genre"] is None
    r = c.post("/api/arrange/understand", json={"prompt": "сумний трап", "preset": "Рок"}, headers=OWN).get_json()
    assert r["genre_id"] == "rock"


def test_short_menus_keep_every_tool():
    idx = (UI / "index.html").read_text(encoding="utf-8")
    simple = (UI / "simple.js").read_text(encoding="utf-8")
    assert idx.index("/ui/simple.js") > idx.index("/ui/native.js")
    assert "function openAllTools" in simple and "Object.keys(MENUS)" in simple
    assert "menuShort" in (UI / "layout.js").read_text(encoding="utf-8")
    js = "".join(f.read_text(encoding="utf-8") for f in UI.glob("*.js") if not f.name.startswith("i18n") and f.name != "simple.js")
    for block in re.findall(r'^  "[^"]+": \[(.+)\],$', simple, re.M):
        for name in re.findall(r'"([^"]+)"', block):
            assert name.rstrip(":") in js or all(x in js for x in name.split(": ", 1)), name


def test_prep_screen_covers_processing():
    idx = (UI / "index.html").read_text(encoding="utf-8")
    prep = (UI / "prep.js").read_text(encoding="utf-8")
    arr = (UI / "arranger.js").read_text(encoding="utf-8")
    ed = (UI / "editor.js").read_text(encoding="utf-8")
    assert idx.index("/ui/arranger.js") < idx.index("/ui/prep.js") < idx.index("/ui/home.js")
    stages = re.findall(r'^  \["(\w+)", "', prep, re.M)
    assert stages == ["compose", "sounds", "level", "polish", "ready"]
    body = arr[arr.index("async function arrOpen"):arr.index("const ARG_REF")]
    at = [body.index(f'prepStep("{x}"') for x in stages[1:]]
    assert at == sorted(at) and body.index("prepClose()") > body.index("flushMix()")
    play = ed[ed.index("function play() {"):]
    assert play.index("PREP.on") < play.index("ensureCtx()")
    assert "await arrOpen(p.pid" in (UI / "songbuilder.js").read_text(encoding="utf-8")
    css = (UI / "style.css").read_text(encoding="utf-8")
    assert ".prep { position: fixed; inset: 0;" in css


def test_sample_lookup_is_cached_but_never_caches_a_miss(tmp_path):
    from app.engine import native_render as NR

    NR._FOUND.clear()
    d = tmp_path / "samples"
    d.mkdir()
    assert NR._resolve_sample("a.wav", tmp_path) == ""
    (d / "a.wav").write_bytes(b"x")
    assert NR._resolve_sample("a.wav", tmp_path).endswith("a.wav")
    assert len(NR._FOUND) == 1
