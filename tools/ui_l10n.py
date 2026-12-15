import os, shutil, subprocess, sys, time, urllib.request, json, collections
import tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
port = 8810; home = tempfile.mkdtemp(prefix="ib_l10n_"); os.environ["HOME"] = home
srv = subprocess.Popen([sys.executable, "-c", f"from app.server import app; app.run(port={port}, threaded=True)"], cwd=ROOT, env=os.environ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(80):
    try: urllib.request.urlopen(f"http://127.0.0.1:{port}/api/projects"); break
    except Exception: time.sleep(0.5)
from playwright.sync_api import sync_playwright
SCAN = """(where) => {
  const CY = /[А-Яа-яІіЇїЄєҐґ]/, out = [];
  const skip = (el) => !el || el.closest('[data-notr], #ed-title, .hm-proj b, .lane-head .lh-name, .mx-top b, .pcard h4, .tk-detail, select option, #toasts');
  const vis = (el) => { if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = w.nextNode())) { const t = n.nodeValue.trim(); if (t && CY.test(t) && !skip(n.parentElement) && vis(n.parentElement) && !n.parentElement.closest('script,style')) out.push(t); }
  for (const el of document.querySelectorAll('[data-hint],[title],[placeholder],[aria-label]')) {
    if (skip(el) || !vis(el)) continue;
    for (const a of ['data-hint','title','placeholder','aria-label']) { const v = el.getAttribute(a); if (v && CY.test(v)) out.push('@' + a + ': ' + v); }
  }
  return [...new Set(out)];
}"""
found = collections.OrderedDict()
def scan(pg, where):
    for t in pg.evaluate(SCAN, where):
        found.setdefault(t, where)
with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1600, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.add_init_script("try{localStorage.setItem('inkbeat.lang','en')}catch(e){}")
    pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_selector("[data-wl]"); pg.wait_for_timeout(500)
    scan(pg, "welcome")
    pg.click("[data-wl='assisted']"); pg.wait_for_timeout(400)
    scan(pg, "home")
    pg.click("#hm [data-k='analyze']"); pg.wait_for_timeout(300); scan(pg, "analyze"); pg.click(".hm-anback [data-k=back]")
    for tab in ["ui","audio","midi","projects","sep","extra","sounds","vst","updates","reports","phone","reset"]:
        pg.evaluate(f"openSettings('{tab}')"); pg.wait_for_timeout(700); scan(pg, "settings/" + tab)
    pg.evaluate("setClose()")
    for name in pg.evaluate("Object.keys(MENUS)"):
        pg.evaluate("(n) => { const b = [...document.querySelectorAll('.menubar [data-menu]')].find(x => x.dataset.menu === n); b && b.click(); }", name); pg.wait_for_timeout(200)
        scan(pg, "menu/" + name); pg.keyboard.press("Escape"); pg.evaluate("closeMenu()")
    pid = pg.evaluate("""(async () => { const r = await api.post('/api/arrange/generate', {preset:'Трап', seconds:40, seed:4, quality:'fast', history:false}); for(;;){ await new Promise(x=>setTimeout(x,300)); const j = await api.get('/api/process/'+r.job); if (j.status==='done') return j.result.projects[0].pid; if (j.status!=='running') return 'ERR'; } })()""")
    pg.evaluate(f"openProject('{pid}')"); pg.wait_for_timeout(3500); scan(pg, "project")
    tid = pg.evaluate("tracksAll().find(t => t.gen && !t.is_drums).id")
    for tab in ["fx","notes","inst","mixer"]:
        pg.evaluate(f"selectTrack('{tid}'); S.dockOpen = true; S.dockTab = '{tab}'; renderDock()"); pg.wait_for_timeout(500); scan(pg, "dock/" + tab)
    for tab in ["tab-project","tab-track","tab-sound"]:
        pg.evaluate(f"(() => {{ const b = document.querySelector('[data-tab=\"{tab}\"], [data-side=\"{tab}\"]'); if (b) b.click(); }})()"); pg.wait_for_timeout(200); scan(pg, "side/" + tab)
    pg.locator("#heads .lane-head").first.click(button="right"); pg.wait_for_timeout(200); scan(pg, "ctx/track"); pg.evaluate("closeMenu()")
    pg.evaluate("openProducer()"); pg.wait_for_timeout(300); scan(pg, "producer"); pg.evaluate("document.querySelectorAll('.modal:not([hidden])').forEach(m => m.hidden = true)")
    pg.evaluate("tasksToggle(true)"); pg.wait_for_timeout(600); scan(pg, "tasks"); pg.evaluate("tasksToggle(false)")
    pg.evaluate("setLevel('beginner', true)"); pg.wait_for_timeout(400); scan(pg, "beginner")
    pg.evaluate(f"HMJ.last = {{req:{{}}, pid:'{pid}', title:'x', prev:'{pid}', info:{{}}}}; postCreateBar()"); pg.wait_for_timeout(200); scan(pg, "pcbar")
    pg.evaluate("setLevel('assisted', true)")
    pg.keyboard.press("F1"); pg.wait_for_timeout(800); scan(pg, "help")
    pg.evaluate("document.querySelectorAll('.modal:not([hidden])').forEach(m => m.hidden = true)")
    pg.evaluate(f"openProject('{pid}')"); pg.wait_for_timeout(2500)
    for fn in ["openSongBuilder()", "openSongStudio({task:'arrange'})", "openSongStudio({task:'song'})", "openMixAssistant()", "openWizard()", "openRecovery()", "openLibrary()", "document.getElementById('export-btn').click()", "openRecorder()", "openMastering()", "openVideoStudio()", "openKaraoke()", "openHarmony()", "openGenerator(0)", "openTempoKey()", "openAbout()", "openForensic()", "openHistory()", "openLookSettings()"]:
        try:
            pg.evaluate(fn); pg.wait_for_timeout(900); scan(pg, fn)
        except Exception as e:
            found.setdefault("!! " + fn + " " + str(e)[:80], fn)
        pg.evaluate("document.querySelectorAll('.modal:not([hidden])').forEach(m => m.hidden = true)")
    b.close()
srv.terminate()
by = collections.defaultdict(list)
for t, w in found.items(): by[w].append(t)
ALLOWED = ("Українська", "Language: English → Українська", "Language / Мова", "рояль / piano", "The app reloads in the chosen language")
shutil.rmtree(home, ignore_errors=True)
bad = {k: [t for t in v if not any(a in t for a in ALLOWED) and not t.startswith("!!")] for k, v in by.items()}
bad = {k: v for k, v in bad.items() if v}
print(json.dumps(bad, ensure_ascii=False, indent=1))
print("errors", errs)
sys.exit(1 if bad or errs else 0)
