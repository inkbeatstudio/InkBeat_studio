from __future__ import annotations

import random
from pathlib import Path

LEVELS = {"soft": -0.14, "live": 0.0, "free": 0.13}
BASE = 0.5
FORCE = {0.45: ("rock", "poprock", "hardrock", "indierock", "poppunk", "metal", "dnb", "liquid", "neuro", "breakbeat"), 0.42: ("cinematic",),
         0.55: ("ua_pop", "dance_pop", "trap", "drill", "hiphop", "rnb", "house", "techhouse", "deephouse", "ua_pophouse", "ua_slap", "techno", "melodic_techno", "future_bass", "melodic_bass", "dubstep", "emorap", "ua_poprap")}
RHYTHM, HARMONY = 0.42, 0.66
MELODY = {"mine": 0.0, "guide": 0.2, "new": 0.22}
CEILING = 0.8
TAKES = 3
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
LEAD = {
    BEND: ("ua_pop", "rock", "poprock", "hardrock", "indierock", "poppunk", "metal", "ua_wave", "emorap"), SAX: ("hiphop", "rnb", "chillout", "deephouse"), FLUTE: ("trap", "drill", "ethno", "afrohouse"),
    CHOP: ("house", "ua_slap", "edm", "future_bass", "ukgarage", "techhouse", "dance_pop", "melodic_bass", "liquid"), KEYS: ("ua_poprap", "ua_pophouse", "ua_rap", "lofi", "ballad"),
    STRING: ("cinematic", "indie_folk"), NYLON: ("reggaeton", "lounge_rap", "afrobeats"), "expressive jazz trumpet melody": ("boombap",),
}
PLAYERS = {"guitar": BEND, "nylon": NYLON, "sax": SAX, "flute": FLUTE, "violin": STRING, "piano": KEYS, "chops": CHOP, "synth": SYNTH}
TAIL = "professional studio recording, polished modern mix, rich warm sound"
STYLE = {
    "ua_pop": "modern pop instrumental, catchy lead melody, warm piano, wide pads, punchy drums, deep bass", "dance_pop": "dance pop instrumental, bright hook, punchy drums, disco bass, glossy synths",
    "kpop": "k-pop instrumental, energetic synth hook, punchy drums, thick bass", "ua_poprap": "melodic pop rap instrumental, sad piano, soft trap drums, deep 808",
    "ua_pophouse": "melancholic pop house instrumental, piano, warm bass, soft house drums", "ua_slap": "slap house remix instrumental, bouncing bass, vocal chops, club drums",
    "ua_wave": "new wave indie pop instrumental, chorus guitar, driving bass, drum machine, cold synths", "ua_rap": "rap instrumental, piano loop, hard drums, deep 808 bass",
    "ethno": "ethno electronica instrumental, wooden flute, plucked folk strings, deep house groove", "hiphop": "hip hop instrumental, chopped soul sample, dusty hard hitting live drums, warm bass guitar, vinyl texture",
    "boombap": "boom bap instrumental, swinging live breakbeat, jazzy electric piano, upright bass, trumpet", "trap": "dark trap instrumental, hard 808, crisp hi-hats, sinister piano melody",
    "drill": "drill instrumental, sliding 808 bass, syncopated snares, dark strings", "phonk": "drift phonk instrumental, cowbell melody, distorted 808 bass, hard drums", "emorap": "emo rap instrumental, sad guitar loop, soft trap drums, deep 808",
    "lounge_rap": "lounge rap instrumental, soft piano, nylon guitar, slow trap groove, deep 808", "rnb": "contemporary r&b instrumental, silky electric piano, soulful lead, soft punchy drums, deep warm bass",
    "lofi": "lo-fi hip hop instrumental, dusty drums, warm electric piano, mellow bass, vinyl crackle", "chillout": "chillout instrumental, nylon guitar, soft drums, airy pads",
    "ballad": "piano ballad instrumental, expressive grand piano, strings, soft live drums, warm bass", "cinematic": "epic cinematic orchestral score, strings, brass, choir, big percussion",
    "indie_folk": "indie folk instrumental, acoustic guitar, upright bass, brushed drums, strings", "rock": "rock instrumental, electric guitars, live drums, bass guitar", "poprock": "anthemic pop rock instrumental, driving electric guitars, live drums, solid bass guitar",
    "hardrock": "hard rock instrumental, distorted guitars, heavy live drums", "indierock": "indie rock instrumental, jangly electric guitars, live drums, melodic bass", "poppunk": "pop punk instrumental, fast power chords, energetic live drums",
    "metal": "metal instrumental, heavy distorted riffs, double kick drums", "house": "house instrumental, piano chords, groovy bassline, four on the floor drums", "techhouse": "tech house instrumental, punchy bassline, crisp percussion, club drums",
    "deephouse": "deep house instrumental, warm electric piano, deep bass, soft house drums", "afrohouse": "afro house instrumental, organic percussion, kalimba, deep bass", "ukgarage": "uk garage instrumental, shuffled drums, deep sub bass, organ stabs",
    "techno": "techno instrumental, driving kick, hypnotic synth, dark atmosphere", "melodic_techno": "melodic techno instrumental, evolving arpeggio, deep rolling bass", "trance": "uplifting trance instrumental, supersaw lead, rolling bass, big pads",
    "edm": "festival edm instrumental, huge synth lead, powerful drop, punchy drums", "dnb": "drum and bass instrumental, fast breakbeat, deep reese bass, atmospheric pads", "liquid": "liquid drum and bass instrumental, soulful piano, smooth bass, crisp breakbeat",
    "neuro": "neurofunk instrumental, growling bass, tight technical drums", "dubstep": "dubstep instrumental, heavy wobble bass, half-time drums", "melodic_bass": "melodic bass instrumental, emotional supersaw chords, deep sub, half-time drums",
    "future_bass": "future bass instrumental, lush supersaw chords, vocal chops, punchy trap drums", "breakbeat": "breakbeat instrumental, funky live drums, acid bass", "synthwave": "synthwave instrumental, analog synths, gated drums, pulsing bass",
    "reggaeton": "reggaeton instrumental, dembow drums, latin guitar, deep bass", "afrobeats": "afrobeats instrumental, percussive groove, clean guitar, warm bass",
}
MOOD = {"dark": "dark moody atmosphere", "low": "deep warm low register", "bright": "bright uplifting mood"}
ROOTS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def prompt(genre, mood: str | None = None, extra: str = "", solo: str = "") -> str:
    parts = [solo, style(genre), MOOD.get(mood or "", ""), str(extra or "").strip()[:200], TAIL]
    return ", ".join(p for p in parts if p)


def _ids(genre) -> list:
    return [g for g in (genre if isinstance(genre, (list, tuple)) else [genre]) if g]


def force(genre, level: str, melody: str = "mine") -> float:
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


def lost(r: dict, level: str, melody: str = "mine") -> bool:
    slack = (0.12 if level == "free" else 0.0) + (0.0 if melody == "mine" else 0.12)
    return r["rhythm"] < RHYTHM - slack or r["harmony"] < HARMONY - slack


def listen(files: list[Path]) -> list[float] | None:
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


def rank(rows: list, ears: list | None) -> list:
    for i, x in enumerate(rows):
        x["ear"] = ears[i] if ears else None
        x["score"] = (4.0 * ears[i] if ears else 0.0) + 0.5 * min(0.6, x["like"]["rhythm"]) + 0.5 * min(0.8, x["like"]["harmony"]) - (0.6 if x["lost"] else 0.0)
    return sorted(rows, key=lambda x: -x["score"])


def create(args: dict, folder: Path, src: Path, make, progress=None, takes: int = 1) -> list[dict]:
    say = progress or (lambda f: None)
    takes = max(1, min(TAKES, int(takes or 1)))
    level, melody = args.get("level") or "live", args.get("melody") or "mine"
    seed = args.get("seed")
    seed = int(seed) if seed not in (None, "") else random.randrange(1, 2 ** 31 - 1)
    part = 0.95 / takes
    rows = []
    for k in range(takes):
        one = dict(args, seed=(seed + 7919 * k) % (2 ** 31 - 1))
        at = k * part
        out = make(one, folder, lambda f: say(at + part * (0.6 if takes == 1 else 1.0) * f))
        like = likeness(out, src)
        if lost(like, level, melody) and (takes == 1 or k == takes - 1 and all(x["lost"] for x in rows)):
            two = make(dict(one, denoise=round(max(0.25, args["denoise"] - 0.12), 2)), folder, lambda f: say(at + part * (0.6 + 0.4 * f)))
            better = likeness(two, src)
            if better["rhythm"] + better["harmony"] > like["rhythm"] + like["harmony"]:
                out, two, like = two, out, better
            for f in (two, two.with_suffix(".json")):
                f.unlink(missing_ok=True)
        rows.append({"path": out, "like": like, "lost": lost(like, level, melody)})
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
    return {"task": "cover", "instrumental": True, "prompt": prompt(genre, spec.get("mood"), data.get("extra"), solo), "strength": 1.0, "denoise": force(genre, level, melody),
            "bpm": data.get("bpm") or spec.get("bpm"), "key": data.get("key") or name, "ts": str((spec.get("meter") or {}).get("numerator") or 4), "seed": data.get("seed"), "steps": 8, "level": level, "melody": melody}


def finish(made: Path, src: Path) -> dict:
    import numpy as np
    import soundfile as sf

    from . import polish as PO
    from .album import lufs

    y, sr = sf.read(str(made), dtype="float32", always_2d=True)
    x, xr = sf.read(str(src), dtype="float32", always_2d=True)
    n = min(len(y), int(len(x) / xr * sr))
    y = y[:n]
    y = PO.master(y, sr)
    fade = min(n, int(0.03 * sr))
    if fade:
        y[-fade:] *= np.linspace(1, 0, fade)[:, None]
    sf.write(str(made), y, sr, subtype="PCM_24")
    return {"seconds": round(n / sr, 2), "lufs": round(float(lufs(y.T, sr)), 1)}
