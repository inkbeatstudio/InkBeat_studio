from __future__ import annotations

import importlib
import json
import random
import shutil
import statistics
import sys
import threading
import zipfile
from pathlib import Path

import numpy as np

URL = "https://github.com/m-malandro/composers-assistant-REAPER/releases/download/v2.1.0/composers.assistant.v.2.1.0.zip"
ZIP_SIZE = 716231513
BASE = "Scripts/composers_assistant_v2/"
MODEL = BASE + "models_permuted_labels/unjoined/infill/finetuned_epoch_49_0/model/"
CODE = ["constants", "containers", "midisong", "encoding_functions", "preprocessing_functions", "tokenizer_functions", "spm_train_functions",
        "unjoined_vocab_tokenizer", "nn_str_functions"]
LEGAL = ["license.txt", "disclaimer.txt", "acknowledgments.html"]
MAX_TOKENS = 1650
MAX_MASKS = 256
_LOCK = threading.Lock()
_MODS: dict = {}


def ready(dst: Path) -> bool:
    return (dst / "ready.json").exists() and (dst / "weights.npz").exists() and all((dst / "ca" / f"{m}.py").exists() for m in CODE)


def unpack(zip_path: Path, dst: Path, progress=None) -> Path:
    from .t5np import load_torch_zip

    dst.mkdir(parents=True, exist_ok=True)
    code = dst / "ca"
    code.mkdir(exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for m in CODE:
            (code / f"{m}.py").write_bytes(z.read(BASE + f"{m}.py"))
        for f in LEGAL:
            (dst / f).write_bytes(z.read(BASE + f))
        (dst / "config.json").write_bytes(z.read(MODEL + "config.json"))
        tmp = dst / "model.bin.part"
        with z.open(MODEL + "pytorch_model.bin") as src, open(tmp, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 22)
    if progress:
        progress(0.5)
    sd = load_torch_zip(tmp)
    np.savez(dst / "weights.npz", **{k: v.astype(np.float16) for k, v in sd.items()})
    del sd
    tmp.unlink()
    (dst / "ready.json").write_text(json.dumps({"source": URL, "license": "MIT"}), encoding="utf-8")
    if progress:
        progress(1.0)
    return dst


def _mods(dst: Path) -> dict:
    key = str(dst)
    if key in _MODS:
        return _MODS[key]
    path = str(dst / "ca")
    saved = {m: sys.modules.pop(m) for m in CODE if m in sys.modules}
    sys.path.insert(0, path)
    try:
        mods = {m: importlib.import_module(m) for m in CODE}
    finally:
        sys.path.remove(path)
        for m in CODE:
            sys.modules.pop(m, None)
        sys.modules.update(saved)
    _MODS[key] = mods
    return mods


def _model(dst: Path):
    from .t5np import T5

    cfg = json.loads((dst / "config.json").read_text(encoding="utf-8"))
    with np.load(dst / "weights.npz") as w:
        weights = {k: w[k] for k in w.files}
    return T5(weights, cfg)


def _song(M: dict, tracks: list, bpb: float, bars: int):
    ms, pre, enc, cs = M["midisong"], M["preprocessing_functions"], M["encoding_functions"], M["constants"]
    mes = [round(i * bpb * 960) for i in range(bars + 5)]
    S = ms.MidiSong(cpq=960, tempo_changes=[ms.TempoChange(val=120, click=m) for m in mes])
    for t in tracks:
        T = ms.Track(inst=128 if t["drums"] else int(t["program"]) % 128, name=t["id"])
        for st, du, p, v in t["notes"]:
            a, b = round(st * 960), round((st + max(du, 0.02)) * 960)
            if 0 <= a < mes[-1] and b < mes[-1]:
                T.notes.append(ms.Note(pitch=int(p), vel=int(v or 90), click=a, end=b))
        S.tracks.append(T)
    S.sort_tracks_by_inst()
    pre.apply_simplified_drum_map(S)
    S = ms.MidiSongByMeasure.from_MidiSong(S, measure_endpoints=mes, consume_calling_song=True)
    S.quantize_notes_by_measure(q=cs.QUANTIZE)
    S.change_cpq(ms.extended_lcm(cs.QUANTIZE))
    enc.transpose_into_acceptable_ranges_TT(S)
    for t in S.tracks:
        t.sort()
    return S


def _octave(pitch: int, lo: int, hi: int) -> int:
    if hi - lo < 11:
        return pitch
    while pitch < lo:
        pitch += 12
    while pitch > hi:
        pitch -= 12
    return pitch


def _vel_at(q: float, bpb: float, lo: int, hi: int) -> int:
    if abs(q) < 1e-6:
        return hi
    if abs(q - round(q)) < 1e-6:
        return round((lo + 2 * hi) / 3) if int(round(q)) % 2 == 0 else round((2 * lo + hi) / 3)
    return lo


def infill(dst: Path, tracks: list, bpb: float, from_bar: int, to_bar: int, targets: list, seed: int | None = None, temperature: float = 1.0,
           progress=None, cancel=None) -> dict:
    with _LOCK:
        M = _mods(dst)
        cs, enc, tok, nns = M["constants"], M["encoding_functions"], M["tokenizer_functions"], M["nn_str_functions"]
        tk = M["unjoined_vocab_tokenizer"].UnjoinedTokenizer("unjoined_include_note_duration_commands")
        cpq = M["midisong"].extended_lcm(cs.QUANTIZE)
        end_bar = max([to_bar] + [int(max(n[0] + n[1] for n in t["notes"]) // bpb) + 1 for t in tracks if t["notes"]])
        targets = [str(x) for x in targets]
        tracks = [dict(t, id=str(t["id"])) for t in tracks]
        keep = [dict(t, notes=[n for n in t["notes"] if not (t["id"] in targets and from_bar * bpb - 1e-6 <= n[0] < to_bar * bpb - 1e-6)]) for t in tracks]
        rng = random.Random(seed)
        ctx = 4
        while True:
            c0, c1 = max(0, from_bar - ctx), min(end_bar, to_bar + ctx)
            near = [t for t in keep if t["id"] in targets or any(c0 * bpb <= n[0] < c1 * bpb for n in t["notes"])]
            S = _song(M, near, bpb, max(c1, to_bar) + 1)
            idx = {t.name: i for i, t in enumerate(S.tracks)}
            masks = [(idx[t], m) for t in targets if t in idx for m in range(from_bar, to_bar)][:MAX_MASKS]
            order = rng.sample(masks, len(masks))
            st = rng.randint(0, 255 - (len(order) - 1)) if order else 0
            dyn = {m: enc.DYNAMICS_DEFAULTS[5] for m in range(c0, max(c1, to_bar))}
            s, _ = enc.encode_midisongbymeasure_with_masks(S, note_off_treatment=tok.spm_type_to_note_off_treatment(cs.SPM_TYPE), mask_locations=order,
                                                           measure_slice=(c0, max(c1, to_bar)), include_heads_for_empty_masked_measures=True,
                                                           return_labels_too=False, extra_id_st=st, extra_id_max=255, velocity_overrides=dyn)
            ids = tk.Encode(s)
            if len(ids) <= MAX_TOKENS or ctx == 0:
                break
            ctx -= 1
        if not order:
            return {}
        if progress:
            progress(0.12)
        model = _model(dst)
        if progress:
            progress(0.2)
        budget = max(64, min(3200, 120 * len(order)))
        out = model.generate(ids, tk.pad_id(), tk.eos_id(), max_new=budget, min_len=10, top_p=0.85, temperature=temperature, seed=seed,
                             on_step=(lambda i: progress(0.2 + 0.78 * min(1.0, i / budget)) if i % 16 == 0 else None) if progress else None, cancel=cancel)
        del model
        ins = nns.instructions_by_extra_id(tk.Decode(out))
        names = {i: t.name for i, t in enumerate(S.tracks)}
        src = {t["id"]: t for t in tracks}
        res = {t: [] for t in targets}
        for k, (tr, m) in enumerate(order):
            tid = names[tr]
            info = src[tid]
            inst = 128 if info["drums"] else int(info["program"]) % 128
            lo, hi = cs.ACCEPTABLE_NOTE_RANGE_BY_INST_RPR[inst]
            vels = [n[3] for n in info["notes"] if n[3]] or [96]
            vhi = int(min(127, statistics.median(vels) + 8))
            vlo = int(max(30, vhi - 14))
            pos, dur = 0.0, 0.5
            seen = set()
            for x in ins.get(f"<extra_id_{st + k}>", []):
                if not x or x[0] not in "wdND":
                    continue
                a, _, b = x.partition(":")
                try:
                    val = int(b)
                except ValueError:
                    continue
                if a == "d":
                    dur = val / cpq
                elif a == "w":
                    pos += val / cpq
                elif pos < bpb - 1e-6:
                    p = val if a == "D" else _octave(val, lo, hi)
                    d = min(dur, bpb - pos) if a == "D" else dur
                    key = (round(pos, 4), p)
                    if key in seen:
                        continue
                    seen.add(key)
                    res[tid].append([round(m * bpb + pos, 5), round(max(0.05, d), 5), int(p), _vel_at(pos, bpb, vlo, vhi)])
        for tid, ns in res.items():
            info = src[tid]
            old = [n[2] for n in info["notes"]]
            if ns and old and not info["drums"]:
                shift = 12 * round((statistics.median(old) - statistics.median([n[2] for n in ns])) / 12)
                ns[:] = [[a, b, max(0, min(127, p + shift)), v] for a, b, p, v in ns]
            ns.sort()
        if progress:
            progress(1.0)
        return res


SCALES = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10)}


def melody_score(notes: list, bpb: float, bars: int, tonic: int, mode: str) -> float:
    if len(notes) < 3:
        return 0.0
    ns = sorted(notes)
    pcs = {(tonic + x) % 12 for x in SCALES.get(mode, SCALES["minor"])}
    ps = [n[2] for n in ns]
    in_key = sum(1 for p in ps if p % 12 in pcs) / len(ps)
    span = max(ps) - min(ps)
    rng = 1.0 if 7 <= span <= 16 else max(0.0, 1 - abs(span - (7 if span < 7 else 16)) / 8)
    iv = [abs(b - a) for a, b in zip(ps, ps[1:])]
    steps = sum(1 for x in iv if x <= 2) / len(iv)
    leaps = sum(1 for x in iv if x > 9) / len(iv)
    motion = max(0.0, 1 - abs(steps - 0.62) / 0.62) * (1 - min(1.0, 3 * leaps))
    same = sum(1 for x in iv if x == 0) / len(iv)
    motion *= 1 - max(0.0, same - 0.35)
    durs = {round(n[1] * 4) for n in ns}
    rhythm = min(1.0, len(durs) / 3)
    per_bar = len(ns) / max(1, bars)
    dens = 1.0 if 2 <= per_bar <= 8 else max(0.0, 1 - abs(per_bar - (2 if per_bar < 2 else 8)) / 6)
    half = bars // 2 * bpb
    a = {(round(n[0] % half, 2), n[2]) for n in ns if n[0] < half} if half else set()
    b = {(round(n[0] % half, 2), n[2]) for n in ns if n[0] >= half} if half else set()
    sim = len(a & b) / max(1, len(a | b))
    hook = 1.0 - abs(sim - 0.5) * 1.2
    ends = 1.0 if ps[-1] % 12 in {tonic % 12, (tonic + (3 if mode == "minor" else 4)) % 12, (tonic + 7) % 12} else 0.6
    return round(0.3 * in_key + 0.12 * rng + 0.2 * motion + 0.1 * rhythm + 0.1 * dens + 0.12 * max(0.0, hook) + 0.06 * ends, 4)


MELODY_OK = 0.75


def improve_melody(dst: Path, tracks: list, lead: str, bpb: float, from_bar: int, to_bar: int, tonic: int, mode: str, variants: int = 2,
                   seed: int | None = None, progress=None) -> dict:
    lead = str(lead)
    bars = to_bar - from_bar
    base = from_bar * bpb
    orig = next((t for t in tracks if str(t["id"]) == lead), None)
    if orig is None:
        return {"notes": [], "score": 0.0}
    cur = [[n[0] - base, n[1], n[2], n[3]] for n in orig["notes"] if base - 1e-6 <= n[0] < to_bar * bpb - 1e-6]
    rnd = random.Random(seed)
    best, tried = None, []
    for k in range(max(1, variants)):
        sub = (lambda f, k=k: progress((k + f) / max(1, variants))) if progress else None
        res = infill(dst, tracks, bpb, from_bar, to_bar, [lead], seed=rnd.randrange(1 << 30), temperature=0.95 + 0.1 * k, progress=sub)
        ns = [[n[0] - base, n[1], n[2], n[3]] for n in res.get(lead, [])]
        sc = melody_score(ns, bpb, bars, tonic, mode)
        tried.append(sc)
        if best is None or sc > best[0]:
            best = (sc, ns)
        if sc >= MELODY_OK:
            break
    return {"notes": best[1], "score": best[0], "tried": tried, "original": melody_score(cur, bpb, bars, tonic, mode), "bars": bars}
