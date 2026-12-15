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
    ap.add_argument("--play-bin", default="")
    ap.add_argument("--preset", default="")
    ap.add_argument("--seconds", type=int, default=40)
    a = ap.parse_args()
    home = tempfile.mkdtemp(prefix="ib_natplay_")
    play_bin = Path(a.play_bin or Path(a.bin).with_name("inkbeat-play")).resolve()
    env = dict(os.environ, HOME=home, USERPROFILE=home, INKBEAT_NATIVE_BIN=str(Path(a.bin).resolve()), INKBEAT_NATIVE_PLAY_BIN=str(play_bin), INKBEAT_NATIVE_PLAY_BACKEND="null")
    port = 8833
    srv = subprocess.Popen([sys.executable, "-c", f"from app.server import app; app.run(port={port}, threaded=True)"], cwd=str(ROOT), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    out = {}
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
            preset = a.preset or pg.evaluate("SG_PRESETS[0].n")
            pid = pg.evaluate("""async ([name, sec]) => {
              const r = await api.post('/api/arrange/generate', { preset: name, seconds: sec, seed: 7, quality: 'fast', history: false, taste: false });
              if (r.error) return 'ERR ' + r.error;
              for (;;) { await new Promise((x) => setTimeout(x, 300)); const j = await api.get('/api/process/' + r.job); if (j.status === 'done') return j.result.projects[0].pid; if (j.status !== 'running') return 'ERR ' + j.error; }
            }""", [preset, a.seconds])
            assert not pid.startswith("ERR"), pid
            pg.evaluate("(pid) => openProject(pid)", pid)
            pg.wait_for_timeout(2500)
            out = pg.evaluate("""async () => {
              const wait = (ms) => new Promise((x) => setTimeout(x, ms));
              const log = [];
              const post = api.post;
              api.post = (u, b) => { log.push(u); return post(u, b); };
              const toasts = [];
              const t0 = toast;
              toast = (m, e) => { toasts.push(String(m)); return t0(m, e); };
              const r = {};
              UIP.nativePlay = true;
              S.playBeat = 4;
              play();
              for (let i = 0; i < 100 && NATP.pending; i++) await wait(100);
              r.native = NATP.on && !NATP.pending && S.playing;
              const b1 = S.playBeat;
              await wait(1500);
              const b2 = S.playBeat;
              r.advance_beats = +(b2 - b1).toFixed(3);
              r.expected_beats = +(1.5 / period()).toFixed(3);
              const st = await api.get('/api/native/play/status');
              r.server_beat_gap = +(Math.abs(st.beat - curBeat())).toFixed(3);
              r.underruns = st.underruns;
              const t = tracksAll()[0];
              mt(t.id).mute = true;
              applyGains();
              await wait(400);
              r.mix_sent = log.includes('/api/native/play/mix');
              const gen = NATP.gen;
              mt(t.id).mute = false;
              const m = mt(t.id);
              m.fx = (m.fx || []).concat([{ type: 'delay', on: true, params: { time: 0.25, feedback: 0.3, mix: 0.2 } }]);
              afterEdit(true);
              for (let i = 0; i < 60 && (NATP.gen === gen || NATP.pending); i++) await wait(100);
              r.restarted = NATP.gen !== gen && NATP.on && !NATP.pending;
              r.restart_from = +S.playBeat.toFixed(2);
              stopPlay();
              await wait(300);
              r.stopped = !S.playing && !NATP.on && !(await api.get('/api/native/play/status')).playing;
              S.metro = true;
              play();
              await wait(300);
              r.metro_uses_browser = S.playing && !NATP.on;
              stopPlay();
              S.metro = false;
              UIP.nativePlay = false;
              r.toasts = toasts;
              return r;
            }""")
            out["preset"] = preset
            out["page_errors"] = errs[:10]
            b.close()
    finally:
        srv.terminate()
        shutil.rmtree(home, ignore_errors=True)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    ok = out.get("native") and out.get("mix_sent") and out.get("restarted") and out.get("stopped") and out.get("metro_uses_browser") and not out.get("page_errors")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
