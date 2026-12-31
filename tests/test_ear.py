from pathlib import Path

from app.engine import ear as EA, living as LV
from app.engine.arranger import engine as E


def test_without_the_module_nothing_changes():
    assert not EA.ready() and EA.judge(["a.wav"]) is None and EA.compare([{}, {}]) is None
    a = E.generate_best({"profile": "trap", "seconds": 40, "seed": 5}, candidates=2)
    assert "ear" not in a["selection"]


def test_the_listener_moves_the_choice(monkeypatch):
    seen = []

    def compare(specs, cancel=None, step=None):
        seen.extend(s["seed"] for s in specs)
        return [{"joy": 8.0 if i == len(specs) - 1 else 6.5, "clean": 8.0, "useful": 8.0} for i in range(len(specs))]

    monkeypatch.setattr(EA, "ready", lambda: True)
    monkeypatch.setattr(EA, "compare", compare)
    a = E.generate_best({"profile": "trap", "seconds": 40, "seed": 5}, candidates=4)
    assert len(seen) == 4 and a["seed"] == seen[-1] and len(a["selection"]["ear"]) == 4
    monkeypatch.setattr(EA, "compare", lambda *x, **k: None)
    assert "ear" not in E.generate_best({"profile": "trap", "seconds": 40, "seed": 5}, candidates=2)["selection"]


def test_points_are_limited_and_centred():
    p = EA.points([{"joy": 9, "clean": 9}, {"joy": 3, "clean": 3}, {"joy": 6, "clean": 6}])
    assert p == [round(EA.WEIGHT * EA.SPAN, 4), -round(EA.WEIGHT * EA.SPAN, 4), 0.0]


def test_live_takes_use_the_listener(monkeypatch):
    monkeypatch.setattr(LV, "_timbre", lambda f: [0.0, 0.05])
    monkeypatch.setattr(EA, "judge", lambda f: [{"joy": 8.0, "clean": 8.0}, {"joy": 7.0, "clean": 7.0}])
    a, b = LV.listen([Path("a"), Path("b")])
    assert a > b
    monkeypatch.setattr(EA, "judge", lambda f: None)
    assert LV.listen([Path("a"), Path("b")]) == [0.0, 0.05]
