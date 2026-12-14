import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "app" / "ui"
OUT = ROOT / "app" / "engine" / "arranger" / "ui_presets.json"
FILES = ["dsp.js", "plugins.js", "sfui.js", "mixing.js", "beats.js", "sound3.js", "sounds4.js", "arrange.js", "library.js", "native.js"]
STUB = (
    "var rebuildStrips = () => {}, applyGains = () => {}, dockTarget = () => null, liveStrip = () => null, renderPlugin = () => {}, renderMixQuick = null, renderAll = null, renderDock = () => {};"
    " var MENUS = {}; var S = {}; var period = () => 0.5; var LAYOUTS = new Proxy({}, { get: (o, k) => o[k] || (o[k] = {}) }); var arranged = (t) => t.notes || [];"
    " var renderInstTab = () => {}; var hmRebuild = () => {}; var renderSynth = () => {}; var renderDrums = () => {}; var renderSampler = () => {}; var clamp = (x, a, b) => Math.min(b, Math.max(a, x));"
)
DUMP = """() => {
  let seed = 1;
  Math.random = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const synth = {};
  for (const items of Object.values(Plugins.SYNTH_PRESETS)) for (const n of Object.keys(items)) synth[n] = Plugins.presetByName(n);
  const fx = {};
  for (const [t, def] of Object.entries(Plugins.FX)) {
    fx[t] = { "": Plugins.newFx(t).params };
    for (const p of Object.keys(def.presets || {})) fx[t][p] = Plugins.newFx(t, p).params;
  }
  const pitches = [35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 59, 69, 70, 75, 76];
  const kits = {};
  for (const [kit] of DRUM_KITS) {
    if (kit === "song" || kit === "808" || kit === "acoustic" || kit.startsWith("pk:")) continue;
    const tables = [], voices = {};
    const inst = { type: "drums", kit, pads: {} };
    for (const p of pitches) for (const v of [70, 100, 127]) {
      const r = nativeRecordVoice(inst, p, v / 127, 0.25, new Map(), new Map(), 44100, tables, null);
      if (r && r.nodes.length) voices[p + ":" + v] = r;
    }
    kits[kit] = { voices, curves: tables.map((x) => x.kind === "curve" ? JSON.parse(x.data) : []), waves: tables.map((x) => x.kind === "wave" ? JSON.parse(x.data) : null) };
  }
  return { synth, fx, kits };
}"""


def dump() -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        pg.goto("about:blank")
        pg.add_script_tag(content=STUB)
        for f in FILES:
            pg.add_script_tag(content=(UI / f).read_text(encoding="utf-8"))
        data = pg.evaluate(DUMP)
        b.close()
    return data


def canon(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    data = dump()
    text = canon(data)
    if args.check:
        same = OUT.exists() and canon(json.loads(OUT.read_text(encoding="utf-8"))) == text
        print("ui_presets.json is up to date" if same else "ui_presets.json is stale: run tools/export_presets.py")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(data['synth'])} synth presets, {sum(len(v) for v in data['fx'].values())} effect presets, {len(data['kits'])} drum kits, {OUT.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
