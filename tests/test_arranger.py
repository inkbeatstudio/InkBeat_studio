import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_create_")
os.environ["USERPROFILE"] = os.environ["HOME"]

import pytest

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def _gen(**kw):
    from app.engine import arranger as A

    kw.setdefault("seed", 7)
    return A.generate(kw)


def test_same_seed_same_song_and_new_seed_differs():
    a, b, c = _gen(preset="Трап", seconds=60), _gen(preset="Трап", seconds=60), _gen(preset="Трап", seconds=60, seed=8)
    strip = lambda s: json.dumps([t["notes"] for t in s["tracks"]])
    assert strip(a) == strip(b) and strip(a) != strip(c)
    assert a["chords"] == b["chords"]


@pytest.mark.parametrize("req,bpm,key,num,secs", [
    ({"prompt": "українська фортепіанна балада 30 секунд"}, None, None, 4, 30),
    ({"prompt": "трап 140 bpm A minor 90 сек без вокалу", "preset": "Трап"}, 140, "A minor", 4, 90),
    ({"prompt": "neurofunk 170 BPM F minor два дропи 3 хв", "preset": "Нейрофанк"}, 170, "F minor", 4, 180),
    ({"preset": "Клубний хаус", "bpm": 124, "seconds": 120}, 124, None, 4, 120),
    ({"prompt": "епічна кіномузика 3/4", "preset": "Кіно і трейлер", "seconds": 90}, None, None, 3, 90),
])
def test_acceptance_prompts(req, bpm, key, num, secs):
    s = _gen(**req)
    assert s["meter"] == {"numerator": num, "denominator": 4}
    if bpm:
        assert s["bpm"] == bpm
    if key:
        assert s["key"]["name"] == key
    bar_s = 60 / s["bpm"] * num
    assert abs(s["actual_seconds"] - secs) <= bar_s + 1e-6
    roles = {t["role"] for t in s["tracks"]}
    assert {"drums", "bass", "chords"} <= roles or "drums" in s["exclude"]
    assert not s["report"]["issues"]
    for t in s["tracks"]:
        for n in t["notes"]:
            assert 0 <= n["start_tick"] < s["total_ticks"] and n["duration_tick"] > 0 and 0 <= n["pitch"] <= 127 and 1 <= n["velocity"] <= 127
    kinds = [x["kind"] for x in s["sections"]]
    if secs >= 90:
        assert len(set(kinds)) >= 3
    if "два дропи" in req.get("prompt", ""):
        assert kinds.count("drop") == 2


def test_form_has_development_not_one_loop():
    s = _gen(preset="Український поп-хіт", seconds=150)
    lead = next(t for t in s["tracks"] if t["role"] == "lead")["notes"]
    bar = 4 * s["ppq"]
    phrases = {}
    for n in lead:
        phrases.setdefault(n["start_tick"] // (4 * bar), []).append((n["start_tick"] % (4 * bar), n["pitch"]))
    assert len({tuple(v) for v in phrases.values()}) >= 3
    by_sec = {}
    for t in s["tracks"]:
        for sec in s["sections"]:
            if any(sec["start_tick"] <= n["start_tick"] < sec["end_tick"] for n in t["notes"]):
                by_sec.setdefault(sec["kind"], set()).add(t["role"])
    assert len(by_sec["chorus"]) > len(by_sec.get("intro", set()))


def test_validation_rejects_bad_specs():
    from app.engine import arranger as A
    from app.engine.arranger import contracts as K

    with pytest.raises(A.SpecError):
        A.plan({"preset": "Трап", "meter": [6, 4]})
    s = _gen(preset="Трап", seconds=30)
    bad = json.loads(json.dumps(s))
    bad["tracks"][0]["notes"][0]["pitch"] = 140
    with pytest.raises(K.SpecError):
        K.validate(bad)
    bad = json.loads(json.dumps(s))
    bad["sections"][1]["start_tick"] += 1
    with pytest.raises(K.SpecError):
        K.validate(bad)
    bad = json.loads(json.dumps(s))
    bad["bpm"] = float("nan")
    with pytest.raises(K.SpecError):
        K.validate(bad)


def test_prompt_parser():
    from app.engine.arranger import prompt as PP

    p = PP.parse("Темний трап 140 BPM, ля мінор, 2 хв, без барабанів, piano melody")
    assert p["bpm"] == 140 and p["key"] == "A minor" and p["seconds"] == 120 and p["exclude"] == ["drums", "perc"] and p["voice"] == "piano"
    assert "exclude" not in PP.parse("dark grand piano melody")
    assert PP.parse("вальс 3/4 до дієз мажор")["key"] == "C# major"


def test_profiles_cover_all_presets_and_reference_real_sounds():
    from app.engine import content as CT
    from app.engine.arranger import profiles as PR

    js = (ROOT / "app" / "ui" / "sgpresets.js").read_text(encoding="utf-8")
    names = re.findall(r'\{ cat: "\w+", n: "([^"]+)"', js)
    assert names and all(n in PR.PRESET_MAP for n in names)
    out = subprocess.run(["node", "-e", r"""
global.window=global;global.document={createElement:()=>({getContext:()=>null}),querySelector:()=>null};
const fs=require('fs');const Plugins=eval(fs.readFileSync(process.argv[1],'utf8')+'\n;Plugins');
const o={fx:{},synth:[]};for(const [k,v] of Object.entries(Plugins.FX))o.fx[k]=Object.keys(v.presets||{});
for(const g of Object.values(Plugins.SYNTH_PRESETS))o.synth.push(...Object.keys(g));console.log(JSON.stringify(o));""", str(ROOT / "app" / "ui" / "plugins.js")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        pytest.skip("node недоступний")
    have = json.loads(out.stdout)
    more = (ROOT / "app/ui/sounds4.js").read_text(encoding="utf-8")
    mixing = (ROOT / "app" / "ui" / "mixing.js").read_text(encoding="utf-8")
    gs = {(x["program"], x["drums"]) for x in CT.builtin_list()}
    from app.engine.arranger import mixplan as MP

    for pid, prof in PR.PROFILES.items():
        for role, ref in prof["inst"].items():
            if ref["engine"] == "synth":
                assert ref["preset"] in have["synth"] or f'"{ref["preset"]}":' in more, (pid, role, ref)
            elif ref["engine"] in ("gm", "gmkit"):
                assert (ref["program"], ref["engine"] == "gmkit") in gs, (pid, role, ref)
            for fx in MP.chain(role, prof["arch"], ref):
                if fx[0] in have["fx"]:
                    assert fx[1] in have["fx"][fx[0]], (fx, pid)
                else:
                    assert f'"{fx[1]}"' in mixing, fx
    for fx in MP.master() + [f for b in MP.buses("pop") for f in b["fx"]]:
        assert fx[1] in have["fx"].get(fx[0], []) or f'"{fx[1]}"' in mixing


def _no_audio_path(monkeypatch):
    from app.engine import compose as CM, separation
    from app.engine import project as P

    def boom(*a, **k):
        raise AssertionError("рушій проєктів не повинен викликати аудіогенерацію чи розпізнавання")
    monkeypatch.setattr(CM, "song", boom)
    monkeypatch.setattr(separation, "separate", boom)
    monkeypatch.setattr(P, "transcribe_track", boom, raising=False)


def test_commit_builds_native_editable_project(monkeypatch):
    from app.engine import project as P
    from app.engine.arranger import adapter as AD

    _no_audio_path(monkeypatch)
    s = _gen(preset="Фортепіанна балада" if False else "Інді-фолк", seconds=40)
    r = AD.commit(s)
    d = P.workspace() / r["pid"]
    mix = json.loads((d / "mix.json").read_text(encoding="utf-8"))
    proj = json.loads((d / "project.json").read_text(encoding="utf-8"))
    assert not list((d / "stems").glob("*")) and proj["mode"] == "arranged"
    assert proj["analysis"]["chords"] and proj["analysis"]["sections"]
    b = P.build(r["pid"])
    assert b["chords"] and b["sections"] and b["timing"]["pad"] == 0
    assert len(mix["gens"]) == len(s["tracks"]) and mix["timingKey"] == f"{s['bpm']:.4f}|0.0000"
    for g in mix["gens"]:
        m = mix["tracks"][g["id"]]
        assert m["mode"] == "midi" and m["inst"]["type"] in ("synth", "multi", "drums") and g["notes"]
        assert all(len(n) == 4 and n[0] >= 0 and n[1] > 0 for n in g["notes"])
        if m["inst"]["type"] == "multi":
            for z in m["inst"]["zones"][:3]:
                assert (d / "samples" / z["file"]).exists()
    bass = next(g for g in mix["gens"] if g["role"] == "bass")
    assert any(f["type"] == "duck" and f["source"] == "arr_drums" for f in mix["tracks"][bass["id"]]["fx"])
    assert (d / "arrange" / "spec_v1.json").exists() and mix["arr"]["meta"]["sections"]
    P.export(r["pid"])
    import mido

    mid = next((d / "export").rglob("* - all tracks.mid"))
    tracks = mido.MidiFile(str(mid)).tracks
    assert len(tracks) >= len(mix["gens"])
    assert sum(1 for t in tracks for msg in t if msg.type == "note_on" and msg.velocity > 0) >= sum(len(g["notes"]) for g in mix["gens"]) * 0.95


def test_create_empty_ids_never_collide():
    from app.engine import extras as X

    a = X.create_empty("Одне", 120, 4, 0, "major", 8)
    b = X.create_empty("Одне", 120, 4, 0, "major", 8)
    assert a != b


def _client():
    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    return c


def _wait(c, jid):
    import time

    for _ in range(1200):
        j = c.get(f"/api/process/{jid}", headers=OWN).get_json()
        if j["status"] != "running":
            return j
        time.sleep(0.1)
    raise AssertionError("job timeout")


def test_api_plan_generate_regen_and_add(monkeypatch):
    _no_audio_path(monkeypatch)
    c = _client()
    r = c.post("/api/arrange/plan", json={"preset": "Трап", "seconds": 45, "seed": 3}, headers=OWN)
    j = r.get_json()
    assert r.status_code == 200 and j["sections"] and j["roles"] and j["seed"] == 3
    assert c.post("/api/arrange/plan", json={"preset": "Трап", "meter": [7, 8]}, headers=OWN).status_code == 400
    job = c.post("/api/arrange/generate", json={"preset": "Трап", "seconds": 45, "seed": 3, "variants": 2}, headers=OWN).get_json()["job"]
    res = _wait(c, job)
    assert res["status"] == "done", res.get("error")
    pids = [p["pid"] for p in res["result"]["projects"]]
    assert len(pids) == 2 and pids[0] != pids[1]
    pid = pids[0]
    from app.engine import project as P

    mix = json.loads((P.workspace() / pid / "mix.json").read_text(encoding="utf-8"))
    sec = mix["arr"]["meta"]["sections"][1]
    rr = c.post(f"/api/project/{pid}/arrange/regen", json={"roles": ["bass"], "sections": [sec["id"]], "seed": 99}, headers=OWN).get_json()
    a, z = rr["ranges"][0]
    notes = rr["parts"][0]["notes"]
    assert rr["parts"][0]["role"] == "bass" and notes and all(a <= n[0] < z for n in notes)
    old = [n for n in next(g for g in mix["gens"] if g["role"] == "bass")["notes"] if a <= n[0] < z]
    assert notes != old
    same = c.post(f"/api/project/{pid}/arrange/regen", json={"roles": ["bass"], "sections": [sec["id"]], "seed": 99}, headers=OWN).get_json()
    assert same["parts"][0]["notes"] == notes
    add = c.post(f"/api/project/{pid}/arrange/add", json={"roles": ["arp", "pad"], "preset": "Транс", "seed": 5}, headers=OWN).get_json()
    assert {p["role"] for p in add["parts"]} <= {"arp", "pad"} and add["parts"]
    for p in add["parts"]:
        assert p["inst"]["type"] in ("synth", "multi") and all(n[0] >= 0 for n in p["notes"])
    from app.engine import extras as X

    empty = X.create_empty("Порожній", 100, 4, 0, "major", 8)
    assert c.post(f"/api/project/{empty}/arrange/add", json={"roles": ["bass"]}, headers=OWN).status_code == 400
    assert c.post(f"/api/project/{empty}/arrange/regen", json={"roles": ["bass"]}, headers=OWN).status_code == 400


def test_humanize_bounded_and_no_negative_starts():
    s = _gen(preset="Лоу-фай хіп-хоп", seconds=40, humanize=1.0)
    for t in s["tracks"]:
        assert min(n["start_tick"] for n in t["notes"]) >= 0
    s0 = _gen(preset="Лоу-фай хіп-хоп", seconds=40, humanize=0.0)
    d0 = next(t for t in s0["tracks"] if t["role"] == "chords")["notes"]
    d1 = next(t for t in s["tracks"] if t["role"] == "chords")["notes"]
    shifts = [min(abs(x["start_tick"] - y["start_tick"]) for y in d1 if y["pitch"] == x["pitch"]) for x in d0]
    assert shifts and max(shifts) <= 960 // 4


def test_exclusions_and_meter_bars():
    s = _gen(prompt="хаус без басу і без арпеджіо", preset="Клубний хаус", seconds=60)
    roles = {t["role"] for t in s["tracks"]}
    assert "bass" not in roles and "arp" not in roles
    w = _gen(preset="Кіно і трейлер", meter=[3, 4], seconds=40)
    bar = 3 * w["ppq"]
    assert all((x["end_tick"] - x["start_tick"]) % bar == 0 for x in w["sections"])


def test_ui_wiring():
    ui = ROOT / "app" / "ui"
    idx = (ui / "index.html").read_text(encoding="utf-8")
    assert '<script src="/ui/arranger.js"></script>' in idx
    js = (ui / "arranger.js").read_text(encoding="utf-8")
    for k in ("arrHydrate", "arrGo", "arrAutoGain", "openArrRegen", "openArrAdd", "/api/arrange/generate", "/arrange/regen", "/arrange/add"):
        assert k in js
    cr = (ui / "create.js").read_text(encoding="utf-8")
    assert 'data-task="arrange"' in cr and "arrGo(st, m)" in cr and "arrTrackItems" in cr
    mx = (ui / "mixing.js").read_text(encoding="utf-8")
    assert "include: pick" in mx
    assert "arrHydrate" in (ui / "editor.js").read_text(encoding="utf-8")
    for f in ("arranger.js", "create.js", "mixing.js", "editor.js", "sgpresets.js"):
        r = subprocess.run(["node", "--check", str(ui / f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode not in (0,) and "not found" not in r.stderr:
            raise AssertionError(r.stderr)


@pytest.mark.parametrize("num,pre", [(6, "Інді-фолк"), (12, "Поп-рок гімн"), (6, "Кіно і трейлер")])
def test_compound_meters(num, pre):
    from app.engine.arranger import contracts as K

    s = _gen(preset=pre, meter=[num, 8], seconds=45)
    assert s["meter"] == {"numerator": num, "denominator": 8}
    bar = K.bar_ticks(s)
    assert bar == num * 480
    assert all((x["end_tick"] - x["start_tick"]) % bar == 0 for x in s["sections"])
    assert abs(s["actual_seconds"] - 45) <= bar / 960 * 60 / s["bpm"] + 1e-6
    dr = next(t for t in s["tracks"] if t["role"] == "drums")["notes"]
    kicks = {n["start_tick"] % bar for n in dr if n["pitch"] in (35, 36)}
    assert 0 in {round(k / 120) * 120 for k in kicks}
    pulses = [k for k in range(0, bar, 1440)]
    main = [n for n in dr if n["pitch"] in (36, 38) and n["velocity"] >= 60]
    near = sum(1 for n in main if min(abs(n["start_tick"] % bar - p) for p in pulses + [bar]) <= 60)
    assert near >= 0.6 * len(main)
    assert not s["report"]["issues"]
    assert _gen(preset=pre, meter=[num, 8], seconds=45)["tracks"] == s["tracks"]


def test_compound_project_midi_and_daw_export():
    import mido
    import zipfile
    from app.engine import project as P
    from app.engine.arranger import adapter as AD

    s = _gen(preset="Інді-фолк", meter=[6, 8], seconds=30, bpm=90)
    r = AD.commit(s)
    b = P.build(r["pid"])
    assert b["timing"]["bpb"] == 6 and abs(b["timing"]["bpm"] - 180) < 1e-6
    d = P.workspace() / r["pid"]
    mix = json.loads((d / "mix.json").read_text(encoding="utf-8"))
    end = max(n[0] + n[1] for g in mix["gens"] for n in g["notes"])
    assert end <= b["end_beat"] + 1e-6 and abs(b["end_beat"] - s["total_ticks"] / 480) < 1e-6
    P.export(r["pid"])
    mf = mido.MidiFile(str(next((d / "export").rglob("* - all tracks.mid"))))
    ts = next(m for m in mf.tracks[0] if m.type == "time_signature")
    tempo = next(m for m in mf.tracks[0] if m.type == "set_tempo")
    assert (ts.numerator, ts.denominator) == (6, 8) and mf.ticks_per_beat == 1920
    assert abs(mido.tempo2bpm(tempo.tempo) - 90) < 0.01
    assert abs(mf.length - s["actual_seconds"]) < 3
    from app.engine import daw_export as DX

    out = d / "t.dawproject"
    DX.write_dawproject(out, "t", 180, 6, [{"name": "a", "notes": [[6, 3, 60, 100]], "color": "#ffffff"}], 12)
    xml = zipfile.ZipFile(out).read("project.xml").decode()
    assert 'denominator="8" numerator="6"' in xml and 'value="90.000000"' in xml and 'time="3.00000"' in xml


def test_regen_bass_follows_edited_kicks(monkeypatch):
    _no_audio_path(monkeypatch)
    from app.engine.arranger import adapter as AD

    s = _gen(preset="Трап", seconds=40, seed=11)
    r = AD.commit(s)
    from app.engine import project as P

    mix = json.loads((P.workspace() / r["pid"] / "mix.json").read_text(encoding="utf-8"))
    sec = next(x for x in mix["arr"]["meta"]["sections"] if x["kind"] in ("chorus", "drop"))
    a, z = sec["start_tick"] / 960, sec["end_tick"] / 960
    kicks = [a + i * 1.25 for i in range(int((z - a) / 1.25))]
    c = _client()
    rr = c.post(f"/api/project/{r['pid']}/arrange/regen", json={"roles": ["bass"], "sections": [sec["id"]], "seed": 5, "kicks": kicks}, headers=OWN).get_json()
    starts = [n[0] for n in rr["parts"][0]["notes"]]
    assert sum(1 for k in kicks if any(abs(k - x) < 0.07 for x in starts)) >= 0.8 * len(kicks)


def test_section_dynamics_automation():
    s = _gen(preset="Клубний хаус", seconds=75)
    pad = next(t for t in s["tracks"] if t["role"] == "pad")["automation"]["vol"]
    bpb = 4
    at = lambda beat: [v for b, v in pad if b <= beat][-1]
    secs = {x["kind"]: x for x in s["sections"]}
    drop = secs["drop"]["start_bar"] * bpb + 4
    brk = secs["breakdown"]["start_bar"] * bpb + 4
    assert at(drop) == 0 and at(brk) < -2


def test_generate_job_can_be_cancelled(monkeypatch):
    import time
    from app.engine.arranger import adapter as AD
    from app.engine import project as P

    before = {p.name for p in P.workspace().iterdir()} if P.workspace().exists() else set()
    real = AD.commit

    def slow(spec, progress=None):
        r = real(spec, progress)
        time.sleep(0.4)
        return r
    monkeypatch.setattr(AD, "commit", slow)
    c = _client()
    job = c.post("/api/arrange/generate", json={"preset": "Трап", "seconds": 20, "variants": 3}, headers=OWN).get_json()["job"]
    time.sleep(0.15)
    assert c.post(f"/api/process/{job}/cancel", headers=OWN).get_json()["ok"]
    res = _wait(c, job)
    assert res["status"] == "cancelled"
    after = {p.name for p in P.workspace().iterdir()}
    assert not [x for x in after - before if "трап" in x]


def test_hybrid_vocal_track(monkeypatch):
    import numpy as np
    import soundfile as sf
    from app.engine import compose as CM, extra_models as XM, project as P
    from app.engine.arranger import adapter as AD

    s = _gen(preset="Інді-фолк", seconds=20)
    pid = AD.commit(s)["pid"]
    sr = 44100
    n = int(s["actual_seconds"] * sr)
    t = np.arange(n) / sr
    clicks = np.zeros(n, np.float32)
    clicks[(np.arange(0, s["actual_seconds"], 60 / s["bpm"]) * sr).astype(int)] = 1.0
    mixwav = np.convolve(clicks, np.exp(-np.arange(800) / 120.0))[:n].astype(np.float32)
    up = P.workspace() / "_generated" / "_src"
    up.mkdir(parents=True, exist_ok=True)
    sf.write(str(up / "hyb.wav"), np.stack([mixwav, mixwav], 1), sr)
    calls = {}

    def fake_song(args, out_dir, progress=None):
        calls.update(args)
        assert args["task"] == "cover" and Path(args["src"]).exists() and args["lyrics"].startswith("[verse]")
        sh = int(0.12 * sr)
        inst = np.concatenate([np.zeros(sh, np.float32), mixwav])[:n]
        voc = 0.2 * np.sin(2 * np.pi * 220 * t).astype(np.float32)
        out = out_dir / "hyb_song.wav"
        out_dir.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), np.stack([inst + voc, inst + voc], 1), sr)
        calls["voc"], calls["inst"] = voc, inst
        return out

    monkeypatch.setattr(CM, "song", fake_song)
    monkeypatch.setattr(CM, "split_vocals", lambda y, sr_, progress=None: (np.stack([calls["voc"]] * 2), np.stack([calls["inst"]] * 2), sr_))
    real_path = XM.path
    monkeypatch.setattr(XM, "path", lambda k: Path("/") if k == "song" else real_path(k))
    c = _client()
    assert c.post(f"/api/project/{pid}/arrange/vocal", json={"src_id": "hyb.wav", "lyrics": ""}, headers=OWN).status_code == 400
    job = c.post(f"/api/project/{pid}/arrange/vocal", json={"src_id": "hyb.wav", "lyrics": "[verse]\nрядок пісні", "prompt": "folk, female vocals"}, headers=OWN).get_json()["job"]
    res = _wait(c, job)
    assert res["status"] == "done", res.get("error")
    assert abs(res["result"]["shift_ms"] - 120) <= 15
    assert calls["bpm"] == round(s["bpm"]) and calls["key"] == s["key"]["name"]
    p = P.load_project(pid)
    tr = next(x for x in p["tracks"] if x["id"] == res["result"]["track"])
    assert tr["kind"] == "vocals" and tr["role"] == "skip" and "аудіо" in tr["name"]
    assert not (up / "hyb.wav").exists()


def _fake_packs(monkeypatch, have):
    from app.engine import content as CT

    def zones(pack, inst):
        if pack == "bigrusty":
            zs = [{"file": f"pack:bigrusty/basic/z{n}.wav", "lo": n, "hi": n, "vlo": 0, "vhi": 127, "root": n} for n in (36, 38, 42, 46, 43, 49)]
            return {"name": "Big Rusty Drums — Великі рок-ударні", "drums": True, "zones": zs, "src": {"kind": "pack"}}
        rng = {"vc_sus": (12, 77), "vla_sus": (24, 86), "vln_sus": (31, 108)}.get(inst, (0, 127))
        return {"name": f"{pack} — {inst}", "drums": False, "src": {"kind": "pack", "pack": pack, "inst": inst},
                "zones": [{"file": f"pack:{pack}/{inst}/z0.wav", "lo": rng[0], "hi": rng[1], "vlo": 0, "vhi": 127, "root": 60}]}
    monkeypatch.setattr(CT, "_installed", lambda pack: {i for p, i in have if p == pack})
    monkeypatch.setattr(CT, "pack_zones", zones)


def test_recorded_instruments_replace_builtin_when_installed(monkeypatch, tmp_path):
    from app.engine.arranger import adapter as AD
    from app.engine.arranger.profiles import gm, gmkit, kit

    _fake_packs(monkeypatch, {("splendid", "grand"), ("vsco_strings", "vc_sus"), ("vsco_strings", "vla_sus"), ("vsco_strings", "vln_sus"), ("bigrusty", "basic")})
    inst, _ = AD.resolve_instrument(tmp_path, gm(0), "chords", [])
    assert inst["type"] == "multi" and inst["zones"][0]["file"].startswith("pack:splendid/")
    sec, _ = AD.resolve_instrument(tmp_path, gm(49), "pad", [])
    parts = {z["file"].split("/")[1]: (z["lo"], z["hi"]) for z in sec["zones"]}
    assert parts == {"vc_sus": (12, 52), "vla_sus": (53, 61), "vln_sus": (62, 108)}
    dr, _ = AD.resolve_instrument(tmp_path, gmkit(16), "drums", [])
    notes = {z["lo"] for z in dr["zones"]}
    assert {41, 45, 47, 48, 50, 44, 35} <= notes
    assert all(z.get("fixed") for z in dr["zones"] if z["lo"] == 41)
    rock, _ = AD.resolve_instrument(tmp_path, kit("rock", None, 16), "drums", [])
    assert rock["type"] == "multi"
    light, _ = AD.resolve_instrument(tmp_path, gm(0), "chords", [], "light")
    assert not any(z["file"].startswith("pack:") for z in light.get("zones", []))
    plan = AD.sound_plan({"inst": {"chords": gm(0), "bass": gm(33), "pad": gm(49)}}, ["chords", "bass", "pad"])
    by = {x["role"]: x for x in plan}
    assert by["chords"]["installed"] and by["pad"]["installed"] and not by["bass"]["installed"] and by["bass"]["size"] > 0


def test_hd_synths_and_reverb_presets_exist():
    from app.engine.arranger import adapter as AD, mixplan as MP

    js = (ROOT / "app" / "ui" / "plugins.js").read_text(encoding="utf-8")
    for name in list(AD.HD.values()) + ["Суперсо-акорд HD", "Кімната HD", "Плейт HD", "Зал HD", "Собор HD"]:
        assert f'"{name}"' in js
    for arch in ("trap", "cine", "pop", "rock"):
        assert MP.buses(arch)[0]["fx"][0][1].endswith("HD")
    inst, _ = AD.resolve_instrument(Path("."), {"engine": "synth", "preset": "Суперсо-лід"}, "lead", [])
    assert inst["preset"] == "Суперсо-лід HD"
    assert AD.resolve_instrument(Path("."), {"engine": "synth", "preset": "Суперсо-лід"}, "lead", [], "light")[0]["preset"] == "Суперсо-лід"


def test_arrangement_events_and_development():
    s = _gen(preset="Транс", seconds=150, seed=3)
    bar = 4 * s["ppq"]
    secs = s["sections"]
    for i, x in enumerate(secs[:-1]):
        if x["kind"] == "build" and secs[i + 1]["kind"] == "drop":
            end = x["end_tick"]
            for t in s["tracks"]:
                if t["role"] != "fx":
                    assert not [n for n in t["notes"] if end - s["ppq"] + 40 <= n["start_tick"] < end - 40], t["role"]
    r = _gen(preset="Поп-рок гімн", seconds=200, seed=2)
    dr = next(t for t in r["tracks"] if t["role"] == "drums")["notes"]
    long = [x for x in r["sections"] if x["bars"] >= 12 and x["kind"] not in ("intro", "outro") and x["energy"] >= 0.5]
    assert long
    x = long[0]
    t1 = x["start_tick"] + 8 * bar
    assert any(n["pitch"] == 49 and abs(n["start_tick"] - t1) <= 60 for n in dr)
    roles_in = lambda sec: {t["role"] for t in r["tracks"] if any(sec["start_tick"] <= n["start_tick"] < sec["end_tick"] for n in t["notes"])}
    ch = [x for x in r["sections"] if x["kind"] == "chorus"]
    if len(ch) >= 2:
        assert roles_in(ch[0]) <= roles_in(ch[1])


def test_wobble_bass_automation():
    s = _gen(preset="Дабстеп", seconds=60, seed=4)
    bass = next(t for t in s["tracks"] if t["role"] == "bass")
    cut = bass["automation"]["cut"]
    drop = next(x for x in s["sections"] if x["kind"] == "drop")
    a, z = drop["start_bar"] * 4, (drop["start_bar"] + drop["bars"]) * 4
    inside = [v for b, v in cut if a <= b < z]
    assert len(inside) >= drop["bars"] * 4 and min(inside) < 400 and max(inside) > 2000
    assert cut == sorted(cut)


def test_prompt_parser_durations_exclusions_hook_first():
    from app.engine.arranger import prompt as PP

    assert PP.parse("Трап 2 хв 30 сек без хору") == {"seconds": 150.0, "exclude": ["pad"]}
    assert PP.parse("реп 2:45")["seconds"] == 165
    assert PP.parse("2 хвилини і 10 секунд")["seconds"] == 130
    assert PP.parse("repeated hook at the start and end")["hook_first"]
    assert PP.parse("почати з приспіву")["hook_first"]
    s = _gen(preset="Трап", prompt="hook at the start", seconds=150, seed=3)
    assert "chorus" in [x["kind"] for x in s["sections"][:2]]


def test_composition_diversity_across_seeds():
    forms, progs, grooves, keys = set(), set(), set(), set()
    for sd in range(1, 41):
        s = _gen(preset="Український поп-хіт", seconds=150, seed=sd)
        forms.add(tuple(x["kind"] for x in s["sections"]))
        progs.add(tuple(c["label"] for c in s["chords"][:8]))
        keys.add(s["key"]["name"])
        bar = 4 * s["ppq"]
        sec = next(x for x in s["sections"] if x["kind"] == "chorus")
        dr = next(t for t in s["tracks"] if t["role"] == "drums")["notes"]
        grooves.add(frozenset((n["pitch"], round(((n["start_tick"] - sec["start_tick"]) % (2 * bar)) / 240)) for n in dr if sec["start_tick"] <= n["start_tick"] < sec["start_tick"] + 2 * bar))
    assert len(forms) >= 3 and len(progs) >= 20 and len(grooves) >= 15 and len(keys) >= 6


def test_candidate_selection_and_exact_reproduction():
    from app.engine import arranger as A

    best = A.generate_best({"preset": "Трап", "seconds": 60, "seed": 21}, [], 4)
    sel = best["selection"]
    assert len(sel["candidates"]) == 4 and sel["chosen"] == best["seed"]
    assert max(c["total"] for c in sel["candidates"]) == next(c["total"] for c in sel["candidates"] if c["seed"] == best["seed"])
    again = A.generate_best({"preset": "Трап", "seconds": 60, "seed": best["seed"]}, [], 1)
    assert again["tracks"] == best["tracks"]


def test_surprise_me_varies_genre_and_stays_valid():
    from app.engine import arranger as A

    genres = set()
    for sd in range(1, 13):
        s = A.generate({"surprise": True, "seed": sd, "seconds": 60})
        genres.add(s["genre"])
        assert not s["report"]["issues"] and s["tracks"]
    assert len(genres) >= 6


def test_novelty_history_avoids_repeats(monkeypatch, tmp_path):
    from app.engine import arranger as A
    from app.engine.arranger import novelty as NV

    monkeypatch.setattr(NV, "history_path", lambda: tmp_path / "hist.json")
    first = A.generate({"preset": "Трап", "seconds": 60, "seed": 8})
    sig = NV.signature(first)
    assert NV.similarity(sig, sig) == 1.0
    NV.remember([sig])
    assert len(NV.load()) == 1
    pool = NV.load()
    best = A.generate_best({"preset": "Трап", "seconds": 60, "seed": 8}, pool, 4)
    assert best["seed"] != 8 and best["selection"]["novelty"] > 0.2
    assert NV.clear() == 1 and NV.load() == []


def test_api_generate_quality_and_history(monkeypatch, tmp_path):
    from app.engine.arranger import novelty as NV

    monkeypatch.setattr(NV, "history_path", lambda: tmp_path / "hist.json")
    _no_audio_path(monkeypatch)
    c = _client()
    job = c.post("/api/arrange/generate", json={"preset": "Трап", "seconds": 30, "quality": "fast"}, headers=OWN).get_json()["job"]
    res = _wait(c, job)
    assert res["status"] == "done" and res["result"]["projects"][0]["candidates"] == 1
    job = c.post("/api/arrange/generate", json={"surprise": True, "seconds": 30, "quality": "studio"}, headers=OWN).get_json()["job"]
    res = _wait(c, job)
    assert res["status"] == "done" and res["result"]["projects"][0]["candidates"] == 6
    assert len(NV.load()) == 2
    assert c.post("/api/arrange/history/clear", headers=OWN).get_json()["removed"] == 2


def test_melody_fits_short_and_compound_bars():
    from app.engine import arranger as A
    from app.engine.arranger import contracts as AK
    from app.engine.arranger.parts import fit_rhythm

    assert fit_rhythm([(0, 4), (8, 4), (12, 4)], 12) == [(0, 4), (8, 4)]
    assert fit_rhythm([(0, 4), (10, 8)], 12) == [(0, 4), (10, 2)]
    assert fit_rhythm([(0, 4), (4, 4)], 20) == [(0, 4), (4, 4), (16, 4)]
    for meter in ([3, 4], [2, 4], [6, 8], [5, 4]):
        for sd in (1, 2, 3):
            s = A.generate({"preset": "Поп", "seconds": 60, "seed": sd, "meter": meter})
            lead = sorted((n for t in s["tracks"] if t["role"] == "lead" for n in t["notes"]), key=lambda n: n["start_tick"])
            bad = [(a, b) for a, b in zip(lead, lead[1:]) if a["start_tick"] + a["duration_tick"] > b["start_tick"] + 5]
            assert not bad, (meter, sd, bad[:2])
            assert not s["warnings"]


def test_final_chorus_modulation():
    from app.engine import arranger as A
    from app.engine.arranger.engine import shifted_chords
    from app.engine.arranger import theory as AT

    base = A.generate({"preset": "Поп", "seconds": 150, "seed": 3, "modulate": False})
    up = A.generate({"preset": "Поп", "seconds": 150, "seed": 3, "modulate": True})
    assert "modulation" not in base and up["modulation"]["semitones"] in (1, 2)
    m = up["modulation"]
    last = [x for x in up["sections"] if x["kind"] in ("chorus", "drop")][-1]
    assert m["start_tick"] == last["start_tick"] and m["section"] == last["id"]
    for role in ("bass", "lead", "chords"):
        a = {(n["start_tick"], n["duration_tick"]): n["pitch"] for t in base["tracks"] if t["role"] == role for n in t["notes"] if n["start_tick"] >= m["start_tick"]}
        b = {(n["start_tick"], n["duration_tick"]): n["pitch"] for t in up["tracks"] if t["role"] == role for n in t["notes"] if n["start_tick"] >= m["start_tick"]}
        common = set(a) & set(b)
        assert common and all(b[k] - a[k] == m["semitones"] for k in common)
    drums_a = [n["pitch"] for t in base["tracks"] if t["role"] == "drums" for n in t["notes"]]
    drums_b = [n["pitch"] for t in up["tracks"] if t["role"] == "drums" for n in t["notes"]]
    assert drums_a == drums_b
    ch = shifted_chords(up)
    for c0, c1 in zip(up["chords"], ch):
        if c0["start_tick"] >= m["start_tick"]:
            assert c1["root"] == (c0["root"] + m["semitones"]) % 12 and c1["label"].startswith(AT.chord_label(c1["root"], c0["kind"])[0])
        else:
            assert c1 == c0
    assert not up["warnings"]
    regen = A.compose(up, roles=["bass"])
    sc = set(AT.scale_pcs((up["key"]["tonic"] + m["semitones"]) % 12, up["key"]["mode"]))
    pcs = set()
    for c in ch:
        if c["start_tick"] >= m["start_tick"]:
            pcs |= set(AT.chord_pcs(c["root"], c["kind"]))
    late = [n[2] % 12 for n in regen[0]["notes"] if n[0] >= m["start_tick"] + 200]
    assert late and sum(1 for p in late if p in sc | pcs) / len(late) > 0.95


def test_post_chorus_section():
    from app.engine import arranger as A
    found = None
    for sd in range(1, 60):
        s = A.generate({"preset": "Поп", "seconds": 180, "seed": sd})
        if any(x["kind"] == "postchorus" for x in s["sections"]):
            found = s
            break
    assert found is not None
    kinds = [x["kind"] for x in found["sections"]]
    for i, k in enumerate(kinds):
        if k == "postchorus":
            assert kinds[i - 1] == "chorus"
    pc = next(x for x in found["sections"] if x["kind"] == "postchorus")
    assert pc["name_ua"].startswith("Після приспіву") and pc["ui_kind"] == "chorus"
    lead = [n for t in found["tracks"] if t["role"] == "lead" for n in t["notes"] if pc["start_tick"] <= n["start_tick"] < pc["end_tick"]]
    assert lead and not found["warnings"]


SB_TEXT = """[Куплет 1]
Я іду по місту вночі
Ліхтарі мовчать, як завжди
Твоє ім'я в моїй душі
І я не знаю, де ти

[Приспів]
Лети, лети, моя весна
Розбуди мене від сна
Лети, лети, моя весна
Ти одна, лише одна
"""


def test_songbuilder_parse_and_melody():
    from app.engine import stress as ST
    from app.engine.arranger import contracts as AK, songbuilder as SB

    table = ST.lookup(SB.stress_words(SB_TEXT)) if ST.available() else {}
    secs = SB.parse(SB_TEXT, table)
    assert [s["kind"] for s in secs] == ["verse", "chorus"]
    assert secs[0]["lines"][2]["syl"][:3] == ["Тво-", "є", "і-"] and "м'я" in secs[0]["lines"][2]["syl"]
    plain = SB.parse("Перший рядок тут\nДругий рядок тут\n\nПриспів рядок\nПриспів рядок два\n\nТретій рядок тут\nЧетвертий рядок\n\nПриспів рядок\nПриспів рядок два")
    assert [s["kind"] for s in plain] == ["verse", "chorus", "verse", "chorus"]
    assert SB.parse("I walk the stre+ets at night")[0]["lines"][0]["stress"][3] == 2
    for meter, voice in (([4, 4], "male"), ([3, 4], "female"), ([6, 8], "high_female")):
        spec = SB.build(SB_TEXT, {"preset": "Поп", "seed": 7, "voice": voice, "meter": meter}, table)
        assert not spec["warnings"]
        kinds = [s["kind"] for s in spec["sections"]]
        assert kinds[0] == "intro" and kinds[-1] == "outro" and "verse" in kinds and "chorus" in kinds
        voc = next(t for t in spec["tracks"] if t["id"] == "arr_vocal")
        assert not any(t["role"] == "lead" and t["id"] != "arr_vocal" for t in spec["tracks"])
        syl = spec["syl"]["arr_vocal"]
        n_syl = sum(len(l["syl"]) for s in secs for l in s["lines"])
        assert len(voc["notes"]) == len(syl) == n_syl
        lo, hi = SB.RANGES[voice]
        mod = (spec.get("modulation") or {}).get("semitones", 0)
        assert all(lo <= n["pitch"] <= hi + mod for n in voc["notes"])
        beat = AK.beat_ticks(spec)
        step = beat * (3 if meter[1] == 8 else 1)
        stressed = [n for n, l in zip(voc["notes"], [x for s in secs for l in s["lines"] for x in l["stress"]]) if l == 2]
        on_beat = sum(1 for n in stressed if n["start_tick"] % step == 0)
        assert on_beat / len(stressed) >= 0.7, (meter, on_beat, len(stressed))
        ordered = sorted(voc["notes"], key=lambda n: n["start_tick"])
        assert all(a["start_tick"] + a["duration_tick"] <= b["start_tick"] for a, b in zip(ordered, ordered[1:]))


def test_songbuilder_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    from app.server import app

    c = app.test_client()
    r = c.post("/api/arrange/songbuilder/plan", json={"text": SB_TEXT})
    j = r.get_json()
    assert r.status_code == 200 and [s["kind"] for s in j["sections"]] == ["intro", "verse", "chorus", "outro"] and len(j["voices"]) == 4
    assert c.post("/api/arrange/songbuilder/plan", json={"text": "   "}).status_code == 400


def test_midi_model_eval_roundtrip(tmp_path):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import midi_model_eval as ME
    from app.engine import arranger as A

    for s in range(3):
        spec = A.generate({"preset": "Трап", "seed": s, "seconds": 40})
        ME.write_spec_midi(spec, tmp_path / f"t{s}.mid")
        mid = ME.read_midi(tmp_path / f"t{s}.mid")
        assert len(mid["notes"]) == sum(len(t["notes"]) for t in spec["tracks"])
        assert abs(mid["bpm"] - spec["bpm"]) < 0.01
    agg = ME.eval_dir(tmp_path)
    assert agg["files"] == 3 and agg["files_with_drums"] == 3
    assert agg["scale_fit"] > 0.8 and agg["same_pitch_overlaps_total"] == 0


def _tune(shift=0, start=4.0):
    seq = [(60, 1), (62, 1), (64, 1), (65, 1), (67, 2), (67, 2), (69, 1), (69, 1), (69, 1), (69, 1), (67, 4),
           (65, 1), (65, 1), (65, 1), (65, 1), (64, 2), (64, 2), (62, 1), (62, 1), (62, 1), (62, 1), (60, 4)]
    out, t = [], start
    for p, d in seq:
        out.append([t, d * 0.95, p + shift, 90])
        t += d
    return out


def test_accomp_key_and_harmony():
    from app.engine.arranger import accomp as AC

    assert AC.detect_key(_tune()) == (0, "major")
    assert AC.detect_key(_tune(-3)) == (9, "major")
    minor = [[i, 0.9, p, 90] for i, p in enumerate([57, 59, 60, 62, 64, 62, 60, 59, 57, 64, 57, 56, 57])]
    assert AC.detect_key(minor) == (9, "minor")
    amb = [[i, 0.9, p, 90] for i, p in enumerate([60, 64, 67, 69, 72, 69, 67, 64])]
    base = AC.detect_key(amb)
    other = (9, "minor") if base == (0, "major") else (0, "major")
    assert AC.detect_key(amb, hint=other) == other
    assert AC.detect_key(_tune(), hint=(2, "major")) == (0, "major")
    r = AC.accompany(_tune(), 110, 4, "Світовий поп-хіт", seed=3)
    labels = [c["label"] for c in r["chords"]]
    assert r["key"] == "C major" and r["origin"] == 4 and r["bars"] == 8
    assert labels[0] == "C" and labels[-1] == "C" and "F" in labels and "G" in labels
    assert sum(c["len"] for c in r["chords"]) == 32


def test_accomp_variants_fit_melody():
    from app.engine.arranger import accomp as AC
    from app.engine.arranger import theory as T

    for pre, bpb in (("Світовий поп-хіт", 4), ("Трап", 4), ("Ліричний R&B", 3)):
        mel = _tune(2, start=bpb * 2)
        r = AC.accompany(mel, 100, bpb, pre, seed=11)
        assert [v["id"] for v in r["variants"]] == ["A", "B", "C"]
        end = r["origin"] + r["bars"] * bpb
        assert not any(p["drums"] for p in r["variants"][0]["parts"])
        assert any(p["drums"] for p in r["variants"][2]["parts"])
        scale = set(T.scale_pcs(r["tonic"], r["mode"]))
        for v in r["variants"]:
            assert v["parts"], (pre, v["id"])
            for p in v["parts"]:
                assert all(r["origin"] - 0.05 <= n[0] < end + 0.01 for n in p["notes"]), (pre, v["id"], p["name"])
                if not p["drums"]:
                    inside = sum(1 for n in p["notes"] if n[2] % 12 in scale)
                    assert inside / len(p["notes"]) >= 0.9, (pre, v["id"], p["name"])
    again = AC.accompany(_tune(), 110, 4, "Трап", seed=3)
    assert again == AC.accompany(_tune(), 110, 4, "Трап", seed=3)
    assert again["variants"][1]["parts"] != AC.accompany(_tune(), 110, 4, "Трап", seed=4)["variants"][1]["parts"]


def test_songbuilder_backing_harmony():
    from app.engine.arranger import songbuilder as SB

    spec = SB.build(SB_TEXT, {"preset": "Поп", "seed": 7, "voice": "female"})
    main = {n["start_tick"]: n["pitch"] for n in next(t for t in spec["tracks"] if t["id"] == "arr_vocal")["notes"]}
    harm = next(t for t in spec["tracks"] if t["id"] == "arr_vocal_harm")
    chorus = [(s["start_tick"], s["end_tick"]) for s in spec["sections"] if s["kind"] == "chorus"]
    assert harm["role"] == "counter" and len(harm["notes"]) >= 8
    assert all(main[n["start_tick"]] - n["pitch"] in (3, 4) for n in harm["notes"])
    assert all(any(a <= n["start_tick"] < b for a, b in chorus) for n in harm["notes"])
    off = SB.build(SB_TEXT, {"preset": "Поп", "seed": 7, "voice": "female", "harmony": False})
    assert not any(t["id"] == "arr_vocal_harm" for t in off["tracks"])


def test_generate_respects_manual_automation(monkeypatch):
    from app.engine.arranger import audio_score as AS

    calls = []
    real = AS.balance
    monkeypatch.setattr(AS, "balance", lambda spec, pdir, **kw: calls.append(1) or real(spec, pdir, **kw))
    c = _client()
    for flag, want in ((False, 0), (True, 1)):
        calls.clear()
        job = c.post("/api/arrange/generate", json={"preset": "Трап", "seconds": 20, "seed": 5, "quality": "fast", "history": False, "auto_balance": flag}, headers=OWN).get_json()["job"]
        res = _wait(c, job)
        assert res["status"] == "done", res.get("error")
        assert len(calls) == want


def test_workmode_wiring():
    ui = ROOT / "app" / "ui"
    idx = (ui / "index.html").read_text(encoding="utf-8")
    assert idx.index("/ui/songflow.js") < idx.index("/ui/workmode.js")
    js = (ui / "workmode.js").read_text(encoding="utf-8")
    assert "//" not in js.replace("://", "") and "/*" not in js
    for k in ("auto_balance", "autoLevel", "perfProfile", "setPerfProfile", "tipsRender", "wmAfterRecord", "saveTake", "saveAllTakes", "prAnalyse"):
        assert k in js
    en = (ui / "i18n_en.js").read_text(encoding="utf-8")
    texts = set(re.findall(r'tr\("([^"]+)"\)', js))
    for m in re.finditer(r'\["\w+", "([^"]+)", "([^"]+)"\]', js):
        texts |= {m.group(1), m.group(2)}
    assert [t for t in texts if f'"{t}":' not in en] == []


def test_loudness_is_k_weighted_bs1770():
    import numpy as np
    from app.engine.arranger import audio_score as AS

    sr = 48000
    t = np.arange(sr * 3) / sr
    x = 0.1 * np.sin(2 * np.pi * 997 * t)
    assert abs(AS.loudness(x[None, :], sr) - (-23.01)) < 0.15
    low = 0.1 * np.sin(2 * np.pi * 30 * t)
    assert AS.loudness(low[None, :], sr) < -26.0
    clicks = np.zeros(sr * 4)
    clicks[:: sr // 4] = 0.9
    assert AS.loudness(np.stack([clicks, clicks]), sr) < -30.0


def test_plan_balance_limits_moves_and_keeps_perc_under_drums():
    from app.engine.arranger import audio_score as AS

    spec = {"tracks": [{"id": "d", "role": "drums", "mix": {"vol": -2.0}}, {"id": "p", "role": "perc", "mix": {"vol": -10.0}},
                       {"id": "b", "role": "bass", "mix": {"vol": -3.0}}, {"id": "l", "role": "lead", "mix": {"vol": -5.0}}]}
    res = AS.plan_balance(spec, {"d": -9.0, "p": -45.0, "b": -16.0, "l": -40.0})
    moves = {k: v["to"] - v["from"] - res["trim_db"] for k, v in res["tracks"].items()}
    assert all(abs(m) <= AS.BAL_MAX + 0.5 for m in moves.values())
    pred = {k: {"d": -9.0, "p": -45.0, "b": -16.0, "l": -40.0}[k] + v["to"] - v["from"] for k, v in res["tracks"].items()}
    assert pred["p"] <= pred["d"] - AS.BAL_PERC_GAP + 0.5
    spec2 = {"tracks": [{"id": "d", "role": "drums", "mix": {"vol": -2.0}}, {"id": "p", "role": "perc", "mix": {"vol": -10.0}}]}
    res2 = AS.plan_balance(spec2, {"d": -30.0, "p": -20.0})
    p2 = {k: {"d": -30.0, "p": -20.0}[k] + v["to"] - v["from"] for k, v in res2["tracks"].items()}
    assert p2["p"] <= p2["d"] - AS.BAL_PERC_GAP + 0.5


def test_trap_has_no_bells_sparse_perc_and_clean_drums():
    from app.engine.arranger import engine as E

    seen = set()
    for seed in range(1, 9):
        spec = E.generate({"preset": "Трап", "seconds": 120, "seed": seed})
        tr = {t["role"]: t for t in spec["tracks"]}
        for r in ("lead", "arp", "chords", "pad"):
            if r in tr:
                ref = tr[r]["instrument_ref"]
                assert ref.get("preset") != "Дзвіночок (FM)" and ref.get("program") not in (9, 10, 14, 112)
                seen.add((r, ref.get("name") or ref.get("preset")))
        assert not any(f[0] == "drive" for f in tr["drums"]["fx"])
        if "perc" in tr:
            assert len(tr["perc"]["notes"]) < 160
    assert len({n for r, n in seen if r == "lead"}) >= 3


def test_rock_genres_exist_and_sound_like_rock():
    from app.engine.arranger import engine as E, profiles as PR

    for name, pid in (("Рок", "rock"), ("Хард-рок", "hardrock"), ("Інді-рок", "indierock"), ("Поп-панк", "poppunk"), ("Метал", "metal")):
        assert PR.match(None, name) == pid
        spec = E.generate({"preset": name, "seconds": 60, "seed": 3})
        assert not spec["warnings"], (name, spec["warnings"])
        refs = {t["role"]: t["instrument_ref"] for t in spec["tracks"]}
        assert refs["chords"].get("program") in (27, 29, 30)
        assert refs["drums"]["engine"] == "gmkit"
        lo, hi = PR.PROFILES[pid]["bpm"]
        assert lo <= spec["bpm"] <= hi
    assert PR.match("важкий метал про війну") == "metal" and PR.match("інді-рок про літо") == "indierock" and PR.match("рок про дорогу") == "rock"
    assert PR.match("поп-рок гімн") == "poprock" and PR.match("поп-панк") == "poppunk"
    metal = E.generate({"preset": "Метал", "seconds": 90, "seed": 2})
    kicks = [n for t in metal["tracks"] if t["role"] == "drums" for n in t["notes"] if n["pitch"] == 36]
    assert len(kicks) > 200


def test_audio_probe_is_reused_by_balance(monkeypatch):
    from app.engine.arranger import audio_score as AS, engine as E

    spec = E.generate({"preset": "Трап", "seconds": 30, "seed": 4})
    spec["soundprint"] = False
    spec["audio_probe"] = {"sig": AS.probe_sig(spec), "loud": {t["id"]: -20.0 for t in spec["tracks"]}}
    monkeypatch.setattr(AS, "_measure", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rendered")))
    res = AS.balance(spec)
    assert res["reused"] and "audio_probe" not in spec and spec["balance"] is res


def test_live_drums_from_groove_midi_dataset():
    import statistics
    from app.engine.arranger import engine as E, grooves as G

    lib = G._gmd()
    assert {"rock", "punk", "hiphop", "soul", "indie", "country"} <= set(lib)
    for name in ("Рок", "Поп-панк", "Бум-бек", "Інді-рок"):
        a = E.generate({"preset": name, "seconds": 60, "seed": 9})
        b = E.generate({"preset": name, "seconds": 60, "seed": 9})
        da = next(t for t in a["tracks"] if t["role"] == "drums")["notes"]
        db = next(t for t in b["tracks"] if t["role"] == "drums")["notes"]
        assert da == db
        s16 = a["ppq"] // 4
        offs = [((n["start_tick"] + s16 // 2) % s16) - s16 // 2 for n in da]
        assert sum(1 for o in offs if o) > len(da) * 0.5
        assert max(abs(o) for o in offs) <= s16 // 2
        assert statistics.pstdev([n["velocity"] for n in da]) > 12
    trap = next(t for t in E.generate({"preset": "Трап", "seconds": 60, "seed": 9})["tracks"] if t["role"] == "drums")["notes"]
    assert not G.lanes("trap", 140).get("human") and G.lanes("rock", 120)["human"] and not G.lanes("rock", 120, 3).get("human")
    assert trap


def test_groove_data_is_attributed():
    notices = (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert "Groove MIDI Dataset" in notices and "CC BY 4.0" in notices
    import json

    d = json.loads((ROOT / "app" / "engine" / "data" / "gmd_grooves.json").read_text(encoding="utf-8"))
    assert "CC BY 4.0" in d["source"]


def test_sound_needs_lists_live_instruments_for_genre(tmp_path, monkeypatch):
    from app.engine.arranger import adapter as AD

    monkeypatch.setattr(AD, "_installed", lambda p, i: (p, i) == ("salamander", "grand"))
    c = _client()
    r = c.post("/api/arrange/sound_needs", json={"preset": "Трап"}, headers=OWN).get_json()
    packs = {(x["pack"], x["inst"]) for x in r["need"]}
    assert ("salamander", "grand") not in packs and ("vsco_strings", "vln_pizz") in packs and ("vsco_strings", "harp") in packs
    assert r["size"] == sum(x["size"] for x in r["need"]) and r["size"] > 0
    rock = c.post("/api/arrange/sound_needs", json={"preset": "Рок"}, headers=OWN).get_json()
    assert any(x["pack"] in ("bigrusty", "virtuosity") for x in rock["need"])
    core = c.post("/api/arrange/sound_needs", json={}, headers=OWN).get_json()
    assert {(x["pack"], x["inst"]) for x in core["need"]} == set(AD.CORE_SOUNDS) - {("salamander", "grand")}
    js = (ROOT / "app" / "ui" / "home.js").read_text(encoding="utf-8")
    assert "/api/arrange/sound_needs" in js and "homeInstallSounds" in js


def test_drum_packs_have_round_robin_groups():
    import json
    from collections import defaultdict

    man = json.loads((ROOT / "app" / "engine" / "data" / "content_packs.json").read_text(encoding="utf-8"))
    rr_packs = 0
    for p in man["packs"]:
        for inst in p["instruments"]:
            groups = defaultdict(set)
            for z in inst["zones"]:
                if z.get("seqn", 0) > 1:
                    assert 1 <= z["seq"] <= z["seqn"] <= 8
                    key = (z["lo"], z["hi"], z["vlo"], z["vhi"], z["path"].split("/")[1] if "/" in z["path"] else "")
                    groups[key].add((z["seq"], z["seqn"]))
            for g in groups.values():
                n = next(iter(g))[1]
                assert {s for s, _ in g} == set(range(1, n + 1))
            if groups:
                rr_packs += 1
                assert p.get("rev", 1) >= 2
    assert rr_packs >= 5
    src = (ROOT / "app" / "ui" / "sfui.js").read_text(encoding="utf-8")
    assert "z.seqn" in src and "91733.123" in src
    cpp = (ROOT / "native" / "src" / "render.cpp").read_text(encoding="utf-8")
    assert "z.seqn > 1" in cpp and "91733.123" in cpp


def test_audio_scoring_uses_excerpt_and_parallel_workers(monkeypatch):
    import threading
    import time as _t
    from app.engine.arranger import audio_score as AS, engine as E

    spec = E.generate({"preset": "Трап", "seconds": 150, "seed": 11})
    cut = AS.excerpt(spec)
    ppq, bar = spec["ppq"], 4
    assert cut and 0 < cut[1] - cut[0] <= 2 * AS.EXCERPT_BARS * bar
    starts = [x["start_tick"] / ppq for x in spec["sections"] if x["kind"] in ("chorus", "drop")]
    assert any(cut[0] < x < cut[1] for x in starts)
    plan = {"tracks": [{"notes": [[0, 1, 60, 90], [cut[0], 1, 60, 90], [cut[1], 1, 60, 90]]}]}
    AS._cut(plan, cut)
    assert (plan["from"], plan["end"]) == cut and [n[0] for n in plan["tracks"][0]["notes"]] == [cut[0]]
    live, peak = [0], [0]
    lock = threading.Lock()

    def fake(sp, cancel=None, **kw):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        _t.sleep(0.2)
        with lock:
            live[0] -= 1
        return {"score": 0.5, "clarity": 1, "low_end": 1, "tilt": 1, "contrast": 1, "headroom": 1, "peak": 0.5, "loud": {}, "probe": "x"}

    monkeypatch.setattr(AS, "score_spec", fake)
    monkeypatch.setattr(E.os if hasattr(E, "os") else __import__("os"), "cpu_count", lambda: 8)
    out = E.generate_best({"preset": "Трап", "seconds": 60, "seed": 3, "quality": "ultimate"})
    assert len(out["selection"]["audio"]) == 3 and peak[0] >= 2


def test_plan_balance_trims_unmeasured_tracks_too():
    from app.engine.arranger import audio_score as AS

    spec = {"tracks": [{"id": "d", "role": "drums", "mix": {"vol": -2.0}}, {"id": "c", "role": "counter", "mix": {"vol": -10.0}}]}
    res = AS.plan_balance(spec, {"d": -5.0})
    assert res["tracks"]["c"]["loud"] is None
    assert abs((res["tracks"]["c"]["to"] - -10.0) - res["trim_db"]) <= 0.5


def test_trap_kit_kick_is_short_and_808_boom_on_35():
    import json

    kits = json.loads((ROOT / "app" / "engine" / "arranger" / "ui_presets.json").read_text(encoding="utf-8"))["kits"]["trap"]["voices"]
    assert "36:100" in kits and "35:100" in kits and kits["36:100"] != kits["35:100"]
    js = (ROOT / "app" / "ui" / "beats.js").read_text(encoding="utf-8")
    assert 'n === 35 ? "kick2"' in js and 'g === "kick2" ? P.kick' in js


def test_canvas_palette_follows_theme_and_first_time_tips():
    ui = ROOT / "app" / "ui"
    ed = (ui / "editor.js").read_text(encoding="utf-8")
    notes = (ui / "notes.js").read_text(encoding="utf-8")
    assert "function cvRefresh()" in ed and "getComputedStyle(document.body)" in ed
    for old in ('"#0e1014"; c.fillRect(0, 0, w, h)', '"#2c313d" : beat ? "#1d2028"', '"#262a34" : isBeat ? "#191c23"'):
        assert old not in notes and old not in ed
    assert "cvRefresh()" in (ui / "layout.js").read_text(encoding="utf-8")
    harm = (ui / "harmony.js").read_text(encoding="utf-8")
    assert "CVP.tonic" in harm and "#1b2620" not in harm
    tips = (ui / "ctxtips.js").read_text(encoding="utf-8")
    for k in ('wrap("renderNotesTab"', 'wrap("renderMixerDock"', "UIP.seenTips", "UIP.ctxTips"):
        assert k in tips
    assert "//" not in tips.replace("://", "")
    idx = (ui / "index.html").read_text(encoding="utf-8")
    assert idx.index("/ui/workmode.js") < idx.index("/ui/ctxtips.js")
    en = (ui / "i18n_en.js").read_text(encoding="utf-8")
    assert '"Підказки при першому відкритті":' in en


def test_description_is_understood():
    from app.engine.arranger import profiles as PR, prompt as PP

    want = {"сумний трап зі скрипкою, 2 хвилини": "trap", "музика для відео про гори": "cinematic", "щось для навчання": "lofi", "весільний танець": "house", "швидкий драм енд бейс": "dnb"}
    assert {k: PR.match(k) for k in want} == want
    assert not PR.has_genre("емоційна музика про осінь") and not PR.has_genre("урок математики")
    p = PP.parse("сумний трап зі скрипкою, 2 хвилини")
    assert p["voice"] == "violin" and p["seconds"] == 120 and p["mode"] == "minor"
    assert "voice" not in PP.parse("рок без гітари") and {"drums", "perc"} <= set(PP.parse("рок без барабанів")["exclude"])
    from app.engine.arranger import engine as E

    a = E.generate({"prompt": "сумний трап зі скрипкою", "seed": 5, "default_seconds": 60})
    lead = next(t for t in a["tracks"] if t["role"] == "lead")
    assert "Violin" in str(lead) and abs(a["actual_seconds"] - 60) < 15
