import argparse
import bisect
import io
import math
import multiprocessing as mp
import pickle
import statistics
import sys
import tarfile
from pathlib import Path

import mido
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
TEMPL = {"maj": (0, 4, 7), "min": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10), "sus4": (0, 5, 7), "dim": (0, 3, 6)}
QUAL = list(TEMPL)
PRIOR = {"maj": 0.06, "min": 0.06, "7": 0.0, "maj7": 0.0, "min7": 0.01, "sus4": -0.05, "dim": -0.06}
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
STATES = [(r, q) for r in range(12) for q in QUAL]
MASK = np.zeros((len(STATES), 12), np.float32)
for _i, (_r, _q) in enumerate(STATES):
    for _x in TEMPL[_q]:
        MASK[_i, (_r + _x) % 12] = 1
SIZE = MASK.sum(1)


def find_key(h):
    best = None
    for t in range(12):
        x = np.roll(h, -t)
        for mode, prof in (("major", MAJ), ("minor", MIN)):
            c = float(np.corrcoef(x, prof)[0, 1])
            if best is None or c > best[0]:
                best = (c, t, mode)
    return best


def find_chords(chroma, bass):
    n = len(chroma)
    e = chroma / np.maximum(1e-6, chroma.sum(1, keepdims=True))
    inside = e @ MASK.T
    cover = (np.minimum(e[:, None, :] * 4, 1) * MASK[None]).sum(2) / SIZE[None]
    s = inside + 0.45 * cover + np.array([PRIOR[q] for _, q in STATES])[None]
    b = bass / np.maximum(1e-6, bass.sum(1, keepdims=True))
    s += 0.35 * b[:, [r for r, _ in STATES]]
    s[chroma.sum(1) < 1e-6] = 0
    pen = np.full(n, 0.28)
    pen[::2] = 0.14
    best = s[0].copy()
    back = np.zeros((n, len(STATES)), int)
    for i in range(1, n):
        j = int(best.argmax())
        jump = best[j] - pen[i]
        stay = best >= jump
        back[i] = np.where(stay, np.arange(len(STATES)), j)
        best = np.where(stay, best, jump) + s[i]
    k = int(best.argmax())
    out = [k]
    for i in range(n - 1, 0, -1):
        k = int(back[i][k])
        out.append(k)
    return out[::-1]


def finish(mel, rest, bars, domain, key=None, chords=None):
    if bars < 8 or len(mel) < 24:
        return None
    h = np.zeros(12)
    for a, d, p in mel + rest:
        h[p % 12] += d
    if key is None:
        c, tonic, mode = find_key(h)
        if c < 0.6:
            return None
    else:
        tonic, mode = key
    if chords is None:
        cr, bs = np.zeros((bars * 2, 12), np.float32), np.zeros((bars * 2, 12), np.float32)
        low = {}
        for a, d, p in rest:
            for k in range(a // 8, min(bars * 2, (a + d - 1) // 8 + 1)):
                w = min(a + d, k * 8 + 8) - max(a, k * 8)
                cr[k, p % 12] += w
                if k not in low or p < low[k][0]:
                    low[k] = (p, w)
        for a, d, p in mel:
            for k in range(a // 8, min(bars * 2, (a + d - 1) // 8 + 1)):
                cr[k, p % 12] += 0.4 * (min(a + d, k * 8 + 8) - max(a, k * 8))
        for k, (p, w) in low.items():
            bs[k, p % 12] += w
        chords = [((STATES[i][0] - tonic) % 12, QUAL.index(STATES[i][1])) for i in find_chords(cr, bs)]
    return {"mel": [(a, d, p - tonic) for a, d, p in mel], "chords": chords, "mode": int(mode == "minor"), "tonic": tonic, "bars": bars, "dom": domain}


def skyline(notes):
    best = {}
    for a, d, p in notes:
        if a not in best or p > best[a][1]:
            best[a] = (d, p)
    st = sorted(best)
    out = []
    for i, s in enumerate(st):
        d, p = best[s]
        if i + 1 < len(st):
            d = min(d, st[i + 1] - s)
        if out and out[-1][0] + out[-1][1] > s:
            out[-1] = (out[-1][0], s - out[-1][0], out[-1][2])
        out.append((s, max(1, d), p))
    return out


def pdmx(args):
    raw, sung, dom = args
    try:
        m = mido.MidiFile(file=io.BytesIO(raw))
        q = m.ticks_per_beat / 4
        tracks, lyr = [], []
        for tr in m.tracks:
            t, on, out, words = 0, {}, [], 0
            for x in tr:
                t += x.time
                if x.type == "time_signature" and (x.numerator, x.denominator) != (4, 4):
                    return None
                if x.type == "lyrics":
                    words += 1
                elif x.type == "note_on" and x.velocity and x.channel != 9:
                    on.setdefault(x.note, t)
                elif x.type in ("note_off", "note_on") and x.note in on:
                    a = on.pop(x.note)
                    s = int(round(a / q))
                    if abs(a / q - s) > 0.2:
                        continue
                    out.append((s, max(1, int(round((t - a) / q))), x.note))
            if out:
                tracks.append(out)
                lyr.append(words)
        if not tracks or sum(map(len, tracks)) > 8000:
            return None
        k = int(np.argmax(lyr)) if sung and max(lyr) > 10 else 0
        mel = skyline(tracks[k])
        med = statistics.median(p for _, _, p in mel)
        if not 55 <= med <= 88:
            return None
        chosen = {(a, p) for a, _, p in mel}
        rest = [n for i, tr in enumerate(tracks) for n in tr if i != k or (n[0], n[2]) not in chosen]
        bars = (max(a + d for a, d, _ in mel) + 15) // 16
        if len(rest) < 0.4 * len(mel) or bars > 400:
            return None
        return finish(mel, rest, bars, dom)
    except Exception:
        return None


def pop909(d):
    import build_pop_model as B

    try:
        s = B.load(Path(d))
        if not s:
            return None
        mel = skyline([(int(round(b * 4)), max(1, int(round(l * 4))), p) for b, l, p, _ in s["MELODY"] if b >= 0])
        bars = s["bars"]
        ch = []
        prev = (0, 0)
        for i in range(bars * 2):
            c = B.chord_of(s, i * 2)
            if c:
                prev = ((c[0] - s["tonic"]) % 12, QUAL.index({"m": "min", "dim": "dim", "sus": "sus4"}.get(c[3], "maj")))
            ch.append(prev)
        return finish(mel, [], bars, 0, (s["tonic"], s["mode"]), ch)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    ap.add_argument("--tar")
    ap.add_argument("--pop909")
    ap.add_argument("--out", required=True)
    A = ap.parse_args()
    out = []
    with mp.Pool() as pool:
        if A.pop909:
            for r in pool.imap(pop909, sorted(str(x) for x in Path(A.pop909).iterdir() if x.is_dir()), 8):
                if r:
                    out.append(r)
            print("POP909", len(out), flush=True)
        if A.tar:
            import pandas as pd

            t = pd.read_csv(A.csv, low_memory=False)
            t = t[t["subset:no_license_conflict"] & t["subset:deduplicated"] & t["subset:all_valid"]]
            t = t[(t["n_notes"] >= 40) & (t["n_notes"] < 8000)]
            info = {}
            for f, sung, g, r in zip(t["mid"], t["has_lyrics"], t["genres"].fillna(""), t["is_rated"]):
                pop = any(x in g for x in ("pop", "rock", "rbfunksoul", "hiphop", "electronic", "metal", "reggae", "jazz", "blues", "disco"))
                if pop:
                    info[f[2:]] = (bool(sung), 1)
                elif sung and "classical" not in g:
                    info[f[2:]] = (True, 2)
                elif any(x in g for x in ("folk", "country", "soundtrack", "worldmusic")):
                    info[f[2:]] = (bool(sung), 3)
                elif not g:
                    info[f[2:]] = (False, 3)

            def feed():
                with tarfile.open(A.tar) as tf:
                    for m in tf:
                        k = m.name[2:] if m.name.startswith("./") else m.name
                        if m.isfile() and k in info and m.size < 400_000:
                            yield (tf.extractfile(m).read(), *info[k])

            print("PDMX", len(info), flush=True)
            for r in pool.imap_unordered(pdmx, feed(), 64):
                if r:
                    out.append(r)
    print(len(out), [sum(x["dom"] == k for x in out) for k in range(4)], "нот", sum(len(x["mel"]) for x in out))
    pickle.dump(out, open(A.out, "wb"))


if __name__ == "__main__":
    main()
