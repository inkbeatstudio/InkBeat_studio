import argparse
import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app" / "engine" / "data" / "genre_ear.npz"
KINDS = ["mfcc", "spectral_contrast", "chroma_stft", "spectral_centroid", "spectral_bandwidth", "spectral_rolloff", "zcr"]
STATS = ["mean", "std", "skew", "kurtosis", "median"]
FAMILY = {"rap": ["Hip-Hop", "Rap", "Hip-Hop Beats", "Alternative Hip-Hop", "Abstract Hip-Hop", "Nerdcore"], "house": ["House", "Dance"], "techno": ["Techno", "Minimal Electronic"], "dnb": ["Drum & Bass", "Jungle", "Breakcore - Hard"], "dubstep": ["Dubstep", "Wonky", "Skweee"],
          "breaks": ["Breakbeat", "Bigbeat"], "synth": ["Synth Pop", "New Wave"], "chill": ["Downtempo", "Trip-Hop", "Chill-out", "Lounge"], "ambient": ["Ambient", "Ambient Electronic", "Drone", "New Age"], "chip": ["Chip Music", "Chiptune"],
          "rock": ["Rock", "Garage", "Psych-Rock", "Power-Pop", "Rockabilly", "Progressive", "Rock Opera"], "indie": ["Indie-Rock", "Post-Punk", "Shoegaze", "Post-Rock"], "punk": ["Punk", "Hardcore", "Electro-Punk"], "metal": ["Metal", "Death-Metal", "Black-Metal", "Thrash", "Sludge", "Grindcore"],
          "folk": ["Folk", "Singer-Songwriter", "Americana", "Country", "Bluegrass", "British Folk", "Celtic"], "pop": ["Pop"], "soul": ["Soul-RnB", "Funk", "Disco", "Gospel"], "reggae": ["Reggae - Dub", "Reggae - Dancehall"], "latin": ["Latin America", "Latin", "Cumbia", "Brazilian", "Salsa"],
          "jazz": ["Jazz", "Modern Jazz", "Nu-Jazz", "Big Band/Swing"], "classical": ["Classical", "Chamber Music", "Symphony", "Contemporary Classical", "Choral Music"], "score": ["Soundtrack", "Composed Music"], "world": ["Balkan", "Romany (Gypsy)", "Klezmer", "Turkish", "Middle East", "Afrobeat", "African"], "blues": ["Blues"]}


class Ear(nn.Module):
    def __init__(self, n, k):
        super().__init__()
        self.a, self.b, self.c = nn.Linear(n, 256), nn.Linear(256, 24), nn.Linear(24, k)
        self.d = nn.Dropout(0.35)

    def forward(self, x):
        h = torch.tanh(self.b(self.d(torch.relu(self.a(self.d(x))))))
        return self.c(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    A = ap.parse_args()
    d = Path(A.folder)
    g = pd.read_csv(d / "genres.csv", index_col=0)
    t = pd.read_csv(d / "tracks.csv", index_col=0, header=[0, 1], low_memory=False)
    f = pd.read_csv(d / "features.csv", index_col=0, header=[0, 1, 2])
    where = {n: k for k, v in FAMILY.items() for n in v}
    names = list(FAMILY)
    lab = {}
    for i, x in t[("track", "genres")].items():
        s = {where[g.title[k]] for k in ast.literal_eval(x) if g.title[k] in where}
        if len(s) > 1:
            s -= {"rock", "pop", "score"} if len(s - {"rock", "pop", "score"}) else set()
        if 1 <= len(s) <= 2:
            lab[i] = s
    f = f.loc[[i for i in f.index if i in lab]]
    cols = [(k, s) for k in KINDS for s in STATS]
    X = np.concatenate([f[k][s].to_numpy(np.float32) for k, s in cols], 1)
    Y = np.zeros((len(f), len(names)), np.float32)
    for r, i in enumerate(f.index):
        for n in lab[i]:
            Y[r, names.index(n)] = 1 / len(lab[i])
    art = t[("artist", "id")].loc[f.index].to_numpy()
    held = np.array([int(a) % 10 == 0 for a in art])
    lo, hi = np.percentile(X[~held], 0.5, 0), np.percentile(X[~held], 99.5, 0)
    X = np.clip(X, lo, hi)
    m, s = X[~held].mean(0), X[~held].std(0) + 1e-6
    X = torch.from_numpy((X - m) / s)
    Yt = torch.from_numpy(Y)
    w = torch.from_numpy((Y[~held].sum(0) + 50) ** -0.5)
    w = w / w.mean()
    net = Ear(X.shape[1], len(names))
    opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=0.02)
    tr = torch.from_numpy(np.flatnonzero(~held))
    va = torch.from_numpy(np.flatnonzero(held))
    best = None
    for ep in range(24):
        for gp in opt.param_groups:
            gp["lr"] = 2e-3 * (0.05 + 0.95 * (1 - ep / 24))
        net.train()
        for b in tr[torch.randperm(len(tr))].split(512):
            lg = torch.log_softmax(net(X[b] + 0.05 * torch.randn(len(b), X.shape[1])), -1)
            loss = -(Yt[b] * w * lg).sum(-1).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            p = torch.softmax(net(X[va]), -1)
            o = p.argsort(-1, descending=True)
            hit = [(Yt[va].gather(1, o[:, :k]).sum(-1) > 0).float().mean().item() for k in (1, 3)]
            per = [(Yt[va][:, j] > 0) for j in range(len(names))]
            bal = np.mean([(Yt[va][q].gather(1, o[q][:, :3]).sum(-1) > 0).float().mean().item() for q in per if q.sum() > 10])
        if best is None or hit[0] + bal > best[0]:
            best = (hit[0] + bal, {k: v.clone() for k, v in net.state_dict().items()}, hit, bal, ep)
    print("треків", len(tr), len(va), "перше", round(best[2][0], 3), "у трійці", round(best[2][1], 3), "у трійці по родинах", round(best[3], 3), "епоха", best[4])
    np.savez_compressed(OUT, names=np.array(names), lo=lo.astype(np.float32), hi=hi.astype(np.float32), mean=m.astype(np.float32), std=s.astype(np.float32), **{k.replace(".", "_"): v.numpy().astype(np.float32) for k, v in best[1].items()})
    print(OUT.stat().st_size)


if __name__ == "__main__":
    main()
