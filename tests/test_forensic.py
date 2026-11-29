import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_fx_")
os.environ["USERPROFILE"] = os.environ["HOME"]

import numpy as np
import pytest
import soundfile as sf

from forensic_signals import add_clicks, add_clipping, add_dropout, add_hiss, add_hum, lowpass, music, vocal
from app.engine.forensic import detect as D
from app.engine.forensic import dsp
from app.engine.forensic import metrics as MT
from app.engine.forensic import restore as R

SR = 44100


def found(res, typ, t=None, tol=0.01, cert=None):
    out = [a for a in res["artifacts"] if a["type"] == typ and (cert is None or a["certainty"] in cert)]
    if t is not None:
        out = [a for a in out if a["t0"] - tol <= t <= a["t1"] + tol]
    return out


def snr(ref, x):
    n = min(ref.shape[-1], x.shape[-1])
    e = ref[..., :n] - x[..., :n]
    return 10 * np.log10(np.sum(ref[..., :n] ** 2) / (np.sum(e ** 2) + 1e-20))


@pytest.fixture(scope="module")
def clean():
    return music(SR, 16, 1, True)


@pytest.fixture(scope="module")
def clean_res(clean):
    return D.analyze(clean, SR, "mix", "clean", "c")


def test_loudness_reference():
    t = np.arange(SR * 10) / SR
    sine = 0.5 * np.sin(2 * np.pi * 997 * t)
    assert abs(dsp.loudness(np.stack([sine, sine]), SR)["integrated"] - (-6.02)) < 0.1
    assert abs(dsp.loudness(sine[None], SR)["integrated"] - (-9.03)) < 0.1
    assert abs(dsp.loudness(np.stack([sine * 2, sine * 0]), SR)["integrated"] - (-3.01)) < 0.1


def test_true_peak_intersample():
    t = np.arange(SR) / SR
    x = np.sin(2 * np.pi * SR / 4 * t + np.pi / 4).astype(np.float32)[None] * 0.99
    sp = dsp.db(np.abs(x).max())
    tp = dsp.true_peak(x, SR)["max_dbtp"]
    assert tp > sp + 2.5


def test_no_false_positives_on_clean(clean_res):
    bad = [a for a in clean_res["artifacts"] if a["certainty"] in ("confirmed", "probable")]
    assert not bad, [(a["type"], a["t0"]) for a in bad]


@pytest.mark.parametrize("times", [[3.123, 7.777, 12.5]])
def test_clicks_timing(clean, times):
    res = D.analyze(add_clicks(clean, SR, times), SR, "mix", "x", "x")
    for t in times:
        assert found(res, "click", t, 0.003), t
    assert len(found(res, "click")) <= len(times) + 1


def test_clipping(clean):
    res = D.analyze(add_clipping(clean, SR, 5.0, 6.0, 5.0), SR, "mix", "x", "x")
    a = found(res, "clipping", cert=("confirmed",))
    assert a and min(x["t0"] for x in a) >= 4.95 and max(x["t1"] for x in a) <= 6.05


def test_dropout_timing(clean):
    res = D.analyze(add_dropout(clean, SR, 9.322, 0.08), SR, "mix", "x", "x")
    a = found(res, "dropout")
    assert len(a) == 1 and abs(a[0]["t0"] - 9.322) < 0.003 and abs(a[0]["t1"] - 9.402) < 0.004


@pytest.mark.parametrize("base", [50.0, 60.0])
def test_hum_frequency(clean, base):
    res = D.analyze(add_hum(clean, SR, base, 0.003), SR, "mix", "x", "x")
    a = found(res, "hum")
    assert a and abs(a[0]["f_c"] - base) < 0.5


def test_bandwidth_cutoff(clean):
    res = D.analyze(lowpass(clean, SR, 11000), SR, "mix", "x", "x")
    a = found(res, "bandwidth")
    assert a and abs(a[0]["f_c"] - 11000) < 900


def test_dc_and_polarity(clean):
    y = clean.copy()
    y[0] += 0.05
    assert found(D.analyze(y, SR, "mix", "x", "x"), "dc_offset")
    y2 = clean.copy()
    y2[1] = -y2[1]
    assert found(D.analyze(y2, SR, "mix", "x", "x"), "polarity")


def test_quantization():
    y = music(SR, 12, 2, True)
    q = np.round(y * 127) / 127
    res = D.analyze(q.astype(np.float32), SR, "mix", "x", "x", file_bits=16)
    eb = res["extras"]["effective_bits"]
    assert (eb if isinstance(eb, (int, float)) else eb["bits"]) <= 9
    assert found(res, "quantization")


def test_hiss_vocal():
    v = vocal(SR, 12, 3)
    res = D.analyze(add_hiss(v, SR, 0.004), SR, "vocals", "v", "v")
    assert found(res, "hiss") or found(res, "noise")


def test_mono_and_rates():
    for sr in (32000, 48000, 96000):
        y = music(sr, 8, 4, False)
        y = add_clicks(y, sr, [4.321])
        res = D.analyze(y, sr, "mix", "m", "m")
        assert found(res, "click", 4.321, 0.004), sr


def test_long_file_chunked():
    y = music(32000, 300, 5, False)
    y = add_clicks(y, 32000, [123.456, 251.37])
    t = time.time()
    res = D.analyze(y, 32000, "mix", "long", "l", low_memory=True)
    assert time.time() - t < 240
    assert found(res, "click", 123.456, 0.005) and found(res, "click", 251.37, 0.005)


def test_cancel(clean):
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(D.Cancelled):
        D.analyze(clean, SR, "mix", "x", "x", cancel=cancel)


def test_declick_restores(clean):
    y = add_clicks(clean, SR, [3.123, 7.777, 12.5])
    out, ctx = R.run("declick", y, SR, {}, None, {"kind": "mix"})
    assert snr(clean, out) > snr(clean, y) + 6
    assert not found(D.analyze(out, SR, "mix", "x", "x"), "click", cert=("confirmed", "probable"))


def test_dehum_restores():
    v = vocal(SR, 12, 4)
    y = add_hum(v, SR, 50, 0.01)
    out, ctx = R.run("dehum", y, SR, {"base": "auto", "harm": 8}, None, {"kind": "vocals"})
    assert snr(v, out) > snr(v, y) + 20


def test_dc_restores(clean):
    y = clean.copy()
    y += 0.05
    out, _ = R.run("dc", y, SR, {}, None, {})
    assert abs(float(out.mean())) < 1e-3


def test_specatten_local(clean):
    sel = {"t0": 4.0, "t1": 6.0, "f_lo": 1000, "f_hi": 4000}
    out, _ = R.run("specatten", clean, SR, {"gain": -30, "soft": 0.0}, sel, {})
    outside = np.r_[0:int(3.5 * SR), int(6.5 * SR):clean.shape[1]]
    assert np.abs(out[:, outside] - clean[:, outside]).max() < 1e-4


def test_tplimit(clean):
    y = clean * 3.0
    out, _ = R.run("tplimit", y, SR, {"ceiling": -1.0, "release": 80}, None, {})
    assert dsp.true_peak(out, SR)["max_dbtp"] <= -0.9


def test_difference_null(clean):
    d, info = MT.difference(clean, clean.copy(), SR)
    assert info["residual_db"] < -100
    shifted = np.roll(clean, 37, axis=1)
    d2, info2 = MT.difference(clean, -shifted, SR)
    assert info2["lag_samples"] == 37 and info2["polarity"] == -1


def test_compare_metrics(clean):
    y = add_clicks(clean, SR, [3.0])
    c = MT.compare(clean, y, SR)
    assert c["spectral_similarity"] > 0.99 and c["transient_preservation"] > 0.9


def _session_with(files):
    from app.engine.forensic import session as S

    s = S.create("тест")
    S.add_files(s["id"], files)
    return S, s["id"]


@pytest.fixture(scope="module")
def tmpdir_files(clean):
    d = Path(tempfile.mkdtemp())
    sf.write(d / "drums.wav", add_clicks(clean, SR, [2.0, 5.0]).T, SR, subtype="PCM_24")
    sf.write(d / "vocals.wav", add_hum(vocal(SR, 16, 2), SR, 50, 0.01).T, SR, subtype="PCM_16")
    sf.write(d / "bass.flac", (clean * 0.5).T, SR)
    (d / "broken.wav").write_bytes(b"RIFF0000WAVEfmt garbage")
    return d


def test_import_folder_and_corrupted(tmpdir_files):
    S, sid = _session_with([str(tmpdir_files)])
    s = S.load(sid)
    names = sorted(t["name"] for t in s["tracks"])
    assert names == ["bass", "drums", "vocals"]
    assert {t["name"]: t["kind"] for t in s["tracks"]}["vocals"] == "vocals"


def test_zip_import_safe(tmpdir_files):
    import zipfile

    z = tmpdir_files / "pack.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.write(tmpdir_files / "drums.wav", "../../evil/drums.wav")
        zf.write(tmpdir_files / "bass.flac", "sub/bass.flac")
    S, sid = _session_with([str(z)])
    s = S.load(sid)
    assert len(s["tracks"]) == 2
    for t in s["tracks"]:
        assert (S.sdir(sid) / t["versions"][0]["file"]).resolve().is_relative_to(S.sdir(sid).resolve())


def test_session_process_undo_export(tmpdir_files):
    from app.engine.forensic import export as EX

    S, sid = _session_with([str(tmpdir_files / "drums.wav"), str(tmpdir_files / "vocals.wav")])
    S.analyze(sid)
    s = S.load(sid)
    dr = next(t for t in s["tracks"] if t["name"] == "drums")
    orig_file = S.sdir(sid) / dr["orig"]
    before = orig_file.read_bytes()
    S.process(sid, [dr["id"]], "declick", {})
    s = S.load(sid)
    assert S.track(s, dr["id"])["cur"] == 1
    assert S.undo(sid)["ok"] and S.track(S.load(sid), dr["id"])["cur"] == 0
    assert S.redo(sid)["ok"] and S.track(S.load(sid), dr["id"])["cur"] == 1
    assert orig_file.read_bytes() == before
    S.process(sid, [dr["id"]], "dc", {})
    r = S.remove_op(sid, dr["id"], 0)
    s = S.load(sid)
    ops = next(v for v in S.track(s, dr["id"])["versions"] if v["v"] == r["version"])["ops"]
    assert [o["algo"] for o in ops] == ["dc"]
    for fmt in ("wav16", "wav24", "wav32f", "flac24"):
        out = EX.export(sid, {"format": fmt, "what": "all"})
        for f in out["files"]:
            y, sr = sf.read(f)
            assert sr == SR and y.size > 0 and np.isfinite(y).all()
    out = EX.export(sid, {"format": "wav24", "what": "mix", "sr": 48000, "ceiling": -1.0})
    y, sr = sf.read(out["files"][0])
    assert sr == 48000 and dsp.true_peak(y.T.astype(np.float32), sr)["max_dbtp"] <= -0.8


def test_lossy_export_or_clear_error(tmpdir_files):
    from app.engine.forensic import export as EX
    from app.engine import video

    S, sid = _session_with([str(tmpdir_files / "bass.flac")])
    if video.ffmpeg_exe():
        out = EX.export(sid, {"format": "mp3", "what": "mix"})
        assert Path(out["files"][0]).stat().st_size > 1000
    orig = video.ffmpeg_exe
    video.ffmpeg_exe = lambda: None
    try:
        with pytest.raises(RuntimeError, match="FFmpeg"):
            EX.export(sid, {"format": "ogg", "what": "mix"})
    finally:
        video.ffmpeg_exe = orig


def test_mixdown_sample_accurate_offset(tmpdir_files):
    from app.engine.forensic import export as EX

    d = Path(tempfile.mkdtemp())
    imp = np.zeros((1, SR), np.float32)
    imp[0, 1000] = 0.5
    sf.write(d / "a.wav", imp.T, SR, subtype="FLOAT")
    sf.write(d / "b.wav", imp.T, SR, subtype="FLOAT")
    S, sid = _session_with([str(d)])
    s = S.load(sid)
    b = next(t for t in s["tracks"] if t["name"] == "b")
    S.patch_track(sid, b["id"], {"offset": 123 / SR})
    y, sr, used = EX.mixdown(S.load(sid))
    nz = np.flatnonzero(np.abs(y[0]) > 0.1)
    assert list(nz) == [1000, 1123]


def test_autorepair_cycle(tmpdir_files):
    S, sid = _session_with([str(tmpdir_files / "vocals.wav")])
    S.analyze(sid)
    s = S.load(sid)
    tid = s["tracks"][0]["id"]
    r = S.auto_run(sid, [tid], "gentle")
    rep = r["done"][0]["report"]
    assert any(st["algo"] == "dehum" for st in rep["applied"])
    assert rep["after"]["confirmed"] <= rep["before"]["confirmed"]
    assert S.track(S.load(sid), tid)["pending"]
    S.accept(sid, tid)
    t = S.track(S.load(sid), tid)
    assert t["cur"] == 1 and not t["pending"] and S.get_analysis(sid, tid) is not None


def test_reports(tmpdir_files):
    from app.engine.forensic import report as RP

    S, sid = _session_with([str(tmpdir_files / "drums.wav")])
    S.analyze(sid)
    for fmt in ("json", "csv", "html", "pdf"):
        r = RP.build(sid, fmt)
        p = Path(r["file"])
        assert p.exists() and p.stat().st_size > 200
    assert "Імпульсне клацання" in Path(RP.build(sid, "csv")["file"]).read_text(encoding="utf-8")


def test_corrupted_file_message():
    d = Path(tempfile.mkdtemp())
    (d / "bad.wav").write_bytes(b"not audio at all")
    from app.engine.forensic import session as S

    s = S.create()
    r = S.add_files(s["id"], [str(d / "bad.wav")])
    assert not r["added"] and r["errors"]


def test_accept_into_project():
    import json
    from app.engine import project as P
    from app.engine.forensic import export as EX
    from app.engine.forensic import session as S

    pid = "fx-test-project"
    pd = P.workspace() / pid
    (pd / "stems").mkdir(parents=True, exist_ok=True)
    v = add_hum(vocal(SR, 10, 2), SR, 50, 0.01)
    sf.write(pd / "stems" / "t1.wav", v.T, SR)
    (pd / "project.json").write_text(json.dumps({"id": pid, "title": "Тест", "sr": SR, "tracks": [{"id": "t1", "name": "Vox", "kind": "vocals"}]}), encoding="utf-8")
    (pd / "mix.json").write_text(json.dumps({"tracks": {"t1": {"source": None}, "c1": {"source": None}}, "clones": [{"id": "c1", "of": "t1"}]}), encoding="utf-8")
    s = S.create()
    S.add_project(s["id"], pid)
    t = S.load(s["id"])["tracks"][0]
    assert t["link"] == {"pid": pid, "tid": "t1", "source": None}
    S.process(s["id"], [t["id"]], "dehum", {})
    r = EX.to_project(s["id"])
    vid = r["done"][0]["vid"]
    mix = json.loads((pd / "mix.json").read_text(encoding="utf-8"))
    assert mix["tracks"]["t1"]["source"] == vid and mix["tracks"]["c1"]["source"] == vid
    y, _ = sf.read(pd / "versions" / f"{vid}.wav")
    assert snr(vocal(SR, 10, 2), y.T) > snr(vocal(SR, 10, 2), v) + 15
    assert (pd / "stems" / "t1.wav").exists()


def test_api_roundtrip(tmpdir_files):
    from app.server import app

    c = app.test_client()

    def wait(resp):
        j = resp.get_json()
        assert "job" in j, j
        for _ in range(600):
            st = c.get(f"/api/forensic/job/{j['job']}").get_json()
            if st["status"] != "running":
                break
            time.sleep(0.1)
        assert st["status"] == "done", st
        return st["result"]

    sid = c.post("/api/forensic/sessions", json={}).get_json()["id"]
    wait(c.post(f"/api/forensic/s/{sid}/add", json={"paths": [str(tmpdir_files / "drums.wav")]}))
    wait(c.post(f"/api/forensic/s/{sid}/analyze", json={}))
    s = c.get(f"/api/forensic/s/{sid}").get_json()
    tid = s["tracks"][0]["id"]
    assert s["tracks"][0]["analysis"]["n"] >= 2
    r = c.get(f"/api/forensic/s/{sid}/t/{tid}/spec?w=400&h=120")
    assert r.status_code == 200 and r.data[:4] == b"\x89PNG"
    pv = wait(c.post(f"/api/forensic/s/{sid}/preview", json={"track": tid, "algo": "declick", "params": {}, "sel": {"t0": 1.8, "t1": 2.2}}))
    assert c.get(f"/api/forensic/s/{sid}/preview/{pv['id']}/b").status_code == 200
    wait(c.post(f"/api/forensic/s/{sid}/process", json={"tracks": [tid], "algo": "declick", "params": {}}))
    assert c.get(f"/api/forensic/s/{sid}/t/{tid}/diff?a=0&b=cur").status_code == 200
    assert c.post(f"/api/forensic/s/{sid}/undo").get_json()["ok"]
    assert c.get(f"/api/forensic/s/{sid}/file?path=/etc/passwd").status_code in (400, 403)
    assert c.get("/api/forensic/s/..%2F..%2Fetc").status_code == 404


def test_dehum_kick_dense_mix():
    m = music(SR, 30, 1, True)
    for base, amp in ((50.0, 0.01), (50.03, 0.01), (60.0, 0.005)):
        y = add_hum(m, SR, base, amp)
        out, ctx = R.run("dehum", y, SR, {}, None, {"kind": "mix"})
        assert snr(m, out) > snr(m, y) + 15, base
    t = np.arange(m.shape[1]) / SR
    wob = 50 + 0.02 * np.sin(2 * np.pi * t / 20)
    y = (m + 0.01 * np.sin(2 * np.pi * np.cumsum(wob) / SR)).astype(np.float32)
    out, _ = R.run("dehum", y, SR, {}, None, {})
    assert snr(m, out) > snr(m, y) + 10


def test_dropout_repeat_fill():
    bar = music(SR, 8, 3, True)[:, :int(SR * 1.88)]
    loop = np.tile(bar, (1, 14))
    for L in (0.04, 0.4, 1.0):
        y = add_dropout(loop, SR, 17.333, L)
        out, ctx = R.run("dropfill", y, SR, {}, None, {})
        i0, i1 = int(17.3 * SR), int((17.333 + L + 0.03) * SR)
        assert ctx["repeat"] == 1
        assert snr(loop[:, i0:i1], out[:, i0:i1]) > 30, L


def test_dereverb_no_warble():
    from scipy.signal import fftconvolve

    v = vocal(SR, 16, 3)
    rng = np.random.default_rng(0)
    n = int(2.0 * SR)
    tt = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-6.9 * tt / 1.5)
    ir[0] = 4
    ir /= np.sqrt((ir ** 2).sum())
    wet = np.stack([fftconvolve(v[0], ir)[:v.shape[1]]]).astype(np.float32)
    early = np.stack([fftconvolve(v[0], ir[:int(0.03 * SR)])[:v.shape[1]]]).astype(np.float32)
    out, _ = R.run("dereverb", wet, SR, {"t60": 1.5, "amount": 0.6}, None, {})
    assert snr(early, out) > snr(early, wet) + 4
    res = D.analyze(out, SR, "vocals", "v", "v")
    assert not found(res, "warble") and not found(res, "musical_noise")


def test_bwext_adaptive_better():
    import librosa

    full = music(SR, 20, 1, True) + (np.random.default_rng(2).standard_normal((2, SR * 20)) * 0.004).astype(np.float32)
    cut = lowpass(full, SR, 11000)
    out, _ = R.run("bwext", cut, SR, {"cutoff": 11000}, None, {})
    A = np.abs(librosa.stft(dsp.mono(full), n_fft=2048)) ** 2 + 1e-10
    f = np.fft.rfftfreq(2048, 1 / SR)
    hb = (f > 11500) & (f < 20000)
    lsd = lambda B: float(np.sqrt(np.mean((10 * np.log10(A[hb]) - 10 * np.log10(np.abs(librosa.stft(dsp.mono(B), n_fft=2048))[hb] ** 2 + 1e-10)) ** 2)))
    assert lsd(out) < lsd(cut) / 3
    lo = f < 10500
    B = np.abs(librosa.stft(dsp.mono(out), n_fft=2048)) ** 2 + 1e-10
    C = np.abs(librosa.stft(dsp.mono(cut), n_fft=2048)) ** 2 + 1e-10
    assert float(np.sqrt(np.mean((10 * np.log10(B[lo]) - 10 * np.log10(C[lo])) ** 2))) < 0.5


def test_accept_all_and_reject_all(tmpdir_files):
    S, sid = _session_with([str(tmpdir_files / "vocals.wav"), str(tmpdir_files / "drums.wav")])
    S.analyze(sid)
    tids = [t["id"] for t in S.load(sid)["tracks"]]
    S.auto_run(sid, tids, "advanced")
    pend = [t["id"] for t in S.load(sid)["tracks"] if t.get("pending")]
    assert pend
    r = S.accept_all(sid)
    assert sorted(d["track"] for d in r["done"]) == sorted(pend) and not r["errors"]
    s = S.load(sid)
    assert all(not t.get("pending") for t in s["tracks"])
    assert all(S.track(s, t)["cur"] >= 1 for t in pend)
    S.auto_run(sid, pend, "advanced")
    S.reject_all(sid)
    assert all(not t.get("pending") for t in S.load(sid)["tracks"])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider", "-rA"]))
