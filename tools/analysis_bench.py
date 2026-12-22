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

SONGS = [
    {"preset": "Світовий поп-хіт"},
    {"preset": "Трап"},
    {"preset": "Рок"},
    {"preset": "Клубний хаус"},
    {"preset": "Драм-енд-бейс"},
    {"prompt": "емоційна фортепіанна балада"},
    {"preset": "Ліричний R&B"},
    {"preset": "Фестивальний EDM"},
    {"preset": "Інді-рок"},
    {"preset": "Український поп-хіт"},
    {"preset": "Дрилл"},
    {"preset": "Кіно і трейлер"},
    {"preset": "Лоу-фай хіп-хоп"},
    {"preset": "Кальянний реп"},
    {"preset": "Поп-панк"},
    {"preset": "Техно"},
]
ROLE_KIND = {"drums": "drums", "perc": "percussion", "bass": "bass", "chords": "piano", "pad": "pad", "arp": "synth",
             "lead": "synth", "counter": "strings", "fx": "fx"}
DRUM_CLASS = {35: "kick", 36: "kick", 37: "snare", 38: "snare", 39: "snare", 40: "snare", 42: "hihat", 44: "hihat",
              46: "hihat", 41: "toms", 43: "toms", 45: "toms", 47: "toms", 48: "toms", 50: "toms", 49: "cymbals",
              51: "cymbals", 52: "cymbals", 53: "cymbals", 55: "cymbals", 57: "cymbals", 59: "cymbals"}
TOL = 0.05


def match(ref: list, est: list, tol: float = TOL, pitch: bool = True) -> tuple[int, int, int]:
    used = [False] * len(est)
    est_s = sorted(range(len(est)), key=lambda i: est[i][0])
    times = [est[i][0] for i in est_s]
    import bisect

    hit = 0
    for r in sorted(ref):
        lo = bisect.bisect_left(times, r[0] - tol)
        best, bd = None, tol + 1e-9
        for j in range(lo, len(times)):
            if times[j] > r[0] + tol:
                break
            i = est_s[j]
            if used[i] or (pitch and est[i][1] != r[1]):
                continue
            d = abs(times[j] - r[0])
            if d < bd:
                best, bd = i, d
        if best is not None:
            used[best] = True
            hit += 1
    return hit, len(ref), len(est)


def prf(hit: int, n_ref: int, n_est: int) -> dict:
    p = hit / n_est if n_est else (1.0 if not n_ref else 0.0)
    r = hit / n_ref if n_ref else (1.0 if not n_est else 0.0)
    return {"p": round(p, 4), "r": round(r, 4), "f": round(2 * p * r / (p + r), 4) if p + r else 0.0, "n": n_ref}


def _minor(q: str) -> bool:
    return q.startswith("m") and not q.startswith("maj") or q == "dim"


def truth(spec: dict) -> dict:
    from app.engine.arranger import contracts as K

    ppq = K.beat_ticks(spec)
    per = 60.0 / K.app_bpm(spec)
    out = {}
    for t in spec["tracks"]:
        out[t["role"]] = [(n["start_tick"] / ppq * per, n["pitch"], n["duration_tick"] / ppq * per) for n in t["notes"]]
    chords = [(c["start_tick"] / ppq * per, c["end_tick"] / ppq * per, c["root"], _minor(c.get("quality") or "")) for c in spec["chords"]]
    bounds = [s["start_tick"] / ppq * per for s in spec["sections"]][1:]
    return {"notes": out, "chords": chords, "bounds": bounds, "bpm": K.app_bpm(spec), "key": spec["key"],
            "end": spec["total_ticks"] / ppq * per}


def render(spec: dict, wd: Path) -> tuple[Path, dict]:
    from app.engine import native_render as NR
    from app.engine.arranger import audio_score as AS

    plan, _ = AS.plan_from_spec(spec, wd)
    rep = NR.render(plan, wd, wd / "mix.wav", sr=44100, stems_dir=wd / "stems_out", timeout=600)
    if rep.get("error"):
        raise RuntimeError(rep["error"])
    roles = {t["id"]: t["role"] for t in spec["tracks"]}
    stems = {}
    for st in rep.get("stems") or []:
        if st.get("kind") == "track" and str(st["id"]) in roles:
            role = roles[str(st["id"])]
            dst = wd / f"{role}.wav"
            os.replace(st["file"], dst)
            stems[role] = dst
    return wd / "mix.wav", stems


def analyse(inputs: list[Path], mode: str, forced: dict | None, model: str) -> dict:
    from app.engine import project as P

    job = P.Job(id=f"bench{time.time_ns()}", inputs=[str(x) for x in inputs], mode=mode, model=model, title="bench",
                forced_kinds=forced)
    pid = P.analyze(job)
    return P.build(pid)


def est_notes(b: dict) -> dict:
    tm = b["timing"]
    out = {}
    for t in b["tracks"]:
        if t.get("virtual"):
            continue
        out[t["id"]] = {"kind": t["kind"], "drums": t["is_drums"],
                        "notes": [(n[0] * tm["period"] - tm["pad"], int(n[2])) for n in t["notes"]]}
    return out


def chord_acc(ref: list, b: dict, end: float, quality: bool = False) -> float | None:
    tm = b["timing"]
    est = [(c["start"] * tm["period"] - tm["pad"], c["end"] * tm["period"] - tm["pad"], c["root"], _minor(c.get("kind") or "")) for c in b["chords"]]
    ok = tot = 0
    t = 0.0
    while t < end:
        r = next((c for c in ref if c[0] <= t < c[1]), None)
        if r is not None:
            e = next((c for c in est if c[0] <= t < c[1] and c[2] is not None), None)
            tot += 1
            ok += int(e is not None and int(e[2]) % 12 == int(r[2]) % 12 and (not quality or e[3] == r[3]))
        t += 0.25
    return round(ok / tot, 4) if tot else None


def bound_f(ref: list, b: dict, tol: float) -> float:
    tm = b["timing"]
    est = [s["start"] * tm["period"] - tm["pad"] for s in b["sections"]][1:]
    h, nr, ne = match([(x, 0) for x in ref], [(x, 0) for x in est], tol, pitch=False)
    return prf(h, nr, ne)["f"]


def song_metrics(gt: dict, b: dict, mode: str) -> dict:
    est = est_notes(b)
    bpm = b["timing"]["detected_bpm"]
    m = {"bpm_err": round(abs(bpm - gt["bpm"]), 3),
         "bpm_ok": int(min(abs(bpm * f - gt["bpm"]) for f in (1, 2, 0.5, 1.5, 2 / 3)) < 1.5),
         "bpm_exact": int(abs(bpm - gt["bpm"]) < 1.5)}
    k = b["detected_key"]
    m["key_ok"] = int(int(k["tonic"]) % 12 == gt["key"]["tonic"] and k["mode"] == gt["key"]["mode"])
    rel = (gt["key"]["tonic"] + (3 if gt["key"]["mode"] == "minor" else 9)) % 12
    m["key_rel"] = int(m["key_ok"] or int(k["tonic"]) % 12 == rel)
    m["key_est"] = f"{k['tonic']} {k['mode']}"
    m["key_ref"] = f"{gt['key']['tonic']} {gt['key']['mode']}"
    m["chord_root"] = chord_acc(gt["chords"], b, gt["end"])
    m["chord_full"] = chord_acc(gt["chords"], b, gt["end"], True)
    m["section_f"] = bound_f(gt["bounds"], b, 60.0 / gt["bpm"] * 2)
    roles = {}
    drum_ref = [(t, DRUM_CLASS.get(p)) for r in ("drums", "perc") for t, p, _ in gt["notes"].get(r, []) if DRUM_CLASS.get(p)]
    drum_est = [(t, DRUM_CLASS.get(p)) for v in est.values() if v["drums"] for t, p in v["notes"] if DRUM_CLASS.get(p)]
    for cls in ("kick", "snare", "hihat", "toms", "cymbals"):
        r = [x for x in drum_ref if x[1] == cls]
        e = [x for x in drum_est if x[1] == cls]
        if r or e:
            roles[f"drum_{cls}"] = prf(*match(r, e))
    if mode == "stems":
        for role, notes in gt["notes"].items():
            if role in ("drums", "perc", "fx") or not notes:
                continue
            e = est.get(role)
            ref = [(t, p) for t, p, _ in notes]
            got = e["notes"] if e else []
            roles[role] = prf(*match(ref, got))
            roles[role + "_onset"] = prf(*match(ref, got, pitch=False))
            roles[role + "_pc"] = prf(*match([(t, p % 12) for t, p in ref], [(t, p % 12) for t, p in got]))
    else:
        mel = [(t, p) for r, ns in gt["notes"].items() if r not in ("drums", "perc", "fx", "bass") for t, p, _ in ns]
        bass = [(t, p) for t, p, _ in gt["notes"].get("bass", [])]
        eb = [n for v in est.values() if v["kind"] == "bass" for n in v["notes"]]
        em = [n for v in est.values() if not v["drums"] and v["kind"] not in ("bass", "vocals") for n in v["notes"]]
        roles["bass"] = prf(*match(bass, eb))
        roles["melodic"] = prf(*match(mel, em))
        roles["melodic_onset"] = prf(*match(mel, em, pitch=False))
    m["roles"] = roles
    return m


def summarize(rows: list) -> dict:
    out = {}
    for key in ("bpm_err", "bpm_ok", "bpm_exact", "key_ok", "key_rel", "chord_root", "chord_full", "section_f", "seconds"):
        vals = [r[key] for r in rows if r.get(key) is not None]
        if vals:
            out[key] = round(statistics.mean(vals), 4)
    roles = {}
    for r in rows:
        for k, v in r["roles"].items():
            roles.setdefault(k, []).append(v)
    for k, vs in sorted(roles.items()):
        h = sum(v["r"] * v["n"] for v in vs)
        n = sum(v["n"] for v in vs)
        out[k] = {"f": round(statistics.mean(v["f"] for v in vs), 4), "p": round(statistics.mean(v["p"] for v in vs), 4),
                  "r": round(h / n, 4) if n else None, "songs": len(vs)}
    return out


def run(songs: int, seconds: float, mode: str, model: str, seed0: int, log=print) -> dict:
    from app.engine import native_render as NR
    from app.engine import project as P
    from app.engine.arranger import engine as E

    if not NR.binary():
        raise RuntimeError("no native renderer")
    base = Path(tempfile.mkdtemp(prefix="inkbeat_abench_"))
    ws = base / "ws"
    ws.mkdir()
    P.workspace = lambda: ws
    rows = []
    for i in range(songs):
        req = dict(SONGS[i % len(SONGS)], seconds=seconds, seed=seed0 + i)
        import random

        random.seed(i)
        try:
            import torch

            torch.manual_seed(i)
        except Exception:
            pass
        spec = E.generate(req)
        wd = base / f"s{i}"
        wd.mkdir()
        t0 = time.time()
        mix, stems = render(spec, wd)
        gt = truth(spec)
        if mode == "stems":
            files = [p for r, p in stems.items() if r != "fx"]
            forced = {p.name: ROLE_KIND.get(r, "other") for r, p in stems.items()}
            b = analyse(files, "stems", forced, model)
        else:
            b = analyse([mix], "mix", None, model)
        for t in b["tracks"]:
            src = next((x for x in stems if t["id"] == x or t["id"].startswith(x + "_")), None)
            if src and mode == "stems":
                t["id"] = src
        m = song_metrics(gt, b, mode)
        m.update(genre=spec["genre"], seed=spec["seed"], seconds=round(time.time() - t0, 1))
        rows.append(m)
        import shutil

        shutil.rmtree(wd, ignore_errors=True)
        for x in list(ws.iterdir()):
            shutil.rmtree(x, ignore_errors=True)
        log(json.dumps({k: v for k, v in m.items() if k != "roles"}, ensure_ascii=False),
            {k: v["f"] for k, v in m["roles"].items()})
    from app.engine import beatnet, drumnet

    import shutil

    shutil.rmtree(base, ignore_errors=True)
    return {"mode": mode, "model": model, "songs": songs, "seconds": seconds, "seed0": seed0,
            "drums_net": drumnet.available(), "beat_net": beatnet.available(), "summary": summarize(rows), "rows": rows}


def compare(new: dict, old: dict, tol: float = 0.01) -> list[str]:
    bad = []
    a, b = new["summary"], old["summary"]
    for k, v in b.items():
        if k not in a:
            continue
        if not isinstance(v, (int, float, dict)) or k == "seconds":
            continue
        if k == "bpm_err":
            if a[k] > v + 0.05:
                bad.append(f"{k}: {v} -> {a[k]}")
        elif isinstance(v, dict):
            if a[k]["f"] < v["f"] - tol:
                bad.append(f"{k}: {v['f']} -> {a[k]['f']}")
        elif a[k] < v - tol:
            bad.append(f"{k}: {v} -> {a[k]}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--songs", type=int, default=16)
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--mode", choices=["stems", "mix"], default="stems")
    ap.add_argument("--model", default="6")
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--out")
    ap.add_argument("--compare")
    ap.add_argument("--no-bleed", action="store_true")
    a = ap.parse_args()
    if a.no_bleed:
        from app.engine import project as P

        P._cross_bleed_filter = lambda *x, **k: None
    res = run(a.songs, a.seconds, a.mode, a.model, a.seed)
    print(json.dumps(res["summary"], ensure_ascii=False, indent=1))
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.compare and Path(a.compare).exists():
        bad = compare(res, json.loads(Path(a.compare).read_text(encoding="utf-8")))
        if bad:
            print("REGRESSIONS:\n" + "\n".join(bad))
            sys.exit(1)
        print("no regressions")


if __name__ == "__main__":
    main()
