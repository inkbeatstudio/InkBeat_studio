from __future__ import annotations

import json
import random
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data"
BARS, TOP = 8, 128
GAPS, END, PITCH, DURS = 34, 33, 48, 16
QUAL = {"": 0, "m": 1, "7": 2, "maj7": 3, "m7": 4, "sus4": 5, "sus2": 5, "dim": 6, "m7b5": 6, "dim7": 6, "m9": 4, "maj9": 3, "9": 2, "add9": 0, "madd9": 1, "6": 0, "m6": 1, "aug": 0, "5": 0}
CHROMA = np.zeros((7, 12), np.float32)
for _i, _t in enumerate(((0, 4, 7), (0, 3, 7), (0, 4, 7, 10), (0, 4, 7, 11), (0, 3, 7, 10), (0, 5, 7), (0, 3, 6))):
    CHROMA[_i, list(_t)] = 1
BINS = {"dens": [1.5, 2.5, 3.5, 4.5, 6, 8, 10.5], "off": [0.08, 0.25, 0.42, 0.6], "long": [0.1, 0.25, 0.45], "range": [5, 8, 11, 15], "leap": [0.12, 0.25, 0.4], "rep": [0.2, 0.4, 0.6]}
GROUPS = {"ua_pop": ("pop909", "pop", "dance"), "kpop": ("pop909", "dance", "pop"), "dance_pop": ("dance", "pop"), "synthwave": ("electronic", "pop"), "rock": ("rock",), "poprock": ("rock", "pop"), "hardrock": ("rock", "metal"),
          "indierock": ("indie", "rock"), "poppunk": ("punk", "rock"), "metal": ("metal",), "indie_folk": ("folk", "indie"), "ballad": ("love", "pop909"), "cinematic": ("soundtrack",), "rnb": ("rnb", "soul"), "lofi": ("chill", "jazz", "rnb"),
          "chillout": ("chill", "electronic"), "trap": ("rap", "rnb"), "drill": ("rap",), "boombap": ("rap", "soul", "jazz"), "hiphop": ("rap", "rnb", "soul"), "ua_rap": ("rap", "rnb"), "emorap": ("rap", "indie", "pop909"), "lounge_rap": ("rap", "jazz", "chill"), "phonk": ("rap", "techno"),
          "ua_poprap": ("rnb", "pop909", "rap"), "ua_pophouse": ("house", "pop909", "dance"), "ua_slap": ("dance", "house"), "ua_wave": ("indie", "electronic", "pop"), "house": ("house", "dance"), "techhouse": ("house", "techno"), "deephouse": ("house", "chill"),
          "afrohouse": ("house", "chill"), "ukgarage": ("rnb", "house"), "edm": ("dance", "trance"), "trance": ("trance",), "melodic_techno": ("trance", "techno"), "techno": ("techno",), "dubstep": ("electronic", "dance"), "future_bass": ("dance", "pop909"),
          "melodic_bass": ("trance", "pop909"), "dnb": ("electronic", "trance"), "liquid": ("chill", "soul"), "neuro": ("techno", "electronic"), "breakbeat": ("electronic", "soul"), "reggaeton": ("latin", "rnb", "dance"), "afrobeats": ("reggae", "rnb"), "ethno": ("folk", "house")}
from .profiles import adopt as _adopt

_adopt(GROUPS)
MODE = 62
_LOCK = threading.RLock()


def bins(rows: list) -> list:
    ps = [p for _, _, p in rows]
    iv = [abs(a - b) for a, b in zip(ps, ps[1:]) if a != b]
    at: dict = {}
    for a, d, p in rows:
        at.setdefault(a // 16, set()).add((a % 16, p))
    rep = [max(len(v & at.get(b - k, set())) for k in (1, 2, 4)) / len(v) for b, v in at.items() if b >= 2]
    f = {"dens": len(rows) / max(1, len(at)), "off": sum(a % 4 != 0 for a, _, _ in rows) / len(rows), "long": sum(d >= 6 for _, d, _ in rows) / len(rows),
         "range": max(ps) - min(ps), "leap": sum(x > 2 for x in iv) / max(1, len(iv)), "rep": sum(rep) / max(1, len(rep))}
    return [int(np.searchsorted(BINS[k], f[k], side="right")) for k in BINS]


_C: dict = {}


def _load() -> dict | None:
    with _LOCK:
        if "net" not in _C:
            try:
                z = np.load(DATA / "tune_model.npz", allow_pickle=False)
                net = {k: z[k].astype(np.float32) for k in z.files if k != "cfg"}
                net["cfg"] = [int(x) for x in z["cfg"]]
                _C["net"] = net
            except Exception:
                _C["net"] = None
        return _C["net"]


def ready() -> bool:
    return _load() is not None


def styles() -> dict:
    with _LOCK:
        if "st" not in _C:
            try:
                _C["st"] = json.loads((DATA / "tune_styles.json").read_text(encoding="utf-8"))
            except Exception:
                _C["st"] = {}
        return _C["st"]


def aims(genre: str, seed: int, own: list | None = None) -> list | None:
    with _LOCK:
        if "aims" not in _C:
            try:
                with np.load(DATA / "tune_aims.npz") as z:
                    _C["aims"] = {k: z[k] for k in z.files}
            except Exception:
                _C["aims"] = {}
        z = _C["aims"]
    rng = random.Random(f"{seed}:{genre}:aims")
    gs = [g for g in GROUPS.get(genre, ("pop909", "pop")) if g + ".m" in z]
    if not gs:
        return None
    g = rng.choices(gs, weights=[3, 2, 1][:len(gs)])[0]
    i = rng.randrange(len(z[g + ".m"]))
    if own:
        like = np.array(rng.choices([k for _, k in own], weights=[w for w, _ in own])[0][:6], float)
        g, i = min(((x, int(j)) for x in z if x.endswith(".c") for j in (np.abs(z[x].astype(float) - like).sum(-1).mean(1)).argsort(kind="stable")[:1]), key=lambda v: (float(np.abs(z[v[0]][v[1]].astype(float) - like).sum(-1).mean()), v[0]))
        g = g[:-2]
    return [[c.tolist(), m.astype(np.float32) / 40] for c, m in zip(z[g + ".c"][i], z[g + ".m"][i])]


def group(genre: str, rng: random.Random) -> str | None:
    gs = [g for g in GROUPS.get(genre, ("pop909", "pop")) if g in styles()]
    return rng.choices(gs, weights=[3, 2, 1][:len(gs)])[0] if gs else None


UP = {0: "I", 1: "bII", 2: "II", 3: "III", 4: "III", 5: "IV", 6: "#IV", 7: "V", 8: "VI", 9: "VI", 10: "VII", 11: "VII"}
FLAT = {3: "bIII", 8: "bVI", 10: "bVII"}
COLOURED = {"lofi", "chillout", "boombap", "hiphop", "rnb", "liquid", "deephouse", "lounge_rap", "breakbeat", "hiphop_old"}


def token(root: int, qual: int, minor: bool, colour: bool) -> str:
    n = UP[root] if minor or root not in FLAT else FLAT[root]
    if qual == 6:
        return n.lower().replace("b", "b") + "°"
    if qual == 1:
        return n.lower() + ("7" if colour else "")
    if not colour:
        return n
    return n + ("7" if root == 7 else "" if root == 10 else "maj7")


def loops(genre: str, mode: str, seed: int, own: list | None = None) -> dict | None:
    minor = mode == "minor"
    m = "minor" if minor else "major"
    if mode not in ("minor", "major"):
        return None
    pool: dict = {}
    names = [g for g in GROUPS.get(genre, ("pop909", "pop")) if g in styles()]
    every: dict = {}
    for g, v in styles().items():
        for n, k in v["loops"][m]:
            t = tuple(map(tuple, k))
            every[t] = every.get(t, 0.0) + n / v["songs"]
    for w, g in zip((1.0, 0.7, 0.4), names):
        v = styles()[g]
        for n, k in v["loops"][m]:
            t = tuple(map(tuple, k))
            pool[t] = pool.get(t, 0.0) + w * n / v["songs"]
    for w, k in own or []:
        if k[0] == int(minor):
            t = tuple(map(tuple, k[1:]))
            pool[t] = pool.get(t, 0.0) + w
            every[t] = every.get(t, 0.0) + w / 4
    diat = {(0, 1), (3, 0), (5, 1), (7, 1), (8, 0), (10, 0), (7, 0)} if minor else {(0, 0), (2, 1), (4, 1), (5, 0), (7, 0), (9, 1), (10, 0), (5, 1)}
    rows = []
    for t, x in pool.items():
        kinds = len(set(t))
        ch = sum(t[i] != t[i + 1] for i in range(7))
        out = sum(c not in diat for c in t)
        if out > 1 or kinds < 2 or sum(q == 6 for _, q in t) > 1:
            continue
        rare = x / (every[t] / len(styles()) + 1e-4)
        rows.append((x ** 0.55 * {2: 0.3, 3: 1.0, 4: 1.7}.get(kinds, 1.2) * min(3.0, rare) ** 0.5 * (1.0 if ch <= 3 else 0.55), t))
    if len(rows) < 12:
        return None
    rows.sort(key=lambda r: (-r[0], r[1]))
    rows = rows[:90]
    rng = random.Random(f"{seed}:{genre}:loops")
    used: list = []

    def pick(calm: bool, after=None):
        ws = []
        for w, t in rows:
            if any(sum(a == b for a, b in zip(t, u)) > 5 for u in used):
                w = 0.0
            if after is not None and t[0] == after[0]:
                w *= 0.35
            if calm and len(set(t)) > 3:
                w *= 0.6
            ws.append(w)
        t = rng.choices([t for _, t in rows], weights=ws)[0] if any(ws) else rows[0][1]
        used.append(t)
        return t

    colour = genre in COLOURED

    def text(t):
        out = []
        for b in range(4):
            x, y = (token(r, q, minor, colour) for r, q in t[b * 2:b * 2 + 2])
            out.append(x if x == y else f"{x}/{y}")
        return out

    hook = pick(False)
    main = hook if rng.random() < 0.3 else pick(True, hook)
    alt, bridge = pick(True, hook), pick(False, hook)
    return {"main": text(main), "hook": text(hook), "alt": text(alt), "bridge": text(bridge)}


def _gelu(x):
    y = np.abs(x) * np.float32(0.70710678)
    np.minimum(y, np.float32(4), out=y)
    q = ((((np.float32(0.0000430638) * y + np.float32(0.0002765672)) * y + np.float32(0.0001520143)) * y + np.float32(0.0092705272)) * y + np.float32(0.0422820123)) * y + np.float32(0.0705230784)
    q = q * y + np.float32(1)
    q *= q
    q *= q
    q *= q
    q *= q
    e = np.float32(1) - np.float32(1) / q
    return np.float32(0.5) * x + np.float32(0.5) * np.abs(x) * e


def _lin(net, n, x):
    y = x @ net[n + ".weight"].T
    return y + net[n + ".bias"] if n + ".bias" in net else y


def _norm(net, n, x):
    n1 = np.float32(1 / x.shape[-1])
    y = x - x.sum(-1, keepdims=True) * n1
    y /= np.sqrt(np.einsum("bd,bd->b", y, y)[:, None] * n1 + np.float32(1e-5))
    return y * net[n + ".weight"] + net[n + ".bias"]


def _pick(rng, lg, temp, top):
    lg = lg / temp
    lg = lg - lg.max(-1, keepdims=True)
    p = np.exp(lg)
    p /= p.sum(-1, keepdims=True)
    order = np.argsort(-p, -1)
    s = np.take_along_axis(p, order, -1)
    cum = np.cumsum(s, -1)
    s[(cum - s) > top] = 0
    s /= s.sum(-1, keepdims=True)
    k = (np.cumsum(s, -1) < rng.random((len(p), 1))).sum(-1).clip(0, p.shape[-1] - 1)
    return np.take_along_axis(order, k[:, None], -1)[:, 0]


def _logp(lg):
    m = lg.max(-1, keepdims=True)
    return lg - m - np.log(np.exp(lg - m).sum(-1, keepdims=True))


@lru_cache(maxsize=1)
def mark() -> str:
    import hashlib

    try:
        return hashlib.sha256((DATA / "tune_model.npz").read_bytes()).hexdigest()[:10]
    except OSError:
        return ""


def sample(chords: list, ctrl: np.ndarray, rng, lo: int, hi: int, scale: set, prefix: list | None = None, temp=(1.0, 0.95, 0.92), top: float = 0.98, rhythm: list | None = None, stop: int = TOP, guide: dict | None = None) -> list:
    lean_gap = np.array(guide["gap"], np.float32) if guide else None
    lean_iv = np.array(guide["iv"], np.float32) if guide else None
    net = _load()
    d, layers, heads = net["cfg"]
    B = len(ctrl)
    ch = np.array(chords, np.int64)
    root = np.eye(12, dtype=np.float32)[ch[:, 0]]
    chroma = np.stack([np.roll(CHROMA[q], r) for r, q in ch])
    cvec = _lin(net, "chord", np.concatenate([root, chroma], -1))
    style = sum(net[f"ctrl.{i}.weight"][ctrl[:, i]] for i in range(ctrl.shape[1]))
    allow = np.full((BARS * 2, PITCH), -1e9, np.float32)
    for k in range(BARS * 2):
        for p in range(max(0, lo), min(PITCH, hi + 1)):
            if p % 12 in scale:
                allow[k, p] = 0.0
            elif chroma[k][p % 12]:
                allow[k, p] = -0.5
        if len(scale) == 7:
            for p in range(max(0, lo), min(PITCH, hi + 1)):
                if allow[k, p] == 0 and not chroma[k][p % 12] and any(chroma[k][(p + x) % 12] and (p + x) % 12 not in scale for x in (1, -1)):
                    allow[k, p] = -3.0
    keys = [np.zeros((B, heads, 100, d // heads), np.float32) for _ in range(layers)]
    vals = [np.zeros_like(k) for k in keys]
    times = np.zeros((B, 100), np.int64)
    grid = np.full((B, TOP + 128), PITCH, np.int64)
    t = np.zeros(B, np.int64)
    gap = np.zeros(B, np.int64)
    pit = np.full(B, 24)
    dur = np.zeros(B, np.int64)
    alive = np.ones(B, bool)
    out: list = [[] for _ in range(B)]
    lp = np.zeros(B)
    free = np.zeros(B)
    prefix = prefix or []
    for i in range(98):
        k0 = np.clip(t // 8, 0, BARS * 2 - 1)
        k1 = np.clip(t // 8 + 1, 0, BARS * 2 - 1)
        x = net["gap.weight"][gap] + net["pos.weight"][t % 16] + net["bar.weight"][np.minimum(t // 16, BARS)] + cvec[k0] + cvec[k1] + style
        if i:
            x = x + net["pit.weight"][pit] + net["dur.weight"][dur]
        times[:, i] = t
        for l in range(layers):
            y = _norm(net, f"ln1.{l}", x)
            q, k, v = np.split(_lin(net, f"qkv.{l}", y).reshape(B, 3, heads, -1), 3, 1)
            keys[l][:, :, i], vals[l][:, :, i] = k[:, 0], v[:, 0]
            a = np.einsum("bhd,bhnd->bhn", q[:, 0], keys[l][:, :, :i + 1]) / np.sqrt(np.float32(d // heads))
            a = a + net["bias"][l][:, np.clip(t[:, None] - times[:, :i + 1], 0, TOP)].transpose(1, 0, 2)
            a = np.exp(a - a.max(-1, keepdims=True))
            a /= a.sum(-1, keepdims=True)
            x = x + _lin(net, f"proj.{l}", np.einsum("bhn,bhnd->bhd", a, vals[l][:, :, :i + 1]).reshape(B, d))
            x = x + _lin(net, f"f2.{l}", _gelu(_lin(net, f"f1.{l}", _norm(net, f"ln2.{l}", x))))
        h = _norm(net, "out", x)
        forced = i < len(prefix)
        fr = rhythm is not None and not forced
        if forced:
            g = np.full(B, prefix[i][0] - (prefix[i - 1][0] if i else 0))
        elif fr:
            if i >= len(rhythm):
                break
            g = np.full(B, rhythm[i][0] - (rhythm[i - 1][0] if i else 0))
        else:
            refs = []
            for j, back in enumerate((16, 32, 64)):
                z = np.full(B, GAPS)
                for step in range(32, 0, -1):
                    hit = grid[np.arange(B), t + 64 - back + step] != PITCH
                    z = np.where(hit, step, z)
                refs.append(net[f"refgap.{j}.weight"][z])
            lg = _lin(net, "g2", _gelu(_lin(net, "g1", np.concatenate([h] + refs, -1))))
            if i:
                lg[:, 0] = -1e9
                if guide:
                    lg[:, :33] += lean_gap[t % 16]
            lg[t + 16 < stop - 32, END] = -1e9
            g = _pick(rng, lg, temp[0], top)
            lp += np.where(alive, _logp(lg)[np.arange(B), g], 0)
            free += alive
        ended = (g == END) | (t + g >= stop)
        alive &= ~ended
        if not alive.any():
            break
        g = np.where(alive, np.minimum(g, 32), 0)
        new = np.minimum(t + g, TOP - 1)
        u = h + net["gap.weight"][g] + net["pos.weight"][new % 16] + net["bar.weight"][new // 16] + cvec[new // 8] + cvec[np.minimum(new // 8 + 1, BARS * 2 - 1)]
        if forced:
            p = np.full(B, prefix[i][2])
            du = np.full(B, prefix[i][1])
        else:
            ref = [net[f"refpit.{j}.weight"][grid[np.arange(B), new + 64 - back]] for j, back in enumerate((16, 32, 64))]
            y = _gelu(_lin(net, "p1", np.concatenate([u] + ref, -1)))
            iv = np.clip(np.arange(PITCH)[None] - pit[:, None], -12, 12) + 12
            lg = _lin(net, "p2", y) + np.take_along_axis(_lin(net, "pi", y), iv, -1) + allow[new // 8]
            if guide and i:
                lg = lg + lean_iv[iv]
            p = _pick(rng, lg, temp[1], top)
            lp += np.where(alive, _logp(lg)[np.arange(B), p], 0)
            if fr:
                du = np.full(B, rhythm[i][1])
            else:
                lg = _lin(net, "d2", _gelu(_lin(net, "d1", u + net["pit.weight"][p])))
                lg[:, 0] = -1e9
                du = _pick(rng, lg, temp[2], top)
        du = np.clip(du, 0, len(net["dur.weight"]) - 1)
        for b in np.flatnonzero(alive):
            if out[b]:
                e = out[b][-1]
                e[1] = min(e[1], int(new[b]) - e[0])
            out[b].append([int(new[b]), int(du[b]), int(p[b])])
            grid[b, new[b] + 64] = p[b]
        gap, pit, dur, t = g, np.where(alive, p, pit), np.where(alive, du, dur), np.where(alive, new, t)
    return [(o, float(lp[b] / max(1.0, free[b] or len(o)))) for b, o in enumerate(out)]
