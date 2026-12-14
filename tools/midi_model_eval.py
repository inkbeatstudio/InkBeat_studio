import argparse
import json
import math
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido

MAJOR = (0, 2, 4, 5, 7, 9, 11)
MINOR = (0, 2, 3, 5, 7, 8, 10)
DRUM_ROLES = {"drums", "perc"}


def read_midi(path):
    mf = mido.MidiFile(str(path))
    ppq = mf.ticks_per_beat
    tempo, num = 500000, 4
    notes = []
    for ti, tr in enumerate(mf.tracks):
        t, on = 0, {}
        for m in tr:
            t += m.time
            if m.type == "set_tempo" and tempo == 500000:
                tempo = m.tempo
            elif m.type == "time_signature" and num == 4:
                num = m.numerator
            elif m.type == "note_on" and m.velocity > 0:
                on.setdefault((m.channel, m.note), []).append((t, m.velocity))
            elif m.type in ("note_off", "note_on"):
                k = (m.channel, m.note)
                if on.get(k):
                    s, v = on[k].pop(0)
                    notes.append({"track": ti, "ch": m.channel, "start": s / ppq, "dur": max(1e-3, (t - s) / ppq), "pitch": m.note, "vel": v, "drum": m.channel == 9})
    return {"notes": notes, "bpm": 6e7 / tempo, "num": num}


def write_spec_midi(spec, path):
    ppq = spec["ppq"]
    mf = mido.MidiFile(ticks_per_beat=ppq)
    head = mido.MidiTrack()
    head.append(mido.MetaMessage("set_tempo", tempo=int(6e7 / spec["bpm"]), time=0))
    head.append(mido.MetaMessage("time_signature", numerator=spec["meter"]["numerator"], denominator=spec["meter"]["denominator"], time=0))
    mf.tracks.append(head)
    ch = 0
    for t in spec["tracks"]:
        if not t["notes"]:
            continue
        drum = t["role"] in DRUM_ROLES
        c = 9 if drum else ch
        if not drum:
            ch = ch + 1 if ch + 1 != 9 else 10
        ev = []
        for n in t["notes"]:
            ev.append((n["start_tick"], 1, mido.Message("note_on", channel=c, note=n["pitch"], velocity=max(1, n["velocity"]))))
            ev.append((n["start_tick"] + max(1, n["duration_tick"]), 0, mido.Message("note_off", channel=c, note=n["pitch"], velocity=0)))
        ev.sort(key=lambda e: (e[0], e[1]))
        tr = mido.MidiTrack()
        tr.append(mido.MetaMessage("track_name", name=t["role"], time=0))
        last = 0
        for tick, _, m in ev:
            tr.append(m.copy(time=tick - last))
            last = tick
        mf.tracks.append(tr)
    mf.save(str(path))


def _key_fit(pitched):
    if not pitched:
        return 0.0, None
    hist = [0.0] * 12
    for n in pitched:
        hist[n["pitch"] % 12] += n["dur"]
    tot = sum(hist) or 1
    best, key = 0.0, None
    for tonic in range(12):
        for name, sc in (("major", MAJOR), ("minor", MINOR)):
            f = sum(hist[(tonic + d) % 12] for d in sc) / tot
            if f > best:
                best, key = f, (tonic, name)
    return best, key


def _entropy(pitched):
    hist = [0] * 12
    for n in pitched:
        hist[n["pitch"] % 12] += 1
    tot = sum(hist)
    return -sum(h / tot * math.log2(h / tot) for h in hist if h) if tot else 0.0


def _bars(notes, num):
    out = {}
    for n in notes:
        b = int(n["start"] // num)
        out.setdefault(b, set()).add(round((n["start"] - b * num) * 4) % (num * 4))
    return out


def _groove(drums, num):
    bars = _bars(drums, num)
    keys = sorted(bars)
    sims = []
    for a, b in zip(keys, keys[1:]):
        x, y = bars[a], bars[b]
        sims.append(1 - len(x ^ y) / max(1, num * 4))
    return statistics.mean(sims) if sims else 0.0


def _overlaps(pitched):
    by = {}
    for n in pitched:
        by.setdefault((n["track"], n["ch"], n["pitch"]), []).append(n)
    bad = 0
    for ns in by.values():
        ns.sort(key=lambda n: n["start"])
        bad += sum(1 for a, b in zip(ns, ns[1:]) if a["start"] + a["dur"] > b["start"] + 1e-3)
    return bad


def _melody(pitched):
    if not pitched:
        return []
    tracks = {}
    for n in pitched:
        tracks.setdefault(n["track"], []).append(n)
    top = max(tracks.values(), key=lambda ns: statistics.mean(n["pitch"] for n in ns))
    mono, last = [], None
    for n in sorted(top, key=lambda n: (n["start"], -n["pitch"])):
        if last is None or n["start"] - last > 1e-3:
            mono.append(n)
            last = n["start"]
    return [b["pitch"] - a["pitch"] for a, b in zip(mono, mono[1:])]


def _grams(seq, k=4):
    return {tuple(seq[i:i + k]) for i in range(len(seq) - k + 1)}


def file_metrics(mid):
    ns = mid["notes"]
    pitched = [n for n in ns if not n["drum"]]
    drums = [n for n in ns if n["drum"]]
    fit, key = _key_fit(pitched)
    end = max((n["start"] + n["dur"] for n in ns), default=0.0)
    secs = end * 60 / mid["bpm"] if mid["bpm"] else 0.0
    poly = []
    for n in pitched[:4000]:
        poly.append(sum(1 for m in pitched if m["start"] <= n["start"] < m["start"] + m["dur"]))
    rhythms = {tuple(sorted(v)) for v in _bars(drums, mid["num"]).values()}
    return {
        "notes": len(ns),
        "seconds": round(secs, 1),
        "notes_per_second": round(len(ns) / secs, 2) if secs else 0.0,
        "scale_fit": round(fit, 3),
        "key": f"{key[0]}:{key[1]}" if key else None,
        "pitch_class_entropy": round(_entropy(pitched), 3),
        "mean_polyphony": round(statistics.mean(poly), 2) if poly else 0.0,
        "has_drums": bool(drums),
        "drum_groove_consistency": round(_groove(drums, mid["num"]), 3) if drums else None,
        "unique_drum_bar_patterns": len(rhythms),
        "same_pitch_overlaps": _overlaps(pitched),
        "_melody": _melody(pitched),
        "_drum_bars": rhythms,
    }


def set_metrics(rows):
    mel = [_grams(r["_melody"]) for r in rows]
    pairs = dup = 0
    for i in range(len(mel)):
        for j in range(i + 1, len(mel)):
            if not mel[i] or not mel[j]:
                continue
            pairs += 1
            if len(mel[i] & mel[j]) / len(mel[i] | mel[j]) > 0.5:
                dup += 1
    drum_sets = [frozenset(r["_drum_bars"]) for r in rows if r["has_drums"]]
    agg = {}
    for k in ("notes_per_second", "scale_fit", "pitch_class_entropy", "mean_polyphony", "seconds"):
        agg[k] = round(statistics.mean(r[k] for r in rows), 3)
    g = [r["drum_groove_consistency"] for r in rows if r["drum_groove_consistency"] is not None]
    agg["drum_groove_consistency"] = round(statistics.mean(g), 3) if g else None
    agg["files_with_drums"] = sum(1 for r in rows if r["has_drums"])
    agg["same_pitch_overlaps_total"] = sum(r["same_pitch_overlaps"] for r in rows)
    agg["melody_near_duplicate_rate"] = round(dup / pairs, 3) if pairs else 0.0
    agg["unique_drum_patterns"] = len(set(drum_sets))
    agg["unique_keys"] = len({r["key"] for r in rows if r["key"]})
    agg["files"] = len(rows)
    return agg


def eval_dir(folder):
    rows = []
    for p in sorted(Path(folder).glob("*.mid*")):
        try:
            rows.append(file_metrics(read_midi(p)))
        except Exception as e:
            print(f"skip {p.name}: {e}", file=sys.stderr)
    timing = Path(folder) / "timing.json"
    agg = set_metrics(rows) if rows else {"files": 0}
    if timing.exists():
        t = json.loads(timing.read_text())
        agg["gen_seconds_median"] = round(statistics.median(t), 2) if t else None
    return agg


def inkbeat_dir(task, seeds, out):
    os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="inkbeat_eval_"))
    from app.engine import arranger as A
    sys.path.insert(0, str(ROOT / "tools"))
    from music_benchmark import TASKS

    out.mkdir(parents=True, exist_ok=True)
    times = []
    for s in range(seeds):
        req = dict(TASKS[task], seed=s)
        t0 = time.perf_counter()
        spec = A.generate(req)
        times.append(time.perf_counter() - t0)
        write_spec_midi(spec, out / f"{task}_{s:03d}.mid")
    (out / "timing.json").write_text(json.dumps(times))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("--inkbeat", help="task name from music_benchmark")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--json")
    a = ap.parse_args()
    res = {}
    if a.inkbeat:
        d = Path(tempfile.mkdtemp(prefix="inkbeat_eval_mid_"))
        inkbeat_dir(a.inkbeat, a.seeds, d)
        res[f"inkbeat:{a.inkbeat}"] = eval_dir(d)
    for d in a.dirs:
        res[Path(d).name] = eval_dir(d)
    keys = sorted({k for v in res.values() for k in v})
    print("| metric | " + " | ".join(res) + " |")
    print("|---|" + "---|" * len(res))
    for k in keys:
        print(f"| {k} | " + " | ".join(str(v.get(k, "")) for v in res.values()) + " |")
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
