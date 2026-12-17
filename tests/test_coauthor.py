import io
import json
import pickle
import sys
import types
import zipfile
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def _torch_zip(sd: dict) -> bytes:
    mod = types.ModuleType("torch._utils")

    def _rebuild_tensor_v2(*a):
        return None

    _rebuild_tensor_v2.__module__ = "torch._utils"
    _rebuild_tensor_v2.__qualname__ = "_rebuild_tensor_v2"
    mod._rebuild_tensor_v2 = _rebuild_tensor_v2
    tmod = types.ModuleType("torch")

    class FloatStorage:
        pass

    FloatStorage.__module__ = "torch"
    FloatStorage.__qualname__ = "FloatStorage"
    tmod.FloatStorage = FloatStorage
    saved = {k: sys.modules.get(k) for k in ("torch", "torch._utils")}
    sys.modules["torch"], sys.modules["torch._utils"] = tmod, mod
    blobs = {}

    class Ref:
        def __init__(self, key, arr):
            self.key, self.arr = key, arr

    class P(pickle.Pickler):
        def persistent_id(self, obj):
            if isinstance(obj, Ref):
                return ("storage", FloatStorage, obj.key, "cpu", obj.arr.size)
            return None

    class T:
        def __init__(self, key, arr):
            self.ref, self.shape = Ref(key, arr), arr.shape

        def __reduce__(self):
            strides = tuple(int(s // 4) for s in np.ascontiguousarray(self.ref.arr).strides)
            return (_rebuild_tensor_v2, (self.ref, 0, self.shape, strides, False, None))

    import collections

    od = collections.OrderedDict()
    for i, (k, v) in enumerate(sd.items()):
        blobs[str(i)] = np.ascontiguousarray(v, dtype=np.float32)
        od[k] = T(str(i), blobs[str(i)])
    buf = io.BytesIO()
    try:
        P(buf, protocol=2).dump(od)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("archive/data.pkl", buf.getvalue())
        for k, v in blobs.items():
            z.writestr(f"archive/data/{k}", v.tobytes())
    return out.getvalue()


def _tiny(seed=0):
    rng = np.random.default_rng(seed)
    cfg = {"num_heads": 2, "d_kv": 4, "num_layers": 2, "num_decoder_layers": 2, "relative_attention_num_buckets": 32,
           "relative_attention_max_distance": 128, "d_model": 8, "d_ff": 16, "vocab_size": 12}
    d, f, v = 8, 16, 12
    sd = {"shared.weight": rng.normal(size=(v, d)), "encoder.final_layer_norm.weight": np.ones(d), "decoder.final_layer_norm.weight": np.ones(d)}
    for side, layers in (("encoder", 2), ("decoder", 2)):
        for i in range(layers):
            p = f"{side}.block.{i}.layer."
            sd[p + "0.SelfAttention.q.weight"] = rng.normal(size=(d, d)) * 0.3
            sd[p + "0.SelfAttention.k.weight"] = rng.normal(size=(d, d)) * 0.3
            sd[p + "0.SelfAttention.v.weight"] = rng.normal(size=(d, d)) * 0.3
            sd[p + "0.SelfAttention.o.weight"] = rng.normal(size=(d, d)) * 0.3
            sd[p + "0.layer_norm.weight"] = np.ones(d)
            if i == 0:
                sd[p + "0.SelfAttention.relative_attention_bias.weight"] = rng.normal(size=(32, 2))
            ff = "1" if side == "encoder" else "2"
            if side == "decoder":
                for w in "qkvo":
                    sd[p + f"1.EncDecAttention.{w}.weight"] = rng.normal(size=(d, d)) * 0.3
                sd[p + "1.layer_norm.weight"] = np.ones(d)
            sd[p + f"{ff}.DenseReluDense.wi_0.weight"] = rng.normal(size=(f, d)) * 0.3
            sd[p + f"{ff}.DenseReluDense.wi_1.weight"] = rng.normal(size=(f, d)) * 0.3
            sd[p + f"{ff}.DenseReluDense.wo.weight"] = rng.normal(size=(d, f)) * 0.3
            sd[p + f"{ff}.layer_norm.weight"] = np.ones(d)
    return cfg, {k: np.asarray(v, dtype=np.float32) for k, v in sd.items()}


def test_relative_position_buckets_match_t5_definition():
    from app.engine.t5np import _bucket

    rel = np.array([0, -1, 1, -8, 8, -15, 15, -16, -40, -127, -500, 500])
    assert _bucket(rel, True, 32, 128).tolist() == [0, 1, 17, 8, 24, 9, 25, 10, 12, 15, 15, 31]
    assert _bucket(np.array([0, -1, -15, -16, -127, -1000, 5]), False, 32, 128).tolist() == [0, 1, 15, 16, 31, 31, 0]


def test_torch_zip_loader_and_cached_decoder_match_full_recompute(tmp_path):
    from app.engine.t5np import T5, load_torch_zip, _rms

    cfg, sd = _tiny()
    p = tmp_path / "m.bin"
    p.write_bytes(_torch_zip(sd))
    got = load_torch_zip(p)
    assert set(got) == set(sd) and all(np.array_equal(got[k], sd[k]) for k in sd)
    m = T5(got, cfg)
    enc = m.encode([1, 5, 7, 3, 9])
    assert enc.shape == (5, 8)
    st = m._start(enc)
    toks = [3, 4, 6, 2]
    cached = [m._step(st, t) for t in toks]
    for n in range(1, len(toks) + 1):
        st2 = m._start(enc)
        last = None
        for t in toks[:n]:
            last = m._step(st2, t)
        assert np.allclose(last, cached[n - 1], atol=1e-5)
    a = m.generate([1, 5, 7], 3, 2, max_new=20, min_len=3, seed=4)
    b = m.generate([1, 5, 7], 3, 2, max_new=20, min_len=3, seed=4)
    assert a == b and len(a) >= 3 and 2 not in a[:3]
    g = m.generate([1, 5, 7], 3, 2, max_new=8, min_len=0, temperature=0)
    assert all(0 <= x < 12 for x in g)
    assert np.allclose(_rms(np.ones((1, 8)), np.ones(8)), 1.0, atol=1e-5)


def test_coauthor_unpack_from_release_zip(tmp_path):
    from app.engine import coauthor as CO

    cfg, sd = _tiny()
    arc = tmp_path / "rel.zip"
    with zipfile.ZipFile(arc, "w") as z:
        for m in CO.CODE:
            z.writestr(CO.BASE + f"{m}.py", f"NAME = '{m}'\n")
        for f in CO.LEGAL:
            z.writestr(CO.BASE + f, "MIT")
        z.writestr(CO.MODEL + "config.json", json.dumps(cfg))
        z.writestr(CO.MODEL + "pytorch_model.bin", _torch_zip(sd))
    dst = tmp_path / "ib_coauthor"
    CO.unpack(arc, dst)
    assert CO.ready(dst) and not (dst / "model.bin.part").exists()
    with np.load(dst / "weights.npz") as w:
        assert w["shared.weight"].dtype == np.float16 and w["shared.weight"].shape == (12, 8)
    mods = CO._mods(dst)
    assert mods["midisong"].NAME == "midisong" and "midisong" not in sys.modules
    m = CO._model(dst)
    assert m.generate([1, 2], 3, 2, max_new=5, min_len=1, seed=1)


def test_coauthor_endpoint_and_ui(tmp_path, monkeypatch):
    from app.engine import coauthor as CO
    from app.engine import extra_models as XM
    from app.engine import extras as X
    from app.server import app

    pid = X.create_empty("Співавтор", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    body = {"tracks": [{"id": "a", "program": 0, "notes": [[0, 1, 60, 90]]}, {"id": "b", "program": 33, "notes": []}], "targets": ["b"], "from_bar": 0, "to_bar": 2, "bpb": 4}
    monkeypatch.setattr(XM, "path", lambda k: None)
    r = c.post(f"/api/project/{pid}/coauthor", json=body, headers=OWN)
    assert r.status_code == 400 and "Співавтор" in r.get_json()["error"]
    seen = {}
    monkeypatch.setattr(XM, "path", lambda k: tmp_path if k == "coauthor" else None)
    monkeypatch.setattr(CO, "infill", lambda dst, tracks, bpb, a, b, targets, **kw: seen.update(a=a, b=b, targets=targets, n=len(tracks)) or {"b": [[0, 1, 36, 90]]})
    assert c.post(f"/api/project/{pid}/coauthor", json=dict(body, to_bar=20), headers=OWN).status_code == 400
    job = c.post(f"/api/project/{pid}/coauthor", json=body, headers=OWN).get_json()["job"]
    import time

    for _ in range(100):
        j = c.get(f"/api/process/{job}", headers=OWN).get_json()
        if j["status"] != "running":
            break
        time.sleep(0.05)
    assert j["status"] == "done" and j["result"]["tracks"]["b"] == [[0, 1, 36, 90]]
    assert seen == {"a": 0, "b": 2, "targets": ["b"], "n": 2}
    it = XM.CATALOG["coauthor"]
    assert it["manual"] and it["url"].startswith("https://github.com/") and it["unpack"] == "coauthor"
    js = (ROOT / "app" / "ui" / "coauthor.js").read_text(encoding="utf-8")
    assert "/coauthor`" in js and "pushUndo(" in js and "//" not in js.replace("://", "")
    idx = (ROOT / "app" / "ui" / "index.html").read_text(encoding="utf-8")
    assert idx.index("/ui/create.js") < idx.index("/ui/coauthor.js")
    notices = (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert "Composer's Assistant" in notices


def test_melody_score_prefers_singable_lines():
    from app.engine.coauthor import melody_score

    good = [[i * 0.5, 0.5 if i % 3 else 1.0, p, 90] for i, p in enumerate([69, 71, 72, 74, 72, 71, 69, 67, 69, 71, 72, 74, 72, 71, 69, 69])]
    flat = [[i * 0.5, 0.5, 60, 90] for i in range(16)]
    wild = [[i * 0.5, 0.5, p, 90] for i, p in enumerate([40, 90, 41, 88, 43, 86, 61, 70, 42, 91, 44, 85, 40, 90, 61, 70])]
    a, b, c = (melody_score(x, 4, 2, 9, "minor") for x in (good, flat, wild))
    assert a > b and a > c and a > 0.75
    assert melody_score([[0, 1, 60, 90]], 4, 1, 0, "major") == 0.0


def test_improve_melody_endpoint_and_ui(tmp_path, monkeypatch):
    from app.engine import coauthor as CO
    from app.engine import extra_models as XM
    from app.engine import extras as X
    from app.server import app

    calls = []
    monkeypatch.setattr(CO, "infill", lambda dst, tracks, bpb, a, b, targets, **kw: calls.append(kw.get("temperature")) or {targets[0]: [[a * bpb + i * 0.5, 0.5, 60 + (i % 5), 90] for i in range(8)]})
    res = CO.improve_melody(tmp_path, [{"id": "l", "program": 80, "drums": False, "notes": [[16, 1, 64, 90]]}], "l", 4, 4, 6, 0, "major", variants=3, seed=1)
    assert res["notes"] and min(n[0] for n in res["notes"]) == 0 and 1 <= len(calls) <= 3 and res["original"] == 0.0
    pid = X.create_empty("Мелодія", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    monkeypatch.setattr(XM, "path", lambda k: tmp_path)
    body = {"tracks": [{"id": "l", "program": 80, "notes": [[16, 1, 64, 90]]}], "lead": "l", "from_bar": 4, "to_bar": 30, "bpb": 4}
    assert c.post(f"/api/project/{pid}/coauthor_melody", json=body, headers=OWN).status_code == 400
    job = c.post(f"/api/project/{pid}/coauthor_melody", json=dict(body, to_bar=6), headers=OWN).get_json()["job"]
    import time

    for _ in range(100):
        j = c.get(f"/api/process/{job}", headers=OWN).get_json()
        if j["status"] != "running":
            break
        time.sleep(0.05)
    assert j["status"] == "done" and j["result"]["notes"]
    js = (ROOT / "app" / "ui" / "coauthor.js").read_text(encoding="utf-8")
    assert "coauthor_melody" in js and "coaLeadAndChorus" in js
    flow = (ROOT / "app" / "ui" / "songflow.js").read_text(encoding="utf-8")
    assert 'data-pc="melody"' in flow and "coaImproveMelody(b)" in flow
