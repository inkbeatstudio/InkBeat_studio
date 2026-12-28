from __future__ import annotations

import re
import subprocess
from pathlib import Path

from . import profiles as PR

NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
NOISE = re.compile(r"\s*[\(\[][^\)\]]*(official|audio|video|lyric|кліп|премʼєра|прем'єра|премьера|hd|hq|4k|mood|prod)[^\)\]]*[\)\]]", re.I)


def tags(file: str | Path) -> dict:
    from ..video import ffmpeg_exe

    out = {}
    try:
        exe = ffmpeg_exe()
        r = subprocess.run([exe, "-v", "quiet", "-i", str(file), "-f", "ffmetadata", "-"], capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            k, _, v = line.partition("=")
            k, v = k.strip().lower(), re.sub(r"\\(.)", r"\1", v).strip()
            if k in ("title", "artist", "album", "genre", "date") and v and k not in out:
                out[k] = v[:120]
    except Exception:
        pass
    name = re.sub(r"[_]+", " ", Path(str(file)).stem).strip()
    name = NOISE.sub("", re.sub(r"^\d{1,3}[\s.\-]+", "", name)).strip()
    if not out.get("title"):
        a, sep, b = name.partition(" - ")
        if not sep:
            a, sep, b = name.partition(" – ")
        out["title"] = (b if sep else name)[:120].strip()
        if sep and not out.get("artist"):
            out["artist"] = a[:120].strip()
    return out


def _chord(tonic: int, cell) -> str:
    q = str(cell[1])
    return NAMES[(tonic + int(cell[0])) % 12] + ("m" if q == "m" else "")


def mood(ref: dict) -> list[str]:
    minor = (ref.get("key") or {}).get("mode") == "minor"
    bpm = float(ref["bpm"])
    h = ref.get("height")
    loud = (ref.get("tone") or {}).get("lufs")
    drive = (bpm - 100) / 40 + ((loud + 11) / 5 if loud is not None else 0)
    out = ["темна" if minor and h and h < 60.5 else "сумна" if minor and drive < 0.3 else "напружена" if minor else "світла" if drive >= 0 else "тепла"]
    out.append("енергійна" if drive > 0.7 else "спокійна" if drive < -0.5 else "помірна")
    return out


def build(ref: dict, rows: list, tag: dict | None = None) -> dict:
    from . import genreid as GI

    tag = tag or {}
    key = ref.get("key") or {}
    t = int(key.get("tonic") or 0)
    lp = ref.get("loops") or {}
    kinds = ref.get("kinds") or {}
    f = (ref.get("mel") or {}).get("feat") or {}
    top = rows[0][1] if rows else 0
    out = {"title": tag.get("title") or ref.get("title") or "", "artist": tag.get("artist") or "", "album": tag.get("album") or "", "year": (tag.get("date") or "")[:4], "bpm": round(float(ref["bpm"])), "key": f"{NAMES[t]} {'minor' if key.get('mode') == 'minor' else 'major'}",
           "meter": f"{int(ref.get('bpb') or 4)}/4", "seconds": round(float(ref.get("seconds") or 0)), "form": [[s["kind"], int(s["bars"])] for s in ref.get("sections") or []][:24], "mood": mood(ref),
           "chords": {k: [_chord(t, c) for c in v] for k, v in lp.items()}, "parts": sorted(kinds), "vocals": bool(kinds.get("vocals")),
           "guess": [{"id": g, "name": PR.get(g)["name"]} for g, s in rows[:5] if s > top - 3], "sure": GI.confidence(rows) if rows else 0}
    if (ref.get("tone") or {}).get("lufs") is not None:
        out["lufs"] = ref["tone"]["lufs"]
    if f:
        out["melody"] = {"notes": round(f.get("chorus") or f.get("verse") or 0, 1), "range": round(f["range"]), "off": round(100 * f["off"])}
    return out
