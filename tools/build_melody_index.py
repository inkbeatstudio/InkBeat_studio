import pickle
import re
import sys
from pathlib import Path

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.engine.arranger import originality as O


def read(path, want):
    mid = mido.MidiFile(str(path))
    names = [next((m.name for m in t if m.type == "track_name"), "").strip().upper() for t in mid.tracks]
    rows = [t for t, n in zip(mid.tracks, names) if n == want] if want else mid.tracks
    out = []
    for t in rows:
        at = 0
        for m in t:
            at += m.time
            if m.type == "note_on" and m.velocity:
                out.append([at / mid.ticks_per_beat, m.note])
    return out


def main():
    values, songs = set(), 0
    for arg in sys.argv[1:]:
        if arg.endswith(".pkl"):
            for s in pickle.load(open(arg, "rb")):
                g = O.grams([[a / 4, p + s["tonic"]] for a, _, p in s["mel"]])
                if g:
                    songs += 1
                    values.update(g)
            continue
        folder, _, want = arg.partition("=")
        for f in sorted(Path(folder).rglob("*.mid")):
            if re.search(r"versions", str(f)):
                continue
            try:
                g = O.grams(read(f, want.upper() or None))
            except Exception:
                continue
            if g:
                songs += 1
                values.update(g)
    O.save(values, songs)
    print(songs, len(values), O.INDEX.stat().st_size)


if __name__ == "__main__":
    main()
