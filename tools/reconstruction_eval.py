import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="inkbeat_recon_"))

import numpy as np

TASKS = [("pop", "Світовий поп-хіт"), ("trap", "Трап"), ("rnb", "Ліричний R&B"), ("cine", "Кіно і трейлер")]
ROLES = {"lead": "lead", "bass": "bass", "chords": "keys"}
ONSET_TOL = 0.05
OFFSET_RATIO = 0.2
OFFSET_MIN = 0.05


def _match(ref, est, with_offset):
    cand = []
    for i, r in enumerate(ref):
        for j, e in enumerate(est):
            if r[2] != e[2] or abs(r[0] - e[0]) > ONSET_TOL:
                continue
            if with_offset:
                tol = max(OFFSET_MIN, OFFSET_RATIO * (r[1] - r[0]))
                if abs(r[1] - e[1]) > tol:
                    continue
            cand.append((i, j))
    adj = {}
    for i, j in cand:
        adj.setdefault(i, []).append(j)
    owner = {}

    def aug(i, seen):
        for j in adj.get(i, []):
            if j in seen:
                continue
            seen.add(j)
            if j not in owner or aug(owner[j], seen):
                owner[j] = i
                return True
        return False

    sys.setrecursionlimit(max(10000, len(ref) * 4))
    return sum(1 for i in adj if aug(i, set()))


def prf(ref, est, with_offset=False):
    m = _match(ref, est, with_offset)
    p = m / len(est) if est else 0.0
    r = m / len(ref) if ref else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"p": round(p, 4), "r": round(r, 4), "f1": round(f, 4), "matched": m, "ref": len(ref), "est": len(est)}


def read_midi(path):
    import mido

    mf = mido.MidiFile(str(path))
    t, on, out = 0.0, {}, []
    for m in mf:
        t += m.time
        if m.type == "note_on" and m.velocity > 0:
            on.setdefault((m.channel, m.note), []).append(t)
        elif m.type in ("note_off", "note_on"):
            k = (m.channel, m.note)
            if on.get(k):
                s = on[k].pop(0)
                if m.channel != 9:
                    out.append((round(s, 4), round(t, 4), int(m.note)))
    return sorted(out)


def make(out: Path, seeds: int, seconds: float, seed0: int = 1):
    import soundfile as sf

    from app.engine import arranger as A
    from app.engine import native_render as NR
    from app.engine.arranger import audio_score as AS
    from app.engine.arranger import contracts as K

    if not NR.binary():
        raise SystemExit("native renderer not found: set INKBEAT_NATIVE_BIN")
    out.mkdir(parents=True, exist_ok=True)
    meta = []
    for tag, preset in TASKS:
        for seed in range(seed0 - 1, seed0 - 1 + seeds):
            spec = A.generate({"preset": preset, "seed": seed + 1, "seconds": seconds, "humanize": 0.4})
            period = 60.0 / K.app_bpm(spec)
            ppq = K.beat_ticks(spec)
            for t in spec["tracks"]:
                if t["role"] not in ROLES or not t["notes"]:
                    continue
                solo = dict(spec, tracks=[dict(t, sends={})], buses=[], master_fx=[])
                with tempfile.TemporaryDirectory(prefix="inkbeat_recon_r_") as tmp:
                    plan, _ = AS.plan_from_spec(solo, Path(tmp), sr=44100)
                    plan["tracks"][0]["fx"] = [f for f in plan["tracks"][0]["fx"] if f.get("type") in ("eq", "comp", "sat", "filter")]
                    name = f"{tag}_{seed + 1:02d}_{t['role']}"
                    rep = NR.render(plan, Path(tmp), out / f"{name}.wav", sr=44100, timeout=300.0)
                    if rep.get("error"):
                        print("skip", name, rep["error"], file=sys.stderr)
                        continue
                ref = sorted((round(n["start_tick"] / ppq * period, 4), round((n["start_tick"] + n["duration_tick"]) / ppq * period, 4), int(n["pitch"])) for n in t["notes"])
                (out / f"{name}.json").write_text(json.dumps({"role": t["role"], "profile": ROLES[t["role"]], "bpm": K.app_bpm(spec), "notes": ref}))
                y, sr = sf.read(str(out / f"{name}.wav"), dtype="float32", always_2d=True)
                meta.append({"name": name, "role": t["role"], "notes": len(ref), "seconds": round(len(y) / sr, 2)})
                print("made", name, len(ref), "notes")
    (out / "dataset.json").write_text(json.dumps({"items": meta, "seconds": seconds, "seeds": seeds}, ensure_ascii=False, indent=1))


def inkbeat_notes(wav: Path, profile: str, tr):
    import librosa

    from app.engine import cleanup
    from app.engine import project as P
    from app.engine.transcribe import PROFILES, Transcriber

    y, sr = P.load_audio(wav)
    y22 = P.to_mono_sr(y, sr)
    acts = tr.activations(y22)
    prof = PROFILES.get(profile, PROFILES["poly"])
    raw = Transcriber.notes(acts, profile, 0.5, prof["min_ms"])
    ons = librosa.onset.onset_detect(y=y22, sr=P.ANALYSIS_SR, hop_length=128, units="time", backtrack=True)
    env = librosa.feature.rms(y=y22, hop_length=256)[0]
    clean = cleanup.process_track(raw, profile, prof["mono"], prof["min_ms"] / 1000.0, 1 if prof["mono"] else prof["poly"], ons)
    clean = cleanup.loudness_gate(clean, env, P.ANALYSIS_SR / 256, -30.0)
    conv = lambda ns: sorted((round(n.start, 4), round(n.end, 4), int(n.pitch)) for n in ns)
    return conv(raw), conv(clean)


def score(data: Path, ext: list[Path]):
    from app.engine.transcribe import Transcriber

    tr = Transcriber()
    rows = []
    for ref_file in sorted(data.glob("*.json")):
        if ref_file.name == "dataset.json":
            continue
        ref_d = json.loads(ref_file.read_text())
        ref = [tuple(x) for x in ref_d["notes"]]
        wav = ref_file.with_suffix(".wav")
        t0 = time.perf_counter()
        raw, est = inkbeat_notes(wav, ref_d["profile"], tr)
        row = {"name": ref_file.stem, "role": ref_d["role"], "seconds_to_transcribe": round(time.perf_counter() - t0, 2),
               "inkbeat": {"onset": prf(ref, est), "onset_offset": prf(ref, est, True)},
               "inkbeat_raw": {"onset": prf(ref, raw), "onset_offset": prf(ref, raw, True)}}
        for d in ext:
            cands = [d / f"{ref_file.stem}.mid", d / f"{ref_file.stem}.midi", d / f"{ref_file.stem}_basic_pitch.mid"]
            f = next((c for c in cands if c.exists()), None)
            if f is not None:
                e = read_midi(f)
                row[d.name] = {"onset": prf(ref, e), "onset_offset": prf(ref, e, True)}
        rows.append(row)
        print(row["name"], row["inkbeat"]["onset"]["f1"], row["inkbeat"]["onset_offset"]["f1"])
    systems = sorted({k for r in rows for k in r if isinstance(r[k], dict)})
    summary = {}
    for s in systems:
        for role in sorted({r["role"] for r in rows}) + ["all"]:
            sel = [r for r in rows if s in r and (role == "all" or r["role"] == role)]
            if not sel:
                continue
            summary.setdefault(s, {})[role] = {
                "files": len(sel),
                "onset_f1": round(statistics.mean(r[s]["onset"]["f1"] for r in sel), 4),
                "onset_offset_f1": round(statistics.mean(r[s]["onset_offset"]["f1"] for r in sel), 4),
                "onset_precision": round(statistics.mean(r[s]["onset"]["p"] for r in sel), 4),
                "onset_recall": round(statistics.mean(r[s]["onset"]["r"] for r in sel), 4),
            }
    return {"summary": summary, "files": rows}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("make")
    a.add_argument("--out", required=True)
    a.add_argument("--seeds", type=int, default=3)
    a.add_argument("--seconds", type=float, default=30)
    a.add_argument("--seed0", type=int, default=1)
    b = sub.add_parser("score")
    b.add_argument("--data", required=True)
    b.add_argument("--ext", nargs="*", default=[])
    b.add_argument("--json")
    args = ap.parse_args()
    if args.cmd == "make":
        make(Path(args.out), args.seeds, args.seconds, args.seed0)
        return
    res = score(Path(args.data), [Path(x) for x in args.ext])
    print(json.dumps(res["summary"], ensure_ascii=False, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
