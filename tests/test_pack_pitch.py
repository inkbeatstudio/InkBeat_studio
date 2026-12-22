import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_vsco_and_bass_roots_match_sounding_pitch():
    from app.engine import content as CT

    man = {(p["id"], i["id"]): i for p in CT.manifest()["packs"] for i in p["instruments"]}
    cello = man[("vsco_strings", "vc_sus")]
    assert any(z["root"] == 57 and z["path"].endswith("susvib_A2_v3_1.wav") for z in cello["zones"])
    tuba = man[("vsco_brass", "tuba")]
    assert any(z["root"] == 46 and "Tuba3_sus_A#1_v2" in z["path"] for z in tuba["zones"])
    harp = man[("vsco_strings", "harp")]
    assert any(z["root"] == 65 and z["path"].endswith("KSHarp_F4_mf.wav") for z in harp["zones"])
    blue = man[("blackbluebass", "blue")]
    assert any(z["root"] == 26 and z["path"].endswith("babyblue_d2_f_rr1.wav") for z in blue["zones"])
    for key in [("vsco_strings", "vc_sus"), ("blackbluebass", "blue"), ("vsco_brass", "horn")]:
        zs = man[key]["zones"]
        assert all(z["lo"] <= z["root"] + 24 and z["hi"] >= z["root"] - 24 for z in zs)


def test_installed_pack_rezones_without_download(tmp_path, monkeypatch):
    from app.engine import content as CT

    monkeypatch.setattr(CT, "library_root", lambda: tmp_path)
    p = CT._pack("vsco_perc")
    d = tmp_path / "vsco_perc"
    for inst in p["instruments"]:
        od = d / inst["id"]
        od.mkdir(parents=True)
        zones = [{"file": f"pack:vsco_perc/{inst['id']}/z{k}.wav", "lo": z["lo"] - 12, "hi": z["hi"] - 12, "root": z["root"] - 12, "vlo": z["vlo"], "vhi": z["vhi"]}
                 for k, z in enumerate(inst["zones"])]
        (od / "zones.json").write_text(json.dumps({"src": {"kind": "pack", "pack": "vsco_perc", "inst": inst["id"]}, "zones": zones}), encoding="utf-8")
    (d / "installed.json").write_text(json.dumps({"rev": int(p["rev"]) - 1, "insts": [i["id"] for i in p["instruments"]], "sha": p["source"]["sha"]}), encoding="utf-8")
    old = json.loads((d / "marimba" / "zones.json").read_text(encoding="utf-8"))["zones"]
    mix = {"tracks": {"t1": {"inst": {"type": "multi", "src": {"kind": "pack", "pack": "vsco_perc", "inst": "marimba"}, "zones": [dict(z) for z in old]}}}}
    assert CT.outdated("vsco_perc") is False
    z = CT.pack_zones("vsco_perc", "marimba")["zones"]
    want = [x["root"] for x in next(i for i in p["instruments"] if i["id"] == "marimba")["zones"]]
    assert [x["root"] for x in z] == want
    assert json.loads((d / "installed.json").read_text(encoding="utf-8"))["rev"] == p["rev"]
    assert CT.refresh_mix(mix) > 0
    assert [x["root"] for x in mix["tracks"]["t1"]["inst"]["zones"]] == want
    assert CT.refresh_mix(mix) == 0
