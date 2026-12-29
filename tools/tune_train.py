import argparse
import json
import math
import pickle
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BARS = 8
T = BARS * 16
GAPS = 34
END = 33
PITCH = 48
DURS = 16
MAXN = 96
CHROMA = np.zeros((7, 12), np.float32)
for _i, _t in enumerate(((0, 4, 7), (0, 3, 7), (0, 4, 7, 10), (0, 4, 7, 11), (0, 3, 7, 10), (0, 5, 7), (0, 3, 6))):
    CHROMA[_i, list(_t)] = 1
BINS = {"dens": [1.5, 2.5, 3.5, 4.5, 6, 8, 10.5], "off": [0.08, 0.25, 0.42, 0.6], "long": [0.1, 0.25, 0.45], "range": [5, 8, 11, 15], "leap": [0.12, 0.25, 0.4], "rep": [0.2, 0.4, 0.6]}
CTRL = {**{k: len(v) + 1 for k, v in BINS.items()}, "mode": 2, "dom": 4}
NAMES = list(CTRL)


def feats(rows):
    ps = [p for _, _, p in rows]
    iv = [abs(a - b) for a, b in zip(ps, ps[1:]) if a != b]
    at = {}
    for a, d, p in rows:
        at.setdefault(a // 16, set()).add((a % 16, p))
    rep = [max(len(v & at.get(b - k, set())) for k in (1, 2, 4)) / len(v) for b, v in at.items() if b >= 2]
    return {"dens": len(rows) / max(1, len(at)), "off": sum(a % 4 != 0 for a, _, _ in rows) / len(rows), "long": sum(d >= 6 for _, d, _ in rows) / len(rows),
            "range": max(ps) - min(ps), "leap": sum(x > 2 for x in iv) / max(1, len(iv)), "rep": sum(rep) / max(1, len(rep))}


def bins(f):
    return [int(np.searchsorted(BINS[k], f[k], side="right")) for k in BINS]


def windows(songs, hop=4):
    out = []
    for s in songs:
        mel, w = s["mel"], {}
        for a, d, p in mel:
            w.setdefault(a // 16, []).append((a, d, p))
        for b0 in range(0, max(1, s["bars"] - BARS + 1), hop):
            r = [n for b in range(b0, b0 + BARS) for n in w.get(b, ())]
            if not 10 <= len(r) < MAXN or len({n[0] // 16 for n in r}) < 6:
                continue
            med = sorted(p for _, _, p in r)[len(r) // 2]
            sh = 12 * round((med - 24) / 12)
            rows = [(a - b0 * 16, min(DURS, d), min(PITCH - 1, max(0, p - sh))) for a, d, p in r]
            ch = (s["chords"][b0 * 2:(b0 + BARS) * 2] + [s["chords"][-1]] * BARS * 2)[:BARS * 2]
            out.append((np.array(rows, np.int16), np.array(ch, np.int8), np.array(bins(feats(rows)) + [s["mode"], s["dom"]], np.int8)))
    return out


def collate(ws, rng=None, drop=0.15):
    n = max(len(w[0]) for w in ws)
    B = len(ws)
    on = np.zeros((B, n), np.int64)
    du = np.zeros((B, n), np.int64)
    pi = np.zeros((B, n), np.int64)
    ln = np.array([len(w[0]) for w in ws])
    ch = np.stack([w[1] for w in ws]).astype(np.int64)
    ct = np.stack([w[2] for w in ws]).astype(np.int64) + 1
    if rng is not None:
        ct[rng.random(ct.shape) < drop] = 0
        ct[rng.random(B) < 0.08] = 0
    grid = np.full((B, T + 64 + 64), PITCH, np.int64)
    nxt = np.full((B, T + 64 + 64), GAPS, np.int64)
    for i, w in enumerate(ws):
        r = w[0]
        on[i, :len(r)], du[i, :len(r)], pi[i, :len(r)] = r[:, 0], r[:, 1], r[:, 2]
        grid[i, r[:, 0] + 64] = r[:, 2]
        last = None
        k = len(r) - 1
        for t in range(T - 1, -1, -1):
            if last is not None and last - t <= 32:
                nxt[i, t + 64] = last - t
            if k >= 0 and r[k, 0] == t:
                last = t
                k -= 1
    return tuple(torch.from_numpy(x) for x in (on, du, pi, ln, ch, ct, grid, nxt))


class Net(nn.Module):
    def __init__(self, d=192, layers=4, heads=4, drop=0.1):
        super().__init__()
        self.cfg = dict(d=d, layers=layers, heads=heads)
        self.gap, self.pit, self.dur = nn.Embedding(GAPS, d), nn.Embedding(PITCH + 1, d), nn.Embedding(DURS + 1, d)
        self.pos, self.bar = nn.Embedding(16, d), nn.Embedding(BARS + 1, d)
        self.chord = nn.Linear(24, d, bias=False)
        self.ctrl = nn.ModuleList([nn.Embedding(CTRL[k] + 1, d) for k in NAMES])
        self.bias = nn.Parameter(torch.zeros(layers, heads, T + 1))
        self.ln1 = nn.ModuleList([nn.LayerNorm(d) for _ in range(layers)])
        self.ln2 = nn.ModuleList([nn.LayerNorm(d) for _ in range(layers)])
        self.qkv = nn.ModuleList([nn.Linear(d, 3 * d, bias=False) for _ in range(layers)])
        self.proj = nn.ModuleList([nn.Linear(d, d, bias=False) for _ in range(layers)])
        self.f1 = nn.ModuleList([nn.Linear(d, 4 * d) for _ in range(layers)])
        self.f2 = nn.ModuleList([nn.Linear(4 * d, d) for _ in range(layers)])
        self.out = nn.LayerNorm(d)
        self.refgap = nn.ModuleList([nn.Embedding(GAPS + 1, 48) for _ in range(3)])
        self.refpit = nn.ModuleList([nn.Embedding(PITCH + 1, 48) for _ in range(3)])
        self.g1, self.g2 = nn.Linear(d + 144, d), nn.Linear(d, GAPS)
        self.p1, self.p2, self.pi = nn.Linear(d + 144, d), nn.Linear(d, PITCH), nn.Linear(d, 25)
        self.d1, self.d2 = nn.Linear(d, d), nn.Linear(d, DURS + 1)
        self.drop = nn.Dropout(drop)
        for m in self.modules():
            if isinstance(m, nn.Embedding):
                nn.init.normal_(m.weight, std=0.02)

    def chords(self, ch, t):
        k = (t // 8).clamp(0, BARS * 2 - 1)
        c = torch.gather(ch, 1, k[..., None].expand(-1, -1, 2))
        root = F.one_hot(c[..., 0], 12).float()
        base = torch.from_numpy(CHROMA)[c[..., 1]]
        idx = (torch.arange(12)[None, None] - c[..., :1]) % 12
        return self.chord(torch.cat([root, torch.gather(base, 2, idx)], -1))

    def body(self, on, du, pi, ch, ct):
        B, n = on.shape
        z = torch.zeros(B, 1, dtype=torch.long)
        t = torch.cat([z, on], 1)
        g = torch.cat([z, torch.diff(on, dim=1, prepend=z)], 1).clamp(0, END)
        x = self.gap(g) + self.pos(t % 16) + self.bar((t // 16).clamp(max=BARS)) + self.chords(ch, t) + self.chords(ch, t + 8)
        x = x + torch.cat([torch.zeros(B, 1, x.shape[-1]), self.pit(pi) + self.dur(du)], 1)
        c = sum(e(ct[:, i]) for i, e in enumerate(self.ctrl))[:, None]
        x = self.drop(x + c)
        diff = (t[:, :, None] - t[:, None, :]).clamp(0, T)
        mask = torch.triu(torch.full((n + 1, n + 1), -1e9), 1)
        H = self.cfg["heads"]
        for l in range(self.cfg["layers"]):
            y = self.ln1[l](x)
            q, k, v = (a.view(B, n + 1, H, -1).transpose(1, 2) for a in self.qkv[l](y).chunk(3, -1))
            y = F.scaled_dot_product_attention(q, k, v, attn_mask=self.bias[l][:, diff].transpose(0, 1) + mask)
            x = x + self.drop(self.proj[l](y.transpose(1, 2).reshape(B, n + 1, -1)))
            x = x + self.drop(self.f2[l](F.gelu(self.f1[l](self.ln2[l](x)))))
        return self.out(x), t

    def forward(self, on, du, pi, ln, ch, ct, grid, nxt):
        h, t = self.body(on, du, pi, ch, ct)
        B, n1, _ = h.shape
        rg = torch.cat([e(torch.gather(nxt, 1, t + 64 - k)) for e, k in zip(self.refgap, (16, 32, 64))], -1)
        lg = self.g2(F.gelu(self.g1(torch.cat([h, rg], -1))))
        idx = torch.arange(n1)[None].expand(B, -1)
        tgt = torch.cat([torch.diff(on, dim=1, prepend=torch.zeros(B, 1, dtype=torch.long)), torch.zeros(B, 1, dtype=torch.long)], 1).clamp(0, 32)
        tgt = torch.where(idx == ln[:, None], torch.full_like(tgt, END), tgt)
        tgt = torch.where(idx > ln[:, None], torch.full_like(tgt, -100), tgt)
        lossg = F.cross_entropy(lg.reshape(-1, GAPS), tgt.reshape(-1))
        h2, new = h[:, :-1], on
        ok = idx[:, :-1] < ln[:, None]
        u = h2 + self.gap(tgt[:, :-1].clamp(0, END)) + self.pos(new % 16) + self.bar(new // 16) + self.chords(ch, new) + self.chords(ch, new + 8)
        rp = torch.cat([e(torch.gather(grid, 1, new + 64 - k)) for e, k in zip(self.refpit, (16, 32, 64))], -1)
        y = F.gelu(self.p1(torch.cat([u, rp], -1)))
        prev = torch.cat([torch.full((B, 1), 24), pi[:, :-1]], 1)
        iv = (torch.arange(PITCH)[None, None] - prev[..., None]).clamp(-12, 12) + 12
        lp = self.p2(y) + torch.gather(self.pi(y), 2, iv)
        lossp = F.cross_entropy(lp[ok], pi[ok])
        ld = self.d2(F.gelu(self.d1(u + self.pit(pi))))
        lossd = F.cross_entropy(ld[ok], du[ok])
        return lossg, lossp, lossd


def held_loss(net, va, size=64):
    net.eval()
    out = {}
    with torch.no_grad():
        for dom in range(4):
            x = [z for z in va if z[2][-1] == dom][:384]
            if x:
                r = [[float(q) for q in net(*collate(x[i:i + size]))] for i in range(0, len(x), size)]
                out[dom] = np.mean(r, 0)
    return out


def digest(songs):
    import hashlib

    h = hashlib.sha256()
    for s in songs:
        h.update(repr((s["dom"], s["bars"], s["tonic"], [tuple(map(int, n)) for n in s["mel"][:40]])).encode())
    return h.hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("songs")
    ap.add_argument("--out", required=True)
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--minutes", type=float, default=9)
    ap.add_argument("--total", type=int, default=14000)
    ap.add_argument("--d", type=int, default=192)
    ap.add_argument("--layers", type=int, default=4)
    ap.add_argument("--heads", type=int, default=4)
    ap.add_argument("--drop", type=float, default=0.1)
    ap.add_argument("--hours", type=float, default=0)
    A = ap.parse_args()
    songs = pickle.load(open(A.songs, "rb"))
    print("набір", len(songs), digest(songs), flush=True)
    random.Random(1).shuffle(songs)
    held, train = songs[::25], [s for i, s in enumerate(songs) if i % 25]
    tr, va = windows(train), windows(held, 8)
    del songs, held, train
    w = np.array([{0: 4.0, 1: 2.5, 2: 1.5, 3: 0.6}[int(x[2][-1])] for x in tr])
    w /= w.sum()
    net = Net(A.d, A.layers, A.heads, A.drop)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, betas=(0.9, 0.95), weight_decay=0.05)
    step, ema, spent, best = 0, None, 0.0, None
    f = Path(A.out)
    if f.exists():
        s = torch.load(f, weights_only=True)
        net.load_state_dict(s["net"])
        opt.load_state_dict(s["opt"])
        step, ema, spent, best = s["step"], s["ema"], s.get("spent", 0.0), s.get("best")
    if ema is None:
        ema = {k: v.clone() for k, v in net.state_dict().items()}
    print("вікон", len(tr), len(va), "параметрів", sum(p.numel() for p in net.parameters()), "крок", step, flush=True)
    rng, t0, acc = np.random.default_rng(step + 5), time.time(), []
    shadow = Net(A.d, A.layers, A.heads, 0.0)
    pack = lambda: {"net": net.state_dict(), "opt": opt.state_dict(), "step": step, "ema": ema, "cfg": net.cfg, "spent": spent + time.time() - t0, "best": best}
    part = lambda: (spent + time.time() - t0) / (A.hours * 3600) if A.hours else step / A.total
    while time.time() - t0 < A.minutes * 60 and part() < 1:
        lr = 1e-3 * min(1, (step + 1) / 400) * (0.04 + 0.96 * 0.5 * (1 + math.cos(math.pi * part())))
        for g in opt.param_groups:
            g["lr"] = lr
        pick = rng.choice(len(tr), 192, p=w)
        pick = pick[np.argsort([len(tr[i][0]) for i in pick])]
        c = int(rng.integers(0, 3)) * 64
        b = collate([tr[i] for i in pick[c:c + 64]], rng)
        net.train()
        ls = net(*b)
        opt.zero_grad(set_to_none=True)
        sum(ls).backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        step += 1
        d = min(0.999, step / (step + 200))
        with torch.no_grad():
            for k, v in net.state_dict().items():
                ema[k].lerp_(v, 1 - d)
        acc.append([float(x.detach()) for x in ls])
        if step % 1000 == 0:
            if A.hours:
                shadow.load_state_dict(ema)
                r = held_loss(shadow, va)
                v = float(np.mean([x.sum() for x in r.values()]) + r[0].sum()) / 2
                print("відкладені", step, {k: np.round(x, 3).tolist() for k, x in r.items()}, round(v, 4), f"{part():.2f}", flush=True)
                if best is None or v < best["v"]:
                    best = {"v": v, "step": step, "ema": {k: x.clone() for k, x in ema.items()}}
            torch.save(pack(), f)
        if step % 250 == 0:
            print(step, np.round(np.mean(acc[-250:], 0), 3), f"{(time.time() - t0) / 60:.1f} хв", flush=True)
    torch.save(pack(), f)
    if best:
        ema = best["ema"]
        print("найкращий крок", best["step"], round(best["v"], 4), flush=True)
    if A.export:
        dest = Path(__file__).resolve().parents[1] / "app" / "engine" / "data" / "tune_model.npz"
        np.savez_compressed(dest, cfg=np.array([net.cfg["d"], net.cfg["layers"], net.cfg["heads"]]), **{k: v.numpy().astype(np.float16) for k, v in ema.items()})
    test = Net(A.d, A.layers, A.heads)
    test.load_state_dict(ema)
    test.eval()
    with torch.no_grad():
        for dom in (0, 1, 2, 3):
            x = [z for z in va if z[2][-1] == dom][:384]
            r = [[float(q) for q in test(*collate(x[i:i + 64]))] for i in range(0, len(x), 64)]
            print("відкладені", dom, len(x), np.round(np.mean(r, 0), 3), flush=True)


if __name__ == "__main__":
    main()
