from __future__ import annotations

import uuid
from pathlib import Path

from . import arc as AC
from .arranger import fusion as FU

LEVELS = {"soft": -0.14, "live": 0.0, "free": 0.13, "record": 0.0}
RECORD = 0.75
BASE = 0.5
FORCE = {0.45: ("rock", "poprock", "hardrock", "indierock", "poppunk", "metal", "dnb", "dnb_rave", "dnb_trap", "drumstep", "liquid", "neuro", "breakbeat"), 0.42: ("cinematic",),
         0.55: ("ua_pop", "dance_pop", "trap", "drill", "hiphop", "rnb", "hiphop_old", "hiphop_new", "house", "techhouse", "deephouse", "ua_pophouse", "ua_slap", "techno", "melodic_techno", "future_bass", "melodic_bass", "dubstep", "emorap", "ua_poprap")}
RHYTHM, HARMONY = 0.42, 0.66
MELODY = {"mine": 0.0, "guide": 0.2, "new": 0.22}
CEILING = 0.8
TAKES = 3
UNDER = ("rock", "poprock", "hardrock", "indierock", "poppunk", "metal", "dnb", "dnb_rave", "dnb_trap", "drumstep", "dubstep", "neuro", "liquid", "techno")
BEDS = {"full": ("whole",), "hybrid": ("music", "rhythm"), "under": ("whole", "notes")}
OWN, OVER = 0.8, 0.6
NO_BEAT = ("drum", "kick", "snare", "clap", "808", "bass", "hat", "break", "percussion", "cymbal", "beat", "dembow")
SAME = 0.87
FIRST = 17
EAR = ("professional studio recording of a real band", "cheap midi music, video game soundtrack")
CALM = {"cinematic": 0.58, "ballad": 0.58, "phonk": 0.58, "melodic_techno": 0.63, "liquid": 0.53, "ua_wave": 0.48}
BEND = "expressive lead electric guitar melody with bends and vibrato"
SAX = "soulful expressive saxophone melody"
CHOP = "emotional vocal chop melody with glides"
SYNTH = "expressive synth lead with glides and vibrato"
KEYS = "expressive live piano melody with dynamics"
FLUTE = "haunting expressive flute melody, breathy live performance"
STRING = "expressive violin melody with vibrato"
NYLON = "expressive nylon guitar melody, fingerpicked live"
AIRY = "modern melodic trap loop, airy synth keys and pitched vocal texture"
LEAD = {
    BEND: ("rock", "poprock", "hardrock", "indierock", "poppunk", "metal", "ua_wave", "emorap"), SAX: ("hiphop", "hiphop_old", "rnb", "chillout", "deephouse"), AIRY: ("trap", "hiphop_new"), FLUTE: ("drill", "ethno", "afrohouse"),
    CHOP: ("ua_pop", "kpop", "house", "ua_slap", "edm", "future_bass", "ukgarage", "techhouse", "dance_pop", "melodic_bass", "liquid"), KEYS: ("ua_poprap", "ua_pophouse", "ua_rap", "lofi", "ballad"),
    STRING: ("cinematic", "indie_folk"), NYLON: ("reggaeton", "lounge_rap", "afrobeats"), "expressive jazz trumpet melody": ("boombap",),
}
PLAYERS = {"guitar": BEND, "nylon": NYLON, "sax": SAX, "flute": FLUTE, "violin": STRING, "piano": KEYS, "chops": CHOP, "synth": SYNTH}
TAIL = "professional studio recording, punchy modern mix, loud clear master"
STYLE = {
    "drumstep": "drumstep instrumental, heavy half-time drums at drum and bass tempo, growling wobble bass, huge supersaw chords, brutal drop",
    "dnb_trap": "trap drum and bass instrumental, half-time trap verse, distorted 808, hi-hat rolls, fast breakbeat drop, dark synth lead",
    "dnb_rave": "jump up drum and bass instrumental, frantic fast breakbeat, aggressive wobbling mid bass, hoover rave synth, massive dancefloor drop",
    "hiphop_new": "new school hip hop instrumental, plugg and rage trap beat, bright melodic synth loop, distorted sliding 808, fast hi-hat rolls, hard clap",
    "hiphop_old": "90s old school hip hop instrumental, sampled funk drum break, chopped soul sample loop, vinyl scratches, fat bass guitar, golden era rap beat",
    "ua_pop": "modern pop instrumental, catchy lead melody, warm piano, wide pads, punchy drums, deep bass", "dance_pop": "dance pop instrumental, bright hook, punchy drums, disco bass, glossy synths",
    "kpop": "k-pop instrumental, energetic synth hook, punchy drums, thick bass", "ua_poprap": "melodic pop rap instrumental, sad piano, soft trap drums, deep 808",
    "ua_pophouse": "melancholic pop house instrumental, piano, warm bass, soft house drums", "ua_slap": "slap house remix instrumental, bouncing bass, vocal chops, club drums",
    "ua_wave": "new wave indie pop instrumental, chorus guitar, driving bass, drum machine, cold synths", "ua_rap": "rap instrumental, piano loop, hard drums, deep 808 bass",
    "ethno": "ethno electronica instrumental, wooden flute, plucked folk strings, deep house groove", "hiphop": "hip hop instrumental, chopped soul sample, dusty hard hitting live drums, warm bass guitar, vinyl texture",
    "boombap": "boom bap instrumental, swinging live breakbeat, jazzy electric piano, upright bass, trumpet", "trap": "hard modern trap instrumental, booming distorted 808 bass, rapid hi-hat rolls, sharp clap, dark bell melody, eerie pads",
    "drill": "drill instrumental, sliding 808 bass, syncopated snares, dark strings", "phonk": "drift phonk instrumental, cowbell melody, distorted 808 bass, hard drums", "emorap": "emo rap instrumental, sad guitar loop, soft trap drums, deep 808",
    "lounge_rap": "lounge rap instrumental, soft piano, nylon guitar, slow trap groove, deep 808", "rnb": "contemporary r&b instrumental, silky electric piano, soulful lead, soft punchy drums, deep warm bass",
    "lofi": "lo-fi hip hop instrumental, dusty drums, warm electric piano, mellow bass, vinyl crackle", "chillout": "chillout instrumental, nylon guitar, soft drums, airy pads",
    "ballad": "piano ballad instrumental, expressive grand piano, strings, soft live drums, warm bass", "cinematic": "epic cinematic orchestral score, strings, brass, choir, big percussion",
    "indie_folk": "indie folk instrumental, acoustic guitar, upright bass, brushed drums, strings", "rock": "hard-hitting rock instrumental, loud distorted electric guitar riffs, power chords, pounding live rock drums, crashing cymbals, overdriven bass guitar", "poprock": "anthemic pop rock instrumental, big distorted electric guitars, driving live drums, solid bass guitar, stadium energy",
    "hardrock": "hard rock instrumental, heavy distorted guitar riffs, loud live drums, gritty bass guitar, aggressive energy", "indierock": "indie rock instrumental, jangly electric guitars, live drums, melodic bass", "poppunk": "pop punk instrumental, fast power chords, energetic live drums",
    "metal": "metal instrumental, heavy distorted riffs, double kick drums", "house": "club house instrumental, four on the floor kick, crisp open hats, uplifting piano chords, groovy bassline", "techhouse": "tech house instrumental, punchy bassline, crisp percussion, club drums",
    "deephouse": "deep house instrumental, warm electric piano, deep bass, soft house drums", "afrohouse": "afro house instrumental, organic percussion, kalimba, deep bass", "ukgarage": "uk garage instrumental, shuffled drums, deep sub bass, organ stabs",
    "techno": "peak time techno instrumental, pounding kick drum, rumbling bass, acid synth line, industrial percussion, hypnotic warehouse groove", "melodic_techno": "melodic techno instrumental, evolving arpeggio, deep rolling bass", "trance": "uplifting trance instrumental, supersaw lead, rolling bass, big pads",
    "edm": "festival edm instrumental, huge synth lead, powerful drop, punchy drums", "dnb": "high energy drum and bass instrumental, fast chopped amen breakbeat, punchy snare, heavy reese bass, rave synth stabs", "liquid": "liquid drum and bass instrumental, soulful piano, smooth bass, crisp breakbeat",
    "neuro": "neurofunk drum and bass instrumental, growling distorted reese bass, tight technical fast drums, dark sci-fi atmosphere", "dubstep": "heavy dubstep instrumental, growling wobble bass, half-time drums, hard snare, screeching synths, massive drop", "melodic_bass": "melodic bass instrumental, emotional supersaw chords, deep sub, half-time drums",
    "future_bass": "future bass instrumental, lush supersaw chords, vocal chops, punchy trap drums", "breakbeat": "breakbeat instrumental, funky live drums, acid bass", "synthwave": "synthwave instrumental, analog synths, gated drums, pulsing bass",
    "reggaeton": "reggaeton instrumental, dembow drums, latin guitar, deep bass", "afrobeats": "afrobeats instrumental, percussive groove, clean guitar, warm bass",
}
MOOD = {"dark": "dark moody atmosphere", "low": "deep warm low register", "bright": "bright uplifting mood"}
TAGS = {"prechorus": "pre-chorus", "postchorus": "chorus"}
PLAYED = "live session musicians, natural human performance, drum fills and risers into the chorus, rich depth and space"
HEAVY = "loud raw live band, heavy distorted electric guitars up front, crashing cymbals, pounding acoustic drum kit, drum fills into the chorus"
CLUB = "massive club sound system mix, hard hitting drums, aggressive bass, tension risers and snare rolls into the drop"
BANDS = {HEAVY: ("rock", "poprock", "hardrock", "indierock", "poppunk", "metal"),
         CLUB: ("dnb", "dnb_rave", "dnb_trap", "drumstep", "neuro", "dubstep", "melodic_bass", "techno", "techhouse", "trance", "edm", "breakbeat", "future_bass")}
KEEP_BEAT = BANDS[HEAVY] + ("dnb", "dnb_rave", "dnb_trap", "drumstep", "neuro", "liquid", "breakbeat", "dubstep", "techno", "melodic_techno", "trance")
KEEP_TRIM = 0.7
ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def prompt(genre, mood: str | None = None, extra: str = "", solo: str = "") -> str:
    parts = [solo, style(genre), MOOD.get(mood or "", ""), str(extra or "").strip()[:200], TAIL]
    return ", ".join(p for p in parts if p)


def played(genre) -> str:
    return next((text for text, gs in BANDS.items() if any(g in gs for g in _ids(genre)[:1])), PLAYED)


def _ids(genre) -> list:
    return [g for g in (genre if isinstance(genre, (list, tuple)) else [genre]) if g]


def force(genre, level: str, melody: str = "mine") -> float:
    if level == "record":
        return RECORD
    ids = _ids(genre) or [""]
    base = sum(next((v for v, gs in FORCE.items() if g in gs), BASE) for g in ids) / len(ids)
    top = min(CALM.get(g, CEILING) for g in ids) + max(0.0, LEVELS[level]) if melody != "mine" else CEILING
    return round(min(CEILING, top, base + LEVELS[level] + MELODY[melody]), 2)


def soloist(genre, player: str | None = None) -> str:
    last = (_ids(genre) or [""])[-1]
    return PLAYERS.get(player or "") or next((t for t, gs in LEAD.items() if last in gs), SYNTH)


def style(genre) -> str:
    ids = [g for g in _ids(genre) if g in STYLE]
    if not ids:
        return "modern instrumental, expressive melody, punchy drums, deep bass"
    if len(ids) == 1:
        return STYLE[ids[0]]
    rows = [[x.strip() for x in STYLE[g].split(",")] for g in ids]
    names = [r[0].replace(" instrumental", "") for r in rows]
    want = [2, 2] if len(ids) == 2 else [2, 1, 1]
    return ", ".join([f"{' and '.join(names)} fusion instrumental, genre crossover"] + [x for r, n in zip(rows, want) for x in r[1:1 + n]])


def likeness(made: Path, src: Path, seconds: float = 60.0) -> dict:
    import librosa
    import numpy as np

    a, b = [librosa.load(str(p), sr=22050, mono=True, duration=seconds)[0] for p in (src, made)]
    n = min(len(a), len(b))
    if n < 22050 * 4:
        return {"harmony": 1.0, "rhythm": 1.0}
    chroma = [librosa.feature.chroma_cens(y=librosa.effects.harmonic(x[:n]), sr=22050) for x in (a, b)]
    up = (chroma[0] * chroma[1]).sum(0)
    down = np.linalg.norm(chroma[0], axis=0) * np.linalg.norm(chroma[1], axis=0)
    on = [librosa.onset.onset_strength(y=x[:n], sr=22050) for x in (a, b)]
    on = [(x - x.mean()) / (x.std() + 1e-9) for x in on]
    return {"harmony": round(float(np.mean(up / (down + 1e-9))), 3), "rhythm": round(float(np.mean(on[0] * on[1])), 3)}


def mode(genre: str, rhythm: str | None = None, level: str | None = None) -> str:
    if rhythm == "mine" or level == "record" and rhythm is None and genre in KEEP_BEAT:
        return "hybrid"
    if rhythm == "live":
        return "full"
    return "full"


def needs(genres: list, rhythm: str | None = None, level: str | None = None) -> list[str]:
    return sorted({b for g in genres for b in BEDS[mode(g, rhythm, level)]})


def tune_prompt(genre: str, mood: str | None, extra: str, solo: str) -> str:
    bits = [x.strip() for x in STYLE.get(genre, "").split(",")]
    keep = [x for x in bits[1:] if not any(w in x for w in NO_BEAT)]
    name = bits[0].replace(" instrumental", "") if bits[0] else "electronic"
    parts = [solo, f"{name} melody and chords"] + keep + [MOOD.get(mood or "", ""), str(extra or "").strip()[:200], "melodic synths and chords only", "no drums", "no bass", TAIL]
    return ", ".join(p for p in parts if p)


def layered(made: Path, beds: dict, parts: list, trim: float = 1.0) -> None:
    import numpy as np
    import soundfile as sf

    from .album import lufs

    y, sr = sf.read(str(made), dtype="float32", always_2d=True)
    load = {}

    def bed(name):
        if name not in load:
            x, xr = sf.read(str(beds[name]), dtype="float32", always_2d=True)
            if xr != sr:
                import librosa

                x = librosa.resample(x.T, orig_sr=xr, target_sr=sr).T
            z = np.zeros_like(y)
            n = min(len(z), len(x))
            z[:n] = x[:n] if x.shape[1] == z.shape[1] else x[:n, :1]
            load[name] = z
        return load[name]

    def pull(z, rows):
        return np.concatenate([z[int(a * sr):int(b * sr)] for a, b in rows] or [z[:0]])

    out = np.zeros_like(y)
    soft = int(0.03 * sr)
    for way, rows in parts:
        ref = bed({"full": "whole", "hybrid": "music", "under": "notes"}[way])
        a, b = pull(ref, rows), pull(y, rows)
        if len(b) < sr // 2:
            continue
        gain = 10 ** (float(np.clip(lufs(a.T, sr) - lufs(b.T, sr), -20, 20)) / 20)
        z = y * gain if way == "full" else y * gain * trim + bed("rhythm") if way == "hybrid" else OWN * bed("notes") + OVER * gain * y
        for p, q in rows:
            i, j = max(0, int(p * sr) - (soft if p > 0 else 0)), min(len(y), int(q * sr))
            env = np.ones(j - i, np.float32)
            if i > 0:
                env[:soft] = np.linspace(0, 1, soft)
            if j < len(y):
                env[-soft:] = np.linspace(1, 0, soft)
            out[i:j] += z[i:j] * env[:, None]
    top = float(np.abs(out).max())
    sf.write(str(made), out * min(1.0, 0.97 / max(top, 1e-6)), sr, subtype="PCM_24")


def spans(meta: dict, beat: float) -> dict:
    ids = _ids([meta.get("genre")] + list(meta.get("fusion") or []))
    rows, ppq = meta.get("sections"), float(meta.get("ppq") or 0)
    if meta.get("fusion_way") != "turns" or len(ids) < 2 or not isinstance(rows, list) or ppq <= 0 or not 0.1 < beat < 3:
        return {}
    out: dict = {}
    last = None
    try:
        for s in rows:
            who = FU.owner(str(s["kind"]), ids)
            a, b = float(s["start_tick"]) / ppq * beat, float(s["end_tick"]) / ppq * beat
            if b <= a or out and a < max(y for v in out.values() for _, y in v) - 0.01:
                return {}
            mine = out.setdefault(who, [])
            if last == who:
                mine[-1][1] = b
            else:
                mine.append([a, b])
            last = who
    except (KeyError, TypeError, ValueError):
        return {}
    return out if len(out) > 1 else {}


def _alike(x, sr: int, a: float, b: float, size: float) -> float:
    import librosa
    import numpy as np

    rows = []
    for at in (a, b):
        y = x[int(at * sr):int((at + size) * sr)].mean(1)
        rows.append(librosa.feature.chroma_cens(y=librosa.effects.harmonic(librosa.resample(y, orig_sr=sr, target_sr=22050)), sr=22050))
    n = min(c.shape[1] for c in rows)
    p, q = rows[0][:, :n], rows[1][:, :n]
    return float(np.mean((p * q).sum(0) / (np.linalg.norm(p, axis=0) * np.linalg.norm(q, axis=0) + 1e-9)))


def refrain(y, sr: int, x, xr: int, form: list) -> list:
    big = [(a, b) for k, a, b in form if k in AC.BIG and b <= len(y) / sr + 0.05 and b <= len(x) / xr + 0.05]
    if len(big) < 2:
        return []
    best = max(range(len(big)), key=lambda i: (round(big[i][1] - big[i][0], 1), i))
    p, q = big[best]
    out = []
    for i, (a, b) in enumerate(big):
        size = min(q - p, b - a)
        if i != best and size >= 4 and _alike(x, xr, p, a, size) >= SAME:
            out.append((p, a, size))
    return out


def repeat(y, sr: int, rows: list):
    import numpy as np

    out = y.copy()
    k = int(0.02 * sr)
    for p, a, size in rows:
        i, j, n = int(round(p * sr)), int(round(a * sr)), int(round(size * sr))
        left = min(k, i, j)
        n = min(n, len(y) - i, len(y) - j)
        if n <= 4 * k:
            continue
        part = y[i - left:i + n].copy()
        gain = np.ones(len(part), np.float32)
        if left:
            gain[:left] = np.linspace(0, 1, left)
        if j + n < len(y):
            gain[-k:] = np.linspace(1, 0, k)
        out[j - left:j + n] = part * gain[:, None] + out[j - left:j + n] * (1 - gain)[:, None]
    return out


def _cut(x, sr: int, rows: list, pad: float):
    import numpy as np

    bits, where, at = [], [], 0
    for a, b in rows:
        i, j = max(0, int(round((a - pad) * sr))), min(len(x), int(round((b + pad) * sr)))
        if j - i < sr // 4:
            continue
        bit = x[i:j].copy()
        k = min(int(0.005 * sr), len(bit) // 4)
        bit[:k] *= np.linspace(0, 1, k)[:, None]
        bit[-k:] *= np.linspace(1, 0, k)[:, None]
        bits.append(bit)
        where.append((at / sr, i / sr, a, b))
        at += j - i
    if not bits:
        return None, []
    y = np.concatenate(bits)
    while len(y) < 12 * sr:
        y = np.concatenate([y, y])
    return y, where


def braid(make, turns: list, beat: float):
    def run(one: dict, folder: Path, say) -> Path:
        import numpy as np
        import soundfile as sf

        heard = {}
        for t in turns:
            p = str(t.get("src") or one["src"])
            if p not in heard:
                x, sr = sf.read(p, dtype="float32", always_2d=True)
                heard[p] = x[: 285 * sr]
        shift = one["denoise"] - sum(t["denoise"] for t in turns) / len(turns)
        jobs = []
        for t in turns:
            x = heard[str(t.get("src") or one["src"])]
            y, where = _cut(x, sr, t["spans"], 2 * beat)
            if y is not None:
                jobs.append((t, y, where))
        total, done, full, first, weight = sum(len(y) for _, y, _ in jobs), 0, None, None, None
        for t, y, where in jobs:
            tmp = folder / "_src" / f"_turn_{uuid.uuid4().hex[:8]}.wav"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            try:
                sf.write(str(tmp), y, sr)
                a, b = done / total, len(y) / total
                out = make(dict(one, src=str(tmp), prompt=t["prompt"], denoise=round(max(0.25, t["denoise"] + shift), 2)), folder, lambda f: say(a + b * f))
            finally:
                tmp.unlink(missing_ok=True)
            done += len(y)
            z, zr = sf.read(str(out), dtype="float32", always_2d=True)
            if full is None:
                full = np.zeros((int(len(x) / sr * zr), z.shape[1]), np.float32)
                weight = np.zeros(len(full), np.float32)
                first = out
            else:
                for f in (out, out.with_suffix(".json")):
                    f.unlink(missing_ok=True)
            z *= min(4.0, float(np.sqrt((y ** 2).mean()) / (np.sqrt((z ** 2).mean()) + 1e-6)))
            soft = int(0.03 * zr)
            for at, real, p, q in where:
                i, j = max(0, int(round(p * zr)) - soft), min(len(full), int(round(q * zr)))
                k = int(round((at + i / zr - real) * zr))
                n = min(j - i, len(z) - k)
                if n <= soft * 2:
                    continue
                gain = np.ones(n, np.float32)
                if i > 0:
                    gain[:soft] = np.linspace(0, 1, soft)
                if j < len(full):
                    gain[-soft:] = np.linspace(1, 0, soft)
                full[i:i + n] += z[k:k + n] * gain[:, None]
                weight[i:i + n] += gain
        full /= np.maximum(weight, 1.0)[:, None]
        sf.write(str(first), full, zr, subtype="PCM_24")
        return first

    return run


def lost(r: dict, level: str, melody: str = "mine", beat: bool = True) -> bool:
    slack = (0.12 if level in ("free", "record") else 0.0) + (0.0 if melody == "mine" else 0.12)
    return beat and r["rhythm"] < RHYTHM - slack or r["harmony"] < HARMONY - slack


def _timbre(files: list[Path]) -> list[float] | None:
    from . import compose as CM
    from . import extra_models as XM
    from . import sidecar

    if XM.path("clap") is None or not sidecar.ready("clap"):
        return None
    try:
        import numpy as np

        model = str(CM.models_dir("clap"))
        text = np.array(sidecar.run("clap", "clap_text", {"model": model, "texts": list(EAR)})["vectors"])
        got = sidecar.run("clap", "clap_index", {"model": model, "files": [str(f) for f in files]})["vectors"]
        return [round(float(np.array(got[str(f)]) @ (text[0] - text[1])), 4) for f in files]
    except Exception:
        return None


def listen(files: list[Path]) -> list[float] | None:
    from . import ear as EA

    joy, real = EA.judge(files), _timbre(files)
    if not joy:
        return real
    joy = [0.2 * (0.75 * x["joy"] + 0.25 * x["clean"] - 7.5) for x in joy]
    return [round(a + b, 4) for a, b in zip(joy, real)] if real else [round(a, 4) for a in joy]


def rank(rows: list, ears: list | None) -> list:
    for i, x in enumerate(rows):
        x["ear"] = ears[i] if ears else None
        x["score"] = (4.0 * ears[i] if ears else 0.0) + 0.5 * min(0.6, x["like"]["rhythm"]) + 0.5 * min(0.8, x["like"]["harmony"]) - (0.6 if x["lost"] else 0.0)
    return sorted(rows, key=lambda x: -x["score"])


def _even(src: Path, folder: Path, form: list) -> Path:
    import soundfile as sf

    y, sr = sf.read(str(src), dtype="float32", always_2d=True)
    y = AC.level(y, sr, form, 1.0)
    top = float(abs(y).max())
    out = folder / f"_even_{uuid.uuid4().hex[:8]}.wav"
    sf.write(str(out), y * min(1.0, 0.97 / max(top, 1e-6)), sr)
    return out


def create(args: dict, folder: Path, src: Path, make, progress=None, takes: int = 1) -> list[dict]:
    say = progress or (lambda f: None)
    takes = max(1, min(TAKES, int(takes or 1)))
    level, melody = args.get("level") or "live", args.get("melody") or "mine"
    seed = args.get("seed")
    beds = dict(args.get("beds") or {})
    beds.setdefault("whole", str(src))
    form, turns = args.get("arc"), args.get("turns")
    way = args.get("mode") or "full"
    temp = []
    folder.mkdir(parents=True, exist_ok=True)
    try:
        heard = {}
        for m in {t.get("mode", "full") for t in turns} if turns else {way}:
            name = "music" if m == "hybrid" else "whole"
            heard[m] = Path(beds[name])
            if form:
                heard[m] = _even(heard[m], folder, form)
                temp.append(heard[m])
        if turns:
            base = heard.get("full") or next(iter(heard.values()))
            parts = [(t.get("mode", "full"), t["spans"]) for t in turns]
            make = braid(make, [dict(t, src=str(heard[t.get("mode", "full")])) for t in turns], args["beat"])
        else:
            base, parts = heard[way], [(way, [(0.0, 1e6)])]
        one = dict({k: v for k, v in args.items() if k not in ("turns", "beat", "arc", "beds", "mode", "trim")}, src=str(base))
        mix = any(m != "full" for m, _ in parts)
        return _takes(one, folder, Path(base), make, say, takes, level, melody, seed, (lambda f: layered(f, beds, parts, float(args.get("trim") or 1.0))) if mix else None, any(m != "hybrid" for m, _ in parts))
    finally:
        for f in temp:
            f.unlink(missing_ok=True)


def _takes(args: dict, folder: Path, src: Path, make, say, takes: int, level: str, melody: str, seed, dress=None, beat: bool = True) -> list[dict]:
    seed = int(seed) if seed not in (None, "") else FIRST
    part = 0.95 / takes
    rows = []
    for k in range(takes):
        one = dict(args, seed=(seed + 7919 * k) % (2 ** 31 - 1))
        at = k * part
        out = make(one, folder, lambda f: say(at + part * (0.6 if takes == 1 else 1.0) * f))
        like = likeness(out, src)
        if lost(like, level, melody, beat) and (takes == 1 or k == takes - 1 and all(x["lost"] for x in rows)):
            two = make(dict(one, denoise=round(max(0.25, args["denoise"] - 0.12), 2)), folder, lambda f: say(at + part * (0.6 + 0.4 * f)))
            better = likeness(two, src)
            if better["rhythm"] + better["harmony"] > like["rhythm"] + like["harmony"]:
                out, two, like = two, out, better
            for f in (two, two.with_suffix(".json")):
                f.unlink(missing_ok=True)
        if dress:
            dress(out)
        rows.append({"path": out, "like": like, "lost": lost(like, level, melody, beat)})
    say(0.96)
    return rank(rows, listen([x["path"] for x in rows]) if takes > 1 else None)


def request(data: dict, meta: dict) -> dict:
    spec = meta.get("spec") if isinstance(meta.get("spec"), dict) else meta
    key = spec.get("key") if isinstance(spec.get("key"), dict) else {}
    name = f"{ROOTS[int(key['tonic']) % 12]} {'major' if key.get('mode') == 'major' else 'minor'}" if key.get("tonic") is not None else None
    level = data.get("level") if data.get("level") in LEVELS else "live"
    melody = data.get("melody") if data.get("melody") in MELODY else "mine"
    genre = data.get("genre") or spec.get("genre")
    genre = [genre] + [g for g in spec.get("fusion") or [] if g in STYLE] if genre else genre
    solo = soloist(genre, data.get("player")) if melody != "mine" or data.get("player") in PLAYERS else ""
    rhythm = data.get("rhythm") if data.get("rhythm") in ("mine", "live") else None
    ids = _ids(genre)
    ways = [mode(g, rhythm, level) for g in ids]
    way = "hybrid" if ways and ways[0] == "hybrid" or "hybrid" in ways and "under" not in ways else "under" if "under" in ways else "full"
    if level == "record" and ways:
        way = ways[0]
    try:
        beat = float(data.get("beat") or 60 / float(data.get("bpm") or spec.get("bpm") or 0))
    except (TypeError, ValueError, ZeroDivisionError):
        beat = 0.0
    own = lambda g: soloist(g, data.get("player")) if solo else ""
    turns = [{"spans": v, "mode": mode(g, rhythm, level), "prompt": tune_prompt(g, spec.get("mood"), data.get("extra"), own(g)) if mode(g, rhythm, level) == "hybrid" else prompt(g, spec.get("mood"), data.get("extra"), own(g)), "denoise": force(g, level, melody)} for g, v in spans(dict(spec, genre=(_ids(genre) or [None])[0]), beat).items()]
    more = {"turns": turns, "beat": beat} if turns else {}
    form = AC.spans(spec.get("sections"), spec.get("ppq"), beat) if beat else []
    if len(form) > 1:
        more.update(arc=form)
    out = {"task": "cover", "instrumental": True, "prompt": prompt(genre, spec.get("mood"), data.get("extra"), solo), "strength": 1.0, "denoise": force(genre, level, melody),
            "bpm": data.get("bpm") or spec.get("bpm"), "key": data.get("key") or name, "ts": str((spec.get("meter") or {}).get("numerator") or 4), "seed": data.get("seed"), "steps": 8, "level": level, "melody": melody}
    if turns:
        out["denoise"] = sum(t["denoise"] for t in turns) / len(turns)
    elif way == "hybrid":
        out["prompt"] = tune_prompt(ids[-1], spec.get("mood"), data.get("extra"), solo)
    if level == "record":
        if way == "hybrid":
            more["trim"] = KEEP_TRIM
        else:
            out["prompt"] = f"{played(genre)}, {out['prompt']}"
        if not turns:
            out["form"] = [TAGS.get(str(s.get("kind")), str(s.get("kind") or "verse")) for s in spec.get("sections") or [] if isinstance(s, dict)]
    return dict(out, mode=way, **more)


def finish(made: Path, src: Path, form: list | None = None) -> dict:
    import numpy as np
    import soundfile as sf

    from . import polish as PO
    from .album import lufs

    y, sr = sf.read(str(made), dtype="float32", always_2d=True)
    x, xr = sf.read(str(src), dtype="float32", always_2d=True)
    n = min(len(y), int(len(x) / xr * sr))
    y = y[:n]
    if form:
        y = AC.level(repeat(y, sr, refrain(y, sr, x, xr, form)), sr, form)
    y = PO.master(y, sr)
    fade = min(n, int(0.03 * sr))
    if fade:
        y[-fade:] *= np.linspace(1, 0, fade)[:, None]
    sf.write(str(made), y, sr, subtype="PCM_24")
    return {"seconds": round(n / sr, 2), "lufs": round(float(lufs(y.T, sr)), 1)}
