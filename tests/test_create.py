import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_create_")
os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ.setdefault("TORCH_HOME", tempfile.mkdtemp(prefix="inkbeat_models_"))

import pytest

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def test_plan_keeps_shared_packages():
    from app.engine import sidecar as SC

    rows = [("torch", "2.0.0", ""), ("numpy", "1.26.4", ""), ("transformers", "4.45.1", ""), ("mido", "1.3.3", ""),
            ("nvidia-cublas-cu12", "12.1", ""), ("anticipation", "", "https://example.org/a.zip"), ("filelock", "3.0", "")]
    have = {"torch": "2.7.1+cu128", "numpy": "2.2.0", "mido": "1.3.3", "filelock": "3.18.0"}
    assert SC.plan(rows, have) == ["transformers==4.45.1", "anticipation @ https://example.org/a.zip"]


def test_torch_pin_uses_matching_index():
    from app.engine import sidecar as SC

    assert SC._torch_pin({"torch": "2.7.1+cpu"}) == (["torch==2.7.1"], [])
    assert SC._torch_pin({"torch": "2.7.1+cu124"}) == (["torch==2.7.1"], [])
    assert SC._torch_pin({}) == ([], [])
    assert SC._torch_local({"torch": "2.7.1+cu124"}) == "cu124" and SC._torch_local({"torch": "2.7.1"}) == ""


def test_tied_packages_follow_torch_build(tmp_path, monkeypatch):
    from app.engine import sidecar as SC

    monkeypatch.setattr(SC, "base", lambda: tmp_path)
    monkeypatch.setattr(SC, "_uv", lambda: None)
    monkeypatch.setattr(SC, "_installed", lambda: {"torch": "2.7.1+cpu"})
    monkeypatch.setattr(SC, "resolve", lambda specs: [("torch", "2.7.1", ""), ("torchvision", "0.22.1", ""), ("diffsynth", "2.2.3", "")])
    calls = []
    monkeypatch.setattr(SC, "_run", lambda cmd, **kw: calls.append(cmd[cmd.index("--quiet") + 1:]) or "")
    SC.install("t", ["diffsynth==2.2.3"])
    assert calls[0][-1] == "diffsynth==2.2.3"
    assert "torchvision==0.22.1+cpu" in calls[1] and calls[1][-1].endswith("/whl/cpu")
    assert not any(any(x.startswith("torch==") for x in c) for c in calls)


def test_sidecar_runs_tasks_in_isolated_env(tmp_path, monkeypatch):
    from app.engine import sidecar as SC

    monkeypatch.setattr(SC, "base", lambda: tmp_path)
    d = tmp_path / "t"
    (d / "fakepkg").mkdir(parents=True)
    (d / "fakepkg" / "__init__.py").write_text("__version__ = '9.9'\n", encoding="utf-8")
    (d / "inkbeat_env.json").write_text(json.dumps({"specs": []}), encoding="utf-8")
    seen = []
    r = SC.run("t", "probe", {"modules": ["fakepkg", "json", "missing_pkg_x"]}, seen.append)
    assert r["modules"]["fakepkg"]["version"] == "9.9" and str(d) in r["modules"]["fakepkg"]["file"]
    assert "error" in r["modules"]["missing_pkg_x"] and "json" in r["modules"]
    with pytest.raises(RuntimeError):
        SC.run("t", "nope", {})
    with pytest.raises(RuntimeError):
        SC.run("absent", "probe", {})


def test_new_catalog_entries_and_gpu_rule(monkeypatch):
    from app.engine import extra_models as X

    for k in ("piano", "clap", "accomp", "song"):
        assert k in X.CATALOG and k in X.ORDER and X.CATALOG[k]["title"]
        assert X.path(k) is None
    monkeypatch.setattr(X, "gpu_ok", lambda: False)
    assert "song" not in X.auto_list() and "song_plan" not in X.auto_list() and "accomp" in X.auto_list() and "multi" not in X.CATALOG
    monkeypatch.setattr(X, "gpu_ok", lambda: True)
    assert X.auto_list()[-2:] == ["song", "song_plan"]
    assert X.CATALOG["song_plan"]["env_of"] == "song" and X.path("song_plan") is None
    st = X.status()
    assert st["models"]["song"]["gpu"] and "free" in st
    assert "diffsynth==2.2.0" in X.CATALOG["song"]["env"]


def test_download_refuses_without_space(monkeypatch):
    from app.engine import extra_models as X

    monkeypatch.setattr(X, "free_bytes", lambda: 10)
    with pytest.raises(RuntimeError, match="місця"):
        X.download("song")


def test_env_download_flow(tmp_path, monkeypatch):
    from app.engine import extra_models as X
    from app.engine import sidecar as SC

    monkeypatch.setattr(X, "folder", lambda: tmp_path)
    monkeypatch.setattr(X, "free_bytes", lambda: 1 << 50)
    calls = []

    def install(key, specs, progress=None, bare=None):
        calls.append(("install", key))
        d = tmp_path / "envs" / key
        d.mkdir(parents=True, exist_ok=True)
        (d / "inkbeat_env.json").write_text("{}", encoding="utf-8")
        return d

    def run(key, task, args, progress=None, **kw):
        calls.append((task, key))
        if task == "probe":
            return {"modules": {m: {"version": "1"} for m in args["modules"]}}
        Path(args["dir"]).mkdir(parents=True, exist_ok=True)
        return {"ok": True}

    monkeypatch.setattr(SC, "install", install)
    monkeypatch.setattr(SC, "run", run)
    monkeypatch.setattr(SC, "env_dir", lambda k: tmp_path / "envs" / k)
    X.download("clap")
    assert [c[0] for c in calls] == ["install", "probe", "fetch"]
    assert X.path("clap") == tmp_path / "ib_clap"
    X.remove("clap")
    assert X.path("clap") is None and not (tmp_path / "envs" / "clap").exists()


def test_midi_roundtrip_groups_instruments(tmp_path):
    from app.engine import compose as CM

    parts = [{"program": 33, "notes": [[0.0, 0.5, 40, 100], [0.5, 0.5, 43, 90]]},
             {"program": 0, "notes": [[0.0, 1.0, 60, 80], [0.0, 1.0, 64, 80]]},
             {"drums": True, "program": 0, "notes": [[0.0, 0.1, 36, 120], [0.5, 0.1, 38, 110]]}]
    f = tmp_path / "x.mid"
    CM.write_midi(f, parts, 120)
    back = CM.read_midi(f)
    kinds = {(g["kind"], g["drums"]): g for g in back}
    assert ("bass", False) in kinds and ("piano", False) in kinds and ("drums", True) in kinds
    bass = kinds[("bass", False)]
    assert [n[2] for n in bass["notes"]] == [40, 43]
    assert abs(bass["notes"][1][0] - 0.5) < 0.01 and abs(bass["notes"][0][1] - 0.5) < 0.01
    assert CM.family(41) == ("Струнні", "strings") and CM.family(0, True)[1] == "drums"


def test_sound_search_ranks_by_similarity(tmp_path, monkeypatch):
    from app.engine import compose as CM
    from app.engine import extra_models as X
    from app.engine import sidecar as SC

    monkeypatch.setattr(X, "folder", lambda: tmp_path)
    (tmp_path / "ib_clap").mkdir()
    monkeypatch.setattr(CM, "need", lambda k: None)
    files = []
    for i, name in enumerate(["bass.wav", "guitar.wav", "choir.wav"]):
        f = tmp_path / name
        f.write_bytes(b"x")
        files.append(f)
    vec = {"bass.wav": [1, 0, 0], "guitar.wav": [0, 1, 0], "choir.wav": [0.6, 0.8, 0]}
    asked = []

    def run(key, task, args, progress=None, **kw):
        asked.append(task)
        if task == "clap_index":
            return {"vectors": {f: vec[Path(f).name] for f in args["files"]}}
        return {"vectors": [[0, 1, 0]]}

    monkeypatch.setattr(SC, "run", run)
    hits = CM.search("гітара", files)
    assert [h["name"] for h in hits] == ["guitar.wav", "choir.wav", "bass.wav"]
    asked.clear()
    CM.search("бас", files)
    assert asked == ["clap_text"]


def test_song_validates_and_writes_meta(tmp_path, monkeypatch):
    from app.engine import compose as CM
    from app.engine import sidecar as SC

    monkeypatch.setattr(CM, "need", lambda k: None)
    seen = {}

    def run(key, task, args, progress=None, **kw):
        seen.update(args)
        Path(args["out"]).write_bytes(b"\0" * 5000)
        return {"path": args["out"]}

    monkeypatch.setattr(SC, "run", run)
    out = CM.song({"title": 'Літо: "мрія"', "prompt": "pop", "lyrics": "", "duration": 999, "steps": 100}, tmp_path)
    assert out.name == "Літо мрія.wav" and seen["lyrics"] == "[Instrumental]" and seen["duration"] == 285 and seen["steps"] == 32
    assert json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))["prompt"] == "pop, instrumental"
    with pytest.raises(ValueError):
        CM.song({"task": "repaint", "src": str(out), "ranges": [[1, 1.5]]}, tmp_path)
    with pytest.raises(ValueError):
        CM.song({"task": "explode"}, tmp_path)


def test_create_api_guards(monkeypatch):
    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.get("/api/song/options", headers={**HOST, "Sec-Fetch-Site": "same-origin"})
    j = r.get_json()
    assert r.status_code == 200 and j["ready"] is False and any(k == "uk" for k, _ in j["langs"])
    r = c.post("/api/song/generate", json={"task": "text2music", "prompt": "pop"}, headers=OWN)
    assert r.status_code == 400 and "Створення пісень" in r.get_json()["error"]
    r = c.post("/api/sound_search", json={"text": ""}, headers=OWN)
    assert r.status_code == 400
    r = c.post("/api/sound_search", json={"text": "бас"}, headers=OWN)
    assert r.status_code == 400 and "Пошук звуків" in r.get_json()["error"]


def test_create_ui_wired():
    ui = ROOT / "app" / "ui"
    html = (ui / "index.html").read_text(encoding="utf-8")
    assert "/ui/tabs.js" in html and "/ui/create.js" in html and 'id="mode-song"' in html
    src = (ui / "create.js").read_text(encoding="utf-8")
    for name in ("function openSongStudio", "function openSoundSearch", "function openAccomp", "function sgPianoNotes", "function openTagger"):
        assert name in src
    assert "sgTrackItems" in (ui / "editor.js").read_text(encoding="utf-8")
    vend = ui / "vendor" / "alphatab"
    for f in ("alphaTab.min.js", "font/Bravura.woff2", "soundfont/sonivox.sf2", "LICENSE.txt"):
        assert (vend / f).exists(), f


@pytest.mark.skipif(not shutil.which("node"), reason="node")
def test_tabs_text_parses_in_renderer():
    script = r"""
const fs=require('fs'),vm=require('vm');const R=process.argv[1];
const at=require(R+'/vendor/alphatab/alphaTab.min.js');
const tracks=[{id:'g',name:'Гітара',kind:'guitar',program:25,notes:[[0,1,64,90],[0,1,60,90],[0,1,55,90],[1,0.5,67,90],[1.5,2.5,69,90],[4,0.75,40,80],[4.75,0.25,43,80],[5,3,45,80]]},
{id:'b',name:'Бас',kind:'bass',program:33,notes:[[0,2,28,90],[2,2,31,90],[4,6,33,90],[10,1,20,90]]},{id:'p',name:'Клавіші',kind:'piano',program:0,notes:[[0,4,60,90],[0,4,64,90],[4,1.5,61,90]]}];
const ctx={S:{B:{timing:{bpb:4,bpm:118},key:{tonic:3,mode:'minor'},project:{title:'Т "x"'}},mix:{}},MENUS:{"Інструменти":()=>[]},needProject:f=>f,trackNotes:t=>t.notes,arranged:t=>t.notes,tmM:x=>x,findT:id=>tracks.find(t=>t.id===id)};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(R+'/score.js','utf8')+fs.readFileSync(R+'/tabs.js','utf8')+';this.tbTex=tbTex;this.TB=TB;',ctx);
const out=[];
for(const v of ['both','tabs','score']){ctx.TB.view.g=v;ctx.TB.tune.b=v==='tabs'?'five':'std';const imp=new at.importer.AlphaTexImporter();imp.initFromString(ctx.tbTex(['g','b','p'],1,3),new at.Settings());const sc=imp.readScore();
const g=sc.tracks[0].staves[0].bars.flatMap(b=>b.voices[0].beats.flatMap(x=>x.notes.map(n=>n.realValue)));new at.exporter.Gp7Exporter().export(sc,new at.Settings());
out.push({v,bars:sc.masterBars.length,tabs:sc.tracks[0].staves[0].showTablature,g});}
console.log(JSON.stringify(out));
"""
    r = subprocess.run(["node", "-e", script, str(ROOT / "app" / "ui")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0, r.stderr[-800:]
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert [x["bars"] for x in res] == [3, 3, 3]
    assert res[0]["tabs"] and res[1]["tabs"] and not res[2]["tabs"]
    assert sorted(res[0]["g"][:3]) == [55, 60, 64] and res[0]["g"][3:5] == [67, 69]


def test_create_code_has_no_comments():
    import re

    for f in ("tabs.js", "create.js", "launchpad.js", "loopstation.js"):
        src = (ROOT / "app" / "ui" / f).read_text(encoding="utf-8")
        assert not re.search(r"(^|\s)//\s", src) and not re.search(r"/\*(?![\"'`])", src), f


def test_new_scripts_do_not_clash_with_globals():
    import re

    ui = ROOT / "app" / "ui"
    rx = re.compile(r"^(?:const|let|var|function|async function|class)\s+([A-Za-z_$][\w$]*)", re.M)
    owners = {}
    for f in sorted(ui.glob("*.js")):
        if f.name.startswith("i18n_"):
            continue
        for name in rx.findall(f.read_text(encoding="utf-8")):
            owners.setdefault(name, set()).add(f.name)
    clash = {n: o for n, o in owners.items() if len(o) > 1 and o & {"tabs.js", "create.js", "hear.js", "launchpad.js", "loopstation.js", "library.js"}}
    assert not clash, clash


@pytest.mark.skipif(not shutil.which("node"), reason="node")
def test_install_window_ignores_gpu_only_modules():
    script = r"""
const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(process.argv[1],'utf8');
const body=src.slice(src.indexOf('function xmmMissing'),src.indexOf('async function xmmStart'));
const ctx={};vm.createContext(ctx);vm.runInContext(body+';this.f=xmmMissing;',ctx);
const st={engine:true,order:['piano','clap','song'],install:['piano','clap'],models:{piano:{ready:true},clap:{ready:true},song:{ready:false}}};
const a=ctx.f(st);st.models.clap.ready=false;const b=ctx.f(st);
console.log(JSON.stringify([a,b]));
"""
    r = subprocess.run(["node", "-e", script, str(ROOT / "app" / "ui" / "modules.js")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stderr[-400:]
    assert json.loads(r.stdout.strip()) == [[], ["clap"]]


def test_weak_gpu_is_not_used_for_songs(monkeypatch):
    import types

    from app.engine import sidework as W

    def fake(gb, cc):
        props = types.SimpleNamespace(total_memory=gb * 2 ** 30, major=cc[0], minor=cc[1])
        cuda = types.SimpleNamespace(is_available=lambda: True, get_device_properties=lambda i: props)
        return types.SimpleNamespace(cuda=cuda, backends=types.SimpleNamespace())

    for gb, cc, want in ((2, (6, 1), "cpu"), (3, (7, 5), "cpu"), (4, (6, 1), "cuda"), (8, (8, 6), "cuda"), (8, (5, 2), "cpu")):
        monkeypatch.setitem(sys.modules, "torch", fake(gb, cc))
        assert W.song_device()[0] == want, (gb, cc)


def test_song_memory_plans_and_fallback(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")

    from app.engine import sidework as W

    assert W.memory_plan("cpu", 0, 6.5) == "fp8" and W.memory_plan("cpu", 0, 7.5) == "half" and W.memory_plan("cpu", 0, 12) == "half" and W.memory_plan("cpu", 0, 32) == "full"
    assert W.memory_plan("cuda", 8, 16) == "gpu_low" and W.memory_plan("cuda", 8, 6) == "gpu_fp8" and W.memory_plan("cuda", 24, 16) == "gpu" and W.memory_plan("cuda", 2, 16) == "gpu_low"
    assert W._vram("fp8", "cpu", torch)["offload_dtype"] == torch.float8_e4m3fn and W._vram("fp8", "cpu", torch, True)["offload_dtype"] == torch.bfloat16
    assert W._vram("half", "cpu", torch)["offload_dtype"] == torch.bfloat16 and W._vram("gpu_fp8", "cuda", torch)["computation_device"] == "cuda"
    assert not any(v == "disk" for p in ("fp8", "half", "gpu_low", "gpu_fp8") for v in W._vram(p, "cpu", torch).values())
    assert W.low_memory(RuntimeError("The paging file is too small for this operation to complete. (os error 1455)"))
    assert not W.low_memory(ValueError("bad lyrics"))
    assert "файл підкачки" in W.clean("The paging file is too small for this operation to complete. (os error 1455)")
    tried = []

    class Pipe:
        def __call__(self, **kw):
            return torch.zeros(2, 48000)

    def fake_pipe(root, dev, plan):
        tried.append(plan)
        if plan != "fp8":
            raise RuntimeError("The paging file is too small for this operation to complete. (os error 1455)")
        return Pipe()

    monkeypatch.setattr(W, "_song_pipe", fake_pipe)
    monkeypatch.setattr(W, "_song_pipe_staged", lambda root, plan: W._song_pipe(root, "cpu", plan))
    monkeypatch.setattr(W, "song_device", lambda **kw: ("cpu", 0.0))
    monkeypatch.setattr(W, "ram_gb", lambda: 12.0)
    monkeypatch.setattr(W, "say", lambda f: None)
    out = tmp_path / "s.wav"
    r = W.song({"models": str(tmp_path), "out": str(out), "prompt": "pop", "duration": 10})
    assert tried == ["half", "fp8"] and r["plan"] == "fp8" and out.exists()
    tried.clear()
    monkeypatch.setattr(W, "_song_pipe", lambda root, dev, plan: tried.append(plan) or (_ for _ in ()).throw(RuntimeError("os error 1455")))
    with pytest.raises(MemoryError):
        W.song({"models": str(tmp_path), "out": str(out), "prompt": "pop", "duration": 10})
    assert tried == ["half", "fp8"]


def test_reports_keep_their_version(tmp_path, monkeypatch):
    from app.engine import reports as R

    monkeypatch.setattr(R, "LOG", tmp_path / "e.jsonl")
    monkeypatch.setattr(R, "DIR", tmp_path)
    (tmp_path / "e.jsonl").write_text(json.dumps({"id": "old1", "at": "2026-11-30 15:40:59", "kind": "engine", "message": "RuntimeError: paging", "stack": "", "context": {}, "sent": False}) + "\n", encoding="utf-8")
    new = R.record("engine", "RuntimeError: fresh")
    its = {i["id"]: i for i in R.items()}
    assert its["old1"]["old"] and not its[new["id"]]["old"] and its[new["id"]]["v"] == R.UPD.VERSION
    txt = R.compose(["old1"])["text"]
    assert "версія старіша (до оновлення)" in txt
    assert f"версія {R.UPD.VERSION}]" in R.compose([new["id"]])["text"]


def test_song_retries_after_crash(tmp_path, monkeypatch):
    from app.engine import compose as CM
    from app.engine import sidecar as SC

    monkeypatch.setattr(CM, "need", lambda k: None)
    seen = []

    def run(key, task, args, progress=None, **kw):
        seen.append(args.get("plan"))
        if args.get("plan") is None:
            raise SC.CrashError("Процес закрився через нестачу пам'яті (код 0xc0000409).", "gpu_low on cuda")
        if args["plan"] == "gpu_fp8":
            raise SC.CrashError("Обробка несподівано зупинилась.", "gpu_fp8 on cuda")
        Path(args["out"]).write_bytes(b"\0" * 5000)
        return {"plan": "fp8"}

    monkeypatch.setattr(SC, "run", run)
    out = CM.song({"prompt": "pop", "duration": 20}, tmp_path)
    assert seen == [None, "gpu_fp8", "fp8"] and out.exists()
    seen.clear()

    def run2(key, task, args, progress=None, **kw):
        seen.append(args.get("plan"))
        if args.get("plan") == "gpu_fp8":
            return {"skip": True}
        raise SC.CrashError("Процес закрився через нестачу пам'яті.", "fp8 on cpu")

    monkeypatch.setattr(SC, "run", run2)
    with pytest.raises(RuntimeError, match="найекономнішому"):
        CM.song({"prompt": "pop", "duration": 20}, tmp_path)
    assert seen == [None, "gpu_fp8"]


def test_sidecar_reports_native_crash(tmp_path, monkeypatch):
    from app.engine import sidecar as SC

    monkeypatch.setattr(SC, "base", lambda: tmp_path)
    d = tmp_path / "c"
    d.mkdir()
    (d / "inkbeat_env.json").write_text("{}", encoding="utf-8")
    (d / "app").mkdir()
    monkeypatch.setattr(SC, "BOOT", "import sys,os\nsys.stderr.write('plan fp8 on cpu\\n');sys.stderr.write('Windows fatal exception: access violation\\n');sys.stderr.write('  File \"<string>\", line 5 in <module>\\n');sys.stderr.flush()\nos._exit(3)\n")
    with pytest.raises(SC.CrashError) as e:
        SC.run("c", "probe", {})
    assert "код 0x3" in str(e.value) and e.value.stage == "fp8 on cpu"
    assert "<string>" not in str(e.value) and "access violation" not in str(e.value)


def test_fp8_storage_on_real_layers(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("diffsynth")
    import importlib

    from safetensors.torch import save_file
    from diffsynth.configs.vram_management_module_maps import VRAM_MANAGEMENT_MODULE_MAPS as MAPS
    from diffsynth.core.loader.model import load_model
    from diffsynth.models.ace_step_dit import AceStepDiTModel

    from app.engine import sidework as W

    imp = lambda p: getattr(importlib.import_module(p.rsplit(".", 1)[0]), p.rsplit(".", 1)[1])
    torch.manual_seed(0)
    cfg = dict(hidden_size=64, intermediate_size=128, num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2, head_dim=16)
    ref = AceStepDiTModel(**cfg).eval()
    path = str(tmp_path / "d.safetensors")
    save_file({k: v.contiguous() for k, v in ref.state_dict().items()}, path)
    a = dict(hidden_states=torch.randn(1, 16, 64), timestep=torch.tensor([0.5]), timestep_r=torch.tensor([0.5]), attention_mask=torch.ones(1, 16),
             encoder_hidden_states=torch.randn(1, 5, 64), encoder_attention_mask=torch.ones(1, 5), context_latents=torch.randn(1, 16, 128))
    with torch.no_grad():
        want = ref(**a)[0]
    mm = {imp(x): imp(y) for x, y in MAPS["diffsynth.models.ace_step_dit.AceStepDiTModel"].items()}
    m = load_model(AceStepDiTModel, path, config=cfg, torch_dtype=torch.float32, device="cpu", module_map=mm, vram_config=W._vram("fp8", "cpu", torch))
    W.fix_roots(m, "cpu", torch.float32)
    with torch.no_grad():
        got = m(**a)[0]
    assert torch.isfinite(got).all() and (got - want).abs().max() / want.abs().max() < 0.1


def test_safetensors_reader_handles_unicode_paths(tmp_path):
    torch = pytest.importorskip("torch")
    import struct

    from app.engine import sidework as W

    d = tmp_path / "Коля" / "моделі"
    d.mkdir(parents=True)
    ts = {"w": torch.randn(4, 3).to(torch.bfloat16), "q": torch.randn(5).to(torch.float8_e4m3fn), "i": torch.arange(6, dtype=torch.int32), "z": torch.empty(0, 2)}
    head, blobs, off = {"__metadata__": {"format": "pt"}}, [], 0
    names = {torch.bfloat16: "BF16", torch.float8_e4m3fn: "F8_E4M3", torch.int32: "I32", torch.float32: "F32"}
    for k, t in ts.items():
        b = t.contiguous().view(torch.uint8).numpy().tobytes() if t.numel() else b""
        head[k] = {"dtype": names[t.dtype], "shape": list(t.shape), "data_offsets": [off, off + len(b)]}
        blobs.append(b)
        off += len(b)
    h = json.dumps(head).encode()
    p = d / "model.safetensors"
    p.write_bytes(struct.pack("<Q", len(h)) + h + b"".join(blobs))
    with W.StFile(str(p)) as f:
        assert sorted(f.keys()) == sorted(ts) and f.metadata() == {"format": "pt"} and f.get_slice("w").get_shape() == [4, 3]
        for k, t in ts.items():
            g = f.get_tensor(k)
            assert g.dtype == t.dtype and g.shape == t.shape
            if t.numel():
                assert torch.equal(g.view(torch.uint8), t.view(torch.uint8))
    p.write_bytes(p.read_bytes()[:-3])
    with pytest.raises(ValueError, match="обрізаний"):
        W.StFile(str(p)).get_tensor("i")


def test_cpu_namespace_has_cache_and_memory_calls():
    torch = pytest.importorskip("torch")
    from app.engine import sidework as W

    W.patch_torch_devices()
    getattr(torch, "cpu").empty_cache()
    free, total = getattr(torch, "cpu").mem_get_info("cpu")
    assert 0 < free <= total


def test_update_download_resumes_after_drop(tmp_path):
    import hashlib
    import http.server
    import threading

    from app.engine import updater as U

    blob = os.urandom(3 * 2 ** 20 + 17)
    hits = {"n": 0}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            hits["n"] += 1
            rng = self.headers.get("Range")
            start = int(rng.split("=")[1].split("-")[0]) if rng else 0
            body = blob[start:]
            self.send_response(206 if rng else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if hits["n"] == 1:
                self.wfile.write(body[: 2 ** 20])
                self.wfile.flush()
                self.connection.shutdown(2)
                return
            self.wfile.write(body)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        dest = tmp_path / "u.zip"
        h = U.download(f"http://127.0.0.1:{srv.server_address[1]}/u.zip", dest, 0, None, tries=3)
    finally:
        srv.shutdown()
    assert dest.read_bytes() == blob
    assert h.hexdigest() == hashlib.sha256(blob).hexdigest()
    assert hits["n"] == 2


def test_song_pipeline_models_are_found_for_root_fix():
    torch = pytest.importorskip("torch")
    from app.engine import sidework as W

    class Pipe(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.dit = torch.nn.Linear(2, 2)
            self.vae = torch.nn.Conv1d(2, 2, 1)
            self.extra = None

    p = Pipe()
    p.tokenizer = object()
    found = W.pipe_models(p)
    assert p.dit in found and p.vae in found and len(found) == 2


def test_fp8_root_params_become_float_for_cpu():
    torch = pytest.importorskip("torch")
    pytest.importorskip("diffsynth")
    from app.engine import sidework as W

    m = torch.nn.Module()
    m.table = torch.nn.Parameter(torch.ones(1, 2, 4).to(torch.float8_e4m3fn), requires_grad=False)
    W.fix_roots(m, "cpu", torch.float32)
    assert m.table.dtype == torch.float32
    assert (m.table + torch.zeros(4)).dtype == torch.float32


def test_retired_vocal_model_is_removed_and_catalog_is_licensed(tmp_path, monkeypatch):
    from app.engine import extra_models as X

    monkeypatch.setenv("TORCH_HOME", str(tmp_path))
    d = tmp_path / "inkbeat"
    d.mkdir()
    (d / "ib_vocal_a.ckpt").write_bytes(b"x" * 10)
    assert X.folder() == d
    assert not (d / "ib_vocal_a.ckpt").exists()
    assert "TRvlvr" not in X.CATALOG["vocal"]["url"]
    assert X.CATALOG["vocal"]["file"] != "ib_vocal_a.ckpt"


def test_gpl_stretch_runs_outside_main_process():
    import sys as _sys

    import numpy as np

    pytest.importorskip("soundfile")
    from importlib.util import find_spec

    from app.engine import creative as C

    y = (np.random.default_rng(0).standard_normal((2, 22050)) * 0.1).astype(np.float32)
    z = C._stretch_hq(y, 44100, 2.0)
    assert z.shape[0] == 2 and abs(z.shape[1] - 44100) < 2000
    assert "pedalboard" not in _sys.modules
    if find_spec("pedalboard") is not None:
        assert C._STRETCHD["proc"] is not None


def test_licence_files_ship_with_app():
    root = Path(__file__).resolve().parents[1]
    for name in ("LICENSE.txt", "PRIVACY.txt", "THIRD_PARTY_NOTICES.txt"):
        assert (root / name).stat().st_size > 1000
    assert "LICENSE.txt" in (root / "tools" / "payload.sh").read_text(encoding="utf-8")
    notes = (root / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert "KimberleyJensen" in notes and "Pedalboard" in notes and "Signalsmith Audio" in notes


class _CharTok:
    def __init__(self, extra=("<|im_end|>", "<|audio_code_0|>", "<|audio_code_1|>")):
        self.chars = [chr(i) for i in range(32, 127)] + ["\n"] + [chr(c) for c in range(0x400, 0x460)] + list(extra)
        self.idx = {c: i for i, c in enumerate(self.chars)}
        self.eos_token_id = self.idx["<|im_end|>"]

    def _enc(self, text):
        out, i = [], 0
        while i < len(text):
            for sp in ("<|im_end|>", "<|audio_code_0|>", "<|audio_code_1|>"):
                if text.startswith(sp, i):
                    out.append(self.idx[sp])
                    i += len(sp)
                    break
            else:
                out.append(self.idx.get(text[i], self.idx[" "]))
                i += 1
        return out

    def __call__(self, text, return_tensors=None, add_special_tokens=False):
        import torch

        ids = self._enc(text)
        return {"input_ids": torch.tensor([ids]) if return_tensors == "pt" else ids}

    def decode(self, ids, skip_special_tokens=False):
        return "".join(self.chars[i] for i in ids)

    def convert_tokens_to_ids(self, t):
        return self.idx.get(t)

    def apply_chat_template(self, msgs, tokenize=False, add_generation_prompt=True):
        return "".join(f"<{m['role']}>{m['content']}" for m in msgs) + "<a>"


def _script_model(tok, script):
    import torch

    seq = tok._enc(script) + [tok.eos_token_id]
    V = len(tok.chars)

    class P(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.w = torch.nn.Parameter(torch.zeros(1))
            self.pos = 0
            self.config = type("C", (), {"vocab_size": V})()

        def forward(self, input_ids, past_key_values=None, use_cache=True):
            fed = input_ids[0].tolist()
            if past_key_values is not None:
                for t in fed:
                    if self.pos < len(seq) and seq[self.pos] == t:
                        self.pos += 1
                    else:
                        while self.pos < len(seq) and seq[self.pos] != tok.idx["\n"]:
                            self.pos += 1
                        if self.pos < len(seq) and t == tok.idx["\n"]:
                            self.pos += 1
            logits = torch.full((1, len(fed), V), -5.0)
            nxt = seq[self.pos] if self.pos < len(seq) else tok.eos_token_id
            logits[0, -1, tok.idx["<|audio_code_0|>"]] = 50.0
            logits[0, -1, nxt] = 10.0
            return type("R", (), {"logits": logits, "past_key_values": object()})()

    return P()


def test_song_planner_forces_duration_and_language_and_blocks_codes():
    pytest.importorskip("torch")
    from app.engine import sidework as W

    tok = _CharTok()
    script = "bpm: 92\ncaption: warm indie pop with acoustic guitar\nduration: 200\ngenres: indie pop\nkeyscale: A minor\nlanguage: en\ntimesignature: 4\n</think>\n\n# Lyric\n[verse]\nОсінь у Києві\n[chorus]\nМи йдемо додому\n"
    model = _script_model(tok, script)
    lo = tok.convert_tokens_to_ids("<|audio_code_0|>")
    text = W.plan_loop(model, tok, W.plan_prompt(tok, "осінь", False), {"duration": 60, "language": "uk"}, 600, 0.0, 1.0, 1, (lo, len(tok.chars)),
                       eos=[tok.eos_token_id])
    meta = W.plan_parse(text)
    assert meta["duration"] == "60" and meta["language"] == "uk"
    assert meta["bpm"] == "92" and meta["keyscale"] == "A minor"
    assert "Осінь у Києві" in meta["lyrics"] and "[chorus]" in meta["lyrics"]
    assert "audio_code" not in text


def test_song_planner_parse_handles_multiline_caption_and_loops():
    from app.engine import sidework as W

    meta = W.plan_parse("bpm: 120\ncaption: bright synth pop,\n  female vocals\nkeyscale: C major\n</think>\n# Lyrics\n[verse]\nline<|im_end|>")
    assert meta["caption"] == "bright synth pop, female vocals"
    assert meta["lyrics"] == "[verse]\nline"
    assert W._looping("[chorus]\n" + "la la la\nla la la\n" * 6)
    assert not W._looping("[verse]\none\ntwo\nthree\nfour\nfive\nsix\nseven\n")


def test_song_planner_loads_weights_without_mmap(tmp_path):
    torch = pytest.importorskip("torch")
    tf = pytest.importorskip("transformers")
    from safetensors.torch import save_file

    from app.engine import sidework as W

    cfg = tf.Qwen3Config(vocab_size=300, hidden_size=64, intermediate_size=128, num_hidden_layers=2, num_attention_heads=4,
                         num_key_value_heads=2, head_dim=16, tie_word_embeddings=True)
    ref = tf.Qwen3ForCausalLM(cfg).eval()
    cfg.save_pretrained(tmp_path)
    save_file({k: v.contiguous() for k, v in ref.state_dict().items() if k != "lm_head.weight"}, str(tmp_path / "model.safetensors"))
    m = W.plan_model(str(tmp_path), torch.float32, "cpu")
    x = torch.randint(0, 300, (1, 6))
    with torch.no_grad():
        assert float((ref(x).logits - m(x).logits).abs().max()) < 1e-4


def test_plan_song_normalizes_planner_output(monkeypatch):
    from app.engine import compose as C
    from app.engine import sidecar

    monkeypatch.setattr(C, "need", lambda key: None)
    monkeypatch.setattr(sidecar, "run", lambda key, task, payload, progress=None: {
        "bpm": "96", "caption": "warm  indie pop,   acoustic guitar", "genres": "indie pop", "keyscale": "F♯ minor", "timesignature": "4",
        "language": "uk", "duration": "60", "lyrics": "# Lyric\n[Verse 1]\nОсінь у Києві\n\n\n[Chorus]\nМи йдемо додому!\n"})
    r = C.plan_song({"query": "осінній Київ, інді-поп", "duration": 60, "lang": "uk"})
    assert r["bpm"] == 96 and r["key"] == "F# minor" and r["ts"] == "4"
    assert r["prompt"].startswith("warm indie pop, acoustic guitar")
    assert r["lyrics"].startswith("[verse 1]\nОсінь у Києві\n\n[chorus]")
    assert r["title"] == "Ми йдемо додому" and r["instrumental"] is False
    with pytest.raises(ValueError):
        C.plan_song({"query": "a"})


def _fake_device(monkeypatch, ram, gpus):
    from app.engine import device as DV

    monkeypatch.setattr(DV, "memory", lambda: (ram * 0.6, ram))
    monkeypatch.setattr(DV, "gpus", lambda: gpus)
    monkeypatch.setattr(DV, "cpu_name", lambda: "Test CPU")
    return DV.analyze(force=True)


def test_device_tiers_follow_hardware(monkeypatch):
    from app.engine import device as DV

    weak = _fake_device(monkeypatch, 7.85, [{"name": "GeForce MX230", "vram": 2.0, "cc": 6.1, "vendor": "nvidia"}])
    assert weak["recommended"] == "eco" and not weak["gpu_used"]
    assert weak["tiers"]["standard"]["status"] == "risky" and weak["tiers"]["best"]["status"] == "risky"
    assert "замало відеопам'яті" in weak["note"]
    w = DV.tier_check("best", weak)
    assert w["plan"] == "full" and "аварійно" in w["warn"]
    assert DV.tier_check("eco", weak)["plan"] == "fp8"
    mid = _fake_device(monkeypatch, 16, [{"name": "RTX 3060", "vram": 12.0, "cc": 8.6, "vendor": "nvidia"}])
    assert mid["recommended"] == "standard" and mid["tiers"]["standard"]["plan"] == "gpu_low"
    assert mid["tiers"]["best"]["planner"] == "song_plan_4b" and mid["tiers"]["eco"]["planner"] == "song_plan"
    big = _fake_device(monkeypatch, 32, [{"name": "RTX 4090", "vram": 24.0, "cc": 8.9, "vendor": "nvidia"}])
    assert big["recommended"] == "best" and big["tiers"]["best"]["plan"] == "gpu" and DV.tier_check("best", big)["warn"] == ""
    cpu = _fake_device(monkeypatch, 32, [])
    assert cpu["tiers"]["best"]["status"] == "slow" and "процесорі" in DV.tier_check("best", cpu)["warn"]


def test_bigger_planners_are_manual():
    from app.engine import extra_models as X

    for k in ("song_plan_17", "song_plan_4b"):
        assert X.CATALOG[k].get("manual") and k not in X.auto_list()
    from app.engine import compose as CM

    assert CM.PLANNER_ORDER[0] in X.CATALOG


def test_regen_track_cuts_role_stem(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf

    from app.engine import compose as CM
    from app.engine import extra_models as X
    from app.engine import separation

    src = tmp_path / "ctx.wav"
    sf.write(str(src), np.zeros((44100 * 8, 2), dtype="float32"), 44100)
    seen = {}

    def fake_song(args, out_dir, progress=None):
        seen.update(args)
        p = Path(out_dir) / "gen.wav"
        sf.write(str(p), np.zeros((44100 * 9, 2), dtype="float32"), 44100)
        return p

    def fake_sep(y, sr, model, progress=None):
        bass = np.full((2, y.shape[1]), 0.05, dtype="float32")
        return {"bass": bass, "drums": np.zeros_like(bass)}, sr

    monkeypatch.setattr(X, "has_engine", lambda: True)
    monkeypatch.setattr(CM, "song", fake_song)
    monkeypatch.setattr(separation, "separate", fake_sep)
    r = CM.regen_track({"role": "bass", "desc": "тепла  бас-гітара", "style": "фанк", "lyrics": "не має потрапити"}, src, tmp_path)
    y, sr = sf.read(r["path"], always_2d=True)
    assert r["role"] == "bass" and abs(y.shape[0] / sr - 8.0) < 0.01 and np.max(np.abs(y)) > 0.01
    assert seen["task"] == "cover" and seen["lyrics"] == "" and "тепла бас-гітара" in seen["prompt"] and "фанк" in seen["prompt"]
    assert not (tmp_path / "gen.wav").exists()
    monkeypatch.setattr(separation, "separate", lambda y, sr, m, p=None: ({"bass": np.zeros((2, y.shape[1]), dtype="float32")}, sr))
    with pytest.raises(RuntimeError):
        CM.regen_track({"role": "bass"}, src, tmp_path)


def test_hum_cover_uses_upload_length_and_voice_ref(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf

    from app.engine import compose as CM
    from app.engine import sidecar as SC

    hum = tmp_path / "hum.wav"
    sf.write(str(hum), np.zeros((16000 * 23, 1), dtype="float32"), 16000)
    monkeypatch.setattr(CM, "need", lambda k: None)
    seen = {}

    def run(key, task, args, progress=None, **kw):
        seen.update(args)
        Path(args["out"]).write_bytes(b"\0" * 5000)
        return {"path": args["out"]}

    monkeypatch.setattr(SC, "run", run)
    CM.song({"task": "cover", "prompt": "pop", "src": str(hum), "ref": str(hum), "duration": 120}, tmp_path)
    assert seen["duration"] == 23 and seen["src"] == str(hum) and seen["ref"] == str(hum)
    seen.clear()
    CM.song({"task": "text2music", "prompt": "pop", "ref": str(tmp_path / "none.wav")}, tmp_path)
    assert "ref" not in seen


def test_song_upload_endpoint(tmp_path):
    import io

    import numpy as np
    import soundfile as sf

    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    buf = io.BytesIO()
    sf.write(buf, np.zeros(16000 * 5, dtype="float32"), 16000, format="WAV")
    buf.seek(0)
    r = c.post("/api/song/upload", data={"file": (buf, "voice.wav")}, headers=OWN, content_type="multipart/form-data")
    j = r.get_json()
    assert r.status_code == 200 and abs(j["seconds"] - 5) < 0.01 and "/" not in j["id"]
    short = io.BytesIO()
    sf.write(short, np.zeros(16000, dtype="float32"), 16000, format="WAV")
    short.seek(0)
    r = c.post("/api/song/upload", data={"file": (short, "s.wav")}, headers=OWN, content_type="multipart/form-data")
    assert r.status_code == 400 and "закороткий" in r.get_json()["error"]


def test_sidework_passes_voice_reference_only_when_supported():
    src = (ROOT / "app" / "engine" / "sidework.py").read_text(encoding="utf-8")
    assert '"reference_audios" in inspect.signature(pipe.__call__).parameters' in src
    js = (ROOT / "app" / "ui" / "create.js").read_text(encoding="utf-8")
    assert 'data-task="hum"' in js and "body.src_id" in js and "body.ref_id" in js


def test_voice_module_is_manual_and_isolated():
    from app.engine import extra_models as X

    it = X.CATALOG["voice"]
    assert it.get("manual") and "voice" not in X.auto_list() and it["bare"] == ["seed-vc==0.4.3"]
    assert all("seed" not in s for s in it["env"]) and all(not m.startswith("seed_vc") for m in it["probe"])
    for name in ("sidework.py", "sidecar.py", "separation.py", "project.py"):
        src = (ROOT / "app" / "engine" / name).read_text(encoding="utf-8")
        assert "import seed_vc" not in src and "from seed_vc" not in src
    notices = (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert "Seed-VC" in notices and "GPL-3.0" in notices


def test_sidecar_installs_bare_packages_without_deps(tmp_path, monkeypatch):
    from app.engine import sidecar as SC

    monkeypatch.setattr(SC, "base", lambda: tmp_path)
    monkeypatch.setattr(SC, "_uv", lambda: None)
    monkeypatch.setattr(SC, "_installed", lambda: {"torch": "2.7.1+cpu"})
    monkeypatch.setattr(SC, "resolve", lambda specs: [("munch", "4.0.0", "")])
    calls = []
    monkeypatch.setattr(SC, "_run", lambda cmd, **kw: calls.append(cmd[cmd.index("--quiet") + 1:]) or "")
    SC.install("voice", ["munch"], bare=["seed-vc==0.4.3"])
    assert calls[0][-1] == "munch==4.0.0" and "seed-vc==0.4.3" in calls[-1]
    mark = json.loads((tmp_path / "voice" / "inkbeat_env.json").read_text(encoding="utf-8"))
    assert mark["specs"] == ["munch", "bare:seed-vc==0.4.3"]
    calls.clear()
    SC.install("voice", ["munch"], bare=["seed-vc==0.4.3"])
    assert calls == []


def test_run_cli_reports_progress_and_errors(tmp_path, monkeypatch):
    from app.engine import sidecar as SC

    monkeypatch.setattr(SC, "base", lambda: tmp_path)
    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "inkbeat_env.json").write_text("{}", encoding="utf-8")
    seen = []
    out = SC.run_cli("v", "import sys;print('hello', sys.argv[1])", ["x"], seen.append)
    assert "hello x" in out and seen[-1] == 1.0
    with pytest.raises(SC.CrashError) as e:
        SC.run_cli("v", "raise SystemExit('зламалось')", [])
    assert "зламалось" in str(e.value)


def test_voice_shift_moves_by_octaves_only():
    import numpy as np

    from app.engine import compose as CM

    sr = 16000
    t = np.arange(sr * 4) / sr
    low, high, near = (np.sin(2 * np.pi * f * t).astype("float32")[None] * 0.5 for f in (130.0, 262.0, 150.0))
    assert CM.voice_shift(high, sr, low, sr) == -12
    assert CM.voice_shift(low, sr, high, sr) == 12
    assert CM.voice_shift(low, sr, near, sr) == 0


def test_voice_convert_runs_isolated_cli(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf

    from app.engine import compose as CM
    from app.engine import sidecar as SC

    monkeypatch.setattr(CM, "need", lambda k: None)
    monkeypatch.setattr(CM, "models_dir", lambda k: tmp_path / "m")
    monkeypatch.setattr(CM, "_voice_device", lambda: {"CUDA_VISIBLE_DEVICES": ""})
    src, ref = tmp_path / "v.wav", tmp_path / "r.wav"
    sf.write(str(src), np.zeros((44100 * 3, 2), dtype="float32"), 44100)
    sf.write(str(ref), np.zeros((22050 * 40, 1), dtype="float32"), 22050)
    seen = {}

    def fake(key, code, argv, progress=None, cwd=None, env=None, **kw):
        seen.update(key=key, code=code, argv=argv, env=env, cwd=cwd)
        o = Path(argv[argv.index("--output") + 1])
        o.mkdir(parents=True)
        sf.write(str(o / "vc_x.wav"), np.full(44100 * 2, 0.1, dtype="float32"), 44100)
        r = Path(argv[argv.index("--target") + 1])
        seen["ref_len"] = sf.info(str(r)).duration
        return []

    monkeypatch.setattr(SC, "run_cli", fake)
    r = CM.voice_convert(src, ref, tmp_path / "out.wav", steps=99, shift=5)
    y, sr = sf.read(r["path"])
    assert seen["key"] == "voice" and "seed_vc.inference" in seen["code"] and seen["env"]["HF_HUB_OFFLINE"] == "1" and seen["env"]["CUDA_VISIBLE_DEVICES"] == ""
    assert seen["argv"][seen["argv"].index("--diffusion-steps") + 1] == "50" and seen["argv"][seen["argv"].index("--f0-condition") + 1] == "True"
    assert seen["argv"][seen["argv"].index("--fp16") + 1] == "False" and abs(seen["ref_len"] - 30) < 0.01
    assert abs(len(y) / sr - 3.0) < 0.01 and not any((tmp_path / "m" / "work").iterdir())
    sf.write(str(ref), np.zeros(22050, dtype="float32"), 22050)
    with pytest.raises(ValueError):
        CM.voice_convert(src, ref, tmp_path / "o2.wav")


def test_sing_as_me_keeps_instrumental(tmp_path, monkeypatch):
    import numpy as np
    import soundfile as sf

    from app.engine import compose as CM

    monkeypatch.setattr(CM, "need", lambda k: None)
    song = tmp_path / "Пісня.wav"
    sr = 44100
    inst = np.full((2, sr * 4), 0.1, dtype="float32")
    voc = np.zeros((2, sr * 4), dtype="float32")
    voc[:, sr:sr * 3] = 0.2
    sf.write(str(song), (inst + voc).T, sr)
    monkeypatch.setattr(CM, "split_vocals", lambda y, s, p=None: (voc, y - voc, s))

    def conv(src, ref, out, steps, shift, progress=None):
        y, s = sf.read(str(src), always_2d=True)
        sf.write(str(out), (y[:, :1] * 3).astype("float32"), s)
        return {"path": str(out), "shift": 0}

    monkeypatch.setattr(CM, "voice_convert", conv)
    r = CM.sing_as_me(song, tmp_path / "ref.wav")
    y, s = sf.read(r["path"], always_2d=True)
    assert r["path"].endswith("Пісня (мій голос).wav") and y.shape == (sr * 4, 2)
    assert abs(y[100, 0] - 0.1) < 1e-3 and abs(y[int(sr * 1.5), 0] - 0.3) < 1e-2
    assert not list(tmp_path.glob("_voice_*"))


def test_voice_api_guards():
    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.post("/api/voice/sing", json={"name": "x.wav"}, headers=OWN)
    assert r.status_code == 400 and "Мій голос" in r.get_json()["error"]
    j = c.get("/api/song/options", headers={**HOST, "Sec-Fetch-Site": "same-origin"}).get_json()
    assert j["voice"]["ready"] is False and j["voice"]["size"] > 1e9
    js = (ROOT / "app" / "ui" / "create.js").read_text(encoding="utf-8")
    assert "openMyVoice" in js and "/api/voice/sing" in js and "sgm-ok" in js


def test_enrich_expands_short_style(monkeypatch):
    from app.engine import compose as CM

    seen = {}
    monkeypatch.setattr(CM, "planner_ready", lambda: "song_plan")

    def fake_plan(a, progress=None):
        seen.update(a)
        return {"prompt": "dreamy lo-fi hip hop, dusty drums, warm rhodes, vinyl crackle", "bpm": 82, "key": "A minor", "ts": "4"}

    monkeypatch.setattr(CM, "plan_song", fake_plan)
    out = CM.enrich({"task": "text2music", "prompt": "лоу-фай, нічне місто", "lyrics": "", "duration": 60, "bpm": None, "key": "C major"})
    assert seen["cot_only"] and seen["instrumental"] and seen["query"] == "лоу-фай, нічне місто"
    assert out["prompt"].startswith("лоу-фай, нічне місто, dreamy") and out["bpm"] == 82 and "key" not in out
    out = CM.enrich({"task": "cover", "prompt": "rock", "lyrics": "[verse]\nрядок"})
    assert "bpm" not in out and "Song lyrics begin: рядок" in seen["query"] and not seen["instrumental"]
    monkeypatch.setattr(CM, "plan_song", lambda a, p=None: (_ for _ in ()).throw(RuntimeError("x")))
    assert CM.enrich({"prompt": "pop"}) == {}
    monkeypatch.setattr(CM, "planner_ready", lambda: None)
    assert CM.enrich({"prompt": "pop"}) == {}


def test_planner_stops_after_thinking_for_style_only():
    src = (ROOT / "app" / "engine" / "sidework.py").read_text(encoding="utf-8")
    assert 'tok.convert_tokens_to_ids("</think>")' in src and "cot_only" in src
    mw = (ROOT / "app" / "ui" / "minwin.js").read_text(encoding="utf-8")
    assert 'querySelectorAll("audio, video")' in mw and "x.pause()" in mw
    js = (ROOT / "app" / "ui" / "create.js").read_text(encoding="utf-8")
    assert "body.enrich = true" in js and "sgg-enr" in js and 'data-task="repaint"' not in js


def test_loaders_are_linear_with_one_percentage():
    ui = ROOT / "app" / "ui"
    js = (ui / "ring.js").read_text(encoding="utf-8")
    assert "pb-line" in js and "pb-pct" in js and "ringHasOwnPct" in js and "MutationObserver" in js and "pb-ring" not in js
    assert '<script src="/ui/ring.js"></script>' in (ui / "index.html").read_text(encoding="utf-8")
    css = (ui / "style.css").read_text(encoding="utf-8")
    assert ".pb-line" in css and ".pb-pct:empty" in css and "@keyframes pbindet" in css and ".mw-bar{display:none!important}" in css
    from app.engine import device as DV

    info = {"ram_total": 8, "tiers": {"eco": {"status": "slow", "need_ram": 5}, "best": {"status": "slow", "need_ram": 22}}}
    assert "якість вища" not in DV.tier_check("eco", info)["warn"] and "якість вища" in DV.tier_check("best", info)["warn"]


def test_installers_are_dark_and_sharp():
    nsi = (ROOT / "installer" / "setup.nsi").read_text(encoding="utf-8")
    for key in ("ManifestDPIAware true", "MUI_CUSTOMFUNCTION_GUIINIT DarkInit", "DwmSetWindowAttribute", "DarkMode_Explorer", "SendMessage $1 0x111D 0 ${CR_PANEL}", "MUI_WELCOMEFINISHPAGE_BITMAP_STRETCH"):
        assert key in nsi
    from PIL import Image

    assert Image.open(ROOT / "installer" / "welcome.bmp").size == (328, 628)
    assert Image.open(ROOT / "installer" / "header.bmp").size == (300, 114)
    sh = (ROOT / "installer" / "bootstrap.sh").read_text(encoding="utf-8")
    assert "\\033]11;#0c0d11" in sh and "wait_spin" in sh and "--progress-bar" not in sh
    mac = (ROOT / "tools" / "build_macos.sh").read_text(encoding="utf-8")
    assert "set background color of t" in mac


def test_style_presets_are_complete():
    js = (ROOT / "app" / "ui" / "sgpresets.js").read_text(encoding="utf-8")
    import re

    cats = set(re.findall(r'\["(\w+)", "[^"]+", "[^"]+"\]', js.split("const SG_PRESETS")[0]))
    body = js.split("const SG_PRESETS")[1]
    items = re.findall(r'\{ cat: "(\w+)", n: "([^"]+)".*?bpm: \[(\d+), (\d+)\].*?p: \[(.*?)\]', body, re.S)
    assert len(items) >= 30 and {c for c, *_ in items} == cats
    names = [n for _, n, *_ in items]
    assert len(names) == len(set(names)) and "Кальянний реп" in names and "Драм-енд-бейс" in names and "Клубний хаус" in names
    for _, n, lo, hi, ps in items:
        assert 60 <= int(lo) <= int(hi) <= 180, n
        prompts = re.findall(r'"([^"]+)"', ps)
        assert len(prompts) >= 2 and all("bass" in p or "808" in p for p in prompts), n
    assert '<script src="/ui/sgpresets.js"></script>' in (ROOT / "app" / "ui" / "index.html").read_text(encoding="utf-8")


def test_instrumental_presets_send_arrangement(tmp_path, monkeypatch):
    from app.engine import compose as CM
    from app.engine import sidecar as SC

    assert CM.form_lyrics(["intro - minimal", "build-up", "[drop]", "<b>bad</b>", "outro"]) == "[intro - minimal]\n\n[build-up]\n\n[drop]\n\n[outro]"
    assert CM.form_lyrics(None) == "" and CM.form_lyrics(["x" * 60]) == ""
    monkeypatch.setattr(CM, "need", lambda k: None)
    seen = {}

    def run(key, task, args, progress=None, **kw):
        seen.update(args)
        Path(args["out"]).write_bytes(b"\0" * 5000)
        return {"path": args["out"]}

    monkeypatch.setattr(SC, "run", run)
    CM.song({"task": "text2music", "prompt": "club house, groovy bass", "instrumental": True, "form": ["intro", "drop", "outro"], "duration": 60}, tmp_path)
    assert seen["lyrics"] == "[intro]\n\n[drop]\n\n[outro]" and seen["prompt"].endswith(", instrumental")
    CM.song({"task": "text2music", "prompt": "lo-fi, instrumental", "instrumental": True, "duration": 60}, tmp_path)
    assert seen["lyrics"] == "[Instrumental]" and seen["prompt"] == "lo-fi, instrumental"
    js = (ROOT / "app" / "ui" / "sgpresets.js").read_text(encoding="utf-8")
    assert js.count("\n    f: [") >= 36 and "function sgPresetForm" in js and "Nile" not in js
    assert "body.form = form" in (ROOT / "app" / "ui" / "create.js").read_text(encoding="utf-8")
