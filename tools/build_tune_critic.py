import argparse
import pickle
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def real(path: Path, held: bool) -> list:
    out = []
    for i, s in enumerate(pickle.load(open(path, "rb"))):
        if (i % 25 == 0) != held:
            continue
        w: dict = {}
        for a, d, p in s["mel"]:
            w.setdefault(a // 16, []).append((a, d, p))
        for b0 in list(range(0, max(1, s["bars"] - 7), 8))[: 6 if held else 3]:
            r = [n for b in range(b0, b0 + 8) for n in w.get(b, ())]
            if not 10 <= len(r) < 96 or len({n[0] // 16 for n in r}) < 6:
                continue
            sh = 12 * round((sorted(p for _, _, p in r)[len(r) // 2] - 24) / 12)
            ch = (s["chords"][b0 * 2:b0 * 2 + 16] + [s["chords"][-1]] * 16)[:16]
            out.append(([[a - b0 * 16, min(16, d), p - sh] for a, d, p in r], ch, not s["mode"], s["dom"]))
    return out


def raw(seeds: range) -> list:
    from app.engine import arranger as AR
    from app.engine.arranger import tunemodel as TM
    from app.engine.arranger import tunes as TU

    got = []
    keep = TU.judge

    def spy(o, chords, kind, bars, lp, major):
        if bars == 8 and kind != "riff":
            got.append((o, chords, major, kind))
        return keep(o, chords, kind, bars, lp, major)

    TU.judge = spy
    for g in TM.GROUPS:
        for s in seeds:
            AR.generate({"preset": g, "seconds": 120, "seed": 7000 + s})
    TU.judge = keep
    return got


def broken(pos: list, n: int) -> list:
    rng = np.random.default_rng(5)
    out = []
    for i in rng.integers(0, len(pos), n):
        o, c, m, _ = pos[i]
        way = rng.integers(0, 6)
        ps = np.array([p for *_, p in o])
        if way == 0:
            ps = rng.integers(8, 42, len(o))
        elif way == 1:
            ps = rng.permutation(ps)
        elif way == 2:
            ps = np.full(len(o), ps[0]) + rng.integers(0, 2, len(o)) * int(rng.integers(0, 4))
        elif way == 3:
            at = np.sort(rng.choice(128, min(90, len(o)), replace=False))
            out.append(([[int(a), 1, int(p)] for a, p in zip(at, ps)], c, m))
            continue
        elif way == 4:
            ps = ps + rng.integers(-2, 3, len(o))
        else:
            k = int(rng.integers(1, 5))
            out.append(([[a, k, int(p)] for a, p in zip(range(0, 128, k * 2), rng.integers(8, 42, 96))], c, m))
            continue
        out.append(([[a, d, int(p)] for (a, d, _), p in zip(o, ps)], c, m))
    return out


def main():
    import torch

    from app.engine.arranger import tunecritic as K

    ap = argparse.ArgumentParser()
    ap.add_argument("songs", type=Path)
    ap.add_argument("--cache", type=Path, default=Path("/tmp/critic_raw.pkl"))
    A = ap.parse_args()
    if not A.cache.exists():
        pickle.dump(raw(range(8)), open(A.cache, "wb"))
    neg = [x for x in pickle.load(open(A.cache, "rb")) if len(x[0]) >= 10 and len({n[0] // 16 for n in x[0]}) >= 6]
    pos, test = real(A.songs, False), real(A.songs, True)
    cut = int(len(neg) * 0.85)
    bad = broken(pos, 5000)
    X = np.array([K.feats(x[0], x[1], x[2]) for x in pos + neg[:cut] + bad], np.float32)
    y = np.r_[np.ones(len(pos)), np.zeros(cut + len(bad))].astype(np.float32)
    dom = np.array([d for *_, d in pos])
    w = np.concatenate([np.where(dom == 0, 0.4 / (dom == 0).sum(), 0.6 / (dom != 0).sum()), np.full(cut, 0.75 / cut), np.full(len(bad), 0.35 / len(bad))])
    w = (w / w.mean()).astype(np.float32)
    mean, std = X.mean(0), X.std(0) + 1e-3
    T = [torch.from_numpy(v) for v in (np.clip((X - mean) / std, -4, 4), y, w)]
    torch.manual_seed(1)
    net = torch.nn.Sequential(torch.nn.Linear(X.shape[1], 48), torch.nn.GELU(), torch.nn.Dropout(0.3), torch.nn.Linear(48, 1))
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=0.05)
    for step in range(4000):
        i = torch.randint(len(y), (512,))
        loss = (torch.nn.functional.binary_cross_entropy_with_logits(net(T[0][i])[:, 0], T[1][i] * 0.9 + 0.05, reduction="none") * T[2][i]).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
    p = [v.detach().numpy() for v in net.parameters()]
    np.savez_compressed(K.DATA, mean=mean, std=std, w1=p[0].astype(np.float16), b1=p[1], w2=p[2].astype(np.float16), b2=p[3])
    K.load.cache_clear()
    a = np.array([K.score(o, c, m) for o, c, m, _ in test])
    b = np.array([K.score(o, c, m) for o, c, m, _ in neg[cut:]])
    z = np.array([K.score(*x) for x in broken(test, 500)])
    print("AUC проти зіпсованих", round(float((a[:, None] > z[None]).mean()), 3))
    print(len(pos), len(neg), X.shape, "AUC", round(float((a[:, None] > b[None]).mean()), 3), K.DATA.stat().st_size)


if __name__ == "__main__":
    main()
