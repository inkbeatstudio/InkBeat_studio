import argparse
import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.engine.native_render import compare

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "app" / "ui"
SR = 44100

GRAPH_JS = r"""
window.__renderPlan = async (plan, samples, audio) => {
  const ibuf = new Map();
  const tmp = new OfflineAudioContext(2, 128, plan.sr);
  window.__P = plan.period;
  const abuf = {};
  for (const [key, b64] of Object.entries(audio || {})) {
    const bin = atob(b64), u = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    abuf[key] = await tmp.decodeAudioData(u.buffer);
  }
  for (const [name, s] of Object.entries(samples || {})) {
    const b = tmp.createBuffer(s.channels.length, s.channels[0].length, s.sr);
    s.channels.forEach((d, c) => b.copyToChannel(Float32Array.from(d), c));
    ibuf.set(name.includes(":") ? name : "multi:" + name, b);
  }
  if (plan.pk_test) {
    const kit = {};
    for (const [role, files] of Object.entries(plan.pk_test)) {
      const bufs = files.map((n) => ibuf.get("drum:" + role + ":" + n));
      kit[role] = [{ b: bufs[0], it: { role, name: role }, takes: bufs.slice(1) }];
    }
    SLIB.ready.set("ptest", kit);
    delete plan.pk_test;
  }
  nativeVoices(plan, ibuf, plan.sr);
  const buf = await renderPlanWeb(plan, ibuf, plan.sr, abuf);
  const enc = (a) => { const u = new Uint8Array(a.buffer); let s = ""; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768)); return btoa(s); };
  return [enc(buf.getChannelData(0)), enc(buf.getChannelData(1)), JSON.stringify(plan)];
};
"""


def phrase(lo=48):
    notes = []
    for i, p in enumerate([0, 4, 7, 12, 7, 4]):
        notes.append([i * 0.5, 0.45, lo + 12 + p, 70 + i * 8])
    for p in [0, 3, 7]:
        notes.append([3.5, 2.0, lo + p, 96])
    notes.append([6.0, 0.25, lo + 24, 120])
    return notes


def drum_notes():
    out = []
    for i in range(16):
        b = i * 0.5
        out.append([b, 0.25, 42, 90 + (i % 2) * 20])
        if i % 4 == 0:
            out.append([b, 0.25, 36, 120])
        if i % 4 == 2:
            out.append([b, 0.25, 38, 110])
    out += [[0, 0.25, 49, 100], [6, 0.25, 46, 100], [7, 0.25, 45, 100], [7.5, 0.25, 51, 90]]
    return out


def plan_for(track, buses=None, end=8.0):
    return {"format": "inkbeat-render-plan", "version": 1, "sr": SR, "period": 0.5, "bpb": 4, "from": 0, "end": end, "master": {"vol": 0, "fx": []}, "buses": buses or [], "tracks": [track]}


def pluck_sample(seconds=1.5, sr=48000):
    t = np.arange(int(seconds * sr)) / sr
    f = 261.6256
    x = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 9)) * np.exp(-t * 2.5) * 0.4
    return {"sr": sr, "channels": [x.astype(np.float32).tolist(), (x * 0.8).astype(np.float32).tolist()]}


def clip_source(seconds=6.0, sr=44100, stereo=True):
    t = np.arange(int(seconds * sr)) / sr
    rng = np.random.default_rng(7)
    x = np.zeros_like(t)
    for i, f in enumerate([220.0, 277.18, 329.63, 440.0, 554.37]):
        x += np.sin(2 * np.pi * f * t + i) * (0.12 / (1 + i * 0.3)) * (0.6 + 0.4 * np.sin(2 * np.pi * (0.5 + i * 0.2) * t))
    for k in range(int(seconds * 4)):
        a = int(k * 0.25 * sr)
        n = min(len(t) - a, int(0.04 * sr))
        x[a:a + n] += rng.standard_normal(n) * np.exp(-np.arange(n) / (0.008 * sr)) * 0.25
    chans = [x * 0.9, np.roll(x, 37) * 0.7] if stereo else [x]
    return {"sr": sr, "channels": [c.astype(np.float32).tolist() for c in chans]}


def write_wav(path, sample):
    import wave

    ch = np.array(sample["channels"], dtype=np.float32)
    pcm = (np.clip(ch.T, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(ch.shape[0])
        w.setsampwidth(2)
        w.setframerate(sample["sr"])
        w.writeframes(pcm.tobytes())
    q = pcm.astype(np.float32).T / 32768.0
    return {"sr": sample["sr"], "channels": [c.tolist() for c in q]}


def read_wav_float(path):
    d = path.read_bytes()
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(d):
        cid, size = d[pos:pos + 4], int.from_bytes(d[pos + 4:pos + 8], "little")
        if cid == b"fmt ":
            fmt = d[pos + 8:pos + 8 + size]
        elif cid == b"data":
            data = d[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)
    ch = int.from_bytes(fmt[2:4], "little")
    return np.frombuffer(data, dtype="<f4").reshape(-1, ch).T


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", default=str(ROOT / "native" / "build" / "inkbeat-render"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "benchmark" / "native_parity.json"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright

    results = []
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        tmp = Path(tmp)
        (tmp / "samples").mkdir()
        browser = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        page = browser.new_page()
        import http.server
        import threading as _th

        (tmp / "blank.html").write_text("<!doctype html><title>parity</title>", encoding="utf-8")
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        handler = lambda *a, **k: Quiet(*a, directory=str(tmp), **k)
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        _th.Thread(target=httpd.serve_forever, daemon=True).start()
        page.goto(f"http://127.0.0.1:{httpd.server_address[1]}/blank.html")
        page.add_script_tag(content="var rebuildStrips = () => {}, applyGains = () => {}, dockTarget = () => null, liveStrip = () => null, renderPlugin = () => {}, renderMixQuick = null, renderAll = null, renderDock = () => {}; var MENUS = {}; var S = {}; var period = () => window.__P; var LAYOUTS = new Proxy({}, { get: (o, k) => o[k] || (o[k] = {}) }); var arranged = (t) => t.notes || []; var renderInstTab = () => {}; var hmRebuild = () => {}; var renderSynth = () => {}; var renderDrums = () => {}; var renderSampler = () => {}; var clamp = (x, a, b) => Math.min(b, Math.max(a, x));")
        for f in ["dsp.js", "plugins.js", "sfui.js", "mixing.js", "beats.js", "sound3.js", "sounds4.js", "arrange.js", "library.js", "native.js"]:
            page.add_script_tag(content=(UI / f).read_text(encoding="utf-8"))
        ed = (UI / "editor.js").read_text(encoding="utf-8")
        a = ed.index("function scheduleClips(")
        page.add_script_tag(content=ed[a:ed.index("\nfunction ", a)])
        page.add_script_tag(content=GRAPH_JS)
        presets = page.evaluate("Object.entries(Plugins.SYNTH_PRESETS).flatMap(([g, ps]) => Object.entries(ps).map(([n, p]) => [g + ' / ' + n, p]))")
        cases = []
        for name, params in presets:
            low = 36 if "Бас" in name else 48
            notes = phrase(low)
            if (params.get("amp") or {}).get("a", 0) >= 0.2:
                notes = notes + [[8.0, 6.0, low + 12, 100], [8.0, 6.0, low + 19, 90], [8.0, 6.0, low + 24, 80]]
            cases.append((f"synth: {name}", {"id": "t", "inst": {"type": "synth", "params": params}, "vol": 0, "pan": 0, "notes": notes}, None, not params.get("noise")))
        for kit in ["808", "acoustic"]:
            cases.append((f"drums: {kit}", {"id": "d", "inst": {"type": "drums", "kit": kit, "pads": {}}, "vol": -3, "pan": 0.2, "notes": drum_notes()}, None, False))
        sample = write_wav(tmp / "samples" / "pluck.wav", pluck_sample())
        multi = {"type": "multi", "params": {"gain": 1, "vel": 0.7, "attack": 1, "release": 1, "tune": 0}, "zones": [{"file": "pluck.wav", "lo": 0, "hi": 127, "vlo": 0, "vhi": 127, "root": 60, "a": 0.002, "d": 1, "s": 1, "r": 0.3, "pan": 0.3}]}
        cases.append(("multi: pluck", {"id": "m", "inst": multi, "vol": 0, "pan": -0.3, "notes": phrase(48)}, {"pluck.wav": sample}, False))
        bus = [{"id": "b1", "vol": -2, "pan": 0.4, "mute": False, "fx": []}]
        p = next(p for n, p in presets if "Синт-бас" in n)
        cases.append(("mix: send, automation, routing", {"id": "x", "inst": {"type": "synth", "params": p}, "vol": -4, "pan": -0.5, "sends": {"b1": -6}, "auto": {"vol": [[0, -20], [4, 0]], "pan": [[4, -1], [8, 1]], "cut": [[0, 300], [8, 12000]]}, "notes": phrase(36)}, None, True))
        fx_cases = page.evaluate("""(() => { const out = []; for (const t of ["eq", "filter", "drive", "delay", "reverb", "comp", "limiter", "gate", "deess", "dyneq", "transient", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "lofi", "tune", "harm"]) { const def = Plugins.FX[t]; const names = [null, ...Object.keys(def.presets)]; for (const n of names) { const f = Plugins.newFx(t, n || undefined); out.push([t + " / " + (n || "стандарт"), f]); } } return out; })()""")
        keys = next(p for n, p in presets if "Піаніно" in n or "Rhodes" in n or "Клавіші" in n) if any(("Піаніно" in n or "Rhodes" in n or "Клавіші" in n) for n, p in presets) else presets[0][1]
        for name, f in fx_cases:
            cases.append((f"fx: {name}", {"id": "f", "inst": {"type": "synth", "params": keys}, "vol": -3, "pan": 0.1, "fx": [f], "notes": phrase(48)}, None, f["type"] in ("eq", "filter", "delay", "comp", "limiter", "gate", "deess", "dyneq", "transient", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "tune", "harm") or (f["type"] == "reverb" and f["params"].get("model") == 1)))
        lead = next((p for n, p in presets if "Пила" in n or "Лід" in n or "лід" in n), presets[0][1])
        frac_notes = [[0.13 + i * 0.37, 0.3, 60 + (i * 5) % 12, 90] for i in range(16)]
        cases.append(("synth: fractional note starts", {"id": "fr", "inst": {"type": "synth", "params": lead}, "vol": -6, "pan": 0, "notes": frac_notes}, None, True))
        cases.append(("drums: trap hats on 1/32", {"id": "th", "inst": {"type": "drums", "kit": "acoustic", "pads": {}}, "vol": -3, "pan": 0, "notes": [[i * 0.125, 0.1, 42, 80 + (i % 4) * 10] for i in range(64)]}, None, False))
        rr = dict(multi, drums=True, zones=[dict(multi["zones"][0], pan=0, tune=t, seq=k + 1, seqn=3) for k, t in enumerate((0, 300, 700))])
        cases.append(("multi: round robin", {"id": "mrr", "inst": rr, "vol": 0, "pan": 0, "notes": [[i * 0.25 + 0.07 * (i % 3), 0.2, 60, 100] for i in range(24)]}, {"pluck.wav": sample}, True))
        ch = dict(multi, drums=True, zones=[dict(multi["zones"][0], pan=0, lo=46, hi=46, root=46, fixed=True, choke=True, r=0.06), dict(multi["zones"][0], pan=0, lo=42, hi=42, root=42, fixed=True)])
        cases.append(("multi: open hat choke", {"id": "mch", "inst": ch, "vol": 0, "pan": 0, "notes": [[i * 0.5, 0.18 + 0.05 * (i % 3), 46 if i % 2 == 0 else 42, 100] for i in range(16)]}, {"pluck.wav": sample}, True))
        cases.append(("multi: fractional starts", {"id": "mf", "inst": multi, "vol": 0, "pan": 0, "notes": [[0.11 + i * 0.41, 0.35, 55 + i, 100] for i in range(12)]}, {"pluck.wav": sample}, True))
        hot = page.evaluate("[Plugins.newFx('drive','Гітара: кранч'), Plugins.newFx('drive','Барабани: агресія')]")
        for f in hot:
            cases.append((f"fx: drive on bright lead / {f['preset']}", {"id": "g", "inst": {"type": "synth", "params": lead}, "vol": -6, "pan": 0, "fx": [f], "notes": phrase(60)}, None, False))
        cases.append(("fx: drums 808 + comp + limiter", {"id": "dl", "inst": {"type": "drums", "kit": "808", "pads": {}}, "vol": -3, "pan": 0, "fx": [page.evaluate("Plugins.newFx('comp','Барабани: удар')"), page.evaluate("Plugins.newFx('limiter','Master: гучно')")], "notes": drum_notes()}, None, False))
        duck = page.evaluate("Plugins.newFx('duck','Бас під бочку')")
        duck["params"]["source"] = "kick"
        bass = next((p for n, p in presets if "Бас" in n), presets[0][1])
        cases.append(("fx: sidechain bass under kick", {"id": "bass", "inst": {"type": "synth", "params": bass}, "vol": -4, "pan": 0, "fx": [duck], "notes": [[i * 1.0, 0.95, 36 + (i % 4) * 3, 100] for i in range(8)],
                      "_extra": [{"id": "kick", "inst": {"type": "drums", "kit": "808", "pads": {}}, "vol": -6, "pan": 0, "notes": [[i * 0.5, 0.25, 36, 120] for i in range(16)]}]}, None, False))
        gaps = page.evaluate("[Plugins.newFx('transient'), Plugins.newFx('dyneq'), Plugins.newFx('gate'), Plugins.newFx('deess')]")
        for f in gaps:
            cases.append((f"fx: {f['type']} with silent gaps", {"id": "gp", "inst": {"type": "synth", "params": keys}, "vol": -3, "pan": 0, "fx": [f], "notes": [[0, 0.5, 60, 100], [4, 0.5, 64, 100], [6.3, 0.5, 67, 110]]}, None, True))
        p_rev = next(f for n, f in fx_cases if n.startswith("reverb"))
        p_eq = next(f for n, f in fx_cases if n.startswith("eq"))
        cases.append(("mix: bus reverb + master eq", {"id": "y", "inst": {"type": "synth", "params": keys}, "vol": -2, "pan": -0.2, "sends": {"b1": -3}, "notes": phrase(48), "_bus_fx": [p_rev], "_master_fx": [p_eq]}, None, False))
        whole = dict(multi, zones=[dict(multi["zones"][0], pan=0, fixed=True, a=0.003, r=0.004, vlo=100), dict(multi["zones"][0], pan=0, fixed=True, a=0.003, r=0.45, vhi=99)])
        cases.append(("multi: live phrase", {"id": "mlp", "inst": whole, "vol": 0, "pan": 0, "notes": [[i * 0.25, 0.25, 60, 90 if i % 4 == 3 else 100] for i in range(16)]}, {"pluck.wav": sample}, True))
        multi_short = dict(multi, zones=[dict(multi["zones"][0], a=0.4, pan=0)])
        cases.append(("multi: slow attack", {"id": "m2", "inst": multi_short, "vol": 0, "pan": 0, "notes": phrase(48)}, {"pluck.wav": sample}, False))
        def with_mods(notes, P=0.5):
            out = []
            for i, n in enumerate(notes):
                t0, t1 = n[0] * P, (n[0] + n[1]) * P
                md = {}
                if i % 2 == 0:
                    md["bend"] = [[t0, 0], [t0 + (t1 - t0) * 0.4, 200 if i % 4 == 0 else -150], [t1 + 0.3, 0]]
                if i % 3 != 1:
                    md["vib"] = [[t0, 0], [t1, 45]]
                out.append(n[:4] + ([md] if md else []))
            return out
        fm_p = next((p for n, p in presets if (p.get("fm") or {}).get("index", 0) > 0), presets[0][1])
        sub_p = next((p for n, p in presets if p.get("sub", 0) > 0), presets[0][1])
        noise_p = next((p for n, p in presets if p.get("noise", 0) > 0), presets[0][1])
        cases.append(("mods: lead bend and vibrato", {"id": "pb", "inst": {"type": "synth", "params": lead}, "vol": -6, "pan": 0, "notes": with_mods(phrase(60))}, None, True))
        cases.append(("mods: fractional starts", {"id": "pf", "inst": {"type": "synth", "params": keys}, "vol": -6, "pan": 0, "notes": with_mods(frac_notes)}, None, True))
        cases.append(("mods: fm synth", {"id": "pm", "inst": {"type": "synth", "params": fm_p}, "vol": -6, "pan": 0, "notes": with_mods(phrase(48))}, None, not fm_p.get("noise")))
        cases.append(("mods: sub bass", {"id": "ps", "inst": {"type": "synth", "params": sub_p}, "vol": -6, "pan": 0, "notes": with_mods(phrase(36))}, None, not sub_p.get("noise")))
        cases.append(("mods: noisy synth", {"id": "pn", "inst": {"type": "synth", "params": noise_p}, "vol": -6, "pan": 0, "notes": with_mods(phrase(48))}, None, False))
        cases.append(("mods: sampler bend and vibrato", {"id": "pmu", "inst": multi, "vol": 0, "pan": 0, "notes": with_mods(phrase(48))}, {"pluck.wav": sample}, True))
        cases.append(("mods: sampler fractional starts", {"id": "pmf", "inst": multi, "vol": 0, "pan": 0, "notes": with_mods([[0.11 + i * 0.41, 0.35, 55 + i, 100] for i in range(12)])}, {"pluck.wav": sample}, True))
        audio_files = {}
        (tmp / "preview").mkdir()
        for key, src in [("st44", clip_source()), ("mono48", clip_source(sr=48000, stereo=False))]:
            write_wav(tmp / "preview" / f"{key}.wav", src)
            audio_files[key] = base64.b64encode((tmp / "preview" / f"{key}.wav").read_bytes()).decode()
        clips = [{"start": 0.0, "dur": 1.5, "src": 0.2, "gain": 0, "fi": 0.05, "fo": 0.3}, {"start": 3.37, "dur": 1.2, "src": 2.0, "gain": -4, "fi": 0, "fo": 0}, {"start": 6.0, "dur": 2.0, "src": 3.5, "gain": 2, "fi": 0.4, "fo": 0.8}, {"start": 9.5, "dur": 0.7, "src": -0.1, "gain": 0, "fi": 0.01, "fo": 0.01}]
        def clip_track(tid, key, mode="audio", notes=None, inst=None, fx=None):
            return {"id": tid, "inst": inst, "vol": -2, "pan": 0.15, "mode": mode, "fx": fx or [], "notes": notes or [], "audio": {"key": key, "path": str(tmp / "preview" / f"{key}.wav"), "clips": clips}}
        cases.append(("audio: clips with fades and gain", clip_track("a1", "st44"), None, True))
        cases.append(("audio: mono 48 kHz source resampled", clip_track("a2", "mono48"), None, True))
        cases.append(("audio: start inside a clip fade", dict(clip_track("a3", "st44"), _from=6.1), None, True))
        cases.append(("audio: clips with MIDI and effects", clip_track("a4", "st44", "both", phrase(48), {"type": "synth", "params": keys}, [p_eq]), None, True))
        kits = page.evaluate("DRUM_KITS.map((k) => k[0]).filter((k) => KIT_SYN.has(k) || k === 'design')")
        for kit in kits:
            cases.append((f"kit: {kit}", {"id": "k_" + kit, "inst": {"type": "drums", "kit": kit, "pads": {"snare": {"pan": 0.3, "tune": 1}, "hat": {"decay": 0.6}}}, "vol": -3, "pan": 0, "notes": drum_notes() + [[1.25, 0.25, 39, 100], [2.75, 0.25, 37, 90], [3.25, 0.25, 56, 90], [5.5, 0.25, 41, 100]]}, None, False))
        kick = {"sr": 44100, "channels": [(np.sin(2 * np.pi * 55 * np.arange(22050) / 44100 * (1 + 2 * np.exp(-np.arange(22050) / 2000))) * np.exp(-np.arange(22050) / 6000) * 0.8).astype(np.float32).tolist()]}
        snr = {"sr": 48000, "channels": [x.tolist() for x in (np.random.default_rng(5).standard_normal((2, 14400)) * np.exp(-np.arange(14400) / 3000) * 0.3).astype(np.float32)]}
        kick_s = write_wav(tmp / "samples" / "kick1.wav", kick)
        snr_s = write_wav(tmp / "samples" / "snr1.wav", snr)
        pads = {"kick": {"sample": "kick1.wav", "vol": 0.9}, "snare": {"sample": "snr1.wav", "pan": -0.4, "decay": 0.5, "tune": -2}}
        cases.append(("kit: song kit with own samples", {"id": "ks", "inst": {"type": "drums", "kit": "song", "pads": pads}, "vol": -3, "pan": 0, "notes": drum_notes() + [[0.37, 0.25, 36, 90]]}, {"drum:kick:kick1.wav": kick_s, "drum:snare:snr1.wav": snr_s, "drum:kick": kick_s, "drum:snare": snr_s}, False))
        pk_files, pk_samples = {}, {}
        for role, n, f0, dec in [("kick", 3, 55, 5000), ("snare", 4, 190, 3500), ("hat", 6, 0, 1200), ("open", 3, 0, 5000)]:
            names = []
            for k in range(n):
                rng = np.random.default_rng(100 + k + len(pk_samples))
                ln = 16000
                tt = np.arange(ln) / 44100
                y = (np.sin(2 * np.pi * f0 * (1 + 0.01 * k) * tt) * 0.6 if f0 else 0) + rng.standard_normal(ln) * (0.3 if f0 else 0.5)
                y = (y * np.exp(-np.arange(ln) / (dec * (1 + 0.05 * k)))).astype(np.float32)
                nm = f"pk_{role}{k}.wav"
                pk_samples[f"drum:{role}:{nm}"] = write_wav(tmp / "samples" / nm, {"sr": 44100, "channels": [y.tolist(), (y * 0.9).tolist()]})
                names.append(nm)
            pk_files[role] = names
        pk_notes = [[i * 0.25, 0.2, 42, 40 + (i * 37) % 88] for i in range(32)] + [[i * 1.0, 0.25, 36, 70 + (i % 3) * 25] for i in range(8)] + [[i * 1.0 + 0.5, 0.25, 38, 50 + (i % 4) * 25] for i in range(8)] + [[3.75, 0.25, 46, 90], [7.75, 0.25, 46, 60]]
        cases.append(("kit: genre kit takes and soft hits", {"id": "pk", "inst": {"type": "drums", "kit": "pk:ptest", "pads": {}}, "vol": -3, "pan": 0, "notes": pk_notes, "_pk": pk_files}, pk_samples, True))
        waves = page.evaluate("Object.entries(WAVES).map(([k, v]) => [k, v[1]])")
        lfo_sets = [("pitch", [{"on": True, "dest": "pitch", "depth": 0.4, "rate": 5.5, "shape": "sine"}]), ("filter", [{"on": True, "dest": "filter", "depth": 0.5, "rate": 3, "shape": "triangle"}]),
                    ("amp", [{"on": True, "dest": "amp", "depth": 0.7, "rate": 6, "shape": "square"}]), ("pan", [{"on": True, "dest": "pan", "depth": 0.8, "rate": 1.5, "shape": "sine"}]),
                    ("all four", [{"on": True, "dest": "pitch", "depth": 0.2, "rate": 6, "shape": "sine"}, {"on": True, "dest": "filter", "depth": 0.4, "rate": 2, "shape": "sawtooth"}, {"on": True, "dest": "amp", "depth": 0.3, "rate": 4, "shape": "triangle"}, {"on": True, "dest": "pan", "depth": 0.5, "rate": 1, "shape": "sine"}])]
        for nm, lf in lfo_sets:
            cases.append((f"voice: synth lfo {nm}", {"id": "vl", "inst": {"type": "synth", "params": dict(keys, lfo=lf)}, "vol": -4, "pan": 0, "notes": phrase(48)}, None, nm != "pan"))
        for wn, h in waves:
            cases.append((f"voice: synth wave {wn}", {"id": "vw", "inst": {"type": "synth", "params": dict(lead, wave={"on": True, "h": h})}, "vol": -4, "pan": 0, "notes": phrase(48) + [[8, 1, 84, 100], [9, 1, 96, 100]]}, None, not lead.get("noise")))
        cases.append(("voice: synth wave + lfo + bend", {"id": "vx", "inst": {"type": "synth", "params": dict(fm_p, wave={"on": True, "h": waves[0][1]}, lfo=lfo_sets[0][1])}, "vol": -4, "pan": 0, "notes": with_mods(phrase(48))}, None, not fm_p.get("noise")))
        cases.append(("voice: fm synth wave", {"id": "vx1", "inst": {"type": "synth", "params": dict(fm_p, wave={"on": True, "h": waves[0][1]})}, "vol": -4, "pan": 0, "notes": phrase(48)}, None, not fm_p.get("noise")))
        cases.append(("voice: fm synth lfo", {"id": "vx2", "inst": {"type": "synth", "params": dict(fm_p, lfo=lfo_sets[0][1])}, "vol": -4, "pan": 0, "notes": phrase(48)}, None, not fm_p.get("noise")))
        cases.append(("voice: lead lfo + bend", {"id": "vx3", "inst": {"type": "synth", "params": dict(lead, lfo=lfo_sets[0][1])}, "vol": -4, "pan": 0, "notes": with_mods(phrase(48))}, None, not lead.get("noise")))
        smp = {"type": "sampler", "sample": "pluck.wav", "params": {"root": 60, "tune": 0, "gain": 0.8, "amp": {"a": 0.01, "d": 0.2, "s": 0.8, "r": 0.2}}}
        cases.append(("voice: sampler", {"id": "vs", "inst": smp, "vol": 0, "pan": 0, "notes": phrase(48) + [[8.13, 0.4, 67, 90]]}, {"sample:pluck.wav": sample}, True))
        cases.append(("voice: sampler one-shot", {"id": "vo", "inst": dict(smp, params=dict(smp["params"], oneshot=True)), "vol": 0, "pan": 0, "notes": phrase(48)}, {"sample:pluck.wav": sample}, True))
        grain = dict(smp, params=dict(smp["params"], grain={"on": True, "pos": 0.3, "scan": 0.1, "spray": 0.05, "size": 0.08, "density": 25, "pitchRand": 0, "width": 0.5}))
        cases.append(("voice: granular sampler", {"id": "vg", "inst": grain, "vol": 0, "pan": 0, "notes": phrase(48)}, {"sample:pluck.wav": sample}, False))
        grain0 = dict(smp, params=dict(smp["params"], grain={"on": True, "pos": 0.3, "scan": 0.1, "spray": 0, "size": 0.08, "density": 25, "pitchRand": 0, "width": 0}))
        cases.append(("voice: granular sampler without randomness", {"id": "vg0", "inst": grain0, "vol": 0, "pan": 0, "notes": phrase(48)}, {"sample:pluck.wav": sample}, True))
        cases.append(("voice: transition fx", {"id": "vt", "inst": {"type": "trfx", "gain": 0.8}, "vol": -3, "pan": 0, "notes": [[0, 2, 37, 100], [2, 1, 38, 100], [3, 1, 39, 100], [4, 2, 40, 100], [6, 1, 41, 100], [7, 1, 42, 100]]}, None, False))
        sing = {"id": "vox", "inst": {"type": "synth", "params": dict(keys, lfo=[{"on": True, "dest": "pitch", "depth": 0.25, "rate": 5.5, "shape": "sine"}])}, "vol": -4, "pan": 0,
                "notes": [[i * 1.0, 0.95, [62, 65, 69, 67, 64, 60, 62, 71][i % 8], 100] for i in range(8)]}
        for tp, params in [("tune", {"key": "auto", "scale": "auto", "speed": 40, "amount": 1, "human": 10, "shift": 0, "mix": 1}), ("tune", {"key": "2", "scale": "pmin", "speed": 0, "amount": 1, "human": 0, "shift": 0, "mix": 1}),
                           ("tune", {"key": "auto", "scale": "major", "speed": 30, "amount": 1, "human": 5, "shift": -12, "mix": 0.45}), ("harm", {"key": "auto", "scale": "auto", "v1": 2, "v2": 4, "v3": -7, "level": 0.6, "spread": 0.6}),
                           ("harm", {"key": "5", "scale": "minor", "v1": "-2", "v2": "0", "v3": "7", "level": 0.8, "spread": 0.3})]:
            cases.append((f"fx: {tp} {json.dumps(params, ensure_ascii=False)[:60]}", dict(sing, fx=[{"type": tp, "on": True, "params": params}], _key=(9, "minor")), None, True))
        if args.only:
            cases = [c for c in cases if args.only in c[0]]
        if args.limit:
            cases = cases[: args.limit]
        for name, track, samples, det in cases:
            track = dict(track)
            bus_fx, master_fx = track.pop("_bus_fx", []), track.pop("_master_fx", [])
            buses = [dict(b, fx=bus_fx) for b in bus] if "mix:" in name else None
            extra = track.pop("_extra", [])
            start = track.pop("_from", 0)
            key = track.pop("_key", None)
            pk_test = track.pop("_pk", None)
            last = [n[0] + n[1] for n in track["notes"]] + [c["start"] + c["dur"] / 0.5 for c in (track.get("audio") or {}).get("clips", [])]
            plan = plan_for(track, buses, end=max(8.0, max(last)))
            plan["from"] = start
            if key:
                plan["tonic"], plan["mode"] = key
            plan["tracks"] = [track] + extra
            plan["master"]["fx"] = master_fx
            plan["bpm"] = 120
            if pk_test:
                plan["pk_test"] = pk_test
            plan["project_dir"] = str(tmp)
            pf = tmp / "plan.json"
            pf.write_text(json.dumps(plan), encoding="utf-8")
            t0 = time.perf_counter()
            enc = page.evaluate("([p, s, a]) => window.__renderPlan(p, s, a)", [plan, samples or {}, {k: v for k, v in audio_files.items() if any((t.get("audio") or {}).get("key") == k for t in plan["tracks"])}])
            t_web = time.perf_counter() - t0
            web = np.stack([np.frombuffer(base64.b64decode(c), dtype="<f4") for c in enc[:2]])
            from app.engine.native_render import prepare
            plan = prepare(json.loads(enc[2]), tmp)
            pf.write_text(json.dumps(plan), encoding="utf-8")
            t0 = time.perf_counter()
            r = subprocess.run([args.bin, "--plan", str(pf), "--out", str(tmp / "n.wav"), "--sr", str(SR)], capture_output=True, text=True)
            t_nat = time.perf_counter() - t0
            if r.returncode:
                results.append({"case": name, "pass": False, "error": r.stdout + r.stderr})
                continue
            rep = json.loads(r.stdout)
            nat = read_wav_float(tmp / "n.wav")
            from app.engine.native_render import has_random_fx, RANDOM_BALANCE_TOL
            res = compare(web, nat, SR, RANDOM_BALANCE_TOL if has_random_fx(plan) else 0.5)
            if not det:
                res.pop("correlation", None)
            res.update(case=name, web_seconds=round(t_web, 3), native_seconds=round(t_nat, 3), warnings=rep.get("warnings", []))
            results.append(res)
            print(("ok  " if res["pass"] else "BAD ") + name, res["level_diff_db"], res["band_max_abs_db"], res.get("correlation", ""), flush=True)
        browser.close()
    summary = {"cases": len(results), "passed": sum(1 for r in results if r.get("pass")), "sample_rate": SR, "criteria": "level within 1 dB, octave bands within 3 dB (bands within 30 dB of the loudest), L/R balance within 0.5 dB; 1.5 dB for the reverb with a randomly generated impulse, whose browser-vs-browser spread reaches 1.05 dB", "results": results}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{summary['passed']}/{summary['cases']} passed")
    return 0 if summary["passed"] == summary["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
