from __future__ import annotations

from pathlib import Path

LEVELS = {"soft": 0.35, "live": 0.5, "free": 0.65}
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


def prompt(genre: str | None, mood: str | None = None, extra: str = "") -> str:
    parts = [STYLE.get(genre or "", "modern instrumental, expressive melody, punchy drums, deep bass"), MOOD.get(mood or "", ""), str(extra or "").strip()[:200], TAIL]
    return ", ".join(p for p in parts if p)


def request(data: dict, meta: dict) -> dict:
    spec = meta.get("spec") if isinstance(meta.get("spec"), dict) else meta
    key = spec.get("key") if isinstance(spec.get("key"), dict) else {}
    name = f"{ROOTS[int(key['tonic']) % 12]} {'major' if key.get('mode') == 'major' else 'minor'}" if key.get("tonic") is not None else None
    level = data.get("level") if data.get("level") in LEVELS else "live"
    return {"task": "cover", "instrumental": True, "prompt": prompt(data.get("genre") or spec.get("genre"), spec.get("mood"), data.get("extra")), "strength": 1.0, "denoise": LEVELS[level],
            "bpm": data.get("bpm") or spec.get("bpm"), "key": data.get("key") or name, "ts": str((spec.get("meter") or {}).get("numerator") or 4), "seed": data.get("seed"), "steps": 8, "level": level}


def finish(made: Path, src: Path) -> dict:
    import numpy as np
    import soundfile as sf

    from .album import lufs

    y, sr = sf.read(str(made), dtype="float32", always_2d=True)
    x, xr = sf.read(str(src), dtype="float32", always_2d=True)
    n = min(len(y), int(len(x) / xr * sr))
    y = y[:n]
    want, have = lufs(x.T, xr), lufs(y.T, sr)
    if np.isfinite(want) and np.isfinite(have):
        y = y * 10 ** (float(np.clip(want - have, -12, 12)) / 20)
    peak = np.abs(y).max(axis=1)
    top = 0.97
    if peak.size and peak.max() > top:
        from scipy.ndimage import maximum_filter1d, uniform_filter1d

        w = max(3, int(0.004 * sr) | 1)
        g = np.minimum(1.0, top / np.maximum(maximum_filter1d(peak, w), 1e-6))
        y = y * uniform_filter1d(g, w)[:, None]
        y = np.clip(y, -top, top)
    fade = min(n, int(0.03 * sr))
    if fade:
        y[-fade:] *= np.linspace(1, 0, fade)[:, None]
    sf.write(str(made), y, sr, subtype="PCM_24")
    return {"seconds": round(n / sr, 2), "lufs": round(float(lufs(y.T, sr)), 1)}
