import base64
import hashlib
import io
import re
import zipfile

import numpy as np
import pytest

from app.engine import content as CT
from app.engine import plugstore as PS
from app.engine import vst as VST


@pytest.fixture()
def home(monkeypatch, tmp_path):
    monkeypatch.setattr(PS.Path, "home", classmethod(lambda c: tmp_path))
    monkeypatch.setattr(VST, "CFG", tmp_path / "vst.json")
    monkeypatch.setattr(CT, "library_root", lambda: tmp_path / "packs")
    monkeypatch.setattr(PS, "STATE", {})
    return tmp_path


def _serve(monkeypatch, files, sha=None):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    data = raw.getvalue()
    item = dict(PS.CATALOG["dragonfly"], size=len(data), sha256=sha or hashlib.sha256(data).hexdigest())
    monkeypatch.setitem(PS.CATALOG, "dragonfly", item)
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: io.BytesIO(data))
    monkeypatch.setattr(VST, "scan", lambda *a, **k: [])


def test_plugins_come_only_from_official_pages():
    for p in PS.CATALOG.values():
        assert p["url"].startswith("https://github.com/") and re.fullmatch(r"[0-9a-f]{64}", p["sha256"]) and p["license"] == "GPL-3.0"


def test_install_and_remove(monkeypatch, home):
    _serve(monkeypatch, {"d/Hall.vst3/Contents/x86_64-win/Hall.vst3": b"x", "d/Hall.exe": b"x"})
    PS.install("dragonfly")
    d = PS.root() / "dragonfly"
    assert PS.ready("dragonfly") and str(d) in VST.config()["folders"] and not list(d.rglob("*.exe"))
    PS.remove("dragonfly")
    assert not d.exists() and str(d) not in VST.config()["folders"]
    monkeypatch.setattr(PS, "supported", lambda: True)
    assert "dragonfly" not in PS.todo() and "surge" in PS.todo()


def test_a_changed_file_is_refused(monkeypatch, home):
    _serve(monkeypatch, {"d/Hall.vst3/a.vst3": b"x"}, sha="0" * 64)
    with pytest.raises(RuntimeError):
        PS.install("dragonfly")
    assert not PS.ready("dragonfly") and not list(PS.root().glob("*.part")) and not (PS.STATE["dragonfly"]["running"])


def test_an_archive_cannot_write_outside(monkeypatch, home):
    _serve(monkeypatch, {"../../evil.vst3/a.vst3": b"x"})
    with pytest.raises(RuntimeError):
        PS.install("dragonfly")
    assert not list(home.rglob("evil.vst3"))


def test_patch_becomes_a_plugin_state():
    data = b"CcnK" + b"\0" * 4 + b"FPCh" + b"\0" * 48 + b"sub3" + bytes(range(200))
    raw = base64.b64decode(PS.patch_state(data))
    assert raw[:4] == b"VC2!" and int.from_bytes(raw[4:8], "little") == len(raw) - 9
    n, s = re.search(rb"<IComponent>(\d+)\.(.*?)</IComponent>", raw).groups()
    v = sum(PS.TABLE.index(c) << (6 * i) for i, c in enumerate(s))
    assert v.to_bytes(int(n) + 1, "little")[:int(n)] == data[60:]
    with pytest.raises(ValueError):
        PS.patch_state(b"RIFF" + b"\0" * 80)


def test_a_plugin_becomes_an_instrument_for_notes(monkeypatch, home):
    VST.save_config({"folders": [], "plugins": [{"path": "p.vst3", "name": "P", "instrument": True}], "mtimes": {}})

    def play(path, name, state, notes, dur, sr):
        y = np.zeros(int(dur * sr), np.float32)
        for a, d, p, v in notes:
            t = np.arange(int(d * sr)) / sr
            i = int(a * sr)
            y[i:i + len(t)] += v / 127 * 0.5 * np.sin(2 * np.pi * 440 * 2 ** ((p - 12 - 69) / 12) * t).astype(np.float32)
        return np.stack([y, y])

    monkeypatch.setattr(VST, "render_notes", play)
    r = PS.sample("p.vst3", "P", None, "Мій звук")
    z = r["zones"]
    assert r["name"] == "Мій звук" and len(z) == 30 and all(x["loop"] for x in z) and {x["root"] for x in z} == {p - 12 for p in range(26, 98, PS.STEP)}
    assert CT.pack_zones("plugins", r["src"]["inst"])["zones"] == z and CT.file_path(z[0]["file"]).exists()
    with pytest.raises(ValueError):
        PS.sample("other.vst3", None, None, "x")


def test_folder_plugins_open_on_windows(tmp_path):
    from app.engine import vstbridge as B

    f = tmp_path / "Hall.vst3" / "Contents" / "x86_64-win" / "Hall.vst3"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"x")
    top = str(tmp_path / "Hall.vst3")
    assert B.binary(top, "win32") == str(f) and B.binary(top, "linux") == top and B.binary(str(f), "win32") == str(f)
