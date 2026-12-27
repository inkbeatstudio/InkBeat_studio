import argparse
import bisect
import collections
import csv
import glob
import json
import math
import re
import statistics
from pathlib import Path

import mido

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "genre_model.json"
BASE = ROOT / "app" / "engine" / "data" / "pop_model.json"
NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)
HELD = 7
TESTING = [False]
Counter = collections.Counter

KINDS = [("prechorus", "prechorus"), ("prever", "prechorus"), ("postchorus", "postchorus"), ("chorus", "chorus"), ("refrain", "chorus"), ("verse", "verse"), ("rap", "verse"), ("intro", "intro"),
         ("fadein", "intro"), ("outro", "outro"), ("fadeout", "outro"), ("bridge", "bridge"), ("breakdown", "breakdown"), ("build", "prechorus"), ("bre", "breakdown"), ("quiet", "breakdown"),
         ("inst", "inst"), ("solo", "bridge"), ("gtr", "inst"), ("mainriff", "inst")]
FORM_FAM = {"Pop": "pop", "Pop-Rock": "pop", "Hip-Hop": "hiphop", "Dance/Electronic": "dance", "Country": "country", "Rock": "rock", "Alternative": "rock", "Classic Rock": "rock", "Grunge": "rock",
            "Indie Rock": "rock", "Punk": "rock", "Metal": "metal", "Prog": "metal", "R&B": "rnb", "Reggaeton": "latin", "Funk/Disco": "dance"}
DANCE = {"chorus": "drop", "postchorus": "drop", "prechorus": "build", "verse": "breakdown", "bridge": "breakdown", "inst": "drop"}

IREAL = {"pop": r"^(Pop|Rock Pop|Pop Rock|Medium Pop|Even 8ths|Even 8th's)$", "ballad": r"^(Pop Ballad|Rock Ballad|Ballad Even|Soul Ballad|Gospel Ballad|Balada|Slow Rock)$",
         "rock": r"^(Rock|Medium Rock|Funk Rock)$", "soul": r"^(Soul|R'n'B|RnB|Funk|Fusion|Smooth.*)$", "jazz": r"^(Medium Swing|Ballad|Slow Swing|Medium Up Swing|Jazz)$",
         "bossa": r"^(Bossa Nova|Samba|Latin|Bolero|Choro|Slow Bossa)$", "reggae": r"^(Reggae|Afro|Calypso|Ska)$", "folk": r"^(Country|Folk Rock|Pop - Country|Folk|Pop - Bluegrass)$", "disco": r"^(Disco|Funk|Dance.*)$",
         "tango": r"^(Tango|Danse.*|Chansons Fr|Bolero)$", "blues": r"^(Blues|Medium Blues|Slow Blues|Shuffle)$"}

GENRE_MEL = {"rock": {"rock", "metal"}, "soul": {"rbfunksoul"}, "jazz": {"jazz", "blues"}, "folk": {"folk", "country"}, "edm": {"electronic", "disco"}, "hiphop": {"hiphop"}, "world": {"worldmusic", "reggaeska"}, "pop": {"pop"}}
GENRE_BASS = {"rock": {"rock", "metal"}, "soul": {"rbfunksoul", "disco"}, "jazz": {"jazz", "blues"}, "pop": {"pop", "country"}, "latin": {"worldmusic", "reggaeska"}, "hiphop": {"hiphop"}}


def pc(name: str) -> int:
    return (NAMES[name[0].upper()] + name.count("#") - name[1:].count("b")) % 12


def held(key: str) -> bool:
    return sum(ord(c) * (i + 1) for i, c in enumerate(key)) % HELD == 0


def skip(key: str) -> bool:
    return held(key) != TESTING[0]


def round_bars(n: int) -> int:
    return max((2, 4, 6, 8, 12, 16, 20, 24, 32), key=lambda x: -abs(x - n))


def section_kind(label: str):
    low = label.lower()
    return next((b for a, b in KINDS if a in low), None)


def merge_sections(secs: list) -> list:
    out = []
    for k, n in secs:
        if k is None:
            if out:
                out[-1][1] += n
            continue
        cap = 32 if k in ("verse", "intro") else 24
        if out and out[-1][0] == k and out[-1][1] + n <= cap:
            out[-1][1] += n
        else:
            out.append([k, n])
    return [(k, round_bars(n)) for k, n in out if n >= 2]


def forms(root: Path) -> tuple:
    chain, length = collections.defaultdict(lambda: collections.defaultdict(Counter)), collections.defaultdict(lambda: collections.defaultdict(Counter))
    n = Counter()
    for x in csv.DictReader(open(root / "dataset" / "metadata.csv", encoding="utf-8")):
        fam = FORM_FAM.get(x["Genre"])
        if not fam or x["Time Signature"] != "4|4" or skip(x["File"]):
            continue
        seg = [l.split(None, 1) for l in open(root / "dataset" / "segments" / f"{x['File']}.txt", encoding="utf-8") if len(l.split(None, 1)) == 2]
        seg = [(float(a), b.strip()) for a, b in seg]
        downs = [float(l.split()[0]) for l in open(root / "dataset" / "beats_and_downbeats" / f"{x['File']}.txt", encoding="utf-8") if l.split()[1] == "1"]
        secs = []
        for (a, l), (b, _) in zip(seg, seg[1:]):
            if l in ("silence", "end"):
                continue
            bars = sum(1 for d in downs if a - 0.25 <= d < b - 0.25)
            k = section_kind(l)
            if k == "inst":
                k = "postchorus" if secs and secs[-1][0] in ("chorus", "postchorus") else "intro" if not secs else "bridge"
            if fam == "dance":
                k = DANCE.get(k, k)
            elif fam == "hiphop" and k == "prechorus":
                k = "chorus"
            secs.append((k, bars))
        secs = merge_sections(secs)
        if len(secs) < 4:
            continue
        n[fam] += 1
        ks = ["S", "S"] + [k for k, _ in secs] + ["E"]
        for a, b, c in zip(ks, ks[1:], ks[2:]):
            chain[fam][f"{a} {b}"][c] += 1
        for k, b in secs:
            length[fam][k][b] += 1
    out = {f: {"songs": n[f], "chain": {k: dict(v) for k, v in chain[f].items()}, "len": {k: {str(b): c for b, c in v.items()} for k, v in length[f].items()}} for f in chain}
    return out, dict(n)


def quality(q: str):
    q = q.replace("^", "maj").replace("-", "m")
    if re.match(r"^(m|min)(7b5|7\(b5|7alt)|^h|^hdim|^o|^dim", q):
        return "dim"
    if q.startswith("min") or q.startswith("m") and not q.startswith("maj"):
        r = q[3:] if q.startswith("min") else q[1:]
        return "m9" if r.startswith(("9", "11")) else "m6" if r.startswith(("6", "maj6")) else "m7" if r.startswith("7") else "m"
    if "sus" in q:
        return "sus2" if "sus2" in q else "sus4"
    if q.startswith("maj"):
        r = q[3:]
        return "maj9" if r.startswith("9") else "maj7" if r.startswith("7") else "6" if r.startswith("6") else ""
    if q.startswith(("7", "9", "11", "13")):
        return "7"
    if q.startswith(("6", "69")):
        return "6"
    if q.startswith("aug") or q.startswith("+"):
        return None
    return ""


def token(root: int, q: str, tonic: int, minor: bool):
    r = (root - tonic) % 12
    sc = MINOR if minor else MAJOR
    acc = ""
    if r not in sc:
        if (r + 1) % 12 in sc:
            acc, r = "b", (r + 1) % 12
        else:
            return None
    num = ("I", "II", "III", "IV", "V", "VI", "VII")[sc.index(r)]
    if q == "dim":
        return acc + num.lower() + "dim"
    if q in ("m", "m7", "m9", "m6"):
        return acc + num.lower() + q[1:]
    return acc + num + q


def tokens_for(bars: list, tonic: int):
    tail = [c for b in bars for c in b if c[0] == tonic]
    minor = sum(c[1] in ("m", "m7", "m9", "m6") for c in tail) > len(tail) / 2 if tail else None
    if minor is None:
        return None, None
    out = []
    for b in bars:
        ts = [token(r, q, tonic, minor) if q is not None else None for r, q in b]
        out.append("/".join(ts) if ts and all(ts) else None)
    return out, "minor" if minor else "major"


def simplify(tok: str, fam: str) -> str:
    if fam in ("jazz", "soul", "bossa", "disco"):
        return tok
    return re.sub(r"(maj9|maj7|7|9|6)$", "", tok) if not re.fullmatch(r"b?V7", tok) else tok


def add_phrases(store, fam: str, mode: str, sec: str, toks: list, song: str, starts):
    seen = set()
    for i in starts:
        p = toks[i:i + 4]
        if len(p) < 4 or any(x is None for x in p) or len({y for x in p for y in x.split("/")}) < 2:
            continue
        p = tuple("/".join(dict.fromkeys(simplify(y, fam) for y in x.split("/"))) for x in p)
        if p in seen or len({y for x in p for y in x.split("/")}) < 2:
            continue
        seen.add(p)
        store[(fam, mode, sec)][p].add(song)


def billboard(root: Path, store):
    n = 0
    for f in sorted(glob.glob(str(root / "partitions/billboard/raw/original/*/salami_chords.txt"))):
        tonic, sec, bars, runs, metre, title = None, None, [], [], "4/4", ""
        for l in open(f, encoding="utf-8"):
            l = l.strip()
            if l.startswith("# title:"):
                title = l[8:].strip().lower()
            elif l.startswith("# metre:"):
                metre = l[8:].strip()
            elif l.startswith("# tonic:"):
                if bars:
                    runs.append((sec, tonic, bars))
                    bars = []
                tonic = pc(l[8:].strip())
            elif "\t" in l and "|" in l:
                body = l.split("\t", 1)[1]
                head = body.split("|", 1)[0]
                k = next((section_kind(x) for x in head.split(",") if section_kind(x.strip())), None)
                if k or re.match(r"^[A-Z]'*,", head):
                    if bars:
                        runs.append((sec, tonic, bars))
                    sec, bars = k, []
                rep = int(m.group(1)) if (m := re.search(r"x(\d+)", body.rsplit("|", 1)[1])) else 1
                row = []
                for cell in body.split("|")[1:-1]:
                    cs = []
                    for w in cell.split():
                        m = re.match(r"^([A-G][#b]*):(.*)$", w)
                        if m:
                            q = m.group(2).split("/")[0].split("(")[0]
                            c = (pc(m.group(1)), quality(q))
                            if not cs or cs[-1] != c:
                                cs.append(c)
                    row.append(cs[:2] if len(cs) <= 2 else cs[:1] + cs[-1:])
                bars += row * min(4, rep)
        if bars:
            runs.append((sec, tonic, bars))
        if metre != "4/4" or tonic is None or skip(title):
            continue
        n += 1
        whole = [b for _, t, bs in runs for b in bs]
        mode = tokens_for(whole, tonic)[1]
        for k, t, bs in runs:
            if t is None or mode is None:
                continue
            ts = [("/".join(x) if x and all(x) else None) for x in ([token(r, q, t, mode == "minor") if q is not None else None for r, q in b] for b in bs)]
            role = "chorus" if k in ("chorus", "postchorus") else "verse" if k == "verse" else "bridge" if k in ("bridge", "prechorus") else "any"
            add_phrases(store, "pop", mode, role, ts, title, range(0, len(ts) - 3, 4))
    return n


def ireal(root: Path, store) -> Counter:
    n, done = Counter(), set()
    files = glob.glob(str(root / "partitions/ireal-pro/choco/playlists/jams/*.jams")) + glob.glob(str(root / "partitions/ireal-pro/choco/forum/jams/*.jams"))
    for f in sorted(files):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        style = str((d.get("sandbox") or {}).get("genre") or "")
        fams = [k for k, r in IREAL.items() if re.match(r, style)]
        title = d["file_metadata"]["title"].lower()
        if not fams or title in done or skip(title):
            continue
        done.add(title)
        an = {a["namespace"]: a["data"] for a in d["annotations"]}
        key, ts = an.get("key_mode"), an.get("timesig")
        chords = an.get("chord_ireal")
        chords = chords or an.get("chord")
        if not key or not chords or len(key) != 1 or ts and ts[0]["value"].get("numerator") != 4:
            continue
        per = collections.defaultdict(float)
        for c in chords:
            per[int(c["time"])] += min(4.0, c["duration"])
        if statistics.median(per.values()) != 4:
            continue
        km = re.match(r"^([A-G][#b]?)", str(key[0]["value"]))
        if not km:
            continue
        tonic = pc(km.group(1))
        bars = collections.defaultdict(list)
        ok = True
        for c in chords:
            m = re.match(r"^([A-G][#b]?)([^/]*)", c["value"])
            if not m:
                ok = False
                continue
            b = int(c["time"])
            x = (pc(m.group(1)), quality(m.group(2)))
            for i in range(max(1, int(c["duration"] // 4))):
                if not bars[b + i] or bars[b + i][-1] != x:
                    bars[b + i].append(x)
        if not bars or not ok and len(bars) < 8:
            continue
        seq = [bars.get(b, []) for b in range(min(bars), max(bars) + 1)]
        seq = [b if len(b) <= 2 else [b[0], b[-1]] for b in seq]
        toks, mode = tokens_for(seq, tonic)
        if toks is None:
            continue
        for fam in fams:
            n[fam] += 1
            add_phrases(store, fam, mode, "any", toks, title, range(0, len(toks) - 3, 4))
    return n


def rock_corpus(root: Path, store) -> int:
    n = 0
    for f in sorted(glob.glob(str(root / "partitions/rock-corpus/choco/jams/*.jams"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        an = {a["namespace"]: a["data"] for a in d["annotations"]}
        title = d["file_metadata"]["title"].lower()
        if skip(title) or (an.get("timesig") or [{"value": {"numerator": 4}}])[0]["value"]["numerator"] != 4:
            continue
        bars, low = collections.defaultdict(list), Counter()
        for c in an.get("chord_roman", []):
            m = re.match(r"^[A-G][#b]*:(b|#)?([ivIV]+)(.*)$", c["value"])
            if not m:
                continue
            acc, num, ext = m.groups()
            deg = ("i", "ii", "iii", "iv", "v", "vi", "vii").index(num.lower()) if num.lower() in ("i", "ii", "iii", "iv", "v", "vi", "vii") else None
            if deg is None:
                continue
            r = (MAJOR[deg] + (-1 if acc == "b" else 1 if acc == "#" else 0)) % 12
            q = "dim" if ext.startswith(("o", "h", "x")) else ("m" if num.islower() else "")
            if r == 0:
                low[q] += 1
            b = int(c["time"])
            for i in range(max(1, int(c["duration"] // 4))):
                if not bars[b + i] or bars[b + i][-1] != (r, q):
                    bars[b + i].append((r, q))
        if len(bars) < 16:
            continue
        n += 1
        seq = [bars.get(b, []) for b in range(min(bars), max(bars) + 1)]
        seq = [b if len(b) <= 2 else [b[0], b[-1]] for b in seq]
        toks, mode = tokens_for(seq, 0)
        if toks:
            add_phrases(store, "rock", mode, "any", toks, title, range(0, len(toks) - 3, 4))
    return n


def progressions(root: Path, least: int) -> tuple:
    store = collections.defaultdict(lambda: collections.defaultdict(set))
    n = {"billboard": billboard(root, store), "ireal": dict(ireal(root, store)), "rock_corpus": rock_corpus(root, store)}
    out = collections.defaultdict(lambda: collections.defaultdict(dict))
    for (fam, mode, sec), ps in store.items():
        rows = sorted(((len(s), list(p)) for p, s in ps.items() if len(s) >= (least if fam not in ("reggae", "disco", "tango", "blues") else min(2, least))), key=lambda x: (-x[0], x[1]))[: 90 if least > 1 else 4000]
        if len(rows) >= 4:
            out[fam][mode][sec] = rows
    return {f: {m: dict(s) for m, s in v.items()} for f, v in out.items()}, n


def read_midi(path: Path):
    m = mido.MidiFile(str(path))
    tpb = m.ticks_per_beat
    tracks, ts, tempo = [], [], []
    for tr in m.tracks:
        t, on, notes, prog, ch = 0, {}, [], 0, 0
        for e in tr:
            t += e.time
            if e.type == "time_signature":
                ts.append((t, e.numerator, e.denominator))
            elif e.type == "set_tempo":
                tempo.append(e.tempo)
            elif e.type == "program_change":
                prog, ch = e.program, e.channel
            elif e.type == "note_on" and e.velocity > 0:
                ch = e.channel
                on.setdefault(e.note, []).append((t, e.velocity))
            elif e.type in ("note_off", "note_on") and on.get(e.note):
                a, v = on[e.note].pop(0)
                if t > a:
                    notes.append((a * 4 / tpb, (t - a) * 4 / tpb, e.note, v))
        if notes:
            tracks.append({"prog": prog, "drum": ch == 9, "notes": sorted(notes)})
    if any((a, b) != (4, 4) for _, a, b in ts) or not ts:
        return None
    return tracks, 60e6 / (tempo[0] if tempo else 500000)


KS_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
KS_MIN = [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def find_key(tracks: list):
    h = [0.0] * 12
    for t in tracks:
        if not t["drum"]:
            for _, d, p, _ in t["notes"]:
                h[p % 12] += min(d, 16)
    best = None
    for k in range(12):
        for mode, w in (("major", KS_MAJ), ("minor", KS_MIN)):
            s = statistics.correlation([h[(k + i) % 12] for i in range(12)], w) if len(set(h)) > 1 else 0
            if best is None or s > best[0]:
                best = (s, k, mode)
    return best


def lead_line(tracks: list):
    best = None
    for t in tracks:
        if t["drum"] or 32 <= t["prog"] < 40 or len(t["notes"]) < 40:
            continue
        rows = collections.defaultdict(list)
        for s, d, p, _ in t["notes"]:
            rows[round(s * 4) / 4].append((p, d))
        poly = sum(len(v) > 1 for v in rows.values()) / len(rows)
        med = statistics.median(max(v)[0] for v in rows.values())
        if poly > 0.12 or not 57 <= med <= 86:
            continue
        sc = med - 40 * poly
        if best is None or sc > best[0]:
            best = (sc, [(s, max(v)[1], max(v)[0]) for s, v in sorted(rows.items())])
    return best[1] if best else None


def melody_rows(line: list, tonic: int, mode: str) -> dict:
    sc = MINOR if mode == "minor" else MAJOR
    bars = collections.defaultdict(list)
    for s, d, p in line:
        q = round(s)
        if abs(s - q) > 0.2:
            return {}
        o, r = divmod(p - tonic, 12)
        bars[q // 16].append((q % 16, d, o * 7 + sc.index(r) if r in sc else None))
    return bars


def melody_stats(songs: list) -> dict:
    half, ioi, step = collections.defaultdict(Counter), collections.defaultdict(Counter), collections.defaultdict(Counter)
    nlls = []
    for bars in songs:
        prev_deg, prev = None, "s"
        for b in sorted(bars):
            ns = bars[b]
            x = sum(1 << st for st in {n[0] for n in ns})
            a, z = x & 255, x >> 8
            half["s"][str(a)] += 1
            half[str(a)][str(z)] += 1
            st = sorted({n[0] for n in ns})
            for i, s in enumerate(st):
                gap = (st[i + 1] if i + 1 < len(st) else 16) - s
                ln = max(1, min(gap, round(next(n[1] for n in ns if n[0] == s))))
                ioi[str(gap)][str(ln)] += 1
            if b - 1 not in bars:
                prev_deg, prev = None, "s"
            for _, _, g in ns:
                if g is None:
                    prev_deg, prev = None, "s"
                    continue
                if prev_deg is not None:
                    d = max(-7, min(7, g - prev_deg))
                    step[prev][str(d)] += 1
                    step["s"][str(d)] += 1
                    prev = str(d)
                prev_deg = g
    return {"half": half, "ioi": ioi, "step": step, "nll": nlls}


def letters(songs: list) -> dict:
    form = Counter()
    for bars in songs:
        for k in range(min(bars), max(bars) - 2, 4):
            four = [frozenset(n[0] for n in bars.get(k + i, [])) for i in range(4)]
            if all(len(x) >= 2 for x in four):
                lab, seen = [], []
                for x in four:
                    j = next((i for i, y in enumerate(seen) if len(x & y) / len(x | y) >= 0.6), None)
                    if j is None:
                        seen.append(x)
                        j = len(seen) - 1
                    lab.append("ABCD"[j])
                form["".join(lab)] += 1
    return dict(form)


def blend(own: dict, base: dict, lam: float) -> dict:
    out = {}
    for part in ("half", "ioi", "step"):
        out[part] = {}
        a, b = own[part], base[part]
        for k in set(a) | set(b):
            x, y = a.get(k, {}), b.get(k, {})
            ny = sum(y.values()) or 1
            w = lam * 200 / ny
            row = {i: round(x.get(i, 0) + w * y.get(i, 0), 2) for i in set(x) | set(y)}
            row = {i: v for i, v in sorted(row.items(), key=lambda z: -z[1])[:60] if v >= 0.05}
            if row:
                out[part][k] = row
    return out


def loglik(tab: dict, songs: list) -> list:
    out = []
    for st in songs:
        s, n = 0.0, 0
        one = melody_stats([st])
        for part in ("half", "step", "ioi"):
            for k, row in one[part].items():
                t = tab[part].get(k) or tab[part].get("s") or {}
                tot, size = sum(t.values()), 40 if part == "half" else 15
                for i, c in row.items():
                    s -= c * math.log((t.get(i, 0) + 0.5) / (tot + 0.5 * size))
                    n += c
        if n:
            out.append(s / n)
    return out


def step_nll(tab: dict, songs: list) -> list:
    vals = []
    for st in songs:
        s, n = 0.0, 0
        for prev, row in melody_stats([st])["step"].items():
            if prev == "s":
                continue
            t = tab["step"].get(prev) or tab["step"]["s"]
            tot = sum(t.values())
            for d, c in row.items():
                s -= c * math.log((t.get(d, 0) + 0.5) / (tot + 7.5))
                n += c
        if n >= 12:
            vals.append(s / n)
    return [round(statistics.mean(vals), 4), round(statistics.pstdev(vals), 4)]


def melody_model(mel: dict) -> tuple:
    base, out, lams = json.loads(BASE.read_text(encoding="utf-8")), {}, {}
    for f, songs in mel.items():
        if len(songs) < 40:
            continue
        fit, val = [s for i, s in enumerate(songs) if i % 4], songs[::4]
        own = pack(melody_stats(fit), 400)
        lam = min((0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0), key=lambda x: statistics.mean(loglik(blend(own, base, x), val)))
        lams[f] = lam
        tab = blend(pack(melody_stats(songs), 400), base, lam)
        out[f] = {**tab, "form": letters(songs), "nll": step_nll(tab, songs), "songs": len(songs)}
    return out, lams


def pack(st: dict, cap: int) -> dict:
    half = {"s": dict(st["half"]["s"].most_common(cap))}
    for k in list(half["s"]):
        row = dict(st["half"][k].most_common(24))
        if sum(row.values()) >= 6:
            half[k] = row
    return {"half": half, "ioi": {k: dict(v.most_common(8)) for k, v in st["ioi"].items()}, "step": {k: dict(sorted(v.items(), key=lambda x: int(x[0]))) for k, v in st["step"].items()}}


def bass_windows(tracks: list):
    bt = [t for t in tracks if not t["drum"] and 32 <= t["prog"] < 40]
    if not bt:
        return
    notes = bt[0]["notes"]
    other = sorted(n for t in tracks if not t["drum"] and t is not bt[0] for n in t["notes"])
    starts, ostarts = [n[0] for n in notes], [n[0] for n in other]
    end = int(notes[-1][0] // 16)
    for b in range(0, end - 1, 2):
        a = b * 16
        w = notes[bisect.bisect_left(starts, a - 0.2):bisect.bisect_left(starts, a + 31.8)]
        if not 3 <= len(w) <= 32:
            continue
        rows, bad = [], False
        roots = {}
        for h in range(4):
            c = Counter()
            for s, d, p, _ in other[bisect.bisect_left(ostarts, a + h * 8 - 0.2):bisect.bisect_left(ostarts, a + h * 8 + 7.8)]:
                c[p % 12] += min(d, 8)
            low = [n for n in w if a + h * 8 - 0.2 <= n[0] < a + h * 8 + 7.8]
            for _, d, p, _ in low:
                c[p % 12] += min(d, 8) * 1.5
            best = max(((sum(c[(r + i) % 12] for i in tri) + (1.5 * low[0][1] if low and low[0][2] % 12 == r else 0) - 0.6 * sum(c[(r + i) % 12] for i in range(12) if i not in tri), r) for r in range(12) for tri in ((0, 4, 7), (0, 3, 7))), default=(0, 0))
            roots[h] = best[1] if best[0] > 0 else roots.get(h - 1)
        for s, d, p, _ in w:
            q = round(s - a)
            if abs(s - a - q) > 0.2 or not 0 <= q < 32:
                bad = True
                break
            r = roots.get(q // 8)
            if r is None:
                bad = True
                break
            iv = (p - r) % 12
            rows.append([q, max(1, min(16, round(d))), iv, p])
        if bad or not rows or rows[0][0] != 0 or rows[0][2] != 0 or {r[0] // 16 for r in rows} != {0, 1}:
            continue
        base = min(r[3] for r in rows if r[2] == 0)
        yield [[q, d, iv if iv <= 10 else iv - 12, 1 if iv == 0 and p - base >= 11 and roots[q // 8] == roots[0] else 0] for q, d, iv, p in rows]


def pdmx(root: Path) -> tuple:
    idx = json.loads((root / "index.json").read_text(encoding="utf-8"))
    mel, bass, n = collections.defaultdict(list), collections.defaultdict(lambda: collections.defaultdict(set)), Counter()
    for k in sorted(idx, key=int):
        if (int(k) % HELD == 0) != TESTING[0]:
            continue
        g = set(idx[k]["g"])
        fm = [f for f, s in GENRE_MEL.items() if g & s]
        fb = [f for f, s in GENRE_BASS.items() if g & s]
        if not fm and not fb:
            continue
        try:
            got = read_midi(root / f"{k}.mid")
        except Exception:
            continue
        if not got:
            continue
        tracks, bpm = got
        key = find_key(tracks)
        if key is None or key[0] < 0.6:
            continue
        line = lead_line(tracks)
        if line:
            rows = melody_rows(line, key[1], key[2])
            if len(rows) >= 8:
                for f in fm:
                    mel[f].append(rows)
                    n["mel_" + f] += 1
        if fb:
            got = 0
            for w in bass_windows(tracks):
                got = 1
                for f in fb:
                    bass[f][json.dumps(w)].add(k)
            for f in fb:
                n["bass_" + f] += got
    return mel, bass, n


def bass_out(bass: dict) -> dict:
    out = {}
    for f, ps in bass.items():
        rows, seen = [], set()
        per = Counter()
        for p, songs in sorted(ps.items(), key=lambda x: (-len(x[1]), x[0])):
            w = json.loads(p)
            shape = tuple((q, iv, up) for q, _, iv, up in w)
            song = min(songs)
            if shape in seen or per[song] >= 3:
                continue
            if sum(x[2] in (0, 7) for x in w) < 0.6 * len(w) or not 4 <= len(w) <= 26:
                continue
            seen.add(shape)
            per[song] += 1
            rows.append([len(songs), w])
        rows = rows[:140]
        out[f] = [w for _, w in sorted(rows, key=lambda r: (len(r[1]), str(r[1])))]
    return out


DRUM = {35: "k", 36: "k", 38: "s", 40: "s", 42: "h", 44: "h", 46: "o", 51: "y", 59: "y", 53: "y", 52: "y", 57: "o", 49: "o"}
ACCENT = {"k": (108, 98, 92), "s": (112, 100, 84), "h": (88, 70, 60), "o": (92, 80, 72), "y": (90, 74, 62)}


def metal_drums(root: Path) -> list:
    idx = json.loads((root / "index.json").read_text(encoding="utf-8"))
    out, seen = [], set()
    for k in sorted(idx, key=int):
        if "metal" not in idx[k]["g"]:
            continue
        try:
            got = read_midi(root / f"{k}.mid")
        except Exception:
            continue
        if not got:
            continue
        ns = sorted(n for t in got[0] if t["drum"] for n in t["notes"])
        starts, per = [n[0] for n in ns], 0
        for b in range(0, int(ns[-1][0] // 16) if ns else 0, 2):
            lanes = collections.defaultdict(set)
            ok = True
            for s, _, p, _ in ns[bisect.bisect_left(starts, b * 16 - 0.1):bisect.bisect_left(starts, b * 16 + 31.9)]:
                q = round(s - b * 16)
                if abs(s - b * 16 - q) > 0.1:
                    ok = False
                if DRUM.get(p) and 0 <= q < 32:
                    lanes[DRUM[p]].add(q)
            sn, ki = lanes.get("s", set()), lanes.get("k", set())
            cym = max(("h", "o", "y"), key=lambda x: len(lanes.get(x, ())))
            if not ok or not 2 <= len(sn) <= 16 or not 3 <= len(ki) <= 32 or len(lanes.get(cym, ())) < 6 or not any(q in sn for q in (4, 8, 12, 2)):
                continue
            keep = {"k": ki, "s": sn, cym: lanes[cym]}
            sig = json.dumps({a: sorted(v) for a, v in keep.items()})
            if sig in seen or per >= 9:
                continue
            seen.add(sig)
            per += 1
            out.append({"bpm": round(got[1]), "lanes": {a: [[q, ACCENT[a][0 if q % 8 == 0 else 1 if q % 4 == 0 else 2], 0] for q in sorted(v)] for a, v in keep.items()}})
    return out


GS = {"BN": "bossa", "Funk": "funk", "Jazz": "jazz", "Rock": "rock", "SS": "folk"}


def strums(root: Path) -> tuple:
    out, n = collections.defaultdict(list), Counter()
    for f in sorted(glob.glob(str(root / "*_comp.jams"))):
        fam = next(v for k, v in GS.items() if re.match(rf"\d+_{k}\d", Path(f).name))
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        beats = [(b["time"], b["value"]) for a in d["annotations"] if a["namespace"] == "beat_position" for b in a["data"]]
        midi = [a["data"] for a in d["annotations"] if a["namespace"] == "note_midi"]
        if not beats or beats[0][1].get("num_beats") != 4:
            continue
        first = next((i for i, b in enumerate(beats) if b[1]["position"] == 1), None)
        times = [b[0] for b in beats][first:]
        bpm = float(re.search(r"-(\d+)-", Path(f).name).group(1))
        if len(times) < 9:
            continue

        def pos(t):
            i = max(0, min(len(times) - 2, bisect.bisect_right(times, t) - 1))
            return (i + (t - times[i]) / max(1e-6, times[i + 1] - times[i])) * 4

        lag = statistics.median(pos(x["time"]) - round(pos(x["time"])) for st in midi for x in st)
        ns = sorted((pos(x["time"]) - lag, pos(x["time"] + x["duration"]) - pos(x["time"]), s, x["value"], x["time"]) for s, st in enumerate(midi) for x in st)
        hits = []
        for x in ns:
            if hits and x[4] - hits[-1][0][4] < 0.045:
                hits[-1].append(x)
            else:
                hits.append([x])
        n[fam] += 1
        for b in range(0, len(times) // 4 - 1, 2):
            rows, off = [], []
            for h in hits:
                if not b * 16 - 0.5 <= h[0][0] < b * 16 + 31.5:
                    continue
                p = statistics.mean(x[0] for x in h) - b * 16
                q = round(p)
                if not 0 <= q < 32 or rows and rows[-1][0] == q:
                    continue
                by = sorted(h, key=lambda x: x[4])
                dirn = 1 if len(h) < 3 or statistics.mean(x[2] for x in by[: len(by) // 2]) <= statistics.mean(x[2] for x in by[-(len(by) // 2):]) else -1
                off.append(abs(p - q))
                spread = by[-1][4] - by[0][4]
                rows.append([q, max(1, min(16, round(statistics.median(x[1] for x in h)))), len(h), min(x[2] for x in h), dirn, round(p - q, 2), round(min(0.045, spread) * 1000)])
            if 4 <= len(rows) <= 28 and {r[0] // 16 for r in rows} == {0, 1} and statistics.mean(off) < 0.27:
                out[fam].append({"bpm": bpm, "n": len(rows), "hits": rows})
    return dict(out), dict(n)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--harmonix", required=True)
    a.add_argument("--choco", required=True)
    a.add_argument("--pdmx", required=True)
    a.add_argument("--guitarset", required=True)
    a.add_argument("--test", default="")
    o = a.parse_args()
    def learn(testing: bool):
        TESTING[0] = testing
        model = {"v": 1}
        model["forms"], nf = forms(Path(o.harmonix))
        model["prog"], np_ = progressions(Path(o.choco), 1 if testing else 3)
        mel, bass, nm = pdmx(Path(o.pdmx))
        return model, mel, bass, nf, np_, nm

    if o.test:
        model, mel, bass, *_ = learn(True)
        Path(o.test).write_text(json.dumps({"forms": model["forms"], "prog": model["prog"], "melody": {f: pack(melody_stats(s), 400) for f, s in mel.items()},
                                            "bass": {f: [json.loads(p) for p in v] for f, v in bass.items()}}), encoding="utf-8")
    model, mel, bass, nf, np_, nm = learn(False)
    model["melody"], lams = melody_model(mel)
    print("lambda", lams)
    model["bass"] = {f: v for f, v in bass_out(bass).items() if len(v) >= 24}
    model["drums"] = {"metal": metal_drums(Path(o.pdmx))}
    print("drums", {k: len(v) for k, v in model["drums"].items()})
    model["strum"], ns = strums(Path(o.guitarset))
    model["strum"] = {f: v[:: max(1, len(v) // 110)] for f, v in model["strum"].items() if f in ("folk", "rock", "bossa")}
    OUT.write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("forms", nf)
    print("prog", np_)
    print("pdmx", dict(nm))
    print("strum", ns, {k: len(v) for k, v in model["strum"].items()})
    print("bass", {k: len(v) for k, v in model["bass"].items()})
    print(OUT, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
