import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["HOME"] = os.environ.get("INKBEAT_TEST_HOME") or tempfile.mkdtemp(prefix="inkbeat_recovery_")
os.environ["USERPROFILE"] = os.environ["HOME"]

HOST = {"Host": "127.0.0.1:47800"}
OWN = {**HOST, "Origin": "http://127.0.0.1:47800", "Sec-Fetch-Site": "same-origin"}


def _mix(n):
    return {"tracks": {f"t{i}": {"vol": -i} for i in range(n)}, "gens": [], "master": {"vol": 0}}


def test_write_json_is_atomic_and_leaves_no_temp(tmp_path):
    from app.engine.jsonio import read_json, write_json

    f = tmp_path / "a.json"
    for i in range(5):
        write_json(f, {"i": i})
    assert read_json(f) == {"i": 4}
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_prev_rotation_and_damage_recovery(tmp_path, monkeypatch):
    from app.engine import recovery as RC

    RC.save_mix(tmp_path, _mix(1))
    assert not (tmp_path / "mix.prev.json").exists()
    RC.save_mix(tmp_path, _mix(2))
    assert json.loads((tmp_path / "mix.prev.json").read_text())["tracks"].keys() == {"t0"}
    RC.save_mix(tmp_path, _mix(3))
    assert len(json.loads((tmp_path / "mix.prev.json").read_text())["tracks"]) == 1
    monkeypatch.setattr(RC, "PREV_EVERY", 0.0)
    RC.save_mix(tmp_path, _mix(4))
    assert len(json.loads((tmp_path / "mix.prev.json").read_text())["tracks"]) == 3
    assert len(RC.load_mix(tmp_path)["tracks"]) == 4

    (tmp_path / "mix.json").write_bytes(b'{"tracks": {"t0": {"vol"')
    mix = RC.load_mix(tmp_path)
    assert len(mix["tracks"]) == 3
    assert len(json.loads((tmp_path / "mix.json").read_text())["tracks"]) == 3
    info = RC.info(tmp_path)
    assert info["events"][0]["kind"] == "damaged" and info["events"][0]["source"] == "prev"
    assert len(info["damaged"]) == 1 and (tmp_path / "recovery" / info["damaged"][0]).read_bytes().startswith(b'{"tracks"')
    RC.ack(tmp_path)
    assert RC.info(tmp_path)["events"] == []
    assert RC.remove_damaged(tmp_path, info["damaged"][0]) and RC.info(tmp_path)["damaged"] == []
    assert not RC.remove_damaged(tmp_path, "../mix.json") and (tmp_path / "mix.json").exists()


def test_damage_without_prev_uses_latest_snapshot(tmp_path):
    from app.engine import extras as X
    from app.engine import recovery as RC

    (tmp_path / "project.json").write_text("{}")
    RC.save_mix(tmp_path, _mix(2))
    X.snapshot(tmp_path, "Перед зведенням")
    (tmp_path / "mix.json").write_bytes(b"")
    mix = RC.load_mix(tmp_path)
    assert len(mix["tracks"]) == 2
    ev = RC.info(tmp_path)["events"][0]
    assert ev["source"] == "snapshot" and ev["label"] == "Перед зведенням"


def test_damage_with_nothing_to_restore_keeps_file(tmp_path):
    from app.engine import recovery as RC

    (tmp_path / "mix.json").write_bytes(b"\x00\x01garbage")
    assert RC.load_mix(tmp_path) is None
    assert not (tmp_path / "mix.json").exists()
    info = RC.info(tmp_path)
    assert info["events"][0]["source"] is None and len(info["damaged"]) == 1
    assert (tmp_path / "recovery" / info["damaged"][0]).read_bytes() == b"\x00\x01garbage"
    (tmp_path / "mix.broken-1.json").write_text("x")
    assert "mix.broken-1.json" in RC.info(tmp_path)["damaged"]
    assert RC.remove_damaged(tmp_path, "mix.broken-1.json") and not (tmp_path / "mix.broken-1.json").exists()
    assert RC.load_mix(tmp_path / "missing") is None


def test_restore_prev_makes_snapshot_first(tmp_path, monkeypatch):
    from app.engine import extras as X
    from app.engine import recovery as RC

    (tmp_path / "project.json").write_text("{}")
    monkeypatch.setattr(RC, "PREV_EVERY", 0.0)
    RC.save_mix(tmp_path, _mix(1))
    RC.save_mix(tmp_path, _mix(5))
    assert RC.restore_prev(tmp_path)
    assert len(RC.load_mix(tmp_path)["tracks"]) == 1
    snaps = X.snapshots(tmp_path)
    assert snaps and snaps[0]["label"] == "Перед відновленням" and snaps[0]["stats"]["tracks"] == 5
    assert not RC.restore_prev(tmp_path / "nope")


def test_api_roundtrip():
    from app.engine import extras as X
    from app.server import app

    pid = X.create_empty("Відновлення", 120, 4, 0, "major", 4)
    c = app.test_client()
    c.get("/", headers=HOST)
    assert c.post(f"/api/project/{pid}/mix", data="[1,2]", headers=OWN, content_type="application/json").status_code == 400
    assert c.post(f"/api/project/{pid}/mix", data="{bad", headers=OWN, content_type="application/json").status_code == 400
    assert c.post(f"/api/project/{pid}/mix", json=_mix(2), headers=OWN).get_json()["ok"]
    assert c.get(f"/api/project/{pid}/mix", headers=OWN).get_json()["tracks"].keys() == {"t0", "t1"}
    r = c.post(f"/api/project/{pid}/snapshots", json={"label": "Незбережені зміни", "mix": _mix(7)}, headers=OWN)
    assert r.status_code == 200
    snaps = c.get(f"/api/project/{pid}/snapshots", headers=OWN).get_json()
    mine = [x for x in snaps if x["label"] == "Незбережені зміни"]
    assert len(mine) == 1 and mine[0]["stats"]["tracks"] == 7
    assert c.get(f"/api/project/{pid}/mix", headers=OWN).get_json()["tracks"].keys() == {"t0", "t1"}
    from app.engine import project as P

    d = P.workspace() / pid
    (d / "mix.json").write_text("{oops")
    j = c.get(f"/api/project/{pid}/mix", headers=OWN).get_json()
    assert isinstance(j, dict)
    info = c.get(f"/api/project/{pid}/recovery", headers=OWN).get_json()
    assert info["events"] and info["damaged"]
    assert c.post(f"/api/project/{pid}/recovery/ack", headers=OWN).get_json()["ok"]
    assert c.get(f"/api/project/{pid}/recovery", headers=OWN).get_json()["events"] == []
    name = info["damaged"][0]
    assert c.delete(f"/api/project/{pid}/recovery/damaged/{name}", headers=OWN).get_json()["ok"]
    r = c.post(f"/api/project/{pid}/recovery/restore-prev", headers=OWN)
    assert r.status_code in (200, 404)


def test_ui_wiring():
    ui = ROOT / "app" / "ui"
    idx = (ui / "index.html").read_text(encoding="utf-8")
    assert idx.index("/ui/studio.js") < idx.index("/ui/recovery.js") < idx.index("/ui/tasks.js")
    editor = (ui / "editor.js").read_text(encoding="utf-8")
    assert "recMarkDirty()" in editor and "mixSync(pid)" in editor
    for f in ["editor.js", "studio.js", "bg.js"]:
        assert '/mix`, { method: "POST"' not in (ui / f).read_text(encoding="utf-8")
    js = (ui / "recovery.js").read_text(encoding="utf-8")
    assert "//" not in js.replace("://", "") and "/*" not in js
    assert "Центр відновлення…" in (ui / "layout.js").read_text(encoding="utf-8")


def test_no_duplicate_top_level_bindings_in_ui():
    import re
    from collections import Counter

    names = Counter()
    for f in (ROOT / "app" / "ui").glob("*.js"):
        if f.name.startswith("i18n"):
            continue
        for m in re.finditer(r"^(?:const|let|class)\s+([A-Za-z_$][\w$]*)", f.read_text(encoding="utf-8"), re.M):
            names[m.group(1)] += 1
    assert [n for n, c in names.items() if c > 1] == []
