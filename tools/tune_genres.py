import argparse
import io
import json
import multiprocessing as mp
import pickle
import re
import statistics
import sys
import tarfile
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tune_data as TD

GROUPS = {"pop": ("Pop", "pop"), "rock": ("Rock", "rock", "classic-rock", "alternative"), "indie": ("indie",), "punk": ("Punk", "punk", "hardcore"), "metal": ("Metal", "metal"), "country": ("Country", "country"), "folk": ("Folk", "folk", "acoustic"),
          "rnb": ("RnB", "rnb"), "soul": ("soul", "funk"), "rap": ("Rap", "rap", "hip-hop"), "house": ("house",), "techno": ("techno", "electro"), "trance": ("trance",), "dance": ("dance",), "electronic": ("Electronic", "electronic", "electronica"),
          "latin": ("Latin",), "reggae": ("Reggae", "reggae"), "jazz": ("Jazz", "jazz"), "blues": ("Blues", "blues"), "chill": ("New-Age", "chillout", "chill", "downtempo", "lounge", "ambient"), "soundtrack": ("soundtrack",), "love": ("love", "sad")}
VOICE = re.compile(r"melod|vocal|voice|vox|sing|lead|voc\b", re.I)
WRONG = re.compile(r"back|harm|choir|bass|drum|guit.*rh|2nd|low", re.I)


def roll(z, i):
    n = f"pianoroll_{i}_csc_"
    from scipy.sparse import csc_matrix

    return csc_matrix((z[n + "data"], z[n + "indices"], z[n + "indptr"]), shape=z[n + "shape"])


def notes(m):
    out = []
    m = m.tocsc()
    for p in range(m.shape[1]):
        r = np.sort(m.indices[m.indptr[p]:m.indptr[p + 1]])
        if not r.size:
            continue
        cut = np.flatnonzero(np.diff(r) > 1)
        for a, b in zip(np.r_[r[0], r[cut + 1]], np.r_[r[cut], r[-1]]):
            out.append((int(round(a / 6)), max(1, int(round((b + 1 - a) / 6))), p))
    return out


def one(args):
    name, raw = args
    try:
        z = np.load(io.BytesIO(raw), allow_pickle=False)
        info = json.loads(z["info.json"])
        tr = []
        for k, t in info.items():
            if not k.isdigit() or t["is_drum"]:
                continue
            r = notes(roll(z, int(k)))
            if r:
                tr.append((t.get("name") or "", int(t["program"]), r))
        if len(tr) < 2:
            return None
        end = max(a + d for _, _, r in tr for a, d, _ in r)
        cands = []
        for i, (nm, pg, r) in enumerate(tr):
            on = {}
            for a, d, p in r:
                on[a] = on.get(a, 0) + 1
            mono = sum(v == 1 for v in on.values()) / len(on)
            med = statistics.median(p for _, _, p in r)
            bars = len({a // 16 for a in on})
            if mono < 0.8 or not 53 <= med <= 88 or bars < 14 or len(on) < 50:
                continue
            named = bool(VOICE.search(nm)) and not WRONG.search(nm)
            sc = 3 * named + bars * 16 / end + 0.6 * (pg in range(64, 88)) + 0.3 * (pg in (52, 53, 54)) - 0.5 * bool(WRONG.search(nm)) - 0.02 * abs(med - 68)
            cands.append((sc, i))
        if not cands or max(cands)[0] < 1.0:
            return None
        k = max(cands)[1]
        mel = TD.skyline(tr[k][2])
        rest = [n for i, t in enumerate(tr) if i != k for n in t[2]]
        s = TD.finish(mel, rest, min(300, (end + 15) // 16), 1)
        return s and dict(s, id=name)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tar")
    ap.add_argument("labels")
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    tags = defaultdict(set)
    for g, names in GROUPS.items():
        for n in names:
            for src in ("tagtraum", "lastfm"):
                f = Path(A.labels) / src / f"id_list_{n}.txt"
                if f.exists():
                    for x in f.read_text().split():
                        tags[x].add(g)

    def feed():
        with tarfile.open(A.tar) as t:
            for m in t:
                if m.name.endswith(".npz"):
                    tid = m.name.split("/")[-2]
                    if tid in tags:
                        yield tid, t.extractfile(m).read()

    out = []
    with mp.Pool(2) as p:
        for r in p.imap_unordered(one, feed(), 16):
            if r:
                r["tags"] = sorted(tags[r["id"]])
                out.append(r)
                if len(out) % 500 == 0:
                    print(len(out), flush=True)
    pickle.dump(out, open(A.out, "wb"))
    print(len(out), {g: sum(g in s["tags"] for s in out) for g in GROUPS})


if __name__ == "__main__":
    main()
