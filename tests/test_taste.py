import importlib

import pytest


@pytest.fixture()
def ts(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    from app.engine.arranger import taste

    importlib.reload(taste)
    return taste


def test_taste_needs_ratings_and_prefers_liked(ts):
    from app.engine import arranger as A

    trap = [A.generate({"preset": "Трап", "seed": s, "seconds": 40}) for s in (1, 2, 3, 4)]
    cine = [A.generate({"preset": "Кіно і трейлер", "seed": s, "seconds": 40}) for s in (1, 2, 3)]
    assert ts.score(trap[3]) is None and ts.summary()["need"] == 3
    for i, sp in enumerate(trap[:3]):
        ts.rate(f"t{i}", sp, 1)
    ts.rate("c0", cine[0], -1)
    s = ts.summary()
    assert s["active"] and s["likes"] == 3 and s["dislikes"] == 1 and s["genres"][0]["likes"] == 3
    assert ts.score(trap[3]) > ts.score(cine[1])
    ts.rate("c0", cine[0], 0)
    assert ts.summary()["ratings"] == 3
    ts.set_on(False)
    assert ts.score(trap[3]) is None
    ts.set_on(True)
    ts.reset()
    assert ts.summary()["ratings"] == 0


def test_generate_best_reports_taste(ts):
    from app.engine.arranger import engine as E

    for i, s in enumerate((5, 6, 7)):
        ts.rate(f"x{i}", E.generate({"preset": "Трап", "seed": s, "seconds": 40}), 1)
    spec = E.generate_best({"preset": "Трап", "seed": 9, "seconds": 40, "quality": "studio"}, audio=False)
    assert "taste" in spec["selection"] and all("taste" in c for c in spec["selection"]["candidates"])
    off = E.generate_best({"preset": "Трап", "seed": 9, "seconds": 40, "quality": "studio", "taste": False}, audio=False)
    assert "taste" not in off["selection"]
