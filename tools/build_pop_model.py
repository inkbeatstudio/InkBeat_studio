import argparse
import bisect
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import mido

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "pop_model.json"
NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SCALE = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10)}
ROMAN = {"major": {0: "I", 2: "II", 4: "III", 5: "IV", 7: "V", 9: "VI", 11: "VII", 10: "bVII", 8: "bVI", 3: "bIII"},
         "minor": {0: "I", 2: "II", 3: "III", 5: "IV", 7: "V", 8: "VI", 10: "VII"}}
HELD = 9


def pc(name: str) -> int:
    return (NAMES[name[0]] + name.count("#") - name[1:].count("b")) % 12


def chord(label: str):
    m = re.match(r"^([A-G][#b]*):?([^/]*)", label)
    if not m or label == "N":
        return None
    q = m.group(2)
    kind = "m" if q.startswith("min") else "dim" if q.startswith(("dim", "hdim")) else "sus" if q.startswith("sus") else "aug" if q.startswith("aug") else ""
    third = 3 if kind in ("m", "dim") else 5 if q.startswith("sus4") else 2 if kind == "sus" else 4
    fifth = 6 if kind == "dim" else 8 if kind == "aug" else 7
    return pc(m.group(1)), third, fifth, kind


def load(d: Path):
    f = d / (d.name + ".mid")
    mid = mido.MidiFile(str(f))
    tempo = [(0, 500000)]
    for tr in mid.tracks:
        t = 0
        for m in tr:
            t += m.time
            if m.type == "set_tempo":
                tempo.append((t, m.tempo))
    tempo.sort()
    marks, sec = [], 0.0
    for i, (tk, tp) in enumerate(tempo):
        if i:
            sec += (tk - tempo[i - 1][0]) * tempo[i - 1][1] / 1e6 / mid.ticks_per_beat
        marks.append((tk, sec, tp))
    ticks = [m[0] for m in marks]

    def at(tk):
        a, s, tp = marks[bisect.bisect_right(ticks, tk) - 1]
        return s + (tk - a) * tp / 1e6 / mid.ticks_per_beat

    rows = [list(map(float, x.split())) for x in (d / "beat_midi.txt").read_text().split("\n") if x.strip()]
    beats = [r[0] for r in rows]
    downs = [i for i, r in enumerate(rows) if r[2] > 0.5]
    if len(beats) < 64 or len(downs) < 12:
        return None
    gaps = Counter(b - a for a, b in zip(downs, downs[1:]))
    if gaps.most_common(1)[0][0] != 4 or gaps[4] < 0.9 * (len(downs) - 1):
        return None
    first = downs[0]

    def beat(s):
        i = max(0, min(len(beats) - 2, bisect.bisect_right(beats, s) - 1))
        return i + (s - beats[i]) / max(1e-6, beats[i + 1] - beats[i]) - first

    tracks = {}
    for tr in mid.tracks:
        name = (tr.name or "").strip().upper()
        if name not in ("MELODY", "PIANO", "BRIDGE"):
            continue
        t, on, out = 0, {}, []
        for m in tr:
            t += m.time
            if m.type == "note_on" and m.velocity > 0:
                on[m.note] = (t, m.velocity)
            elif m.type in ("note_off", "note_on") and m.note in on:
                a, v = on.pop(m.note)
                b0, b1 = beat(at(a)), beat(at(t))
                if b1 > b0:
                    out.append((b0, b1 - b0, m.note, v))
        tracks[name] = sorted(out)
    chords = []
    for x in (d / "chord_midi.txt").read_text().split("\n"):
        p = x.split()
        if len(p) == 3:
            chords.append((round(beat(float(p[0]))), round(beat(float(p[1]))), chord(p[2])))
    k = (d / "key_audio.txt").read_text().split("\n")
    keys = [x.split() for x in k if x.strip()]
    if len(keys) != 1 or "MELODY" not in tracks or "PIANO" not in tracks:
        return None
    kn, mode = keys[0][2].split(":")
    bpm = 60.0 / statistics.median(b - a for a, b in zip(beats, beats[1:]))
    return {"tonic": pc(kn), "mode": "minor" if mode.startswith("min") else "major", "bpm": bpm, "chords": chords, "bars": (len(beats) - first) // 4, **tracks}


def degree(p: int, tonic: int, mode: str):
    sc = SCALE[mode]
    o, r = divmod(p - tonic, 12)
    return o * 7 + sc.index(r) if r in sc else None


def melody_bars(song: dict) -> dict:
    out = defaultdict(list)
    for b, d, p, v in song["MELODY"]:
        q = round(b * 4)
        if q >= 0:
            out[q // 16].append((q % 16, max(1, min(16, round(d * 4))), p))
    res = {}
    for k, ns in out.items():
        best = {}
        for st, ln, p in ns:
            if st not in best or p > best[st][1]:
                best[st] = (ln, p)
        st = sorted(best)
        res[k] = [(s, min(best[s][0], (st[i + 1] if i + 1 < len(st) else 16) - s), best[s][1]) for i, s in enumerate(st)]
    return res


def chord_of(song: dict, beat: float):
    return next((c for a, b, c in song["chords"] if a <= beat < b), None)


def comp_windows(song: dict):
    notes = song["PIANO"]
    starts = [n[0] for n in notes]
    for bar in range(4, song["bars"] - 4, 2):
        a = bar * 4
        cs = [chord_of(song, a + i) for i in range(8)]
        if any(c is None or c[3] in ("dim", "aug", "sus") for c in cs) or any(cs[i] != cs[i - i % 4] for i in range(8)):
            continue
        w = notes[bisect.bisect_left(starts, a - 0.12):bisect.bisect_left(starts, a + 7.88)]
        if not 8 <= len(w) <= 48:
            continue
        rows, off, bad = [], [], 0
        for b, d, p, v in w:
            x = (b - a) * 4
            q = round(x)
            if not 0 <= q < 32:
                continue
            c = cs[q // 4]
            r = (p - c[0]) % 12
            deg = 0 if r == 0 else 1 if r == c[1] else 2 if r == c[2] else None
            if deg is None:
                near = min(((0, 0), (1, c[1]), (2, c[2])), key=lambda z: min((r - z[1]) % 12, (z[1] - r) % 12))
                bad += 1
                deg = near[0]
            off.append(abs(x - q))
            rows.append([q, max(1, min(16, round(d * 4))), deg, p, v, round(x - q, 2)])
        if len(rows) < 8 or bad > 0.2 * len(rows) or statistics.mean(off) > 0.2:
            continue
        if {r[0] // 16 for r in rows} != {0, 1} or min(r[3] for r in rows) > 57 or max(r[3] for r in rows) > 88 or not any(r[0] == 0 for r in rows):
            continue
        yield bar, rows


def collect(songs: dict) -> dict:
    half, ioi = defaultdict(Counter), defaultdict(Counter)
    step = defaultdict(Counter)
    strong = Counter()
    form = Counter()
    prog = {"major": defaultdict(set), "minor": defaultdict(set)}
    comps = []
    follow = defaultdict(Counter)
    for sid, s in songs.items():
        bars = melody_bars(s)
        seq = []
        for k in sorted(bars):
            on = [a for a, _, _ in bars[k]]
            m1, m2 = sum(1 << a for a in on if a < 8), sum(1 << (a - 8) for a in on if a >= 8)
            half["s"][m1] += 1
            half[str(m1)][m2] += 1
            for i, (a, ln, _) in enumerate(bars[k]):
                gap = (on[i + 1] if i + 1 < len(on) else 16) - a
                ioi[str(gap)][ln] += 1
            seq += [(k * 16 + a, p) for a, _, p in bars[k]]
        dg = [(t, degree(p, s["tonic"], s["mode"])) for t, p in seq]
        prev = "s"
        for (t0, a), (t1, b) in zip(dg, dg[1:]):
            if a is None or b is None or t1 - t0 > 8:
                prev = "s"
                continue
            d = max(-7, min(7, b - a))
            step[str(prev)][str(d)] += 1
            prev = d
        for t, p in seq:
            c = chord_of(s, t / 4)
            if c:
                strong[("on" if t % 8 == 0 else "mid" if t % 4 == 0 else "off", (p - c[0]) % 12 in (0, c[1], c[2]))] += 1
        for k in range(0, s["bars"] - 3, 4):
            four = [frozenset(a for a, _, _ in bars.get(k + i, [])) for i in range(4)]
            if all(len(x) >= 2 for x in four):
                lab, seen = [], []
                for x in four:
                    j = next((i for i, y in enumerate(seen) if len(x & y) / len(x | y) >= 0.6), None)
                    if j is None:
                        seen.append(x)
                        j = len(seen) - 1
                    lab.append("ABCD"[j])
                form["".join(lab)] += 1
        rom = ROMAN[s["mode"]]
        line = []
        for k in range(s["bars"]):
            c = chord_of(s, k * 4)
            r = rom.get((c[0] - s["tonic"]) % 12) if c and c[3] in ("", "m") else None
            line.append((r.lower() if c[3] == "m" else r) if r else None)
        for i in range(0, len(line) - 3):
            p = line[i:i + 4]
            if None not in p and len(set(p)) >= 3:
                prog[s["mode"]][tuple(p)].add(sid)
        n = 0
        for bar, rows in comp_windows(s):
            comps.append((sid, round(s["bpm"]), rows))
    return {"half": half, "ioi": ioi, "step": step, "strong": strong, "form": form, "prog": prog, "comps": comps}


def pick_comps(comps: list, limit: int) -> list:
    by = defaultdict(list)
    for sid, bpm, rows in comps:
        on = sorted({r[0] for r in rows})
        by[(tuple(on))].append((sid, bpm, rows))
    sup = sorted(by.items(), key=lambda kv: -len({x[0] for x in kv[1]}))
    out, per = [], Counter()
    for on, xs in sup:
        xs.sort(key=lambda x: (per[x[0]], abs(len(x[2]) - 18)))
        sid, bpm, rows = xs[0]
        if per[sid] >= 2:
            continue
        kept = [set(o["on"]) for o in out]
        if any(len(set(on) & k) / len(set(on) | k) > 0.85 for k in kept):
            continue
        per[sid] += 1
        lo = min(r[3] for r in rows)
        vel = statistics.median(r[4] for r in rows)
        out.append({"on": list(on), "bpm": bpm, "n": len(rows), "lo": lo, "songs": len({x[0] for x in xs}),
                    "notes": [[q, d, g, p - lo, int(round(max(-30, min(30, v - vel)))), o] for q, d, g, p, v, o in rows]})
        if len(out) >= limit:
            break
    return out


def typical(songs: dict, step: dict) -> list:
    vals = []
    for s in songs.values():
        bars = melody_bars(s)
        seq = [degree(p, s["tonic"], s["mode"]) for k in sorted(bars) for _, _, p in bars[k]]
        ds = [max(-7, min(7, b - a)) for a, b in zip(seq, seq[1:]) if a is not None and b is not None]
        prev, t = "s", 0.0
        for d in ds:
            row = step.get(str(prev)) or step["s"]
            t -= math.log((row.get(str(d), 0) + 0.5) / (sum(row.values()) + 7.5))
            prev = d
        if len(ds) > 40:
            vals.append(t / len(ds))
    return [round(statistics.mean(vals), 3), round(statistics.pstdev(vals), 3)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--comps", type=int, default=260)
    a = ap.parse_args()
    songs, held = {}, {}
    for d in sorted(Path(a.data).iterdir()):
        if not d.is_dir() or not d.name.isdigit():
            continue
        try:
            s = load(d)
        except Exception as e:
            print(d.name, e)
            s = None
        if s:
            (held if int(d.name) % HELD == 0 else songs)[d.name] = s
    c = collect(songs)
    trim = lambda t, n: {k: {str(d): x for d, x in v.most_common() if x >= n} for k, v in t.items() if sum(v.values()) >= 4 * n}
    half, ioi = trim(c["half"], 4), trim(c["ioi"], 4)
    step = {k: {d: n for d, n in v.items() if n >= 3} for k, v in c["step"].items() if sum(v.values()) >= 100}
    prog = {m: sorted(([len(v), list(k)] for k, v in p.items() if len(v) >= (12 if m == "major" else 8)), reverse=True) for m, p in c["prog"].items()}
    st = c["strong"]
    model = {"v": 1, "songs": len(songs), "held": len(held), "half": half, "ioi": ioi, "step": step,
             "chord_tone": {k: round(st[(k, True)] / max(1, st[(k, True)] + st[(k, False)]), 3) for k in ("on", "mid", "off")},
             "nll": typical(songs, step), "form": dict(c["form"].most_common(15)), "prog": prog, "comp": pick_comps(c["comps"], a.comps)}
    Path(a.out).write_text(json.dumps(model, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("пісень", len(songs), "відкладено", len(held), "пів-тактів", len(half), sum(map(len, half.values())), "гармоній", {k: len(v) for k, v in prog.items()}, "акомпанементів", len(model["comp"]), "з", len(c["comps"]), "байт", Path(a.out).stat().st_size)
    print(model["chord_tone"], model["form"])
    for m in prog:
        print(m, prog[m][:14])


if __name__ == "__main__":
    main()
