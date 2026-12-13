import glob
import importlib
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
sys.path.insert(0, str(ROOT / "tests"))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_core_")
os.environ["USERPROFILE"] = os.environ["HOME"]

import numpy as np
import pytest

UI = ROOT / "app" / "ui"
HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


@pytest.fixture(scope="module")
def app():
    from app.server import app as a

    return a


def test_python_modules_import():
    bad = []
    for f in sorted((ROOT / "app" / "engine").rglob("*.py")):
        mod = "app." + ".".join(f.relative_to(ROOT / "app").with_suffix("").parts)
        if mod.endswith("__init__") or "vstbridge" in mod:
            continue
        try:
            importlib.import_module(mod)
        except ImportError as e:
            if "torch" in str(e) or "demucs" in str(e) or "pedalboard" in str(e):
                continue
            bad.append(f"{mod}: {e}")
        except Exception as e:
            bad.append(f"{mod}: {e}")
    assert not bad, bad


def test_index_scripts_exist():
    html = (UI / "index.html").read_text(encoding="utf-8")
    refs = re.findall(r'src="/ui/([^"?]+)', html)
    assert refs
    missing = [r for r in refs if not (UI / r).exists()]
    assert not missing, missing


@pytest.mark.skipif(shutil.which("node") is None, reason="node не встановлено")
def test_js_syntax():
    bad = []
    for f in sorted(UI.glob("*.js")):
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            bad.append(f"{f.name}: {r.stderr.strip()[:200]}")
    assert not bad, bad


def test_no_code_comments_in_new_modules():
    import io
    import tokenize

    for f in list((ROOT / "app" / "engine" / "forensic").glob("*.py")) + [ROOT / "app" / "forensic_api.py"]:
        toks = tokenize.generate_tokens(io.StringIO(f.read_text(encoding="utf-8")).readline)
        assert not [t for t in toks if t.type == tokenize.COMMENT], f.name


def test_translation_dictionary():
    src = (UI / "i18n_en.js").read_text(encoding="utf-8")
    d = json.loads(src[src.index("{"): src.rindex("}") + 1])
    assert len(d) > 5000
    cy = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")
    assert all(isinstance(v, str) for v in d.values())
    assert sum(1 for k in d if cy.search(k)) > len(d) * 0.9
    from app.engine import i18n as I

    assert I.tr_line("Аналіз завершено: знайдено 5 знахідок") == "Analysis finished: found 5 findings"
    import time

    keys = [k for i, k in enumerate(d) if i % 37 == 0][:300]
    t = time.time()
    for k in keys:
        I.tr_line(k + " 12 с · " + k[:10] + " нове слово")
    assert time.time() - t < 1.0


@pytest.mark.skipif(shutil.which("node") is None, reason="node не встановлено")
def test_ui_translation_speed():
    js = """
const fs=require('fs');
eval(fs.readFileSync(process.argv[1],'utf8').replace(/^const I18N_EN/m,'global.I18N_EN'));
global.LANG='en'; global.localStorage={getItem:()=>'en'};
const src=fs.readFileSync(process.argv[2],'utf8');
eval(src.slice(src.indexOf('const IS_L'), src.indexOf('function trCore')).replace('const IS_L','global.IS_L').replace('function trIndex','global.trIndex=function').replace('function trFrag','global.trFrag=function'));
global.I18N={rx:null}; global.CYR=/[А-Яа-яІіЇїЄєҐґ]/;
const ks=Object.keys(I18N_EN).filter((_,i)=>i%37==0).slice(0,300);
const t=Date.now(); for(const k of ks) trFrag(k+' 12 с · '+k.slice(0,10)+' нове слово');
console.log(Date.now()-t, trFrag('Аналіз завершено: знайдено 5 знахідок'));
"""
    r = subprocess.run(["node", "-e", js, str(UI / "i18n_en.js"), str(UI / "i18n.js")], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    assert r.returncode == 0, r.stderr
    ms, text = r.stdout.strip().split(" ", 1)
    assert int(ms) < 1000 and text == "Analysis finished: found 5 findings"


def test_security_guard(app):
    c = app.test_client()
    evil = {**HOST, "Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site", "Content-Type": "text/plain"}
    assert c.post("/api/forensic/sessions", data="{}", headers=evil).status_code == 403
    assert c.post("/api/forensic/sessions", data="{}", headers={**HOST, "Origin": "https://evil.example"}).status_code == 403
    assert c.post("/api/forensic/sessions", data="{}", headers={**HOST, "Origin": "null"}).status_code == 403
    assert c.get("/api/system", headers={"Host": "evil.example:47800"}).status_code == 403
    assert c.get("/api/forensic/sessions", headers={**HOST, "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert c.post("/api/forensic/sessions", json={}, headers={**HOST, "Origin": "http://127.0.0.1:9999", "Sec-Fetch-Site": "same-site"}).status_code == 403
    c2 = app.test_client()
    assert c2.post("/api/forensic/sessions", json={}, headers=OWN).status_code == 403
    assert c2.get("/", headers=HOST).status_code == 200
    assert c2.post("/api/forensic/sessions", json={}, headers=OWN).status_code == 200
    assert c2.get("/api/system", headers={"Host": "localhost:47800", "Sec-Fetch-Site": "same-origin"}).status_code == 200
    assert app.test_client().post("/api/ping", data=b"", headers=HOST).status_code == 200


def test_api_smoke(app):
    c = app.test_client()
    c.get("/", headers=HOST)
    for url in ("/api/system", "/api/projects", "/api/settings", "/api/forensic/sessions", "/api/forensic/algos"):
        r = c.get(url, headers={**HOST, "Sec-Fetch-Site": "same-origin"})
        assert r.status_code == 200, url
        assert r.is_json, url


def test_processing_basics():
    import make_test_song as M
    from app.engine import processing as PR

    sr = 44100
    rng = np.random.default_rng(3)
    notes = [69, 67, 64, 67, 69, 72, 71, 69]
    y = np.zeros(int(sr * (len(notes) * 0.5 + 1)))
    for i, m in enumerate(notes):
        off = rng.choice([-1, 1]) * rng.uniform(0.25, 0.45)
        n = int(0.46 * sr)
        t = np.arange(n) / sr
        ph = 2 * np.pi * np.cumsum(M.hz(m + off) * (1 + 0.004 * np.sin(2 * np.pi * 5.5 * t))) / sr
        y[int(i * 0.5 * sr): int(i * 0.5 * sr) + n] += sum((0.5 ** k) * np.sin((k + 1) * ph) for k in range(8)) * M.env(n, 0.03, 2, 0.8, 0.05) * 0.3
    Y = np.stack([y, y]).astype(np.float32)

    def err(x):
        _, f0 = PR.track_pitch(x.mean(0), sr)
        m = PR.hz_to_midi(f0[f0 > 0])
        return float(np.median(np.abs(m - np.round(m))) * 100)

    out, _ = PR.autotune(Y, sr, 9, "minor", 1.0, 0, 0.3)
    assert err(out) < err(Y) / 2
    sh, _ = PR.pitch_shift(Y, sr, 3, "voice")
    med = lambda x: float(np.median(PR.hz_to_midi(PR.track_pitch(x.mean(0), sr)[1][PR.track_pitch(x.mean(0), sr)[1] > 0])))
    assert abs(med(sh) - med(Y) - 3) < 0.3
    noisy = (Y + 0.02 * rng.standard_normal(Y.shape)).astype(np.float32)
    ds, st = PR.denoise_smart(noisy, sr, 18, 1.5, hiss=0.6)
    assert ds.shape == noisy.shape and np.isfinite(ds).all()
    assert st["noise_reduced_db"] > 10


@pytest.mark.slow
def test_stems_pipeline_and_export():
    import make_test_song as M
    import mido
    from app.engine import project as P

    d = tempfile.mkdtemp(prefix="inkbeat_song_")
    try:
        _stems_pipeline(d, M, mido, P)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _stems_pipeline(d, M, mido, P):
    M.main(d)
    truth = json.load(open(Path(d) / "truth.json", encoding="utf-8"))
    j = P.Job(id="core", inputs=sorted(glob.glob(str(Path(d) / "stems" / "*.wav"))), mode="stems")
    pid = P.analyze(j)
    assert j.status == "done" and pid, j.error
    r = P.export(pid)
    out = Path(r["path"])
    info = json.loads((out / "song_info.json").read_text(encoding="utf-8"))
    assert abs(info["bpm"] - truth["bpm"]) < 1.5
    assert "A" in info["key"] and ("minor" in info["key"] or "мінор" in info["key"])
    mids = list(out.rglob("*.mid"))
    assert mids
    mf = mido.MidiFile(str(mids[0]))
    assert sum(1 for t in mf.tracks for m in t if m.type == "note_on" and m.velocity > 0) > 50
