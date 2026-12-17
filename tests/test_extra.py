import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_extra_")
os.environ["USERPROFILE"] = os.environ["HOME"]
os.environ["TORCH_HOME"] = tempfile.mkdtemp(prefix="inkbeat_models_")

import numpy as np
import pytest

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def _spec(mel: bool):
    from app.engine import bandnet as B

    sizes = B._mel_sizes(8) if mel else [512, 513]
    return {"dim": 16, "depth": 2, "linear": False, "t_depth": 1, "f_depth": 1, "heads": 2, "dim_head": 8, "ff": 32,
            "out_norm": mel, "final_norm": not mel, "sizes": [s * 4 for s in sizes], "stems": 1, "mask_depth": 3 if mel else 2,
            "mask_hidden": 24, "mel": mel, "bands": len(sizes), "channels": 2}


@pytest.mark.parametrize("mel", [False, True])
def test_bandnet_roundtrip(mel, tmp_path):
    torch = pytest.importorskip("torch")
    from app.engine import bandnet as B

    torch.manual_seed(0)
    net = B._build_classes()(_spec(mel))
    sd = {("model." if mel else "") + k: v for k, v in net.state_dict().items()}
    p = tmp_path / "m.ckpt"
    torch.save({"state_dict": sd} if mel else sd, p)
    spec = B.infer_spec({k.replace("model.", "", 1): v for k, v in sd.items()})
    assert spec["mel"] == mel and spec["depth"] == 2 and spec["heads"] == 2 and spec["dim_head"] == 8
    assert spec["mask_depth"] == (3 if mel else 2) and spec["out_norm"] == mel and spec["final_norm"] == (not mel)
    loaded = B.load(p)
    y = (np.random.default_rng(1).standard_normal((2, 30000)) * 0.1).astype(np.float32)
    with torch.inference_mode():
        a = loaded(torch.from_numpy(y[None]))
    assert a.shape == (1, 1, 2, 30000) and torch.isfinite(a).all()
    out = B.run(loaded, y, 44100, chunk_s=0.3, overlap=1.25)
    assert out.shape == (1, 2, 30000) and np.isfinite(out).all()
    mono = B.run(loaded, y[:1], 22050, chunk_s=0.3, overlap=2)
    assert mono.shape == (1, 1, 30000)


def test_bandnet_rejects_foreign_file(tmp_path):
    torch = pytest.importorskip("torch")
    from app.engine import bandnet as B

    net = B._build_classes()(_spec(False))
    sd = net.state_dict()
    sd["extra.weight"] = torch.zeros(1)
    p = tmp_path / "bad.ckpt"
    torch.save(sd, p)
    B._CACHE.clear()
    with pytest.raises(ValueError):
        B.load(p)


def test_extra_catalog_status():
    from app.engine import extra_models as X

    st = X.status()
    assert st["order"][0] == "vocal" and set(st["order"]) == set(X.CATALOG)
    for k, m in st["models"].items():
        assert m["title"] and m["about"]
        assert not m["ready"] or not X.CATALOG[k]["file"]
    assert X.path("vocal") is None
    with pytest.raises(ValueError):
        X.apply("vocal", np.zeros((2, 100), np.float32), 44100)
    with pytest.raises(ValueError):
        X.start("nope")


def test_extra_download_resumes(tmp_path, monkeypatch):
    import io

    from app.engine import extra_models as X

    data = os.urandom(3_500_000)
    calls = []

    class Resp(io.BytesIO):
        def __init__(self, body, status, total):
            super().__init__(body)
            self.status = status
            self.headers = {"Content-Length": str(total)}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, context=None, timeout=None):
        rng = req.headers.get("Range")
        calls.append(rng)
        if rng:
            start = int(rng.split("=")[1].rstrip("-"))
            return Resp(data[start:], 206, len(data) - start)
        return Resp(data[:1_000_000], 200, len(data))

    monkeypatch.setitem(X.CATALOG, "t", {"title": "t", "about": "t", "url": "https://example.invalid/t", "file": "t.ckpt", "size": len(data)})
    monkeypatch.setattr(X.urllib.request, "urlopen", fake_open)
    with pytest.raises(RuntimeError):
        X.download("t")
    assert (X.folder() / "t.part").stat().st_size == 1_000_000
    X.download("t")
    assert calls[-1] == "bytes=1000000-"
    assert X.path("t") is not None and X.path("t").read_bytes() == data
    X.remove("t")
    assert X.path("t") is None


def test_beat_grid_fit():
    from app.engine import beatnet as BN

    rng = np.random.default_rng(1)
    beats = 0.37 + np.arange(60) * 0.5 + rng.normal(0, 0.008, 60)
    beats = np.delete(beats, [10, 11, 30])
    downs = beats[(np.round((beats - 0.37) / 0.5) % 4) == 1]
    g = BN.grid_from(beats, downs, 31.0, 4)
    assert abs(g["bpm"] - 120) < 0.1 and abs(g["beat0"] - 0.37) < 0.02
    assert g["drift"] < 0.08 and g["confidence"] > 0.5
    assert abs(g["beats"][g["downbeat"]] - 0.87) < 0.02
    acc = np.cumsum(np.linspace(0.5, 0.42, 80))
    assert BN.grid_from(acc, acc[::4], acc[-1] + 1)["drift"] > 0.08
    assert BN.grid_from(np.arange(5) * 0.5, [], 3.0) is None
    slow = np.arange(40) * 1.2
    assert 60 <= BN.grid_from(slow, slow[::4], 50)["bpm"] <= 200


def test_studio_mode_pipeline(monkeypatch):
    from app.engine import extra_models as X
    from app.engine import separation as S

    class Fake:
        samplerate = 44100

    def run_model(model, audio, dev, shifts, overlap, progress=None, log=None):
        a = np.atleast_2d(audio)
        if progress:
            progress(1.0)
        if getattr(model, "kind", "") == "6":
            return {k: a * f for k, f in (("guitar", 0.3), ("piano", 0.3), ("other", 0.4), ("drums", 0), ("bass", 0), ("vocals", 0))}
        return {"vocals": a * 0.1, "drums": a * 0.3, "bass": a * 0.2, "other": a * 0.4}

    def load(name):
        f = Fake()
        f.kind = "6" if name.endswith("6s") else "ft"
        return f

    monkeypatch.setattr(S, "_load_model", load)
    monkeypatch.setattr(S, "_run_model", run_model)
    monkeypatch.setattr(S, "device_name", lambda: "cpu")
    from app.engine import modules as MOD

    monkeypatch.setattr(MOD, "ensure_engine", lambda progress=None, log=None: None)
    mix = (np.random.default_rng(0).standard_normal((2, 44100)) * 0.1).astype(np.float32)
    logs = []
    res, sr = S.separate(mix, 44100, "studio", log=logs.append)
    assert any("Максимум" in m for m in logs)
    assert set(res) >= {"vocals", "drums", "bass", "guitar", "piano", "other"}
    monkeypatch.setattr(X, "path", lambda k: Path("x"))
    monkeypatch.setattr(X, "apply", lambda key, y, sr, progress=None, overlap=None: np.atleast_2d(y) * 0.5)
    prog = []
    res, sr = S.separate(mix, 44100, "studio", progress=prog.append, log=logs.append)
    assert np.allclose(res["vocals"], mix * 0.5, atol=1e-6)
    total = sum(res[k] for k in ("vocals", "drums", "bass", "guitar", "piano", "other"))
    assert np.allclose(total, mix, atol=1e-4)
    assert prog == sorted(prog) and prog[-1] == 1.0
    assert any("Крок 3 з 3" in m for m in logs)


def test_neural_methods_use_modules(monkeypatch):
    from app.engine import extra_models as X
    from app.engine import processing as PR
    from app.engine.forensic import restore as R

    seen = []
    monkeypatch.setattr(X, "apply", lambda key, y, sr, progress=None, overlap=None: (seen.append(key), np.atleast_2d(y) * 0.5)[1])
    y = (np.random.default_rng(2).standard_normal((2, 8000)) * 0.1).astype(np.float32)
    out = R.a_denoise(y, 44100, {"method": "neural", "amount": 36}, {})
    assert out.shape == y.shape and np.allclose(out, y * 0.5, atol=1e-3)
    out = R.a_dereverb(y, 44100, {"method": "neural", "amount": 0.3}, {})
    assert np.allclose(out, y * 0.75, atol=1e-5)
    out, st = PR.denoise_music(y, 44100, keep=0.0)
    assert np.allclose(out, y * 0.5) and st["noise_reduced_db"] > 0
    assert seen == ["denoise", "dereverb", "denoise"]
    assert R.ALGOS["denoise"]["params"][0]["default"] == "smart"


def test_pitch_net_tracks_with_accompaniment():
    pytest.importorskip("torchcrepe")
    from app.engine.processing import track_pitch_net

    sr = 22050
    t = np.arange(sr * 3) / sr
    f = 220 * 2 ** (np.sin(2 * np.pi * 0.5 * t) * 0.5)
    ph = 2 * np.pi * np.cumsum(f) / sr
    v = sum(np.sin(k * ph) / k for k in range(1, 8)) * 0.2
    noise = np.random.default_rng(3).standard_normal(len(t)) * 0.03
    tm, f0 = track_pitch_net((v + noise).astype(np.float32), sr)
    ref = np.interp(tm, t, f)
    m = (f0 > 0) & (tm > 0.2) & (tm < 2.8)
    assert m.mean() > 0.7
    assert np.median(np.abs(1200 * np.log2(f0[m] / ref[m]))) < 30


def test_extra_api():
    from app.server import app

    c = app.test_client()
    c.get("/", headers=HOST)
    r = c.get("/api/modules/extra", headers={**HOST, "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200 and r.get_json()["order"][0] == "vocal"
    r = c.post("/api/modules/extra/nope/install", json={}, headers=OWN)
    assert r.status_code == 400
    r = c.post("/api/modules/extra/vocal/explode", json={}, headers=OWN)
    assert r.status_code == 400


def test_live_stretch_assets():
    ui = ROOT / "app" / "ui"
    html = (ui / "index.html").read_text(encoding="utf-8")
    assert "/ui/stretch.js" in html
    vend = (ui / "vendor" / "stretch.js").read_text(encoding="utf-8")
    assert "SignalsmithStretch" in vend and "registerProcessor" in vend
    src = (ui / "stretch.js").read_text(encoding="utf-8")
    for name in ("class StretchPlayer", "function liveKeySet", "function strNode"):
        assert name in src


def test_new_modules_have_no_comments():
    import io
    import tokenize

    for f in ("bandnet.py", "extra_models.py", "beatnet.py", "drumnet.py", "lyricsync.py", "sidecar.py", "sidework.py", "compose.py"):
        p = ROOT / "app" / "engine" / f
        toks = tokenize.generate_tokens(io.StringIO(p.read_text(encoding="utf-8")).readline)
        assert not [t for t in toks if t.type == tokenize.COMMENT], f


def test_lyrics_alignment():
    from app.engine import lyricsync as L

    lines = ["Я співаю цю пісню", "для тебе одної", "і вітер несе мелодію"]
    words = "я співаю цю пісню для тебе одної і вітер несе мелодію".split()
    heard = []
    t = 1.0
    for i, w in enumerate(words):
        if i == 5:
            t += 0.4
            continue
        heard.append((t, t + 0.3, ("пісні" if w == "пісню" else w).capitalize() + ","))
        t += 0.4
    heard.insert(3, (2.15, 2.2, "е"))
    rows = L.align_lines(lines, heard, 10.0)
    assert [r["text"] for r in rows] == lines
    assert abs(rows[0]["t0"] - 1.0) < 1e-6 and rows[0]["ws"][3][0] > rows[0]["ws"][2][0]
    assert rows[1]["hit"] < 1 and rows[1]["ws"][1][0] > rows[1]["ws"][0][1] - 1e-6
    assert rows[2]["t1"] <= 10.0 and all(r["t0"] < r["t1"] for r in rows)
    assert all(rows[i]["t1"] <= rows[i + 1]["t0"] + 1e-6 for i in range(2))
    assert L.align_lines(["щось"], [], 5.0)[0]["t0"] is None
    assert L.norm("Пісню,") == "пісню" and L.norm("п’ять") == "п'ять"


def test_drum_parts_events(tmp_path):
    from app.engine import drumnet as D

    sr = 44100
    n = sr * 4
    t = np.arange(n) / sr
    rng = np.random.default_rng(5)
    kick = np.zeros(n, np.float32)
    snare = np.zeros(n, np.float32)
    cym = np.zeros(n, np.float32)
    for k in range(8):
        a = int((0.25 + k * 0.5) * sr)
        seg = np.arange(int(0.25 * sr))
        if k % 2 == 0:
            kick[a:a + len(seg)] += np.sin(2 * np.pi * (55 + 120 * np.exp(-seg / 900)) * seg / sr) * np.exp(-seg / 4000)
        else:
            snare[a:a + len(seg)] += (rng.standard_normal(len(seg)) * 0.6 + np.sin(2 * np.pi * 190 * seg / sr)) * np.exp(-seg / 2500)
    for k in range(15):
        a = int((0.25 + k * 0.25) * sr)
        seg = np.arange(int(0.05 * sr))
        hp = np.diff(rng.standard_normal(len(seg) + 1))
        cym[a:a + len(seg)] += hp * np.exp(-seg / 400) * 0.4
    parts = {"kick": kick, "snare": snare, "cymbals": cym, "toms": np.zeros(n, np.float32)}
    D.save_parts(tmp_path, "d1", {k: np.stack([v, v]) for k, v in parts.items()})
    back = D.load_parts(tmp_path, "d1")
    assert back is not None and set(back) == set(D.PARTS)
    ev = D.events(back, D.STORE_SR, 0.5)
    kicks = [e for e in ev if e["note"] == 36]
    snares = [e for e in ev if e["note"] == 38]
    hats = [e for e in ev if e["note"] in (42, 46)]
    assert len(kicks) == 4 and len(snares) == 4 and 12 <= len(hats) <= 15
    assert not [e for e in ev if e["note"] in (45, 47, 50)]
    assert D.load_parts(tmp_path, "missing") is None


def test_drum_model_loads_safely():
    pytest.importorskip("demucs")
    p = Path("/tmp/th2/inkbeat/ib_drums_a.th")
    if not p.exists():
        pytest.skip("drum model not available")
    from app.engine import drumnet as D

    os.environ["TORCH_HOME"], old = "/tmp/th2", os.environ["TORCH_HOME"]
    try:
        m = D._model("cpu")
        assert [D.ALIAS[s] for s in m.sources] == ["kick", "snare", "cymbals", "toms"]
    finally:
        os.environ["TORCH_HOME"] = old
        D._CACHE.clear()


def test_auto_install_queue(monkeypatch):
    import time

    from app.engine import extra_models as X, modules as M

    done = []
    monkeypatch.setattr(X, "has_engine", lambda wait=True: True)
    monkeypatch.setattr(X, "_auto_sounds", lambda: None)
    monkeypatch.setattr(X, "sounds_ready", lambda: True)
    monkeypatch.setattr(M, "present", lambda: True)
    monkeypatch.setattr(M, "engine_bad", lambda: False)
    monkeypatch.setattr(X, "path", lambda k: Path("x") if k in done else None)

    def worker(k):
        done.append(k)
        X.STATE[k].update(running=False, progress=1.0, error="мережа" if k == "dereverb" else None)

    monkeypatch.setattr(X, "_worker", worker)
    X.set_auto(False)
    assert X.auto_start() is False
    X._cfg().write_text('{"auto": true}', encoding="utf-8")
    assert X.auto_start() is True
    for _ in range(100):
        if not X.AUTO["running"]:
            break
        time.sleep(0.05)
    assert done == X.auto_list()
    st = X.auto_state()
    assert not st["running"] and st["done"] == len(X.auto_list()) and any("реверберації" in e for e in st["errors"])
    assert X.auto_start() is False
    X.set_auto(False)
