from __future__ import annotations

import io
import statistics
import zipfile
from pathlib import Path

import numpy as np

SUFFIX = (".mid", ".midi")
MAX_SIZE = 3_000_000
MAX_FILES = 200
TEMPL = {"maj": (0, 4, 7), "min": (0, 3, 7), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10), "sus4": (0, 5, 7), "dim": (0, 3, 6)}
QUAL = list(TEMPL)
PRIOR = {"maj": 0.06, "min": 0.06, "7": 0.0, "maj7": 0.0, "min7": 0.01, "sus4": -0.05, "dim": -0.06}
MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
STATES = [(r, q) for r in range(12) for q in QUAL]
MASK = np.zeros((len(STATES), 12), np.float32)
for _i, (_r, _q) in enumerate(STATES):
    for _x in TEMPL[_q]:
        MASK[_i, (_r + _x) % 12] = 1
SIZE = MASK.sum(1)


def find_key(h):
    best = None
    for t in range(12):
        x = np.roll(h, -t)
        for mode, prof in (("major", MAJ), ("minor", MIN)):
            c = float(np.corrcoef(x, prof)[0, 1])
            if best is None or c > best[0]:
                best = (c, t, mode)
    return best


def find_chords(chroma, bass):
    n = len(chroma)
    e = chroma / np.maximum(1e-6, chroma.sum(1, keepdims=True))
    inside = e @ MASK.T
    cover = (np.minimum(e[:, None, :] * 4, 1) * MASK[None]).sum(2) / SIZE[None]
    s = inside + 0.45 * cover + np.array([PRIOR[q] for _, q in STATES])[None]
    b = bass / np.maximum(1e-6, bass.sum(1, keepdims=True))
    s += 0.35 * b[:, [r for r, _ in STATES]]
    s[chroma.sum(1) < 1e-6] = 0
    pen = np.full(n, 0.28)
    pen[::2] = 0.14
    best = s[0].copy()
    back = np.zeros((n, len(STATES)), int)
    for i in range(1, n):
        j = int(best.argmax())
        jump = best[j] - pen[i]
        stay = best >= jump
        back[i] = np.where(stay, np.arange(len(STATES)), j)
        best = np.where(stay, best, jump) + s[i]
    k = int(best.argmax())
    out = [k]
    for i in range(n - 1, 0, -1):
        k = int(back[i][k])
        out.append(k)
    return out[::-1]


def finish(mel, rest, bars, domain, key=None, chords=None):
    if bars < 8 or len(mel) < 12:
        return None
    h = np.zeros(12)
    for a, d, p in mel + rest:
        h[p % 12] += d
    if key is None:
        c, tonic, mode = find_key(h)
        if c < 0.5:
            return None
    else:
        tonic, mode = key
    if chords is None:
        cr, bs = np.zeros((bars * 2, 12), np.float32), np.zeros((bars * 2, 12), np.float32)
        low = {}
        for a, d, p in rest:
            for k in range(a // 8, min(bars * 2, (a + d - 1) // 8 + 1)):
                w = min(a + d, k * 8 + 8) - max(a, k * 8)
                cr[k, p % 12] += w
                if k not in low or p < low[k][0]:
                    low[k] = (p, w)
        for a, d, p in mel:
            for k in range(a // 8, min(bars * 2, (a + d - 1) // 8 + 1)):
                cr[k, p % 12] += 0.4 * (min(a + d, k * 8 + 8) - max(a, k * 8))
        for k, (p, w) in low.items():
            bs[k, p % 12] += w
        chords = [((STATES[i][0] - tonic) % 12, QUAL.index(STATES[i][1])) for i in find_chords(cr, bs)]
    return {"mel": [(a, d, p - tonic) for a, d, p in mel], "chords": chords, "mode": int(mode == "minor"), "tonic": tonic, "bars": bars, "dom": domain}


def skyline(notes):
    best = {}
    for a, d, p in notes:
        if a not in best or p > best[a][1]:
            best[a] = (d, p)
    st = sorted(best)
    out = []
    for i, s in enumerate(st):
        d, p = best[s]
        if i + 1 < len(st):
            d = min(d, st[i + 1] - s)
        if out and out[-1][0] + out[-1][1] > s:
            out[-1] = (out[-1][0], s - out[-1][0], out[-1][2])
        out.append((s, max(1, d), p))
    return out


def _tracks(m) -> tuple | None:
    q = m.ticks_per_beat / 4
    rows, drums, tempo, meter = [], 0, None, (4, 4)
    for tr in m.tracks:
        t, on, parts = 0, {}, {}
        name = ""
        for x in tr:
            t += x.time
            if x.type == "track_name":
                name = str(x.name).lower()
            elif x.type == "set_tempo" and tempo is None:
                tempo = 60_000_000 / max(1, x.tempo)
            elif x.type == "time_signature":
                if (x.numerator, x.denominator) != (4, 4) and t < 4 * m.ticks_per_beat:
                    meter = (x.numerator, x.denominator)
            elif x.type == "note_on" and x.velocity and x.channel == 9:
                drums += 1
            elif x.type == "note_on" and x.velocity:
                on.setdefault((x.channel, x.note), t)
            elif x.type in ("note_off", "note_on") and (x.channel, x.note) in on:
                a = on.pop((x.channel, x.note))
                parts.setdefault(x.channel, []).append((a / q, (t - a) / q, x.note))
        for ns in parts.values():
            rows.append((name, sorted(ns)))
    return rows, drums, tempo, meter


def _grid(ns: list, k: int) -> tuple[list, float]:
    out, bad = [], 0
    for a, d, p in ns:
        s = round(a / k)
        if abs(a / k - s) > 0.3:
            bad += 1
            continue
        out.append((int(s), max(1, int(round(d / k))), p))
    return out, bad / max(1, len(ns))


def _lead(rows: list) -> int:
    def score(i):
        name, ns = rows[i]
        starts = {a for a, _, _ in ns}
        poly = len(ns) / max(1, len(starts))
        med = statistics.median(p for _, _, p in ns)
        s = 2.0 * any(w in name for w in ("lead", "melod", "vocal", "voice", "topline", "мелод", "лід", "вокал", "bell", "pluck", "flute"))
        s -= 2.0 * any(w in name for w in ("bass", "808", "chord", "pad", "бас", "акорд", "drum", "kick"))
        s -= 1.2 * max(0.0, poly - 1.15) + (3.0 if med < 52 else 0.0)
        return s + min(1.0, (med - 52) / 24) + min(1.0, len(starts) / 60)

    return max(range(len(rows)), key=score)


def parse(raw: bytes, step: int = 1) -> dict | None:
    import mido

    m = mido.MidiFile(file=io.BytesIO(raw), clip=True)
    rows, drums, tempo, meter = _tracks(m)
    rows = [(n, x) for n, x in rows if len(x) >= 4 and statistics.median(p for _, _, p in x) >= 24]
    if not rows:
        raise ValueError("Тут лише барабани, а потрібна мелодія." if drums else "У файлі замало нот.")
    if meter != (4, 4):
        raise ValueError("Поки що вивчаються лише файли з розміром 4/4.")
    i = _lead(rows)
    k = step
    line, bad = _grid(rows[i][1], k)
    if bad > 0.12 and k > 1:
        k = 1
        line, bad = _grid(rows[i][1], 1)
    if bad > 0.4 or not line:
        raise ValueError("Ноти не потрапляють у сітку такту. Вирівняйте їх у своїй програмі й збережіть ще раз.")
    mel = skyline(line)
    if statistics.median(p for _, _, p in mel) < 48:
        raise ValueError("Тут лише бас, а потрібна мелодія.")
    got = {(a, p) for a, _, p in mel}
    rest = [n for j, (_, ns) in enumerate(rows) for n in _grid(ns, k)[0] if j != i or (n[0], n[2]) not in got]
    first = min(a for a, _, _ in mel + rest) // 16 * 16
    mel, rest = [(a - first, d, p) for a, d, p in mel], [(a - first, d, p) for a, d, p in rest]
    bars = (max(a + d for a, d, _ in mel + rest) + 14) // 16
    if bars > 400:
        raise ValueError("Файл задовгий.")
    if len(mel) < 6:
        raise ValueError("У файлі замало нот.")
    size = 1
    while size < bars:
        size *= 2
    if bars < 8:
        turns = 8 // size
        mel = [(a + r * size * 16, d, p) for r in range(turns) for a, d, p in mel]
        rest = [(a + r * size * 16, d, p) for r in range(turns) for a, d, p in rest]
        bars = 8
    out = finish(mel, rest, bars, 0)
    if out is None:
        raise ValueError("Не вдалося визначити тональність мелодії." if len(mel) >= 24 else "У файлі замало нот.")
    return dict(out, bpm=tempo, step=k)


def files(path: Path) -> list:
    if path.suffix.lower() == ".zip":
        out = []
        try:
            with zipfile.ZipFile(path) as z:
                for m in z.infolist():
                    if not m.is_dir() and m.filename.lower().endswith(SUFFIX) and m.file_size <= MAX_SIZE and not m.flag_bits & 1 and "__MACOSX" not in m.filename:
                        out.append((Path(m.filename).stem, z.read(m)))
                        if len(out) >= MAX_FILES:
                            break
        except (zipfile.BadZipFile, OSError, NotImplementedError, EOFError):
            raise ValueError("Архів пошкоджено.") from None
        return out
    if path.stat().st_size > MAX_SIZE:
        raise ValueError("Файл завеликий для MIDI.")
    return [(path.stem, path.read_bytes())]
