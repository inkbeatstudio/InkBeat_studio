import argparse
import csv
import pickle
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_genre_ear import FAMILY

TAGS = {"rap": ["Hip hop music"], "house": ["House music", "Electronic dance music", "Dance music"], "techno": ["Techno", "Trance music"], "dnb": ["Drum and bass"], "dubstep": ["Dubstep"], "breaks": ["Electronica"], "ambient": ["Ambient music", "New-age music"],
        "chill": ["Electronica"], "rock": ["Rock music", "Rock and roll", "Psychedelic rock", "Progressive rock"], "indie": ["Independent music", "Grunge"], "punk": ["Punk rock"], "metal": ["Heavy metal"], "folk": ["Folk music", "Country", "Bluegrass"], "pop": ["Pop music"],
        "soul": ["Soul music", "Rhythm and blues", "Funk", "Disco"], "reggae": ["Reggae"], "latin": ["Music of Latin America", "Salsa music", "Flamenco"], "jazz": ["Jazz", "Swing music"], "classical": ["Classical music", "Opera"], "score": ["Soundtrack music", "Theme music"],
        "world": ["Middle Eastern music", "Music of Africa", "Afrobeat", "Traditional music"], "blues": ["Blues"], "chip": ["Video game music"], "synth": ["Electronic music"]}
DATA = ROOT / "app" / "engine" / "data"


class Block(nn.Module):
    def __init__(self, a, b):
        super().__init__()
        self.conv1, self.conv2 = nn.Conv2d(a, b, 3, padding=1, bias=False), nn.Conv2d(b, b, 3, padding=1, bias=False)
        self.bn1, self.bn2 = nn.BatchNorm2d(b), nn.BatchNorm2d(b)

    def forward(self, x):
        return F.avg_pool2d(F.relu(self.bn2(self.conv2(F.relu(self.bn1(self.conv1(x)))))), 2)


class Body(nn.Module):
    def __init__(self):
        super().__init__()
        self.bn0 = nn.BatchNorm2d(64)
        for i, (a, b) in enumerate(((1, 64), (64, 128), (128, 256), (256, 512))):
            setattr(self, f"conv_block{i + 1}", Block(a, b))
        self.fc1 = nn.Linear(512, 512)

    def forward(self, x):
        x = self.bn0(x.transpose(1, 3)).transpose(1, 3)
        for i in range(4):
            x = getattr(self, f"conv_block{i + 1}")(x)
        x = x.mean(3)
        return F.relu(self.fc1(x.amax(2) + x.mean(2)))


def small(path: Path):
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    m = onnx.load(str(path))
    casts = []
    for t in list(m.graph.initializer):
        a = numpy_helper.to_array(t)
        if a.dtype != np.float32 or a.size < 1000:
            continue
        m.graph.initializer.remove(t)
        m.graph.initializer.append(numpy_helper.from_array(a.astype(np.float16), t.name + "_h"))
        casts.append(helper.make_node("Cast", [t.name + "_h"], [t.name], to=TensorProto.FLOAT))
    nodes = list(m.graph.node)
    del m.graph.node[:]
    m.graph.node.extend(casts + nodes)
    m.doc_string = ""
    m.producer_name = "inkbeat"
    onnx.checker.check_model(m)
    onnx.save(m, str(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("weights")
    ap.add_argument("clips")
    ap.add_argument("test")
    ap.add_argument("labels")
    A = ap.parse_args()
    w = torch.load(A.weights, weights_only=True)
    body = Body()
    left = body.load_state_dict({k: v for k, v in w.items() if not k.startswith(("spectrogram", "logmel", "fc_audioset"))}, strict=True)
    print(left)
    body.eval()
    out = DATA / "song_ear.onnx"
    torch.onnx.export(body, torch.zeros(1, 1, 1001, 64), str(out), input_names=["mel"], output_names=["e"], dynamic_axes={"mel": {0: "n", 2: "t"}, "e": {0: "n"}}, opset_version=13, dynamo=False)
    small(out)
    d = pickle.load(open(A.clips, "rb"))
    names = list(FAMILY)
    lab = [r[2] for r in list(csv.reader(open(A.labels)))[1:]]
    idx = sorted({lab.index(k) for v in TAGS.values() for k in v})
    tags = lambda v: np.log(v["p"].astype(np.float32)[idx] + 1e-4)
    rows = [v for v in d.values() if not v["held"]]
    X, G = np.array([v["e"].astype(np.float32).mean(0) for v in rows]), np.array([tags(v) for v in rows])
    y = np.array([names.index(v["f"]) for v in rows])
    mean, std, gm, gs = X.mean(0), X.std(0) + 1e-3, G.mean(0), G.std(0) + 0.05
    whole = lambda x, g: np.concatenate([(x - mean) / std * 0.6, (g - gm) / gs], -1).astype(np.float32)
    held = [v for v in pickle.load(open(A.test, "rb")).values() if v["held"]]
    xt, yt = whole(np.array([v["e"].astype(np.float32).mean(0) for v in held]), np.array([tags(v) for v in held])), np.array([names.index(v["f"]) for v in held])
    w0 = 1 / np.bincount(y, minlength=len(names)).clip(1) ** 0.7
    wt = torch.tensor(w0 / w0[y].mean(), dtype=torch.float32)
    torch.manual_seed(3)
    net = nn.Sequential(nn.Dropout(0.5), nn.Linear(xt.shape[1], 24), nn.Tanh(), nn.Linear(24, len(names)))
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=0.3)
    ema = {k: v.clone() for k, v in net.state_dict().items()}
    T, t = torch.from_numpy(whole(X, G)), torch.from_numpy(y)
    for _ in range(40):
        for i in torch.randperm(len(t)).split(64):
            loss = F.cross_entropy(net(T[i]), t[i], weight=wt, label_smoothing=0.1)
            opt.zero_grad()
            loss.backward()
            opt.step()
            for k, v in net.state_dict().items():
                ema[k].lerp_(v, 0.01)
    net.load_state_dict(ema)
    net.eval()
    r = (-net(torch.from_numpy(xt)).detach().numpy()).argsort(1)
    print("відкладених", len(yt), "перше", round(float((r[:, 0] == yt).mean()), 3), "у трійці", round(float((r[:, :3] == yt[:, None]).any(1).mean()), 3))
    group = np.array([[lab[k] in TAGS[n] for k in idx] for n in names])
    np.savez_compressed(DATA / "song_ear.npz", mel=w["logmel_extractor.melW"].numpy().astype(np.float32), mean=mean, std=std, gm=gm, gs=gs, group=group, names=np.array(names), t=w["fc_audioset.weight"].numpy()[idx].astype(np.float16), t0=w["fc_audioset.bias"].numpy()[idx],
                        a=ema["1.weight"].numpy(), a0=ema["1.bias"].numpy(), c=ema["3.weight"].numpy(), c0=ema["3.bias"].numpy())
    print(out.stat().st_size, (DATA / "song_ear.npz").stat().st_size)


if __name__ == "__main__":
    main()
