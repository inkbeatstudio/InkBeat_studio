import sys
from pathlib import Path

import numpy as np

from app.engine import cleanup
from app.engine.transcribe import Note

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


def test_bass_octave_pick_follows_confidence():
    a = [Note(0.0, 0.2, 33, 0.5), Note(0.01, 0.2, 45, 0.8), Note(0.3, 0.5, 33, 0.8), Note(0.31, 0.5, 45, 0.5)]
    out = cleanup.monophonize(a, 0.05, prefer_low=True)
    assert [n.pitch for n in out] == [45, 33]
    same = cleanup.monophonize([Note(0.0, 0.2, 33, 0.6), Note(0.01, 0.2, 45, 0.6)], 0.05, prefer_low=True)
    assert [n.pitch for n in same] == [33]


def test_bass_onsets_pulled_to_attack():
    ons = np.array([0.0, 1.0, 2.0])
    late = [Note(1.15, 1.5, 36, 0.7), Note(2.05, 2.4, 36, 0.7)]
    bass = cleanup.process_track([Note(n.start, n.end, n.pitch, n.amp) for n in late], "bass", True, 0.07, 1, ons)
    assert [round(n.start, 3) for n in bass] == [1.0, 2.0]
    lead = cleanup.process_track([Note(n.start, n.end, n.pitch, n.amp) for n in late], "lead", True, 0.09, 1, ons)
    assert round(lead[0].start, 3) == 1.15


def test_note_matching_metric():
    import reconstruction_eval as R

    ref = [(0.0, 0.5, 60), (0.5, 1.0, 62), (1.0, 1.5, 64)]
    est = [(0.02, 0.52, 60), (0.56, 1.0, 62), (1.0, 2.0, 64), (1.0, 1.5, 67)]
    on = R.prf(ref, est)
    assert on["matched"] == 2 and on["ref"] == 3 and on["est"] == 4
    off = R.prf(ref, est, True)
    assert off["matched"] == 1
    assert R.prf(ref, ref)["f1"] == 1.0 and R.prf(ref, [])["f1"] == 0.0
