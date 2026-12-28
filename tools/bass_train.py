import argparse
import pickle
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.engine.arranger import bassmodel as BM

torch.set_num_threads(1)
T = 128


def tokens(s: dict) -> np.ndarray | None:
    n = s["bars"] * 16
    out = np.zeros(n, np.int64) + BM.REST
    for a, d, p in s["bass"]:
        if a >= n:
            continue
        r, _ = s["chords"][min(len(s["chords"]) - 1, a // 8)]
        root = 28 + (r + s["tonic"] - 28) % 12
        iv = p - root
        while iv < 0:
            iv += 12
        while iv > 23:
            iv -= 12
        out[a] = BM.ON + iv
        for k in range(a + 1, min(n, a + d)):
            out[k] = BM.HOLD
    ons = set(a for a, _, _ in s["bass"])
    for k in range(1, n):
        if out[k] == BM.HOLD and k in ons:
            return None
    return out


def windows(songs: list, hop: int) -> list:
    out = []
    for s in songs:
        tk = tokens(s)
        if tk is None:
            continue
        mel = [(a, d, p + 0) for a, d, p in s["mel"]]
        for b in range(0, s["bars"] - 7, hop):
            y = tk[b * 16:b * 16 + T]
            on = (y >= BM.ON).sum()
            if not 6 <= on <= 110 or (y == BM.REST).mean() > 0.6:
                continue
            a0 = b * 16
            m = [(a - a0, d, p) for a, d, p in mel if a0 <= a < a0 + T]
            ch = (s["chords"][b * 2:b * 2 + 17] + [s["chords"][-1]] * 17)[:17]
            k, sn = [x - a0 for x in s["kick"] if a0 <= x < a0 + T], [x - a0 for x in s["snare"] if a0 <= x < a0 + T]
            out.append((BM.features(ch, m, k, sn, BM.dense(on), s["mode"]).astype(np.float16), y.astype(np.int8)))
    return out


class Net(nn.Module):
    def __init__(self, n, d=160):
        super().__init__()
        self.emb, self.ref = nn.Embedding(BM.SIZE + 1, 32), nn.Embedding(BM.SIZE + 1, 24)
        self.a = nn.Linear(n + 32 + 72, d)
        self.g = nn.GRU(d, d, batch_first=True)
        self.b, self.c = nn.Linear(d + n + 72, d), nn.Linear(d, BM.SIZE)
        self.d = nn.Dropout(0.25)

    def forward(self, x, y):
        pad = torch.full((len(y), 64), BM.SIZE, dtype=torch.long)
        z = torch.cat([pad, y], 1)
        ref = torch.cat([self.ref(z[:, 64 - k:64 - k + y.shape[1]]) for k in (16, 32, 64)], -1)
        u = torch.relu(self.a(self.d(torch.cat([x, self.emb(z[:, 63:63 + y.shape[1]]), ref], -1))))
        h, _ = self.g(u)
        return self.c(self.d(torch.relu(self.b(torch.cat([self.d(h), x, ref], -1)))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("songs", type=Path)
    ap.add_argument("--minutes", type=float, default=8)
    A = ap.parse_args()
    cache = A.songs.with_suffix(".win.npz")
    if not cache.exists():
        songs = pickle.load(open(A.songs, "rb"))
        random.Random(1).shuffle(songs)
        held, train = songs[::12], [s for i, s in enumerate(songs) if i % 12]
        tr, va = windows(train, 4), windows(held, 8)
        np.savez(cache, X=np.stack([w[0] for w in tr]), Y=np.stack([w[1] for w in tr]), vx=np.stack([w[0] for w in va]), vy=np.stack([w[1] for w in va]))
    z = np.load(cache)
    X, Y = z["X"], z["Y"].astype(np.int64)
    vx, vy = torch.from_numpy(z["vx"].astype(np.float32)), torch.from_numpy(z["vy"].astype(np.int64))
    print(len(X), len(vx), flush=True)
    torch.manual_seed(2)
    net = Net(X.shape[2])
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=0.03)
    t0, best, step, rng = time.time(), 9.0, 0, np.random.default_rng(3)
    wt = torch.ones(BM.SIZE)
    while time.time() - t0 < A.minutes * 60:
        i = rng.integers(0, len(X), 48)
        x = torch.from_numpy(X[i].astype(np.float32))
        gone = torch.rand(len(i), 1, 1) < 0.15
        x[:, :, BM.DRUM] = torch.where(gone, torch.zeros(()), x[:, :, BM.DRUM])
        y = torch.from_numpy(Y[i])
        net.train()
        loss = F.cross_entropy(net(x, y).reshape(-1, BM.SIZE), y.reshape(-1), weight=wt, label_smoothing=0.02)
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        for g in opt.param_groups:
            g["lr"] = 2e-3 * max(0.05, 1 - (time.time() - t0) / (A.minutes * 60))
        opt.step()
        step += 1
        if step % 250 == 0:
            net.eval()
            with torch.no_grad():
                lg = net(vx, vy)
                v = float(F.cross_entropy(lg.reshape(-1, BM.SIZE), vy.reshape(-1)))
                on = vy >= BM.ON
                acc = float((lg.argmax(-1) == vy)[on].float().mean())
                nokick = vx.clone()
                nokick[:, :, BM.DRUM] = 0
                nomel = vx.clone()
                nomel[:, :, BM.MEL] = 0
                a, b = (float(F.cross_entropy(net(q, vy).reshape(-1, BM.SIZE), vy.reshape(-1))) for q in (nokick, nomel))
            print(step, round(float(loss.detach()), 3), "відкладені", round(v, 4), "точність нот", round(acc, 3), "без барабанів", round(a, 4), "без мелодії", round(b, 4), f"{(time.time() - t0) / 60:.1f}", flush=True)
            if v < best:
                best = v
                s = {k: t.detach().numpy().astype(np.float16) for k, t in net.state_dict().items()}
                np.savez_compressed(BM.FILE, **s)
    print("найкраще", best, BM.FILE.stat().st_size)


if __name__ == "__main__":
    main()
