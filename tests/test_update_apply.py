import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
HOST = {"Host": "127.0.0.1:8760"}
OWN = dict(HOST, Origin="http://127.0.0.1:8760")


def tree(ver):
    return {"run.py": f"run {ver}", "requirements.txt": "numpy", "app/server.py": f"server {ver}", "app/bin/inkbeat-play.exe": f"player {ver}",
            "app/engine/project.py": f'VERSION = "{ver}"\n', "app/engine/zz.py": f"zz {ver}", "app/manifest.json": f"manifest {ver}"}


@pytest.fixture()
def up(tmp_path, monkeypatch):
    from app.engine import updater as U

    root = tmp_path / "root"
    for k, v in tree("1.0.0").items():
        (root / k).parent.mkdir(parents=True, exist_ok=True)
        (root / k).write_text(v, encoding="utf-8")
    z = tmp_path / "u.zip"
    with zipfile.ZipFile(z, "w") as f:
        for k, v in dict(tree("2.0.0"), **{"app/engine/new.py": "new"}).items():
            f.writestr("InkBeat/" + k, v)
    monkeypatch.setattr(U, "ROOT", root)
    monkeypatch.setattr(U, "TMP", tmp_path / "tmp")
    monkeypatch.setattr(U.time, "sleep", lambda s: None)
    return U, root, z


def read(root):
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file() and ".backup" not in p.parts}


def test_running_player_does_not_stop_the_update(up, monkeypatch):
    U, root, z = up
    real = os.replace
    exe = root / "app" / "bin" / "inkbeat-play.exe"

    def replace(a, b):
        if Path(b) == exe and exe.exists():
            raise PermissionError(13, "locked", str(b))
        return real(a, b)

    monkeypatch.setattr(U.os, "replace", replace)
    assert U.apply_zip(z)["new"] == "2.0.0"
    got = read(root)
    assert all(got[k] == v for k, v in tree("2.0.0").items()) and got["app/engine/new.py"] == "new"
    assert any(U.OLD in k for k in got) and not any(".new-" in k for k in got)
    assert U.sweep(root) == 1 and not any(U.OLD in k for k in read(root))


def test_failed_update_returns_the_previous_version(up, monkeypatch):
    U, root, z = up
    exe = root / "app" / "bin" / "inkbeat-play.exe"
    real = os.replace

    def replace(a, b):
        if Path(b) == exe:
            raise PermissionError(13, "locked", str(b))
        return real(a, b)

    def rename(a, b):
        raise PermissionError(13, "locked", str(a))

    monkeypatch.setattr(U.os, "replace", replace)
    monkeypatch.setattr(U.os, "rename", rename)
    with pytest.raises(RuntimeError, match="Попередню версію збережено"):
        U.apply_zip(z)
    assert read(root) == tree("1.0.0")


def test_version_and_manifest_are_written_last(up, monkeypatch):
    U, root, z = up
    seen = []
    real = U._put
    monkeypatch.setattr(U, "_put", lambda a, b, *k: (seen.append(b.relative_to(root).as_posix()), real(a, b, *k)))
    U.apply_zip(z)
    assert seen[-2:] == ["app/engine/project.py", "app/manifest.json"] and "requirements.txt" not in seen


@pytest.mark.skipif(sys.platform != "win32", reason="лише Windows")
def test_really_running_exe_is_replaced_on_windows(up):
    U, root, z = up
    exe = root / "app" / "bin" / "inkbeat-play.exe"
    shutil.copy2(Path(os.environ["SystemRoot"]) / "System32" / "ping.exe", exe)
    proc = subprocess.Popen([str(exe), "-n", "60", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        U.apply_zip(z)
        assert exe.read_text(encoding="utf-8") == "player 2.0.0" and proc.poll() is None
    finally:
        proc.kill()
        proc.wait()


def test_interface_settings_survive_another_port(tmp_path, monkeypatch):
    import app.server as SV

    monkeypatch.setattr(SV, "UI_STATE", tmp_path / "ui.json")
    c = SV.app.test_client()
    c.get("/", headers=HOST)
    assert c.get("/api/ui_state", headers=OWN).get_json() == {"stamp": 0, "keys": {}}
    body = {"stamp": 5, "keys": {"inkbeat.ui": json.dumps({"wizDone": True}), "other": "x", "inkbeat.bad": 3}}
    assert c.post("/api/ui_state", json=body, headers=OWN).get_json()["ok"]
    assert c.get("/api/ui_state", headers=OWN).get_json() == {"stamp": 5.0, "keys": {"inkbeat.ui": body["keys"]["inkbeat.ui"]}}
    html = (ROOT / "app" / "ui" / "index.html").read_text(encoding="utf-8")
    assert html.index("/ui/uistate.js") < html.index("inkbeat.lang") < html.index("/ui/layout.js")
