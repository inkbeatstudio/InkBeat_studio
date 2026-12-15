import os, shutil, subprocess, sys, time, urllib.request, json
import tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="ib_resp_")
port = 8807; home = tempfile.mkdtemp(prefix="ib_resp_home_"); os.environ["HOME"] = home
srv = subprocess.Popen([sys.executable, "-c", f"from app.server import app; app.run(port={port}, threaded=True)"], cwd=ROOT, env=os.environ, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(80):
    try: urllib.request.urlopen(f"http://127.0.0.1:{port}/api/projects"); break
    except Exception: time.sleep(0.5)
from playwright.sync_api import sync_playwright
SIZES = [("1366x768@1", 1366, 768, 1), ("1366x768@1.5", 911, 512, 1.5), ("1920x1080@1.5", 1280, 720, 1.5), ("1920x1080@2", 960, 540, 2), ("3840x2160@1", 3840, 2160, 1), ("3840x2160@2", 1920, 1080, 2)]
CHECK = """() => {
  const W = innerWidth, H = innerHeight, out = [];
  if (document.documentElement.scrollWidth > W + 1) out.push('hscroll ' + document.documentElement.scrollWidth);
  const vis = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  for (const el of document.querySelectorAll('button, select, input, .hm-card, .tab, [data-k]')) {
    if (!vis(el)) continue;
    const r = el.getBoundingClientRect();
    let a = el.parentElement, sc = false;
    while (a && a !== document.body) { const o = getComputedStyle(a); if (/(auto|scroll)/.test(o.overflowY + o.overflowX)) { sc = true; break; } a = a.parentElement; }
    if (sc) continue;
    if (r.right > W + 1 || r.left < -1) out.push('offscreen-x ' + (el.id || el.textContent.trim().slice(0, 30) || el.className) + ' ' + Math.round(r.left) + '..' + Math.round(r.right));
    if (r.bottom > H + 1 && !el.closest('#view-home, #view-projects')) out.push('offscreen-y ' + (el.id || el.textContent.trim().slice(0, 30)) + ' ' + Math.round(r.bottom));
  }
  for (const el of document.querySelectorAll('.ed-top, .tl-tools, .topbar, header, #pc-bar, .tips-bar, .flow-bar, .hm-top, .hm-inst-act')) {
    if (!vis(el)) continue;
    if (el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).overflowX === 'visible') out.push('overflow ' + (el.id || el.className) + ' ' + el.scrollWidth + '>' + el.clientWidth);
  }
  return [...new Set(out)].slice(0, 25);
}"""
res = {}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    ctx0 = b.new_context(viewport={"width": 1366, "height": 768})
    p0 = ctx0.new_page(); p0.goto(f"http://127.0.0.1:{port}/"); p0.wait_for_selector("[data-wl=assisted]"); p0.click("[data-wl=assisted]")
    pid = p0.evaluate("""(async () => { const r = await api.post('/api/arrange/generate', {preset:'Поп', seconds:60, seed:3, quality:'fast', history:false}); for(;;){ await new Promise(x=>setTimeout(x,300)); const j = await api.get('/api/process/'+r.job); if (j.status==='done') return j.result.projects[0].pid; if (j.status!=='running') return 'ERR '+j.error; } })()""")
    store = p0.evaluate("JSON.stringify(Object.fromEntries(Object.keys(localStorage).map(k=>[k,localStorage.getItem(k)])))")
    ctx0.close()
    for name, w, h, dpr in SIZES:
        c = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr)
        c.add_init_script(f"const __s = {store}; for (const k in __s) localStorage.setItem(k, __s[k]);")
        pg = c.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/"); pg.wait_for_timeout(2500)
        pg.evaluate("document.querySelectorAll('.modal:not([hidden])').forEach(m => m.hidden = true)")
        tag = name.replace("@", "_")
        r = {"home": pg.evaluate(CHECK)}
        pg.screenshot(path=f"{OUT}/r_{tag}_home.jpg", quality=60)
        pg.evaluate(f"openProject('{pid}')"); pg.wait_for_timeout(3000)
        r["project"] = pg.evaluate(CHECK)
        pg.screenshot(path=f"{OUT}/r_{tag}_proj.jpg", quality=60)
        pg.evaluate("openSettings('ui')"); pg.wait_for_timeout(600)
        r["settings"] = pg.evaluate("""() => { const c = document.querySelector('#set-modal .modal-card').getBoundingClientRect(); return [Math.round(c.left), Math.round(c.top), Math.round(c.right), Math.round(c.bottom), innerWidth, innerHeight]; }""")
        pg.screenshot(path=f"{OUT}/r_{tag}_set.jpg", quality=60)
        r["errors"] = errs
        res[name] = r
        c.close()
    b.close()
srv.terminate()
shutil.rmtree(home, ignore_errors=True)
print(json.dumps(res, ensure_ascii=False, indent=1))
print("screenshots:", OUT)
sys.exit(1 if any(v["home"] or v["project"] or v["errors"] or v["settings"][0] < 0 or v["settings"][2] > v["settings"][4] for v in res.values()) else 0)
