import importlib.util
import json
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from app.engine.arranger import engine as E, originality as O, registry as R

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("registry_server", ROOT / "server" / "registry.py")
SRV = importlib.util.module_from_spec(spec)
spec.loader.exec_module(SRV)


class Net:
    def __init__(self, tmp, monkeypatch):
        self.tmp, self.mp, self.srv = tmp, monkeypatch, None
        self.cert, self.key = tmp / "c.pem", tmp / "k.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "30", "-subj", "/CN=t", "-addext", "subjectAltName=IP:127.0.0.1",
                        "-addext", "keyUsage=critical,digitalSignature,keyCertSign", "-keyout", str(self.key), "-out", str(self.cert)], check=True, capture_output=True)
        self.port = 0
        self.up()
        cfg = tmp / "registry.json"
        cfg.write_text(json.dumps({"url": f"https://127.0.0.1:{self.port}", "cert": self.cert.read_text()}))
        monkeypatch.setattr(R, "CONFIG", cfg)
        monkeypatch.setattr(R, "sync_soon", lambda: None)
        monkeypatch.delenv("INKBEAT_NO_FETCH", raising=False)
        monkeypatch.setenv("no_proxy", "127.0.0.1")
        monkeypatch.setenv("NO_PROXY", "127.0.0.1")
        self.person("a")

    def up(self):
        self.srv = SRV.Server(("127.0.0.1", self.port), SRV.Store(self.tmp / "r.db"), str(self.cert), str(self.key))
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def down(self):
        if self.srv:
            self.srv.shutdown()
            self.srv.server_close()
            self.srv.store.db.close()
            self.srv = None

    def person(self, name):
        self.mp.setattr(R, "state_path", lambda: self.tmp / name / "registry.json")
        R._NET.update(quiet_until=0.0, online=None, songs=None)


@pytest.fixture
def net(tmp_path, monkeypatch):
    if not shutil.which("openssl"):
        pytest.skip("openssl is not installed")
    n = Net(tmp_path, monkeypatch)
    yield n
    n.down()
    R._NET.update(quiet_until=0.0, online=None, songs=None)


def test_queue_waits_for_internet_and_reports_late_match(net):
    song = list(range(100, 160))
    R.remember(song, "Перша")
    assert R.sync() == 1 and R.status()["waiting"] == 0
    assert R.shared([song]) == [0]
    net.person("b")
    assert R.shared([song, list(range(900, 960))]) == [60, 0]
    net.down()
    R.remember(song, "Друга", "p2")
    assert R.sync() == 0 and R.status()["waiting"] == 1 and R.status()["online"] is False
    assert R.shared([song]) is None
    net.up()
    R._NET["quiet_until"] = 0.0
    assert R.sync() == 1
    st = R.status()
    assert st["waiting"] == 0 and st["sent"] == 1 and [x["title"] for x in st["late"]] == ["Друга"]
    R.seen()
    assert R.status()["late"] == [] and R.forget() == 1
    net.person("c")
    assert R.shared([song]) == [60]


def test_creation_avoids_a_melody_someone_already_has(net):
    req = {"preset": "trap", "seconds": 45, "seed": 9, "taste": False}
    first = E.generate_best(req, [], 4, audio=False)
    R.remember(O.fingerprint(first))
    assert R.sync() == 1
    net.person("b")
    other = E.generate_best(req, [], 4, audio=False)
    assert other["seed"] != first["seed"] and other["originality"]["shared"] == 0


def test_shipped_address_is_complete():
    import ssl

    c = json.loads((ROOT / "app" / "engine" / "data" / "registry.json").read_text(encoding="utf-8"))
    assert set(c) == {"url", "cert"} and c["url"].startswith("https://") and "PRIVATE" not in c["cert"]
    assert len(ssl.create_default_context(cadata=c["cert"]).get_ca_certs()) == 1


def test_switch_off_sends_nothing(net):
    R.remember([1, 2, 3])
    R.switch(False)
    R.remember([4, 5, 6])
    assert R.status()["waiting"] == 0 and R.sync() == 0 and R.shared([[1, 2, 3]]) is None and net.srv.store.songs() == 0


def test_server_rejects_bad_input_and_keeps_limits(tmp_path, monkeypatch):
    st = SRV.Store(tmp_path / "x.db")
    me = "a" * 32
    for path, d in (("/v1/add", {"id": "x", "items": []}), ("/v1/add", {"id": me, "items": [{"uid": "b" * 32, "grams": [-1]}]}), ("/v1/check", {"id": me, "sets": [["x"]]}),
                    ("/v1/check", {"id": me, "sets": [[True]]}), ("/v1/check", []), ("/nope", {"id": me})):
        with pytest.raises(SRV.Bad):
            SRV.answer(st, path, d)
    monkeypatch.setattr(SRV, "PER_DAY", 2)
    got = SRV.answer(st, "/v1/add", {"id": me, "items": [{"uid": f"{i:032x}", "grams": [i]} for i in range(5)]})
    assert len(got["saved"]) == 2 and st.songs() == 2
    assert len(SRV.answer(st, "/v1/add", {"id": me, "items": [{"uid": f"{0:032x}", "grams": [0]}]})["saved"]) == 1
    SRV.backup(tmp_path / "x.db", tmp_path / "bk")
    assert SRV.Store(next((tmp_path / "bk").glob("*.db"))).songs() == 2
