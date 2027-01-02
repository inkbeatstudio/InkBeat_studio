from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from pathlib import Path

import numpy as np

from . import extra_models as X
from . import sidecar

GM_FAMILY = [(0, 7, "Клавішні", "piano"), (8, 15, "Перкусія тональна", "piano"), (16, 23, "Орган", "piano"), (24, 31, "Гітара", "guitar"),
             (32, 39, "Бас", "bass"), (40, 47, "Струнні", "strings"), (48, 55, "Ансамбль", "strings"), (56, 63, "Мідні", "brass"),
             (64, 71, "Язичкові", "woodwinds"), (72, 79, "Флейти", "woodwinds"), (80, 87, "Синт-соло", "synth"), (88, 95, "Синт-пед", "pad"),
             (96, 103, "Синт-ефекти", "synth"), (104, 111, "Етнічні", "other"), (112, 119, "Ударні тональні", "other"), (120, 127, "Ефекти", "fx")]
TAGS = [
    ("genre", "pop", "Поп", "pop music"), ("genre", "rock", "Рок", "rock music with electric guitars"), ("genre", "hiphop", "Хіп-хоп", "hip hop beat with rap"),
    ("genre", "edm", "Електронна", "electronic dance music"), ("genre", "jazz", "Джаз", "jazz music"), ("genre", "classical", "Класика", "classical orchestral music"),
    ("genre", "folk", "Фолк", "acoustic folk music"), ("genre", "metal", "Метал", "heavy metal music"), ("genre", "rnb", "R&B / соул", "r&b soul music"),
    ("genre", "lofi", "Lo-fi", "lo-fi chill beat"), ("genre", "ambient", "Ембієнт", "ambient atmospheric music"), ("genre", "latin", "Латина", "latin music"),
    ("mood", "happy", "Весела", "happy upbeat music"), ("mood", "sad", "Сумна", "sad melancholic music"), ("mood", "energetic", "Енергійна", "energetic intense music"),
    ("mood", "calm", "Спокійна", "calm relaxing music"), ("mood", "dark", "Темна", "dark tense music"), ("mood", "romantic", "Романтична", "romantic tender music"),
    ("mood", "epic", "Епічна", "epic cinematic music"),
    ("inst", "vocals", "Вокал", "singing voice"), ("inst", "guitar", "Гітара", "guitar"), ("inst", "piano", "Фортепіано", "piano"), ("inst", "synth", "Синтезатор", "synthesizer"),
    ("inst", "strings", "Струнні", "string section violins"), ("inst", "brass", "Мідні", "brass section trumpets"), ("inst", "drums", "Барабани", "drum kit"),
    ("inst", "bass", "Бас", "bass guitar"), ("inst", "flute", "Флейта", "flute"), ("inst", "sax", "Саксофон", "saxophone"),
]
TAG_NAMES = {t[1]: t[2] for t in TAGS}
GROUP_NAMES = {"genre": "Жанр", "mood": "Настрій", "inst": "Інструменти"}


def family(program: int, drums: bool = False) -> tuple[str, str]:
    if drums:
        return "Барабани", "drums"
    for lo, hi, name, kind in GM_FAMILY:
        if lo <= program <= hi:
            return name, kind
    return "Інше", "other"


def need(key: str):
    if X.path(key) is None:
        raise ValueError(f"Потрібен модуль «{X.CATALOG[key]['title']}». Він встановлюється автоматично; стан видно в Налаштування → Додаткові модулі.")


def models_dir(key: str) -> Path:
    d = X.folder() / X.CATALOG[key]["file"]
    sub = X.CATALOG[key].get("sub")
    return d / sub if sub else d


PLANNER_ORDER = ("song_plan_4b", "song_plan_17", "song_plan")


def pick_planner(want: str | None) -> str:
    keys = list(PLANNER_ORDER)
    start = keys.index(want) if want in keys else len(keys) - 1
    for k in keys[start:]:
        if X.path(k) is not None:
            return k
    return "song_plan"


def piano_available() -> bool:
    return X.path("piano") is not None


def piano_notes(y: np.ndarray, sr: int, progress=None) -> tuple[list, list]:
    import librosa
    import torch
    from piano_transcription_inference import PianoTranscription

    need("piano")
    mono = np.atleast_2d(y).mean(axis=0).astype(np.float32)
    a16 = librosa.resample(mono, orig_sr=sr, target_sr=16000) if sr != 16000 else mono
    if progress:
        progress(0.08)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tr = PianoTranscription(device=dev, checkpoint_path=str(X.path("piano")))
    if progress:
        progress(0.2)
    res = tr.transcribe(a16, None)
    if progress:
        progress(0.97)
    out = []
    for ev in res.get("est_note_events") or []:
        t0, t1 = float(ev["onset_time"]), float(ev["offset_time"])
        if t1 - t0 < 0.02:
            continue
        out.append([round(t0, 4), round(t1 - t0, 4), int(ev["midi_note"]), int(max(1, min(127, ev.get("velocity", 90))))])
    pedal = [[round(float(p.get("onset_time", p.get("osnet_time", 0.0))), 4), round(float(p["offset_time"]), 4)] for p in res.get("est_pedal_events") or []]
    out.sort(key=lambda n: (n[0], n[2]))
    return out, pedal


def read_midi(path: Path) -> list[dict]:
    import mido

    mid = mido.MidiFile(str(path))
    tracks: dict[tuple[int, int], dict] = {}
    t = 0.0
    prog = [0] * 16
    on: dict[tuple[int, int], list] = {}
    for msg in mid:
        t += msg.time
        if msg.type == "program_change":
            prog[msg.channel] = msg.program
        elif msg.type in ("note_on", "note_off"):
            k = (msg.channel, msg.note)
            if msg.type == "note_on" and msg.velocity > 0:
                on.setdefault(k, []).append((t, msg.velocity, prog[msg.channel]))
            elif on.get(k):
                t0, vel, pg = on[k].pop(0)
                drums = msg.channel == 9
                key = (9 if drums else msg.channel, -1 if drums else pg)
                g = tracks.setdefault(key, {"program": 0 if drums else pg, "drums": drums, "notes": []})
                g["notes"].append([round(t0, 4), round(max(0.02, t - t0), 4), int(msg.note), int(vel)])
    out = []
    for g in tracks.values():
        if not g["notes"]:
            continue
        name, kind = family(g["program"], g["drums"])
        g.update(name=name, kind=kind)
        g["notes"].sort(key=lambda n: (n[0], n[2]))
        out.append(g)
    out.sort(key=lambda g: (g["drums"], g["program"]))
    return out


def write_midi(path: Path, parts: list[dict], bpm: float = 120.0):
    import mido

    mid = mido.MidiFile(ticks_per_beat=480)
    tempo = mido.bpm2tempo(bpm)
    tps = 480 / (60.0 / bpm)
    for i, part in enumerate(parts):
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        ch = 9 if part.get("drums") else (i if i < 9 else i + 1) % 16
        if i == 0:
            tr.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
        if not part.get("drums"):
            tr.append(mido.Message("program_change", channel=ch, program=int(part.get("program", 0)) % 128, time=0))
        ev = []
        for s, d, p, v in part["notes"]:
            ev.append((round(s * tps), 1, int(p), int(v)))
            ev.append((round((s + d) * tps), 0, int(p), 0))
        ev.sort(key=lambda e: (e[0], e[1]))
        last = 0
        for tick, kind, p, v in ev:
            tr.append(mido.Message("note_on" if kind else "note_off", channel=ch, note=max(0, min(127, p)), velocity=max(1, min(127, v)) if kind else 0, time=max(0, tick - last)))
            last = tick
    mid.save(str(path))


def accompany(melody: list[dict], start: float, end: float, work: Path, bpm: float, progress=None) -> list[dict]:
    need("accomp")
    work.mkdir(parents=True, exist_ok=True)
    src = work / f"acc_in_{uuid.uuid4().hex[:6]}.mid"
    out = src.with_name(src.stem.replace("_in_", "_out_") + ".mid")
    write_midi(src, melody, 120.0)
    keep = sorted({int(m.get("program", 0)) for m in melody if not m.get("drums")}) or [0]
    try:
        sidecar.run("accomp", "accomp", {"src": str(src), "out": str(out), "model": str(models_dir("accomp")), "start": start, "end": end, "keep": keep}, progress)
        parts = read_midi(out)
    finally:
        src.unlink(missing_ok=True)
        out.unlink(missing_ok=True)
    return [p for p in parts if p["notes"]]


def tags(src: Path, progress=None) -> list[dict]:
    need("clap")
    labels = [{"group": g, "id": i, "en": en} for g, i, _, en in TAGS]
    res = sidecar.run("clap", "clap_tags", {"model": str(models_dir("clap")), "src": str(src), "labels": labels}, progress)
    out = []
    for g in res["tags"]:
        out.append({"group": g["group"], "name": GROUP_NAMES.get(g["group"], g["group"]),
                    "top": [{"id": t["id"], "name": TAG_NAMES.get(t["id"], t["id"]), "p": t["p"]} for t in g["top"]]})
    order = {"genre": 0, "mood": 1, "inst": 2}
    return sorted(out, key=lambda g: order.get(g["group"], 9))


def _index_file() -> Path:
    return models_dir("clap") / "index.json"


def load_index() -> dict:
    try:
        return json.loads(_index_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def index_files(files: list[Path], progress=None) -> int:
    need("clap")
    idx = load_index()
    todo = []
    for f in files:
        try:
            st = f.stat()
        except OSError:
            continue
        key = str(f)
        if key in idx and idx[key].get("m") == int(st.st_mtime):
            continue
        todo.append(f)
    if todo:
        res = sidecar.run("clap", "clap_index", {"model": str(models_dir("clap")), "files": [str(f) for f in todo]}, progress)
        for f in todo:
            v = res["vectors"].get(str(f))
            if v:
                idx[str(f)] = {"m": int(f.stat().st_mtime), "v": v}
    live = {str(f) for f in files}
    idx = {k: v for k, v in idx.items() if k in live or Path(k).exists()}
    _index_file().write_text(json.dumps(idx), encoding="utf-8")
    return len(todo)


def search(text: str, files: list[Path] | None = None, top: int = 30, progress=None) -> list[dict]:
    need("clap")
    if files is not None:
        index_files(files, (lambda f: progress(0.85 * f)) if progress else None)
    idx = load_index()
    if not idx:
        return []
    res = sidecar.run("clap", "clap_text", {"model": str(models_dir("clap")), "texts": [text]})
    q = np.asarray(res["vectors"][0], dtype=np.float32)
    keys = [k for k in idx if files is None or k in {str(f) for f in files}]
    if not keys:
        return []
    M = np.asarray([idx[k]["v"] for k in keys], dtype=np.float32)
    sims = M @ q
    order = np.argsort(-sims)[:top]
    if progress:
        progress(1.0)
    return [{"path": keys[i], "name": Path(keys[i]).name, "score": round(float(sims[i]), 4)} for i in order]


LANGS = [("uk", "Українська"), ("en", "English"), ("pl", "Polski"), ("de", "Deutsch"), ("fr", "Français"), ("es", "Español"), ("it", "Italiano"),
         ("pt", "Português"), ("ja", "日本語"), ("ko", "한국어"), ("zh", "中文"), ("unknown", "Без мови / автоматично")]


KEY_RE = re.compile(r"^([A-G])([#b♯♭]?)\s+(major|minor)$", re.I)
SECTION_RE = re.compile(r"^\[([^\]]+)\]$")


def _plan_key(v) -> str | None:
    m = KEY_RE.match(str(v or "").strip())
    if not m:
        return None
    acc = {"♯": "#", "♭": "b"}.get(m.group(2), m.group(2))
    return f"{m.group(1).upper()}{acc} {m.group(3).lower()}"


def _plan_lyrics(text: str) -> str:
    out, blank = [], False
    for raw in str(text or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            if out and not blank:
                out.append("")
            blank = True
            continue
        blank = False
        if re.match(r"^#\s*lyrics?$", line, re.I):
            continue
        m = SECTION_RE.match(line)
        out.append(f"[{m.group(1).strip().lower()}]" if m else line)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out)[:6000]


def _plan_title(lyrics: str, query: str) -> str:
    lines = [x for x in lyrics.split("\n")]
    pick = ""
    for i, x in enumerate(lines):
        if x.startswith("[chorus") and i + 1 < len(lines) and lines[i + 1] and not lines[i + 1].startswith("["):
            pick = lines[i + 1]
            break
    if not pick:
        pick = next((x for x in lines if x and not x.startswith("[")), "") or query
    pick = re.sub(r"[\s,.;:!?…—–-]+$", "", pick.strip())
    words = pick.split()
    return (" ".join(words[:6]) if len(words) > 6 else pick)[:60].strip() or "Нова пісня"


def plan_song(args: dict, progress=None) -> dict:
    key = pick_planner(args.get("planner"))
    need(key)
    query = str(args.get("query") or "").strip()[:600]
    if len(query) < 3:
        raise ValueError("Опишіть пісню хоча б кількома словами: про що вона, настрій і жанр.")
    instrumental = bool(args.get("instrumental"))
    dur = int(max(15, min(285, float(args.get("duration") or 90))))
    lang = str(args.get("lang") or "uk")
    payload = {"models": str(models_dir(key)), "query": query, "instrumental": instrumental, "duration": dur,
               "lang": lang, "seed": args.get("seed"), "temperature": float(args.get("temperature") or 0.85), "cot_only": bool(args.get("cot_only"))}
    try:
        meta = sidecar.run("song", "plan", payload, progress)
    except sidecar.CrashError as e:
        raise RuntimeError(f"Не вдалося скласти пісню: процес аварійно завершився ({e}). Закрийте інші програми й спробуйте ще раз.") from e
    except RuntimeError as e:
        msg = str(e)
        if re.search(r"[а-яіїєґ]", msg, re.I):
            raise
        raise RuntimeError("Не вдалося скласти пісню. Технічна причина: " + msg[:200]) from e
    lyrics = "" if instrumental else _plan_lyrics(meta.get("lyrics") or "")
    if lyrics.strip().lower() in ("[instrumental]", "[inst]"):
        lyrics = ""
    try:
        bpm = int(float(str(meta.get("bpm") or "").split()[0]))
        bpm = bpm if 40 <= bpm <= 220 else None
    except (ValueError, IndexError):
        bpm = None
    ts = str(meta.get("timesignature") or "4").split("/")[0].strip()
    caption = re.sub(r"\s+", " ", str(meta.get("caption") or "")).strip()[:1200]
    genres = str(meta.get("genres") or "").strip()
    if genres and genres.lower() not in caption.lower():
        caption = (caption + ", " + genres).strip(", ")
    return {"title": _plan_title(lyrics, query) if lyrics else (query[:60] or "Нова пісня"), "prompt": caption or query, "lyrics": lyrics,
            "bpm": bpm, "key": _plan_key(meta.get("keyscale")), "ts": ts if ts in ("2", "3", "4", "6") else "4",
            "lang": lang if not instrumental else "unknown", "duration": dur, "instrumental": instrumental or not lyrics,
            "mixed_lang": bool(meta.get("mixed_lang")), "planner": key}


def planner_ready() -> str | None:
    return next((k for k in PLANNER_ORDER if X.path(k) is not None), None)


def enrich(args: dict, progress=None) -> dict:
    prompt = re.sub(r"\s+", " ", str(args.get("prompt") or "")).strip()
    if not prompt or planner_ready() is None:
        return {}
    task = args.get("task") or "text2music"
    instrumental = bool(args.get("instrumental")) or not str(args.get("lyrics") or "").strip()
    query = prompt
    lyr = str(args.get("lyrics") or "").strip()
    if not instrumental and lyr:
        words = re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", lyr)).strip()[:200]
        query = f"{prompt}. Song lyrics begin: {words}"
    try:
        meta = plan_song({"query": query, "instrumental": instrumental, "duration": args.get("duration") or 90, "lang": args.get("lang") or "uk",
                          "seed": args.get("seed"), "planner": args.get("planner"), "temperature": 0.7, "cot_only": True}, progress)
    except Exception:
        return {}
    cap = str(meta.get("prompt") or "").strip()
    if not cap or cap == query:
        return {}
    low = cap.lower()
    lead = ", ".join(w.strip() for w in prompt.split(",") if w.strip() and w.strip().lower() not in low)
    out = {"prompt": (f"{lead}, {cap}" if lead else cap)[:1200]}
    if task == "text2music":
        if not args.get("bpm") and meta.get("bpm"):
            out["bpm"] = meta["bpm"]
        if not args.get("key") and meta.get("key"):
            out["key"] = meta["key"]
        if not args.get("ts") and meta.get("ts"):
            out["ts"] = meta["ts"]
    return out


REGEN_ROLES = {
    "drums": ("drums", "drums", "punchy drums, prominent drum kit"),
    "bass": ("bass", "bass", "prominent bass line"),
    "guitar": ("guitar", "guitar", "prominent guitar part"),
    "piano": ("piano", "piano", "prominent piano and keys"),
    "strings": ("other", "strings", "prominent string section"),
    "synth": ("other", "synth", "prominent synthesizer lead and pads"),
    "brass": ("other", "brass", "prominent brass section"),
    "vocals": ("vocals", "vocals", "prominent lead vocals"),
    "other": ("other", "other", "prominent melodic instrument"),
}


def regen_track(args: dict, src: Path, out_dir: Path, progress=None) -> dict:
    import soundfile as sf

    from . import separation

    role = str(args.get("role") or "other")
    if role not in REGEN_ROLES:
        role = "other"
    stem_name, kind, hint = REGEN_ROLES[role]
    if not X.has_engine():
        raise ValueError("Потрібен модуль розбору пісні (обчислювальний рушій): «Налаштування» → «Розбір пісні».")
    info = sf.info(str(src))
    dur = info.frames / max(1, info.samplerate)
    if dur < 5:
        raise ValueError("Фрагмент закороткий: виділіть щонайменше 5 секунд або візьміть усю пісню.")
    if dur > 285:
        raise ValueError("Фрагмент задовгий: щонайбільше 4 хвилини 45 секунд. Виділіть частину пісні циклом.")
    desc = re.sub(r"\s+", " ", str(args.get("desc") or "")).strip()[:500]
    style = re.sub(r"\s+", " ", str(args.get("style") or "")).strip()[:300]
    prompt = ", ".join(x for x in (desc, hint, style) if x)
    lyrics = str(args.get("lyrics") or "").strip() if role == "vocals" else ""
    gen_args = {"task": "cover", "title": f"_regen_{role}", "prompt": prompt, "lyrics": lyrics, "instrumental": not lyrics,
                "duration": max(10, int(round(dur))), "bpm": args.get("bpm"), "key": args.get("key"), "lang": args.get("lang") or "unknown",
                "seed": args.get("seed"), "steps": args.get("steps") or 8, "strength": float(args.get("strength") or 0.6),
                "src": str(src), "plan": args.get("plan")}
    gen = song(gen_args, out_dir, (lambda f: progress(0.75 * f)) if progress else None)
    try:
        y, sr = sf.read(str(gen), dtype="float32", always_2d=True)
        y = y.T
        stems, ssr = separation.separate(y, sr, "6", (lambda f: progress(0.75 + 0.22 * f)) if progress else None)
        part = stems.get(stem_name)
        if part is None:
            raise RuntimeError("Не вдалося виділити потрібну доріжку з нового варіанта.")
        n = int(round(dur * ssr))
        part = np.atleast_2d(part)[:, :n]
        if part.shape[1] < n:
            part = np.pad(part, ((0, 0), (0, n - part.shape[1])))
        peak = float(np.max(np.abs(part))) if part.size else 0.0
        if peak < 1e-4:
            raise RuntimeError("У новому варіанті ця доріжка вийшла майже тихою. Спробуйте інший опис або інший номер варіанта.")
        out = out_dir / f"regen_{role}_{uuid.uuid4().hex[:6]}.wav"
        sf.write(str(out), np.ascontiguousarray(part.T / max(1.0, peak / 0.98)), ssr, subtype="PCM_24")
    finally:
        for f in (gen, gen.with_suffix(".json")):
            try:
                f.unlink()
            except OSError:
                pass
    if progress:
        progress(1.0)
    return {"path": str(out), "kind": kind, "role": role, "prompt": prompt}


def form_lyrics(form) -> str:
    if not form:
        return ""
    items = form if isinstance(form, list) else str(form).split("\n")
    out = []
    for it in items:
        t = re.sub(r"[\[\]]", "", str(it)).strip().lower()
        if re.fullmatch(r"[a-z][a-z \-]{1,38}", t or ""):
            out.append(f"[{t}]")
        if len(out) >= 14:
            break
    return "\n\n".join(out)


def _src_seconds(path: Path) -> float:
    try:
        import soundfile as sf

        info = sf.info(str(path))
        return info.frames / max(1, info.samplerate)
    except Exception:
        try:
            import librosa

            return float(librosa.get_duration(path=str(path)))
        except Exception:
            return 0.0


def song(args: dict, out_dir: Path, progress=None) -> Path:
    need("song")
    out_dir.mkdir(parents=True, exist_ok=True)
    title = "".join(c for c in str(args.get("title") or "Нова пісня") if c not in '\\/:*?"<>|').strip()[:80] or "Нова пісня"
    out = out_dir / f"{title}.wav"
    n = 2
    while out.exists():
        out = out_dir / f"{title} ({n}).wav"
        n += 1
    task = args.get("task") or "text2music"
    if task not in ("text2music", "cover", "repaint"):
        raise ValueError("Невідомий режим створення.")
    dur = int(max(10, min(285, float(args.get("duration") or 60))))
    lyrics = str(args.get("lyrics") or "").strip()
    prompt = str(args.get("prompt") or "").strip()
    if args.get("instrumental") or not lyrics:
        lyrics = form_lyrics(args.get("form")) or "[Instrumental]"
        low = prompt.lower()
        if task == "text2music" and "instrumental" not in low and "no vocals" not in low:
            prompt = (prompt.rstrip(", ") + ", instrumental").lstrip(", ")
    payload = {"models": str(models_dir("song")), "out": str(out), "task": task, "prompt": prompt[:1200],
               "lyrics": lyrics[:6000], "duration": dur, "bpm": int(args["bpm"]) if args.get("bpm") else None,
               "key": args.get("key") or None, "ts": str(args.get("ts") or "4"), "lang": args.get("lang") or "unknown",
               "seed": args.get("seed"), "steps": int(max(4, min(32, int(args.get("steps") or 8)))), "cfg": float(args.get("cfg") or 1.0)}
    if args.get("codes"):
        payload["codes"] = [int(c) for c in args["codes"]]
    ref = Path(str(args.get("ref") or ""))
    if args.get("ref") and ref.exists():
        payload["ref"] = str(ref)
    if args.get("big", task == "text2music") and X.path("song_big") is not None:
        payload["big"] = str(models_dir("song_big"))
    if args.get("keep"):
        payload["keep"], payload["ranges"] = str(args["keep"]), [[float(a), float(b)] for a, b in args["ranges"]]
    if task in ("cover", "repaint"):
        src = Path(str(args.get("src") or ""))
        if not src.exists():
            raise ValueError("Не знайдено аудіо, з яким працювати.")
        payload["src"] = str(src)
        if task == "cover":
            secs = _src_seconds(src) or dur
            if secs > 285.5:
                import soundfile as sf

                y, ssr = sf.read(str(src), dtype="float32", always_2d=True, frames=int(285 * sf.info(str(src)).samplerate))
                trim = out_dir / f"_cover_src_{uuid.uuid4().hex[:6]}.wav"
                sf.write(str(trim), y, ssr)
                payload["src"] = str(trim)
            payload["duration"] = int(max(10, min(285, round(secs))))
        payload["strength"] = float(args.get("strength", 0.6 if task == "cover" else 1.0))
        if task == "cover" and args.get("denoise"):
            payload["denoise"] = max(0.15, min(1.0, float(args["denoise"])))
    if task == "repaint":
        rngs = [[float(a), float(b)] for a, b in args.get("ranges") or [] if float(b) - float(a) >= 1.0]
        if not rngs:
            raise ValueError("Виділіть фрагмент для перезапису (щонайменше 1 секунда).")
        payload["ranges"] = rngs
    try:
        return _song_run(payload, out, title, args.get("plan"), progress)
    finally:
        if Path(payload.get("src") or "").name.startswith("_cover_src_"):
            Path(payload["src"]).unlink(missing_ok=True)


def _song_run(payload: dict, out: Path, title: str, want: str | None, progress=None) -> Path:
    t0 = time.time()
    last, reached = None, set()
    first = want if want in ("gpu", "gpu_low", "gpu_fp8", "full", "half", "fp8") else None
    for plan in (first, "gpu_fp8", "fp8"):
        if plan in reached:
            continue
        if plan:
            payload["plan"] = plan
        try:
            res = sidecar.run("song", "song", payload, progress)
            if res.get("skip"):
                continue
            payload["plan"] = res.get("plan") or plan
            break
        except sidecar.CrashError as e:
            last = e
            reached.add((e.stage or "").split(" ")[0] or (plan or ""))
            payload.pop("big", None)
            out.unlink(missing_ok=True)
            continue
        except RuntimeError as e:
            msg = str(e)
            if re.search(r"[а-яіїєґ]", msg, re.I):
                raise
            raise RuntimeError("Не вдалося створити пісню. Спробуйте коротшу тривалість або закрийте інші програми. Технічна причина: " + msg[:200]) from e
    else:
        raise RuntimeError(f"{last} Створення не вдалося навіть в найекономнішому режимі: закрийте інші програми, збільште файл підкачки Windows до 16 ГБ і спробуйте коротшу тривалість.")
    if not out.exists() or out.stat().st_size < 1000:
        raise RuntimeError("Створення не дало результату. Спробуйте ще раз з іншим описом.")
    (out.with_suffix(".json")).write_text(json.dumps({**{k: v for k, v in payload.items() if k not in ("models", "out", "big", "keep")}, "title": title, "seconds_spent": round(time.time() - t0, 1)},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
    return out


VOICE_RUN = ("import sys,os\n"
             "from seed_vc._entry import _ensure_local_imports\n"
             "_ensure_local_imports()\n"
             "import runpy\n"
             "sys.argv=['seed-vc']+sys.argv[1:]\n"
             "runpy.run_module('seed_vc.inference', run_name='__main__')\n")


def _f0_median(y: np.ndarray, sr: int) -> float:
    import librosa

    mono = np.atleast_2d(y).mean(axis=0)
    if sr != 16000:
        mono = librosa.resample(mono, orig_sr=sr, target_sr=16000)
    mono = mono[: 16000 * 60]
    f0 = librosa.yin(mono, fmin=65, fmax=1000, sr=16000, frame_length=1024)
    rms = librosa.feature.rms(y=mono, frame_length=1024, hop_length=256)[0]
    n = min(len(f0), len(rms))
    f0, rms = f0[:n], rms[:n]
    keep = rms > max(1e-4, float(np.percentile(rms, 60)) * 0.5)
    v = f0[keep]
    v = v[(v > 70) & (v < 950)]
    return float(np.median(v)) if v.size >= 20 else 0.0


def voice_shift(src: np.ndarray, src_sr: int, ref: np.ndarray, ref_sr: int) -> int:
    a, b = _f0_median(src, src_sr), _f0_median(ref, ref_sr)
    if a <= 0 or b <= 0:
        return 0
    semis = 12 * np.log2(b / a)
    return int(12 * round(semis / 12)) if abs(semis) >= 7 else 0


def _voice_device() -> dict:
    from . import device as DV

    try:
        info = DV.analyze()
        if info.get("gpu_used") and (info.get("gpu") or {}).get("vendor") == "nvidia":
            return {}
    except Exception:
        pass
    return {"CUDA_VISIBLE_DEVICES": ""}


def voice_convert(src: Path, ref: Path, out: Path, steps: int = 25, shift: int | None = None, progress=None) -> dict:
    import soundfile as sf

    from . import sidecar

    need("voice")
    root = models_dir("voice")
    ys, srs = sf.read(str(src), dtype="float32", always_2d=True)
    yr, srr = sf.read(str(ref), dtype="float32", always_2d=True)
    dur = ys.shape[0] / srs
    if dur < 1:
        raise ValueError("Вокал закороткий для перетворення.")
    if yr.shape[0] / srr < 3:
        raise ValueError("Запис вашого голосу закороткий — потрібно щонайменше 3 секунди, краще 15–30.")
    if shift is None:
        shift = voice_shift(ys.T, srs, yr.T, srr)
    shift = int(max(-24, min(24, shift)))
    steps = int(max(4, min(50, steps)))
    env = {"HF_HUB_CACHE": str(root / "checkpoints" / "hf_cache"), "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", **_voice_device()}
    work = root / "work" / uuid.uuid4().hex[:8]
    work.mkdir(parents=True, exist_ok=True)
    try:
        s_in, r_in = work / "source.wav", work / "reference.wav"
        sf.write(str(s_in), ys, srs)
        sf.write(str(r_in), yr[: int(srr * 30)], srr)
        cpu = env.get("CUDA_VISIBLE_DEVICES") == ""
        argv = ["--source", str(s_in), "--target", str(r_in), "--output", str(work / "out"), "--diffusion-steps", str(steps),
                "--f0-condition", "True", "--auto-f0-adjust", "False", "--semi-tone-shift", str(shift), "--fp16", "False" if cpu else "True"]
        sidecar.run_cli("voice", VOICE_RUN, argv, progress, cwd=str(root), env=env, expect=dur * steps * (0.25 if cpu else 0.02) + 40)
        res = sorted((work / "out").glob("*.wav"))
        if not res:
            raise RuntimeError("Перетворення голосу не дало результату. Спробуйте ще раз.")
        y, sr = sf.read(str(res[0]), dtype="float32", always_2d=True)
        n = int(round(dur * sr))
        y = y[:n]
        if y.shape[0] < n:
            y = np.pad(y, ((0, n - y.shape[0]), (0, 0)))
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), y, sr)
        return {"path": str(out), "sr": sr, "shift": shift}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def split_vocals(y: np.ndarray, sr: int, progress=None) -> tuple[np.ndarray, np.ndarray, int]:
    from . import separation

    y = np.atleast_2d(y).astype(np.float32)
    if X.path("vocal") is not None:
        voc = X.apply("vocal", y, sr, progress)
        voc = np.atleast_2d(voc)
        if voc.shape[0] != y.shape[0]:
            voc = np.repeat(voc[:1], y.shape[0], 0)
        voc = voc[:, : y.shape[1]]
        if voc.shape[1] < y.shape[1]:
            voc = np.pad(voc, ((0, 0), (0, y.shape[1] - voc.shape[1])))
        return voc.astype(np.float32), (y - voc).astype(np.float32), sr
    stems, ssr = separation.separate(y, sr, "6", progress)
    voc = np.atleast_2d(stems["vocals"]).astype(np.float32)
    if ssr != sr:
        import librosa

        voc = librosa.resample(voc, orig_sr=ssr, target_sr=sr, axis=-1)
    voc = voc[:, : y.shape[1]]
    if voc.shape[1] < y.shape[1]:
        voc = np.pad(voc, ((0, 0), (0, y.shape[1] - voc.shape[1])))
    return voc, (y - voc).astype(np.float32), sr


def sing_as_me(song_path: Path, ref: Path, steps: int = 25, shift: int | None = None, progress=None) -> dict:
    import librosa
    import soundfile as sf

    need("voice")
    say = progress or (lambda f: None)
    y, sr = sf.read(str(song_path), dtype="float32", always_2d=True)
    y = y.T
    voc, inst, sr = split_vocals(y, sr, lambda f: say(0.3 * f))
    if float(np.max(np.abs(voc))) < 1e-3:
        raise RuntimeError("У пісні не знайдено вокалу, який можна перетворити.")
    work = song_path.parent / f"_voice_{uuid.uuid4().hex[:6]}"
    work.mkdir(parents=True, exist_ok=True)
    try:
        v_in = work / "vocals.wav"
        sf.write(str(v_in), voc.T, sr)
        r = voice_convert(v_in, ref, work / "mine.wav", steps, shift, lambda f: say(0.3 + 0.65 * f))
        mine, msr = sf.read(r["path"], dtype="float32", always_2d=True)
        mine = mine.T
        if msr != sr:
            mine = librosa.resample(mine, orig_sr=msr, target_sr=sr, axis=-1)
        if mine.shape[0] != inst.shape[0]:
            mine = np.repeat(mine.mean(axis=0, keepdims=True), inst.shape[0], 0)
        n = inst.shape[1]
        mine = mine[:, :n]
        if mine.shape[1] < n:
            mine = np.pad(mine, ((0, 0), (0, n - mine.shape[1])))
        ref_rms = float(np.sqrt(np.mean(voc ** 2)) + 1e-9)
        mine *= ref_rms / float(np.sqrt(np.mean(mine ** 2)) + 1e-9)
        mix = inst + mine
        peak = float(np.max(np.abs(mix)))
        if peak > 0.98:
            mix *= 0.98 / peak
        out = song_path.with_name(song_path.stem + " (мій голос).wav")
        k = 2
        while out.exists():
            out = song_path.with_name(song_path.stem + f" (мій голос {k}).wav")
            k += 1
        sf.write(str(out), mix.T, sr)
        say(1.0)
        return {"path": str(out), "shift": r["shift"]}
    finally:
        shutil.rmtree(work, ignore_errors=True)
