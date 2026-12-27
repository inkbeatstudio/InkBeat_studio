import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_native_")
os.environ["USERPROFILE"] = os.environ["HOME"]

import numpy as np
import pytest

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}
_BIN = {}


def _binary():
    if "path" in _BIN:
        return _BIN["path"]
    env = os.environ.get("INKBEAT_NATIVE_BIN")
    path = Path(env) if env and Path(env).is_file() else None
    if not path and sys.platform != "win32" and shutil.which("cmake") and shutil.which("ninja") and (shutil.which("c++") or shutil.which("g++")):
        build = Path(tempfile.mkdtemp(prefix="inkbeat_native_build_"))
        ok = subprocess.run(["cmake", "-S", str(ROOT / "native"), "-B", str(build), "-G", "Ninja", "-DBUILD_TESTING=ON"], capture_output=True).returncode == 0
        ok = ok and subprocess.run(["ninja", "-C", str(build)], capture_output=True).returncode == 0
        if ok:
            path = build / "inkbeat-render"
            tests = subprocess.run([str(build / "inkbeat-core-tests")], capture_output=True, text=True, encoding="utf-8", errors="replace")
            _BIN["core"] = tests
    _BIN["path"] = path
    return path


def _synth():
    return {"type": "synth", "params": {"osc": [{"type": "sawtooth", "oct": 0, "detune": 0, "gain": 0.6}], "unison": 1, "spread": 0, "sub": 0, "noise": 0, "fm": {"ratio": 1, "index": 0, "decay": 0.3, "sustain": 0}, "filter": {"type": "lowpass", "cutoff": 4000, "q": 0.8, "env": 0, "keytrack": 0.3}, "amp": {"a": 0.005, "d": 0.3, "s": 0.7, "r": 0.2}, "fenv": {"a": 0.005, "d": 0.3, "s": 0.3, "r": 0.2}, "pitchEnv": {"semi": 0, "decay": 0.05}, "drive": 0, "gain": 0.3}}


def _plan(**track):
    t = {"id": "lead", "name": "Лід", "inst": _synth(), "vol": 0, "pan": 0, "notes": [[0, 1, 60, 100], [1, 1, 64, 100], [2, 2, 67, 110]]}
    t.update(track)
    return {"format": "inkbeat-render-plan", "version": 1, "period": 0.5, "bpb": 4, "from": 0, "end": 4, "master": {"vol": 0, "fx": []}, "buses": [], "tracks": [t]}


def test_humanize_names_and_dedup():
    from app.engine import native_render as NR

    assert NR.humanize(["effect 'comp' is bypassed by the native renderer"]) == ["Ефект «Компресор» поки пропущено"]
    w = NR.humanize(["lead: pitch bend and modulation are not rendered natively yet", "track effects are bypassed by the native renderer", "track effects are bypassed by the native renderer", "x: instrument type 'sampler' is not supported by the native renderer yet"], {"lead": "Лід"})
    assert w == ["«Лід»: зсув висоти й модуляцію поки не враховано", "Ефекти доріжок поки пропущено", "«x»: тип інструмента «sampler» нативне ядро ще не підтримує"]


def test_compare_metrics():
    from app.engine import native_render as NR

    t = np.arange(44100) / 44100
    x = np.stack([np.sin(2 * np.pi * 220 * t), np.sin(2 * np.pi * 220 * t)]).astype(np.float32) * 0.3
    same = NR.compare(x, x.copy(), 44100)
    assert same["pass"] and same["level_diff_db"] == 0 and same["correlation"] == 1.0
    louder = NR.compare(x, x * 2, 44100)
    assert not louder["pass"] and abs(louder["level_diff_db"] - 6.02) < 0.05
    tilted = x.copy()
    tilted[0] *= 1.1
    assert not NR.compare(x, tilted, 44100)["pass"] and NR.compare(x, tilted, 44100, 1.5)["pass"]
    assert NR.has_random_fx({"tracks": [{"fx": [{"type": "reverb", "params": {"model": 0}}]}]})
    assert not NR.has_random_fx({"tracks": [{"fx": [{"type": "reverb", "params": {"model": 1}}, {"type": "reverb", "on": False, "params": {}}]}]})
    silent = NR.compare(x * 0, x * 0, 44100)
    assert silent["silent"] and not silent["pass"]


def test_prepare_resolves_project_samples_only(tmp_path):
    from app.engine import native_render as NR

    (tmp_path / "samples").mkdir()
    (tmp_path / "samples" / "a.wav").write_bytes(b"RIFF")
    (tmp_path / "samples" / "_gs" / "p1").mkdir(parents=True)
    (tmp_path / "samples" / "_gs" / "p1" / "s1.wav").write_bytes(b"RIFF")
    plan = _plan(inst={"type": "multi", "zones": [{"file": "a.wav"}, {"file": "../../etc/passwd"}, {"file": "nope.wav"}, {"file": "_gs/p1/s1.wav"}]})
    p = NR.prepare(plan, tmp_path)
    zones = p["tracks"][0]["inst"]["zones"]
    assert zones[0]["path"].endswith("a.wav") and zones[1]["path"] == "" and zones[2]["path"] == "" and zones[3]["path"].endswith("s1.wav")
    assert p["format"] == "inkbeat-render-plan" and p["project_dir"] == str(tmp_path)


def test_prepare_resolves_clip_audio(tmp_path):
    from app.engine import native_render as NR

    (tmp_path / "preview").mkdir()
    (tmp_path / "versions").mkdir()
    (tmp_path / "preview" / "t1.wav").write_bytes(b"RIFF")
    (tmp_path / "versions" / "v2_preview.wav").write_bytes(b"RIFF")
    plans = [_plan(mode="audio", audio={"key": k, "clips": [{"start": 0, "dur": 1, "src": 0}]}) for k in ["t1", "v2", "../t1", "missing"]]
    paths = [NR.prepare(pl, tmp_path)["tracks"][0]["audio"]["path"] for pl in plans]
    assert paths[0].endswith(str(Path("preview") / "t1.wav"))
    assert paths[1].endswith("v2_preview.wav")
    assert paths[2].endswith(str(Path("preview") / "t1.wav"))
    assert paths[3] == ""


def test_ui_wiring():
    ui = ROOT / "app" / "ui"
    idx = (ui / "index.html").read_text(encoding="utf-8")
    assert '<script src="/ui/native.js"></script>' in idx
    assert idx.index("/ui/editor.js") < idx.index("/ui/native.js")
    js = (ui / "native.js").read_text(encoding="utf-8")
    assert "//" not in js.replace("://", "") and "/*" not in js
    for f in ["dsp.js", "sfui.js", "native.js"]:
        if shutil.which("node"):
            assert subprocess.run(["node", "--check", str(ui / f)]).returncode == 0


def test_native_sources_have_no_comments():
    for f in list((ROOT / "native" / "src").glob("*.cpp")) + list((ROOT / "native" / "include" / "inkbeat").glob("*.hpp")) + list((ROOT / "native" / "tools").glob("*.cpp")) + list((ROOT / "native" / "tests").glob("*.cpp")):
        text = f.read_text(encoding="utf-8")
        for line in text.splitlines():
            s = line.strip()
            assert not s.startswith("//") and not s.startswith("/*"), f"{f.name}: {line}"


def test_status_endpoint_without_binary(monkeypatch):
    monkeypatch.setenv("INKBEAT_NATIVE_BIN", str(Path(tempfile.gettempdir()) / "definitely-missing-binary"))
    from app.engine import native_render as NR

    monkeypatch.setattr(NR, "APP", Path(tempfile.mkdtemp()))
    from app.server import app

    c = app.test_client()
    j = c.get("/api/native/status", headers=OWN).get_json()
    assert j["available"] is False and "synth" in j["supported"]


def test_core_and_render_with_binary(tmp_path):
    b = _binary()
    if not b:
        pytest.skip("native renderer is not built")
    core = _BIN.get("core")
    if core is not None:
        assert core.returncode == 0, core.stdout + core.stderr
    os.environ["INKBEAT_NATIVE_BIN"] = str(b)
    from app.engine import native_render as NR
    import soundfile as sf

    out = tmp_path / "n.wav"
    rep = NR.render(_plan(), tmp_path, out)
    assert rep["ok"] and rep["notes"] == 3 and rep["non_finite"] == 0 and 0.05 < rep["peak"] < 1
    x, sr = sf.read(str(out), always_2d=True)
    assert sr == 44100 and abs(x.shape[0] / sr - 3.0) < 0.01
    rep2 = NR.render(_plan(), tmp_path, tmp_path / "m.wav")
    y, _ = sf.read(str(tmp_path / "m.wav"), always_2d=True)
    assert np.array_equal(x, y)
    with pytest.raises(InterruptedError):
        NR.render(_plan(), tmp_path, tmp_path / "c.wav", cancel=lambda: True)

    from app.engine import extras as X
    from app.server import app

    pid = X.create_empty("Нативна перевірка", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    assert c.get("/api/native/status", headers=OWN).get_json()["available"] is True
    buf = io.BytesIO()
    sf.write(buf, x, sr, format="WAV", subtype="PCM_24")
    buf.seek(0)
    plan = _plan(fx=[{"type": "vocoder", "on": True, "params": {}}])
    r = c.post(f"/api/project/{pid}/native/check", data={"plan": json.dumps(plan), "file": (buf, "web.wav")}, headers=OWN, content_type="multipart/form-data")
    j = r.get_json()
    assert r.status_code == 200, j
    assert j["pass"] and abs(j["level_diff_db"]) < 0.01 and j["correlation"] > 0.999
    assert "Ефект «vocoder» поки пропущено" in j["warnings"]
    bad = c.post(f"/api/project/{pid}/native/check", data={"plan": "{"}, headers=OWN, content_type="multipart/form-data")
    assert bad.status_code == 400

    (tmp_path / "preview").mkdir()
    tone = (0.4 * np.sin(2 * np.pi * 330 * np.arange(44100) / 44100)).astype(np.float32)
    sf.write(str(tmp_path / "preview" / "voc.wav"), np.stack([tone, tone * 0.5], 1), 44100, subtype="FLOAT")
    clip_plan = _plan(id="voc", inst=None, mode="audio", notes=[], audio={"key": "voc", "clips": [{"start": 1, "dur": 0.5, "src": 0.1, "gain": 0, "fi": 0, "fo": 0}]})
    rep = NR.render(clip_plan, tmp_path, tmp_path / "clip.wav")
    assert rep["ok"] and not rep["warnings"], rep
    z, _ = sf.read(str(tmp_path / "clip.wav"), always_2d=True)
    a, e = int(0.5 * 44100), int(1.0 * 44100)
    assert np.abs(z[: a - 5]).max() < 1e-6 and np.abs(z[e + 50 :]).max() < 1e-3
    ref = tone[int(0.1 * 44100) : int(0.1 * 44100) + (e - a)] * np.sqrt(0.5) * 1.0
    assert np.corrcoef(z[a:e, 0], ref)[0, 1] > 0.999 and abs(np.abs(z[a:e, 1]).max() / np.abs(z[a:e, 0]).max() - 0.5) < 0.02

    (tmp_path / "versions").mkdir(exist_ok=True)
    sf.write(str(tmp_path / "versions" / "voc.wav"), np.stack([tone, tone * 0.5], 1), 44100, subtype="FLOAT")
    exp_plan = _plan()
    exp_plan["tracks"] = [dict(exp_plan["tracks"][0], sends={"b1": -6}), dict(clip_plan["tracks"][0], mute=True)]
    exp_plan["buses"] = [{"id": "b1", "vol": 0, "pan": 0, "mute": False, "fx": []}]
    exp_plan["tail"] = 4
    res = NR.export_stems(exp_plan, tmp_path, {"lead": "01 Лід (instrument)", "voc": "02 voc"}, {"b1": "Ревер"})
    assert res["ok"], res
    files = sorted(res["files"])
    assert len(files) == 4 and any("Full_mix" in f or "Full mix" in f for f in files), files
    mix, msr = sf.read(str(tmp_path / "render" / [f for f in files if "ull" in f][0]), always_2d=True)
    assert msr == 44100 and abs(mix.shape[0] / msr - (4 * 0.5 + 4)) < 0.01
    bad = NR.export_stems(dict(exp_plan, tracks=[dict(exp_plan["tracks"][0], fx=[{"type": "vocoder", "on": True, "params": {}}])]), tmp_path, {"lead": "01"}, {})
    assert bad["ok"] is False and bad["fallback"] and bad["warnings"]


def test_audio_scoring_picks_candidate(tmp_path, monkeypatch):
    b = _binary()
    if not b:
        pytest.skip("native renderer is not built")
    monkeypatch.setenv("INKBEAT_NATIVE_BIN", str(b))
    from app.engine import arranger as AR
    from app.engine.arranger import audio_score as AS

    spec = AR.generate({"preset": "Трап", "seconds": 30, "seed": 4})
    main = next(t for t in AS.plan_from_spec(spec, tmp_path)[0]["tracks"] if t["id"] == "arr_drums")
    assert main["inst"]["type"] == "multi" and {36, 38, 42} <= {z["lo"] for z in main["inst"]["zones"]}
    synth = AR.generate({"preset": "Трап", "seconds": 30, "seed": 4, "instruments": {"drums": {"engine": "kit", "kit": "trap"}}})
    plan, _ = AS.plan_from_spec(synth, tmp_path)
    drums = next(t for t in plan["tracks"] if t["inst"]["type"] == "drums")
    assert drums["inst"]["kit"] in ("808", "acoustic") or drums.get("voices")
    assert all(t["inst"].get("params") for t in plan["tracks"] if t["inst"]["type"] == "synth")
    r = AS.score_spec(spec)
    assert r is not None and r["warnings"] == 0
    for k in ("score", "clarity", "low_end", "tilt", "contrast", "headroom"):
        assert 0.0 <= r[k] <= 1.0
    best = AR.generate_best({"preset": "Трап", "seconds": 30, "seed": 4, "quality": "studio"}, [], 4)
    heard = best["selection"]["audio"]
    assert len(heard) == 2
    assert best["seed"] == max(heard, key=lambda x: x["final"])["seed"]
    pk = next(h["peak"] for h in heard if h["seed"] == best["seed"])
    assert (best.get("master_vol", 0) < 0) == (pk > 0.98)
    again = AR.generate_best({"preset": "Трап", "seconds": 30, "seed": 4, "quality": "studio"}, [], 4)
    assert again["seed"] == best["seed"]
    quiet = AR.generate_best({"preset": "Трап", "seconds": 30, "seed": 4, "quality": "studio"}, [], 4, audio=False)
    assert "audio" not in quiet["selection"]


def test_ui_presets_match_interface():
    pytest.importorskip("playwright.sync_api")
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "export_presets.py"), "--check"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if "Executable doesn't exist" in r.stderr or "BrowserType.launch" in r.stderr:
        pytest.skip("browser for the check is not installed")
    assert r.returncode == 0, r.stdout + r.stderr


def test_auto_balance_levels_and_headroom(tmp_path, monkeypatch):
    b = _binary()
    if not b:
        pytest.skip("native renderer is not built")
    monkeypatch.setenv("INKBEAT_NATIVE_BIN", str(b))
    from app.engine import arranger as AR
    from app.engine import native_render as NR
    from app.engine.arranger import audio_score as AS

    spec = AR.generate({"preset": "Трап", "seconds": 30, "seed": 4})
    import soundfile as sf

    res = AS.balance(spec, tmp_path)
    assert res and spec["master_vol"] == 0.0 and spec["balance"] is res
    plan, _ = AS.plan_from_spec(spec, tmp_path)
    plan["master"] = {"vol": 0, "fx": []}
    NR.render(plan, tmp_path, tmp_path / "m.wav", sr=22050, stems_dir=tmp_path / "st", timeout=300)
    mix, sr = sf.read(str(tmp_path / "m.wav"), dtype="float32", always_2d=True)
    assert 20 * np.log10(np.abs(mix).max()) <= -1.0
    rep = {t["id"]: t["role"] for t in spec["tracks"]}
    for t in spec["tracks"]:
        assert -40.0 <= t["mix"]["vol"] <= 10.0
    assert set(res["tracks"]) <= set(rep)


def test_native_check_accepts_large_plan_field():
    from app.server import app

    c = app.test_client()
    c.get("/", headers={"Host": "127.0.0.1:47800"})
    big = "x" * (3 * 1024 * 1024)
    import io

    r = c.post("/api/project/nope/native/check", data={"plan": big, "file": (io.BytesIO(b"RIFF"), "w.wav")},
               headers={"Host": "127.0.0.1:47800", "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}, content_type="multipart/form-data")
    assert r.status_code != 413


def test_native_freeze_endpoint(tmp_path, monkeypatch):
    b = _binary()
    if not b:
        pytest.skip("native binary unavailable")
    monkeypatch.setenv("INKBEAT_NATIVE_BIN", str(b))
    from app.engine import extras as X
    from app.server import app
    import soundfile as sf

    pid = X.create_empty("Заморожування", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    plan = _plan(fx=[{"type": "reverb", "on": True, "params": {"decay": 1.2, "mix": 0.3}}], vol=-6, pan=0.5)
    plan["tracks"].append({"id": "pad", "name": "Пад", "inst": _synth(), "vol": 0, "pan": 0, "mute": True, "notes": [[0, 4, 48, 90]]})
    r = c.post(f"/api/project/{pid}/native/freeze", json={"plan": plan, "sr": 44100}, headers=OWN).get_json()
    assert r["ok"] and set(r["tracks"]) == {"lead", "pad"}
    w = c.get(f"/api/project/{pid}/native/freeze/{r['tracks']['lead']}", headers=OWN)
    assert w.status_code == 200
    x, sr = sf.read(io.BytesIO(w.data), always_2d=True)
    assert sr == 44100 and x.shape[1] == 2 and np.abs(x).max() > 0.01
    assert c.get(f"/api/project/{pid}/native/freeze/..%2Fmix.json", headers=OWN).status_code == 404


def test_native_freeze_matches_unfaded_stem(tmp_path):
    b = _binary()
    if not b:
        pytest.skip("native binary unavailable")
    import soundfile as sf

    plan = _plan(vol=-12, pan=-0.7)
    pf = tmp_path / "plan.json"
    pf.write_text(json.dumps(plan), encoding="utf-8")
    plan0 = _plan(vol=0, pan=0)
    pf0 = tmp_path / "plan0.json"
    pf0.write_text(json.dumps(plan0), encoding="utf-8")
    subprocess.run([str(b), "--plan", str(pf), "--out", str(tmp_path / "a.wav"), "--stems", str(tmp_path / "fz"), "--freeze", "--report", str(tmp_path / "r.json")], check=True)
    subprocess.run([str(b), "--plan", str(pf0), "--out", str(tmp_path / "b.wav"), "--stems", str(tmp_path / "st"), "--report", str(tmp_path / "r0.json")], check=True)
    fz = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["stems"]
    st = [s for s in json.loads((tmp_path / "r0.json").read_text(encoding="utf-8"))["stems"] if s["kind"] == "track"]
    x, _ = sf.read(fz[0]["file"], always_2d=True)
    y, _ = sf.read(st[0]["file"], always_2d=True)
    assert len(fz) == 1 and np.array_equal(x, y)


def test_native_freeze_ui_wiring():
    js = (ROOT / "app" / "ui" / "native.js").read_text(encoding="utf-8")
    for k in ("async function nativeFreeze", "const _natFreezeWeb = freezeTrack", "/native/freeze", "nativeFreezeAll", "nativeUnfreezeAll", "plan.tail = 2"):
        assert k in js
    cpp = (ROOT / "native" / "src" / "fx.cpp").read_text(encoding="utf-8")
    assert "class PartConv" in cpp and "class DriveShaper" in cpp and "std::unique_ptr<FxProcessor> makeFx" in cpp
    assert "fx_stream" in (ROOT / "native" / "tests" / "core_tests.cpp").read_text(encoding="utf-8")


def _play_binary():
    b = _binary()
    if not b:
        return None
    for n in ("inkbeat-play", "inkbeat-play.exe"):
        for c in (b.parent / n, b.parent / "Release" / n):
            if c.is_file():
                return c
    return None


def test_native_player_capture_matches_stream_render(tmp_path):
    b, p = _binary(), _play_binary()
    if not p:
        pytest.skip("native player unavailable")
    import soundfile as sf

    plan = _plan(fx=[{"type": "delay", "on": True, "params": {"time": 0.25, "feedback": 0.4, "mix": 0.3}}], vol=-3, pan=0.3)
    plan["tracks"].append({"id": "pad", "name": "Пад", "inst": _synth(), "vol": -6, "pan": -0.5, "notes": [[0, 4, 48, 90]]})
    pf = tmp_path / "plan.json"
    pf.write_text(json.dumps(plan), encoding="utf-8")
    subprocess.run([str(b), "--plan", str(pf), "--out", str(tmp_path / "off.wav"), "--sr", "44100", "--from", "1", "--stream"], check=True, capture_output=True)
    cmds = json.dumps({"cmd": "load", "plan": str(pf)}) + "\n" + json.dumps({"cmd": "play", "from": 1}) + "\n"
    proc = subprocess.Popen([str(p), "--capture", str(tmp_path / "cap.wav"), "--sr", "44100"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    proc.stdin.write(cmds)
    proc.stdin.flush()
    events = []
    for line in proc.stdout:
        ev = json.loads(line)
        events.append(ev)
        if ev["ev"] == "captured":
            break
    proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
    proc.stdin.close()
    proc.wait(timeout=20)
    assert any(e["ev"] == "playing" and e["from"] == 1 for e in events)
    cap = next(e for e in events if e["ev"] == "captured")
    assert cap["underruns"] == 0
    x, _ = sf.read(str(tmp_path / "off.wav"), dtype="float32", always_2d=True)
    y, _ = sf.read(str(tmp_path / "cap.wav"), dtype="float32", always_2d=True)
    assert x.shape == y.shape and np.abs(x).max() > 0.01
    assert np.array_equal(x, y)


def test_native_play_endpoints(monkeypatch):
    p = _play_binary()
    if not p:
        pytest.skip("native player unavailable")
    monkeypatch.setenv("INKBEAT_NATIVE_PLAY_BIN", str(p))
    monkeypatch.setenv("INKBEAT_NATIVE_PLAY_BACKEND", "null")
    import time

    from app.engine import extras as X, native_play as NP
    from app.server import app

    pid = X.create_empty("Відтворення", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    assert c.get("/api/native/play/status", headers=OWN).get_json()["available"]
    plan = _plan()
    plan["end"] = 64
    plan["tracks"][0]["notes"] = [[i, 1, 60 + i % 12, 100] for i in range(64)]
    try:
        r = c.post(f"/api/project/{pid}/native/play", json={"plan": plan, "from": 2, "sr": 48000}, headers=OWN).get_json()
        assert r["ok"], r
        assert r["sr"] == 48000 and r["from"] == 2
        assert c.post("/api/native/play/mix", json={"tracks": [{"id": "lead", "vol": -12, "mute": True}], "master": -3}, headers=OWN).get_json()["ok"]
        time.sleep(0.6)
        st = c.get("/api/native/play/status", headers=OWN).get_json()
        assert st["playing"] and st["beat"] > 2 and st["underruns"] == 0
        st = c.post("/api/native/play/stop", headers=OWN, json={}).get_json()
        assert not st["playing"]
        bad = _plan()
        bad["tracks"][0]["inst"] = {"type": "vst"}
        r = c.post(f"/api/project/{pid}/native/play", json={"plan": bad, "sr": 48000}, headers=OWN).get_json()
        assert not r["ok"] and r["fallback"] and r["warnings"]
    finally:
        NP.PLAYER.close()


def test_native_play_ui_wiring():
    js = (ROOT / "app" / "ui" / "native.js").read_text(encoding="utf-8")
    for s in ("const _natPlayWeb = play;", "const _natStopWeb = stopPlay;", "const _natCurBeat = curBeat;", "const _natSaveMix = saveMix;", "/api/native/play/mix", "/native/play`"):
        assert s in js
    st = (ROOT / "app" / "ui" / "settings.js").read_text(encoding="utf-8")
    assert "sa-native" in st and "UIP.nativePlay" in st


def test_native_quick_endpoint(tmp_path, monkeypatch):
    b = _binary()
    if not b:
        pytest.skip("native binary unavailable")
    monkeypatch.setenv("INKBEAT_NATIVE_BIN", str(b))
    from app.engine import extras as X
    from app.server import app
    import soundfile as sf

    pid = X.create_empty("Швидка перевірка", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.post(f"/api/project/{pid}/native/quick", json={"plan": _plan(), "sr": 22050}, headers=OWN)
    assert r.status_code == 200
    x, sr = sf.read(io.BytesIO(r.data), always_2d=True)
    assert sr == 22050 and x.shape[1] == 2 and np.abs(x).max() > 0.01
    bad = _plan()
    bad["tracks"][0]["inst"] = {"type": "nope"}
    assert c.post(f"/api/project/{pid}/native/quick", json={"plan": bad, "sr": 22050}, headers=OWN).status_code == 409
    assert c.post(f"/api/project/{pid}/native/quick", json={"plan": {}}, headers=OWN).status_code == 400


def test_native_quick_ui_falls_back():
    js = (ROOT / "app" / "ui" / "native.js").read_text(encoding="utf-8")
    for k in ("const _natMixQuickWeb = renderMixQuick", "const _natTrackQuickWeb = renderTrackQuick", "return _natMixQuickWeb(", "return _natTrackQuickWeb(", "/native/quick"):
        assert k in js


def test_native_player_reports_levels(monkeypatch):
    p = _play_binary()
    if not p:
        pytest.skip("native player unavailable")
    monkeypatch.setenv("INKBEAT_NATIVE_PLAY_BIN", str(p))
    monkeypatch.setenv("INKBEAT_NATIVE_PLAY_BACKEND", "null")
    import time

    from app.engine import extras as X, native_play as NP
    from app.server import app

    pid = X.create_empty("Рівні", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    plan = _plan()
    plan["end"] = 64
    plan["tracks"][0]["notes"] = [[i * 0.5, 0.5, 60 + i % 12, 110] for i in range(128)]
    try:
        r = c.post(f"/api/project/{pid}/native/play", json={"plan": plan, "from": 0, "sr": 48000}, headers=OWN).get_json()
        assert r["ok"], r
        time.sleep(0.8)
        lv = c.get("/api/native/play/status", headers=OWN).get_json().get("levels")
        assert lv and lv["tracks"]["lead"] > 0.01 and lv["master"] > 0.01
        c.post("/api/native/play/mix", json={"tracks": [{"id": "lead", "vol": 0, "pan": 0, "mute": True, "solo": False}]}, headers=OWN)
        time.sleep(1.2)
        lv = c.get("/api/native/play/status", headers=OWN).get_json().get("levels")
        assert lv["tracks"]["lead"] == 0 and lv["master"] < 0.01
    finally:
        NP.PLAYER.close()


def test_player_starts_after_many_restarts_and_stops_on_failure(tmp_path, monkeypatch):
    from app.engine import native_play as NP

    p = NP.Player()

    class Proc:
        def poll(self):
            return None

    p.proc = Proc()
    monkeypatch.setattr(p, "_ensure", lambda sr, capture=None: None)
    monkeypatch.setattr(NP.NR, "prepare", lambda plan, d: plan)
    monkeypatch.setattr(NP, "START_TIMEOUT", 0.2)

    def send(cmd):
        if cmd["cmd"] == "play":
            with p.cv:
                for ev in ("stopped", "loaded", "playing"):
                    p._push({"ev": ev, "n": cmd["from"]})
                p.cv.notify_all()

    monkeypatch.setattr(p, "_send", send)
    for i in range(60):
        assert p.play({}, tmp_path, i, 44100, tmp_path)["n"] == i
    closed = []
    monkeypatch.setattr(p, "_send", lambda cmd: None)
    monkeypatch.setattr(p, "close", lambda: closed.append(1))
    with pytest.raises(RuntimeError):
        p.play({}, tmp_path, 0, 44100, tmp_path)
    assert closed == [1]


def test_player_exits_when_the_app_is_gone(tmp_path):
    import time

    b = _binary()
    p = b.parent / ("inkbeat-play.exe" if os.name == "nt" else "inkbeat-play") if b else None
    if p is None or not p.exists():
        pytest.skip("програвач не зібрано")
    proc = subprocess.Popen([str(p), "--backend", "null", "--sr", "44100"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    time.sleep(0.3)
    assert proc.poll() is None
    proc.stdin.close()
    assert proc.wait(timeout=6) == 0


def test_player_reports_reserve_and_keeps_samples_between_plays(tmp_path):
    import soundfile as sf

    b = _binary()
    p = b.parent / ("inkbeat-play.exe" if os.name == "nt" else "inkbeat-play") if b else None
    if p is None or not p.exists():
        pytest.skip("програвач не зібрано")
    (tmp_path / "samples").mkdir()
    t = np.arange(22050) / 44100
    for k in range(6):
        sf.write(tmp_path / "samples" / f"s{k}.wav", (0.4 * np.sin(2 * np.pi * (220 + 40 * k) * t) * np.exp(-5 * t)).astype(np.float32), 44100)
    zones = [{"file": f"s{k}.wav", "path": str(tmp_path / "samples" / f"s{k}.wav"), "lo": 60 + k, "hi": 60 + k, "root": 60 + k, "vlo": 0, "vhi": 127} for k in range(6)]
    plan = {"format": "inkbeat-render-plan", "version": 1, "period": 0.5, "bpm": 120, "bpb": 4, "buffer_rate": 48000, "tonic": 0, "mode": "major", "from": 0, "end": 64,
            "master": {"vol": 0, "fx": []}, "buses": [], "tracks": [{"id": "a", "name": "a", "inst": {"type": "multi", "zones": zones, "params": {}}, "vol": 0, "pan": 0, "mute": False, "solo": False, "out": "",
            "sends": {}, "auto": {}, "mode": "midi", "fx": [], "has_mods": False, "notes": [[i * 8, 1, 60 + i, 100] for i in range(6)], "audio": None}]}
    f = tmp_path / "plan.json"
    f.write_text(json.dumps(plan), encoding="utf-8")
    proc = subprocess.Popen([str(p), "--backend", "null", "--sr", "48000"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
    try:
        got = []
        for _ in range(2):
            proc.stdin.write(json.dumps({"cmd": "load", "plan": str(f), "library": str(tmp_path)}) + "\n" + json.dumps({"cmd": "play", "from": 0}) + "\n")
            proc.stdin.flush()
            for line in proc.stdout:
                ev = json.loads(line)
                assert ev["ev"] != "error", ev
                if ev["ev"] == "pos" and ev["samples"] == 6 and ev["ahead_ms"] > 5000:
                    got.append(ev)
                    break
        assert len(got) == 2 and all(e["underruns"] == 0 for e in got)
    finally:
        proc.kill()


def test_playback_and_export_use_full_quality():
    ui = ROOT / "app" / "ui"
    nat = (ui / "native.js").read_text(encoding="utf-8")
    assert nat.count("plan.buffer_rate = SR;") == 2 and "function natRate()" in nat
    assert ">= 6 ? 44100 : 32e3" in (ui / "editor.js").read_text(encoding="utf-8")


def test_cyrillic_project_folder_plays_and_renders(tmp_path):
    import soundfile as sf

    b = _binary()
    if b is None:
        pytest.skip("нативний рендер не зібрано")
    d = tmp_path / "20261226-трап ґанок"
    (d / "samples").mkdir(parents=True)
    t = np.arange(44100) / 44100
    with open(d / "samples" / "звук.wav", "wb") as fh:
        sf.write(fh, (0.4 * np.sin(2 * np.pi * 262 * t)).astype(np.float32), 44100, format="WAV")
    zone = {"file": "звук.wav", "lo": 0, "hi": 127, "root": 60, "vlo": 0, "vhi": 127, "s": 1}
    for path in ("", str(d / "samples" / "звук.wav")):
        plan = {"format": "inkbeat-render-plan", "version": 1, "project_dir": str(d), "period": 0.5, "bpm": 120, "bpb": 4, "buffer_rate": 44100, "tonic": 0, "mode": "major", "from": 0, "end": 4,
                "master": {"vol": 0, "fx": []}, "buses": [], "tracks": [{"id": "a", "name": "a", "inst": {"type": "multi", "zones": [dict(zone, path=path)], "params": {}}, "vol": 0, "pan": 0, "mute": False, "solo": False,
                "out": "", "sends": {}, "auto": {}, "mode": "midi", "fx": [], "has_mods": False, "notes": [[0, 1, 60, 100]], "audio": None}]}
        f = d / "план.json"
        f.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([str(b), "--plan", str(f), "--out", str(d / "вихід.wav"), "--report", str(d / "звіт.json"), "--stems", str(d / "стеми")], capture_output=True)
        assert r.returncode == 0, r.stdout.decode("utf-8", "replace")
        rep = json.loads((d / "звіт.json").read_text(encoding="utf-8"))
        assert not rep.get("warnings"), rep["warnings"]
        assert all(Path(s["file"]).exists() for s in rep["stems"]) and rep["stems"]
        with open(d / "вихід.wav", "rb") as fh:
            y, _ = sf.read(fh)
        assert np.abs(y).max() > 0.05


def test_mixer_faders_fill_the_strip():
    css = (ROOT / "app" / "ui" / "style.css").read_text(encoding="utf-8")
    assert ".mx-vol { width: 6px !important; height: auto !important;" in css
