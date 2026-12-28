from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np

INDEX = Path(__file__).resolve().parents[1] / "data" / "melody_index.bin"
N = 9
RATIOS = (0.42, 0.62, 0.87, 1.2, 1.75, 2.6)


def _plain(ints: list[int]) -> bool:
    if len({abs(i) for i in ints}) == 1 or sum(1 for i in ints if i == 0) >= len(ints) - 2:
        return True
    if all(0 <= i <= 2 for i in ints) or all(-2 <= i <= 0 for i in ints):
        return True
    half = len(ints) // 2
    return ints[:half] == ints[half:2 * half] and len(set(ints[:half])) <= 2


def grams(notes: list) -> list[int]:
    out = []
    ns = sorted((float(n[0]), int(n[1])) for n in notes)
    line = [n for i, n in enumerate(ns) if i == len(ns) - 1 or ns[i + 1][0] - n[0] > 1e-3]
    for i in range(len(line) - N + 1):
        w = line[i:i + N]
        ints = [b[1] - a[1] for a, b in zip(w, w[1:])]
        gaps = [b[0] - a[0] for a, b in zip(w, w[1:])]
        if _plain(ints) or max(gaps) > 12 * min(gaps):
            continue
        rhythm = [sum(b / a > r for r in RATIOS) for a, b in zip(gaps, gaps[1:])]
        h = hashlib.blake2b(bytes([(x + 64) & 127 for x in ints] + rhythm), digest_size=5).digest()
        out.append(int.from_bytes(h, "big"))
    return out


@lru_cache(maxsize=1)
def index() -> tuple[np.ndarray, int]:
    try:
        raw = INDEX.read_bytes()
        songs = int.from_bytes(raw[:4], "big")
        b = np.frombuffer(raw[4:], np.uint8).reshape(-1, 5).astype(np.uint64)
        v = b[:, 0]
        for k in range(1, 5):
            v = (v << np.uint64(8)) | b[:, k]
        return v, songs
    except Exception:
        return np.zeros(0, np.uint64), 0


def save(values: set[int], songs: int, path: Path = INDEX) -> None:
    path.write_bytes(songs.to_bytes(4, "big") + b"".join(v.to_bytes(5, "big") for v in sorted(values)))


def matches(notes: list) -> int:
    table, _ = index()
    g = np.array(sorted(set(grams(notes))), np.uint64)
    if not g.size or not table.size:
        return 0
    at = np.minimum(np.searchsorted(table, g), table.size - 1)
    return int((table[at] == g).sum())


def _lines(spec: dict) -> list:
    from . import novelty as NV

    ppq = spec["ppq"]
    top: dict = {}
    for n in NV.main_line(spec):
        t = n["start_tick"] / ppq
        if t not in top or n["pitch"] > top[t]:
            top[t] = n["pitch"]
    lines = [[[t, p] for t, p in top.items()]]
    lead = next((t for t in spec["tracks"] if t["role"] == "lead"), None)
    if lead:
        lines.append([[n["start_tick"] / ppq, n["pitch"]] for n in lead["notes"]])
    return lines


def fingerprint(spec: dict) -> list[int]:
    return sorted({g for x in _lines(spec) for g in grams(x)})


def check(spec: dict) -> dict:
    return {"matches": max(matches(x) for x in _lines(spec)), "songs": index()[1]}
