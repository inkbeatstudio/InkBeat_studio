import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--out", default=str(ROOT / "docs" / "benchmark" / "native_projects.json"))
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--dump", default="")
    ap.add_argument("--home", default="")
    a = ap.parse_args()
    home = a.home or tempfile.mkdtemp(prefix="ib_natproj_")
    Path(home).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, HOME=home, USERPROFILE=home, INKBEAT_NATIVE_BIN=str(Path(a.bin).resolve()))
    port = 8831
    code = f"from app.server import app; app.run(port={port}, threaded=True)"
    if a.dump:
        Path(a.dump).mkdir(parents=True, exist_ok=True)
        code = ("import json, uuid; from pathlib import Path; from app.engine import native_render as NR; _p = NR.prepare\n"
                f"def _dump(plan, d):\n    r = _p(plan, d)\n    Path({str(Path(a.dump).resolve())!r}, uuid.uuid4().hex[:8] + '.json').write_text(json.dumps(r), encoding='utf-8')\n    return r\n"
                "NR.prepare = _dump\n" + code)
    srv = subprocess.Popen([sys.executable, "-c", code], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rows = []
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/projects")
                break
            except Exception:
                time.sleep(0.5)
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            b = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
            pg = b.new_page(viewport={"width": 1366, "height": 768})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.add_init_script("try{const u=JSON.parse(localStorage.getItem('inkbeat.ui')||'{}'); u.wizDone=true; localStorage.setItem('inkbeat.ui', JSON.stringify(u));}catch(e){}")
            pg.goto(f"http://127.0.0.1:{port}/")
            pg.wait_for_timeout(2500)
            presets = pg.evaluate("SG_PRESETS.map((x) => x.n)")
            if a.only:
                presets = [p for p in presets if a.only.lower() in p.lower()]
            presets = presets[a.skip:]
            if a.limit:
                presets = presets[: a.limit]
            for name in presets:
                t0 = time.time()
                pid = pg.evaluate("""async ([name, sec, seed]) => {
                  const r = await api.post('/api/arrange/generate', { preset: name, seconds: sec, seed, quality: 'fast', history: false, taste: false });
                  if (r.error) return 'ERR ' + r.error;
                  for (;;) { await new Promise((x) => setTimeout(x, 300)); const j = await api.get('/api/process/' + r.job); if (j.status === 'done') return j.result.projects[0].pid; if (j.status !== 'running') return 'ERR ' + j.error; }
                }""", [name, a.seconds, a.seed])
                if pid.startswith("ERR"):
                    rows.append({"preset": name, "error": pid})
                    continue
                pg.evaluate("(pid) => openProject(pid)", pid)
                pg.wait_for_timeout(2500)
                res = pg.evaluate("""async () => {
                  await loadInstrumentBuffers();
                  const end = arrEnd(), plan = nativePlan(0, end);
                  const SR = S.audio && S.audio.ctx ? S.audio.ctx.sampleRate : 44100;
                  nativeVoices(plan, S.audio.ibuf, SR);
                  const fx = {};
                  for (const t of plan.tracks) for (const f of t.fx || []) fx[f.type] = (fx[f.type] || 0) + 1;
                  for (const f of plan.master.fx || []) fx[f.type] = (fx[f.type] || 0) + 1;
                  for (const bb of plan.buses || []) for (const f of bb.fx || []) fx[f.type] = (fx[f.type] || 0) + 1;
                  const t0 = performance.now();
                  const buf = await renderPlanWeb(plan, S.audio.ibuf, SR, S.audio.buffers);
                  const web = (performance.now() - t0) / 1000;
                  const fd = new FormData();
                  fd.append('plan', JSON.stringify(plan));
                  fd.append('lang', 'en');
                  fd.append('file', new Blob([DSP.encodeWav(buf)], { type: 'audio/wav' }), 'web.wav');
                  const resp = await fetch('/api/project/' + S.pid + '/native/check', { method: 'POST', body: fd });
                  const txt = await resp.text();
                  let r;
                  try { r = JSON.parse(txt); } catch (e) { r = { error: 'HTTP ' + resp.status + ': ' + txt.replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ').slice(0, 300) }; }
                  r.web_seconds = +web.toFixed(2);
                  r.tracks_n = plan.tracks.length;
                  r.fx = fx;
                  r.seconds_audio = +((end) * plan.period).toFixed(1);
                  return r;
                }""")
                res["preset"] = name
                res["wall"] = round(time.time() - t0, 1)
                rows.append(res)
                print(f"{name}: err={res.get('error')} pass={res.get('pass')} lvl={res.get('level_diff_db')} bands={res.get('band_max_abs_db')} corr={res.get('correlation')} web={res.get('web_seconds')}s native={res.get('native_seconds')}s warn={len(res.get('warnings') or [])}", flush=True)
            b.close()
            if errs:
                rows.append({"page_errors": errs[:10]})
    finally:
        srv.terminate()
        if not a.home:
            shutil.rmtree(home, ignore_errors=True)
    ok = [r for r in rows if r.get("pass")]
    summary = {"projects": len([r for r in rows if "preset" in r]), "pass": len(ok), "seconds": a.seconds, "seed": a.seed, "rows": rows}
    Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"pass {summary['pass']} / {summary['projects']}")
    sys.exit(0 if summary["pass"] == summary["projects"] else 1)


if __name__ == "__main__":
    main()
