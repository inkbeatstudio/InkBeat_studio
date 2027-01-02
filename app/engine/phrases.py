from __future__ import annotations

import gzip
import hashlib
import json
import math
import random
import shutil
import threading
import urllib.request
import uuid
from functools import lru_cache
from pathlib import Path

import numpy as np

SR = 44100
INDEX = Path(__file__).resolve().parent / "data" / "phrases.json.gz"
PACK = "phrases"
LOW = 24
MOST = 64
TAIL = 4.0
FIRM = 100
CLEAR = 0.5
LICENSES = {"own": ("Ваш семпл", ""), "cc0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"), "by": ("CC BY 3.0", "https://creativecommons.org/licenses/by/3.0/")}
INST = {"guitar": ("Жива гітара", 25), "keys": ("Живі клавіші", 0), "strings": ("Живі струнні", 48), "wind": ("Живі духові", 65), "voice": ("Вокальна фраза", 53), "bells": ("Дзвони", 14), "synth": ("Синтезаторна фраза", 81), "bass": ("Басова фраза", 33),
        "drums": ("Живі ударні", 0), "other": ("Мелодійна фраза", 4)}
TASTE = {
    "trap": ("trap guitar piano bells dark hiphop hip-hop melody flute strings emotional sad", "guitar keys bells strings wind"), "drill": ("drill trap dark piano strings bells melody", "keys strings bells guitar"),
    "phonk": ("phonk memphis trap dark cowbell bells vocal", "bells voice keys synth"), "emorap": ("emo sad guitar acoustic trap melody", "guitar keys"), "hiphop_new": ("trap synth bells melody hiphop hip-hop", "synth bells keys guitar"),
    "hiphop": ("hiphop hip-hop soul jazz piano rhodes funk sample vinyl", "keys guitar wind strings"), "hiphop_old": ("hiphop hip-hop funk soul jazz break old rhodes brass", "keys wind guitar"), "boombap": ("hiphop hip-hop jazz piano rhodes soul vinyl", "keys wind guitar"),
    "ua_rap": ("hiphop hip-hop piano sad dark strings", "keys strings guitar"), "ua_poprap": ("piano sad pop guitar emotional hiphop", "keys guitar"), "lounge_rap": ("jazz lounge guitar piano nylon chill", "guitar keys wind"),
    "lofi": ("lofi lo-fi chill jazz rhodes piano guitar relax mellow", "keys guitar"), "chillout": ("chill chillout ambient relax guitar pad downtempo lounge", "guitar keys synth"), "rnb": ("rnb r&b soul rhodes smooth jazz guitar", "keys guitar"),
    "ballad": ("piano sad emotional ballad slow strings", "keys strings guitar"), "cinematic": ("cinematic film strings orchestral epic piano emotional", "strings keys"), "indie_folk": ("acoustic folk guitar fingerpicking country ukulele banjo mandolin", "guitar"),
    "rock": ("rock guitar electric riff distorted blues", "guitar"), "poprock": ("rock guitar electric pop acoustic", "guitar"), "hardrock": ("rock hard guitar riff distorted heavy", "guitar"), "indierock": ("indie rock guitar clean electric", "guitar"),
    "poppunk": ("punk rock guitar riff", "guitar"), "metal": ("metal heavy guitar distorted riff", "guitar"), "ua_pop": ("pop piano guitar acoustic happy emotional", "keys guitar synth"), "dance_pop": ("pop dance happy synth piano", "synth keys guitar"),
    "kpop": ("pop dance synth bright", "synth keys"), "ua_pophouse": ("house piano deep chords melodic", "keys guitar synth"), "ua_slap": ("house pluck synth dance dark", "synth keys"), "ua_wave": ("80s wave synth retro guitar chorus", "guitar synth"),
    "synthwave": ("80s synthwave retro synth arpeggio analog", "synth"), "ethno": ("ethnic world flute folk oriental tribal", "wind guitar strings"), "house": ("house piano chords organ dance disco stab", "keys synth"), "techhouse": ("tech house minimal groove synth", "synth keys"),
    "deephouse": ("deep house chords rhodes organ", "keys synth"), "afrohouse": ("afro house tribal kalimba marimba african", "bells keys guitar"), "ukgarage": ("garage 2-step house chords vocal", "keys voice synth"), "techno": ("techno acid synth dark minimal sequence", "synth"),
    "melodic_techno": ("techno melodic arpeggio synth trance", "synth keys"), "trance": ("trance uplifting synth arpeggio melody", "synth"), "edm": ("edm electro dance synth lead melody", "synth keys"), "dnb": ("dnb drum and bass jungle synth pad", "synth keys"),
    "liquid": ("liquid dnb piano chords pad soul", "keys synth strings"), "neuro": ("dnb neuro dark synth", "synth"), "dnb_rave": ("rave jungle dnb hoover stab", "synth keys"), "dnb_trap": ("trap dnb dark synth", "synth bells keys"),
    "drumstep": ("dubstep drumstep synth", "synth keys"), "dubstep": ("dubstep dark synth piano", "synth keys strings"), "melodic_bass": ("dubstep melodic synth piano emotional", "synth keys"), "future_bass": ("future bass chords synth", "synth keys voice"),
    "breakbeat": ("breakbeat funk acid synth", "synth keys guitar"), "reggaeton": ("latin reggaeton guitar spanish flamenco salsa", "guitar keys"), "afrobeats": ("afro african guitar highlife kalimba", "guitar bells keys"),
}
_LOCK = threading.Lock()
_OWN: dict = {}


@lru_cache(maxsize=1)
def catalog() -> dict:
    try:
        d = json.loads(gzip.decompress(INDEX.read_bytes()).decode("utf-8"))
    except Exception:
        return {"url": "", "rows": {}}
    return {"url": d["url"], "size": d.get("size", 0), "rows": {r["id"]: r for r in d["rows"]}}


def mine() -> dict:
    from .jsonio import read_json

    f = library() / "mine.json"
    stamp = f.stat().st_mtime_ns if f.exists() else 0
    if _OWN.get("stamp") != (str(f), stamp):
        got = read_json(f, {}) or {}
        _OWN.update(stamp=(str(f), stamp), folders=list(got.get("folders") or []), rows={r["id"]: r for r in got.get("rows") or [] if Path(r["path"]).exists()})
    return _OWN


def rows() -> dict:
    own = mine()["rows"]
    return {**catalog()["rows"], **own} if own else catalog()["rows"]


def library() -> Path:
    from .content import library_root

    d = library_root() / PACK
    d.mkdir(parents=True, exist_ok=True)
    return d


def status() -> dict:
    rows = catalog()["rows"].values()
    have = {f.stem for f in (library() / "raw").glob("*.ogg")} if (library() / "raw").exists() else set()
    kinds: dict = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    return {"total": len(rows), "free": sum(r["lic"] == "cc0" for r in rows), "mine": len(mine()["rows"]), "folders": mine()["folders"], "here": len(have & set(catalog()["rows"])), "size": catalog().get("size", 0), "kinds": kinds}


def raw(pid: str) -> Path:
    row = rows().get(pid)
    if row is None:
        raise ValueError("Цю фразу не знайдено в бібліотеці.")
    if row.get("path"):
        return Path(row["path"])
    f = library() / "raw" / f"{pid}.ogg"
    if f.exists() and f.stat().st_size == row["len"]:
        return f
    f.parent.mkdir(parents=True, exist_ok=True)
    a = int(row["at"])
    req = urllib.request.Request(catalog()["url"], headers={"User-Agent": "InkBeat", "Range": f"bytes={a}-{a + row['len'] - 1}"})
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                data = r.read(row["len"] + 1)
            if len(data) != row["len"] or data[:4] != b"OggS":
                raise RuntimeError("Фраза завантажилася не повністю.")
            tmp = f.with_name(f"{pid}.{uuid.uuid4().hex[:6]}.part")
            tmp.write_bytes(data)
            tmp.replace(f)
            return f
        except Exception as e:
            last = e
    raise RuntimeError("Не вдалося завантажити живу фразу. Перевірте інтернет і спробуйте ще раз.") from last


def pace(bpm: float, target: float) -> tuple[float, float]:
    return min(((abs(math.log2(bpm * m / target)), m) for m in (1.0, 2.0, 0.5)), key=lambda x: x[0])


def _relative(key: int, mode: str) -> int:
    return (key + 9) % 12 if mode == "major" else key % 12


def shift(row: dict, key: int, mode: str) -> int:
    return (_relative(key, mode) - _relative(row["key"], row["mode"]) + 6) % 12 - 6


def words(genres: list) -> tuple[set, list]:
    w, inst = set(), []
    for g in genres:
        a, b = TASTE.get(g, ("", "keys guitar synth"))
        w |= set(a.split())
        inst += [x for x in b.split() if x not in inst]
    return w, inst


def _taste(row: dict, want: set, inst: list, rng: random.Random) -> float:
    got = len(want & set(row["tags"]))
    place = inst.index(row["inst"]) if row["inst"] in inst else len(inst) + 2
    return 2.5 * (min(0.75, row.get("fit", 0.6)) - 0.6) + (1.6 if row["lic"] == "own" else 0) + 0.55 * min(3, got) + 1.0 * (row["joy"] - 7) + 0.4 * (row["clean"] - 7.5) - 0.16 * place + rng.gauss(0, 0.75)


def heroes(genres: list, lo: float, hi: float, seed: int, mood: str | None = None, authors: bool = False, skip=()) -> list:
    rng = random.Random(f"{seed}:hero")
    want, inst = words(genres)
    mid, out = math.sqrt(lo * hi), []
    for r in list(rows().values()):
        if r["kind"] != "melody" or r["id"] in skip or (r["lic"] == "by" and not authors) or r["beats"] < 8 or r.get("fit", 1) < CLEAR or len(set(map(tuple, r["roots"]))) < 2:
            continue
        far, m = pace(r["bpm"], mid)
        edge = max(0.0, far - math.log2(hi / mid))
        if edge > 0.2 or not 8 <= r["beats"] / m * 1.0 <= 64:
            continue
        s = _taste(r, want, inst, rng) - 4.0 * edge
        if mood in ("dark", "low"):
            s += 0.5 if r["mode"] == "minor" else -0.5
        elif mood == "bright":
            s += 0.5 if r["mode"] == "major" else -0.5
        out.append((s, r["id"]))
    return [i for _, i in sorted(out, reverse=True)]


def _line(row: dict, semi: int, beats: int, m: float) -> np.ndarray:
    c = np.zeros((beats, 12))
    for b in range(beats):
        r, q = row["roots"][int(b / 2 * m) % len(row["roots"])] if m else (0, 3)
        for k in (r, r + q, r + 7):
            c[b, (k + semi) % 12] = 1
    return c


def match(hero: dict, bpm: float, key: int, mode: str, seed: int, genres: list, authors: bool = False, wide: bool = False) -> list:
    rng = random.Random(f"{seed}:second")
    want, inst = words(genres)
    a = _line(hero, shift(hero, key, mode), 32, pace(hero["bpm"], bpm)[1])
    out = []
    for r in list(rows().values()):
        if r["kind"] != "melody" or r["id"] == hero["id"] or r["user"] == hero["user"] and r["inst"] == hero["inst"] or (r["lic"] == "by" and not authors) or r["beats"] < 8 or r.get("fit", 1) < CLEAR:
            continue
        far, m = pace(r["bpm"], bpm)
        s = shift(r, key, mode)
        if far > (0.25 if wide else 0.16) or abs(s) > (6 if wide else 4):
            continue
        like = float((a * _line(r, s, 32, m)).sum() / a.sum())
        if like < (0.6 if wide else 0.75):
            continue
        out.append((3.0 * like + 0.5 * _taste(r, want, inst, rng) + (0.3 if r["inst"] != hero["inst"] else 0) - 2 * far, r["id"]))
    return [i for _, i in sorted(out, reverse=True)[:40 if wide else 12]]


def beats_for(genres: list, bpm: float, seed: int, authors: bool = False) -> list:
    rng = random.Random(f"{seed}:loop")
    want, _ = words(genres)
    want |= {"break", "percussion", "shaker", "live", "acoustic", "groove"}
    out = []
    for r in list(rows().values()):
        if r["kind"] != "drums" or (r["lic"] == "by" and not authors):
            continue
        far, _ = pace(r["bpm"], bpm)
        if far <= 0.1:
            out.append((0.5 * min(3, len(want & set(r["tags"]))) + (r["joy"] - 7) + 0.4 * (r["clean"] - 7.5) - 5 * far + rng.random() * 0.8, r["id"]))
    return [i for _, i in sorted(out, reverse=True)[:12]]


def chords(row: dict, bpm: float, key: int, mode: str, beats: int) -> list:
    m, semi = pace(row["bpm"], bpm)[1], shift(row, key, mode)
    out: list = []
    for b in range(0, beats, 2):
        r, q = row["roots"][int(b / 2 * m) % len(row["roots"])]
        r, kind = (r + semi) % 12, "m" if q == 3 else ""
        if out and out[-1][2:] == [r, kind]:
            out[-1][1] = b + 2
        else:
            out.append([b, b + 2, r, kind])
    return out


def sound(row: dict, bpm: float, semi: int) -> tuple[np.ndarray, int]:
    import soundfile as sf

    from .creative import _stretch_hq

    y, sr = sf.read(str(raw(row["id"])), dtype="float32", always_2d=True)
    y = y[:, :2].T if y.shape[1] > 1 else np.vstack([y[:, 0], y[:, 0]])
    if row.get("path"):
        import librosa

        y = librosa.resample(y, orig_sr=sr, target_sr=SR) if sr != SR else y
        long = int(round(row["beats"] * 60 / row["bpm"] * SR))
        y = np.pad(y[:, :long], ((0, 0), (0, max(0, long - y.shape[1]))))
    beats = int(round(row["beats"] / pace(row["bpm"], bpm)[1]))
    n = int(round(beats * 60 / bpm * SR))
    f = n / y.shape[1]
    if abs(f - 1) > 0.002 or semi:
        y = _stretch_hq(y, SR, f, semi)
    y = y[:, :n]
    return np.pad(y, ((0, 0), (0, n - y.shape[1]))).astype(np.float32), beats


def spread(y: np.ndarray, want: float = 0.42) -> np.ndarray:
    from scipy.signal import butter, sosfiltfilt

    m, s = (y[0] + y[1]) / 2, (y[0] - y[1]) / 2
    have = float(s.std() / (m.std() + 1e-9))
    if have >= want:
        return y
    high = sosfiltfilt(butter(2, 280, "high", fs=SR, output="sos"), m)
    ring = lambda ms: np.roll(high, int(ms * SR / 1000))
    side = ring(11.3) - 0.6 * ring(19.7)
    side *= np.sqrt(want ** 2 - have ** 2) * m.std() / (side.std() + 1e-9)
    return np.stack([m + s + side, m - s - side]).astype(np.float32)


def _pack(key: list, name: str, zones_of) -> dict:
    iid = hashlib.sha1(json.dumps(key).encode()).hexdigest()[:16]
    home = library() / iid
    f = home / "zones.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    tmp = library() / f"{iid}.{uuid.uuid4().hex[:6]}"
    tmp.mkdir(parents=True)
    try:
        zones, more = zones_of(tmp, f"pack:{PACK}/{iid}/")
        res = {"src": {"kind": "pack", "pack": PACK, "inst": iid}, "name": name, "drums": False, "zones": zones, **more}
        (tmp / "zones.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        with _LOCK:
            if not home.exists():
                tmp.rename(home)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return json.loads(f.read_text(encoding="utf-8"))


def _zone(file: str, lo: int, hi: int, root: int, gain: float, fixed: bool, release: float) -> dict:
    return {"file": file, "lo": lo, "hi": hi, "vlo": 0, "vhi": 127, "root": root, "tune": 0, "gain": gain, "pan": 0, "loop": None, "a": 0.003, "h": 0, "d": 1, "s": 1, "r": release, "fixed": fixed}


def cut(pid: str, bpm: float, semi: int) -> dict:
    import soundfile as sf

    row = rows()[pid]

    def zones(tmp: Path, at: str):
        y, beats = sound(row, bpm, semi)
        y = spread(y, 0.42 if row["kind"] == "melody" else 0.2)
        rms = float(np.sqrt((y ** 2).mean())) + 1e-6
        y = y * min(0.95 / (float(np.abs(y).max()) + 1e-6), 0.14 / rms)
        ring = np.concatenate([y, y[:, : int((TAIL + 1) * 60 / bpm * SR)]], axis=1)
        out = []
        for i in range(min(beats, MOST)):
            a = int(round(i * 60 / bpm * SR))
            x = ring[:, a:a + int((TAIL + 0.1) * 60 / bpm * SR)]
            sf.write(str(tmp / f"s{i}.wav"), x.T, SR, subtype="PCM_16")
            tight = _zone(f"{at}s{i}.wav", LOW + i, LOW + i, LOW + i, 1.0, True, 0.004)
            out += [{**tight, "vlo": FIRM}, {**tight, "vhi": FIRM - 1, "r": 0.5}]
        return out, {"beats": min(beats, MOST), "phrase": pid, "bpm": bpm, "semi": semi}

    return _pack([pid, round(bpm, 3), semi, "cut4"], f"{INST[row['inst']][0]}: {row['name'][:40]}", zones)


def instrument(iid: str) -> dict:
    f = library() / Path(str(iid)).name / "zones.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    return {"type": "multi", "name": d["name"], "zones": d["zones"], "drums": False, "src": d["src"], "params": {"gain": 1, "attack": 1, "release": 1, "vel": 0.35, "tune": 0}}


def _triad(roots: list, b: float) -> set:
    row = next((x for x in roots if x[0] <= b < x[1]), roots[-1])
    return {row[2], (row[2] + (3 if row[3] == "m" else 4)) % 12, (row[2] + 7) % 12}


def straight(beats: int, a: float, z: float) -> list:
    out, t = [], a
    step = 4 if beats % 4 == 0 else 1
    while t < z - 1e-6:
        d = min(step, z - t)
        out.append([t, d, LOW + int(t - a) % beats, 100])
        t += d
    return out


def twins(beats: int, loop: list) -> dict:
    sign = {b: tuple(tuple(sorted(_triad(loop, b + k))) for k in (0, 2)) for b in range(0, beats, 4)}
    return {b: [x for x in sign if x != b and sign[x] == sign[b]] for b in sign}


def turned(beats: int, a: float, z: float, seed: int, loop: list) -> list:
    rng = random.Random(f"{seed}:turned")
    same = twins(beats, loop) if beats % 4 == 0 else {}
    out = []
    for i, n in enumerate(straight(beats, a, z)):
        near = same.get(n[2] - LOW) or []
        if near and i % 4 and rng.random() < 0.7:
            n = [n[0], n[1], LOW + rng.choice(near), n[3]]
        out.append(n)
    return out


def breathing(rows: list, seed: int) -> list:
    rng = random.Random(f"{seed}:breath")
    rest = rng.choice((1, 2))
    out = []
    for i, n in enumerate(rows):
        if i % 4 == 3 and n[1] >= 4:
            n = [n[0], n[1] - (rest if i % 8 == 7 else 1), n[2], FIRM - 2]
        out.append(n)
    return out


SCALES = {"minor": (0, 2, 3, 5, 7, 8, 10), "major": (0, 2, 4, 5, 7, 9, 11)}
PROFILE = {"major": (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88), "minor": (6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)}
HINTS = {"guitar": "guitar gtr гітара", "keys": "piano keys rhodes organ піаніно wurli", "strings": "strings violin cello струн", "wind": "flute sax trumpet brass horn", "voice": "vocal vox choir voice", "bells": "bell kalimba marimba pluck", "synth": "synth lead pad arp"}


def roots(c: np.ndarray, key: int, mode: str) -> list:
    scale = {(key + i) % 12 for i in SCALES[mode]}
    out = []
    for i in range(0, len(c) - 1, 2):
        v = c[i:i + 2].mean(0)
        _, r, q = max((v[r] * 1.3 + v[(r + 7) % 12] + v[(r + q) % 12], r, q) for r in scale for q in (3, 4) if (r + q) % 12 in scale)
        out.append([int(r), int(q)])
    for i in range(0, len(out) - 1, 2):
        a, b = c[2 * i:2 * i + 4].mean(0), [out[i], out[i + 1]]
        if b[0] != b[1]:
            s = [a[r] * 1.3 + a[(r + 7) % 12] + a[(r + q) % 12] for r, q in b]
            if max(s) > 1.18 * min(s):
                out[i] = out[i + 1] = b[s.index(max(s))]
    return out


def fit(c: np.ndarray, line: list) -> float:
    out = []
    for i, (r, q) in enumerate(line):
        v = c[2 * i:2 * i + 2].mean(0)
        v = np.maximum(0, v - 0.6 * np.median(v))
        out.append((v[r % 12] + v[(r + q) % 12] + v[(r + 7) % 12]) / (v.sum() + 1e-9))
    return round(float(np.mean(out)), 2)


def tempo(name: str, seconds: float, guess: float) -> tuple[float, int] | None:
    import re

    m = re.search(r"(?<!\d)(\d{2,3}(?:\.\d+)?)\s*-?_?bpm", name, re.I) or re.search(r"bpm\s*-?_?(\d{2,3})(?!\d)", name, re.I)
    said = float(m[1]) if m else next((float(x) for x in re.findall(r"(?<![\d.])(\d{2,3})(?![\d.])", name) if 60 <= int(x) <= 190 and abs(seconds * int(x) / 60 / 4 - round(seconds * int(x) / 60 / 4)) < 0.03 and round(seconds * int(x) / 60 / 4)), None)
    if said and 50 <= said <= 200:
        bars = round(seconds * said / 240)
        return (said, bars * 4) if 1 <= bars <= 16 and abs(seconds * said / 240 - bars) < 0.14 else None
    best = None
    for bars in (1, 2, 4, 8, 16):
        b = bars * 240 / seconds
        if 65 <= b <= 180:
            far = min(abs(math.log2(b * k / guess)) for k in (0.5, 1, 2))
            if best is None or far < best[0]:
                best = (far, b, bars * 4)
    return (round(best[1], 2), best[2]) if best and best[0] < 0.05 else None


def study(path: Path) -> dict | None:
    import librosa
    import re
    import soundfile as sf

    if not 1.2 <= sf.info(str(path)).duration <= 45:
        return None
    y, sr = librosa.load(str(path), sr=22050, mono=True)
    edge = np.flatnonzero(np.abs(y) > 1e-4)
    if edge.size < 2205:
        return None
    seconds = len(y) / sr
    got = tempo(path.stem, seconds, float(np.atleast_1d(librosa.feature.tempo(y=y, sr=sr))[0]))
    if got is None:
        return None
    bpm, beats = got
    hard = librosa.effects.percussive(y)
    perc = float((hard ** 2).mean() / ((y ** 2).mean() + 1e-12))
    c = librosa.feature.chroma_cqt(y=librosa.effects.harmonic(y), sr=sr)
    c = c[:, : max(beats, int(c.shape[1] * min(1.0, beats * 60 / bpm / seconds)))]
    v = c.mean(1)
    conf, key, mode = max((float(np.corrcoef(np.roll(p, i), v)[0, 1]), i, m) for m, p in PROFILE.items() for i in range(12))
    spec = np.abs(librosa.stft(y)) ** 2
    low = float(spec[librosa.fft_frequencies(sr=sr) < 160].sum() / (spec.sum() + 1e-12))
    words = {w for w in re.findall(r"[a-zа-яіїєґ&-]{2,}", f"{path.parent.name} {path.stem}".lower().replace("_", " "))}
    drums = bool(words & {"drum", "drums", "break", "beat", "perc", "percussion", "hat", "hats", "shaker", "top", "tops", "ударні", "kick", "snare"}) or perc > 0.6 and conf < 0.6
    if words & {"bass", "808", "бас"} or not drums and (low > 0.75 or conf < 0.45):
        return None
    sync = librosa.util.sync(c, np.linspace(0, c.shape[1], beats + 1).astype(int)[1:-1], aggregate=np.mean).T
    inst = "drums" if drums else next((n for n, t in HINTS.items() if any(h in w for w in words for h in t.split())), "other")
    line = [[0, 3]] if drums else roots(sync, key, mode)
    return {"id": "my" + hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:14], "name": path.stem[:70], "user": "ваша тека", "lic": "own", "kind": "drums" if drums else "melody", "inst": inst, "bpm": bpm, "beats": beats, "key": int(key), "mode": mode,
            "roots": line, "fit": 1 if drums else fit(sync, line), "tags": sorted(words)[:14], "joy": 7.4, "clean": 7.8, "path": str(path), "size": path.stat().st_size}


def learn(folders: list, progress=None) -> dict:
    from concurrent.futures import ThreadPoolExecutor

    from .jsonio import write_json

    say = progress or (lambda f: None)
    files = [f for d in folders for f in sorted(Path(d).rglob("*")) if f.suffix.lower() in (".wav", ".aif", ".aiff", ".flac", ".ogg", ".mp3") and f.is_file()][:6000]
    known = {(r["path"], r["size"]): r for r in mine()["rows"].values()}
    done = [0]

    def one(f):
        r = known.get((str(f), f.stat().st_size))
        if r is None:
            try:
                r = study(f)
            except Exception:
                r = None
        done[0] += 1
        say(done[0] / max(1, len(files)))
        return r

    with ThreadPoolExecutor(2) as ex:
        got = [r for r in ex.map(one, files) if r]
    write_json(library() / "mine.json", {"folders": [str(d) for d in folders], "rows": got})
    return {**status(), "seen": len(files)}


def credit(pid: str) -> dict:
    r = rows()[pid]
    name, url = LICENSES[r["lic"]]
    return {"id": pid, "name": r["name"], "user": r["user"], "license": name, "license_url": url, "url": "" if r["lic"] == "own" else f"https://freesound.org/s/{pid}/", "need": r["lic"] == "by"}


def credits_text(rows: list) -> str:
    out = []
    for c in rows:
        if c["license"] == LICENSES["own"][0]:
            continue
        out.append(f"«{c['name']}» — {c['user']} (Freesound), {c['license']}, {c['url']}")
    return "\n".join(out)
