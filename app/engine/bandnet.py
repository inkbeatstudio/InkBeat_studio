from __future__ import annotations

import re
from pathlib import Path

import numpy as np

SR = 44100
N_FFT = 2048
HOP = 441


def _torch():
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    return torch, nn, F


def _build_classes():
    torch, nn, F = _torch()

    class Norm(nn.Module):
        def __init__(self, dim):
            super().__init__()
            self.scale = dim ** 0.5
            self.gamma = nn.Parameter(torch.ones(dim))

        def forward(self, x):
            return F.normalize(x, dim=-1) * self.scale * self.gamma

    class Rotary(nn.Module):
        def __init__(self, dim):
            super().__init__()
            self.freqs = nn.Parameter(1.0 / (10000 ** (torch.arange(0, dim, 2).float() / dim)), requires_grad=False)

        def forward(self, x):
            n = x.shape[-2]
            f = torch.outer(torch.arange(n, device=x.device, dtype=self.freqs.dtype), self.freqs).repeat_interleave(2, dim=-1)
            x1, x2 = x[..., 0::2], x[..., 1::2]
            rot = torch.stack((-x2, x1), dim=-1).flatten(-2)
            return x * f.cos().to(x.dtype) + rot * f.sin().to(x.dtype)

    class Attention(nn.Module):
        def __init__(self, dim, heads, dim_head):
            super().__init__()
            self.heads = heads
            inner = heads * dim_head
            self.norm = Norm(dim)
            self.rotary_embed = Rotary(dim_head)
            self.to_qkv = nn.Linear(dim, inner * 3, bias=False)
            self.to_gates = nn.Linear(dim, heads)
            self.to_out = nn.Sequential(nn.Linear(inner, dim, bias=False))

        def forward(self, x):
            x = self.norm(x)
            b, n, _ = x.shape
            q, k, v = self.to_qkv(x).view(b, n, 3, self.heads, -1).permute(2, 0, 3, 1, 4)
            q, k = self.rotary_embed(q), self.rotary_embed(k)
            out = F.scaled_dot_product_attention(q, k, v)
            out = out * self.to_gates(x).transpose(1, 2).unsqueeze(-1).sigmoid()
            return self.to_out(out.transpose(1, 2).reshape(b, n, -1))

    class FeedForward(nn.Module):
        def __init__(self, dim, inner):
            super().__init__()
            self.net = nn.Sequential(Norm(dim), nn.Linear(dim, inner), nn.GELU(), nn.Identity(), nn.Linear(inner, dim), nn.Identity())

        def forward(self, x):
            return self.net(x)

    class Stack(nn.Module):
        def __init__(self, dim, depth, heads, dim_head, ff_inner, out_norm):
            super().__init__()
            self.layers = nn.ModuleList([nn.ModuleList([Attention(dim, heads, dim_head), FeedForward(dim, ff_inner)]) for _ in range(depth)])
            self.norm = Norm(dim) if out_norm else nn.Identity()

        def forward(self, x):
            for attn, ff in self.layers:
                x = attn(x) + x
                x = ff(x) + x
            return self.norm(x)

    class Split(nn.Module):
        def __init__(self, dim, sizes):
            super().__init__()
            self.sizes = list(sizes)
            self.to_features = nn.ModuleList([nn.Sequential(Norm(s), nn.Linear(s, dim)) for s in sizes])

        def forward(self, x):
            return torch.stack([f(p) for p, f in zip(x.split(self.sizes, dim=-1), self.to_features)], dim=-2)

    class Masks(nn.Module):
        def __init__(self, dim, sizes, hidden, depth):
            super().__init__()
            nets = []
            for s in sizes:
                dims = [dim] + [hidden] * (depth - 1) + [s * 2]
                mods = []
                for i in range(len(dims) - 1):
                    mods.append(nn.Linear(dims[i], dims[i + 1]))
                    if i < len(dims) - 2:
                        mods.append(nn.Tanh())
                nets.append(nn.Sequential(nn.Sequential(*mods), nn.GLU(dim=-1)))
            self.to_freqs = nn.ModuleList(nets)

        def forward(self, x):
            return torch.cat([m(b) for b, m in zip(x.unbind(dim=-2), self.to_freqs)], dim=-1)

    class Net(nn.Module):
        def __init__(self, spec):
            super().__init__()
            d = spec["dim"]
            self.channels = spec["channels"]
            self.mel = spec["mel"]
            self.layers = nn.ModuleList()
            for _ in range(spec["depth"]):
                blocks = []
                if spec["linear"]:
                    raise ValueError("unsupported")
                blocks.append(Stack(d, spec["t_depth"], spec["heads"], spec["dim_head"], spec["ff"], spec["out_norm"]))
                blocks.append(Stack(d, spec["f_depth"], spec["heads"], spec["dim_head"], spec["ff"], spec["out_norm"]))
                self.layers.append(nn.ModuleList(blocks))
            self.final_norm = Norm(d) if spec["final_norm"] else nn.Identity()
            self.band_split = Split(d, spec["sizes"])
            self.mask_estimators = nn.ModuleList([Masks(d, spec["sizes"], spec["mask_hidden"], spec["mask_depth"]) for _ in range(spec["stems"])])
            self.register_buffer("window", torch.hann_window(N_FFT), persistent=False)
            if self.mel:
                idx, per_freq = _mel_index(spec["bands"], self.channels)
                self.register_buffer("freq_indices", torch.from_numpy(idx), persistent=False)
                self.register_buffer("bands_per_freq", torch.from_numpy(per_freq).float(), persistent=False)

        def forward(self, audio):
            b, ch, n = audio.shape
            spec = torch.stft(audio.reshape(b * ch, n), N_FFT, HOP, N_FFT, self.window, return_complex=True)
            spec = torch.view_as_real(spec)
            nf, nt = spec.shape[1], spec.shape[2]
            spec = spec.view(b, ch, nf, nt, 2).permute(0, 2, 1, 3, 4).reshape(b, nf * ch, nt, 2)
            x = spec[:, self.freq_indices] if self.mel else spec
            x = x.permute(0, 2, 1, 3).reshape(b, nt, -1)
            x = self.band_split(x)
            for blocks in self.layers:
                tt, ft = blocks
                nb = x.shape[2]
                x = x.permute(0, 2, 1, 3).reshape(b * nb, nt, -1)
                x = tt(x)
                x = x.view(b, nb, nt, -1).permute(0, 2, 1, 3).reshape(b * nt, nb, -1)
                x = ft(x)
                x = x.view(b, nt, nb, -1)
            x = self.final_norm(x)
            cplx = torch.view_as_complex(spec.contiguous())
            outs = []
            for est in self.mask_estimators:
                m = est(x).view(b, nt, -1, 2).permute(0, 2, 1, 3).contiguous()
                m = torch.view_as_complex(m)
                if self.mel:
                    acc = torch.zeros_like(cplx)
                    acc.index_add_(1, self.freq_indices, m)
                    m = acc / self.bands_per_freq.clamp(min=1e-8).view(1, -1, 1)
                y = cplx * m
                y = y.view(b, nf, ch, nt).permute(0, 2, 1, 3).reshape(b * ch, nf, nt).clone()
                y[:, 0] = 0
                outs.append(torch.istft(y, N_FFT, HOP, N_FFT, self.window, length=n).view(b, ch, n))
            return torch.stack(outs, dim=1)

    return Net


def _mel_index(bands: int, channels: int):
    import librosa

    fb = librosa.filters.mel(sr=SR, n_fft=N_FFT, n_mels=bands)
    fb[0][0] = 1.0
    fb[-1, -1] = 1.0
    mask = fb > 0
    nf = mask.shape[1]
    idx = np.concatenate([np.nonzero(mask[i])[0] for i in range(bands)])
    if channels == 2:
        idx = (idx[:, None] * 2 + np.arange(2)[None]).reshape(-1)
    return idx.astype(np.int64), np.repeat(mask.sum(0), channels).astype(np.float32)


def _mel_sizes(bands: int) -> list:
    import librosa

    fb = librosa.filters.mel(sr=SR, n_fft=N_FFT, n_mels=bands)
    fb[0][0] = 1.0
    fb[-1, -1] = 1.0
    return (fb > 0).sum(1).tolist()


def infer_spec(sd: dict) -> dict:
    keys = list(sd)
    depth = 1 + max(int(m.group(1)) for k in keys if (m := re.match(r"layers\.(\d+)\.", k)))
    per_block = 1 + max(int(m.group(1)) for k in keys if (m := re.match(r"layers\.0\.(\d+)\.", k)))
    sizes = []
    while f"band_split.to_features.{len(sizes)}.1.weight" in sd:
        sizes.append(int(sd[f"band_split.to_features.{len(sizes)}.1.weight"].shape[1]))
    dim = int(sd["band_split.to_features.0.1.weight"].shape[0])
    t_depth = 1 + max(int(m.group(1)) for k in keys if (m := re.match(r"layers\.0\.0\.layers\.(\d+)\.", k)))
    f_depth = 1 + max(int(m.group(1)) for k in keys if (m := re.match(r"layers\.0\.1\.layers\.(\d+)\.", k)))
    heads = int(sd["layers.0.0.layers.0.0.to_gates.weight"].shape[0])
    inner = int(sd["layers.0.0.layers.0.0.to_out.0.weight"].shape[1])
    lin = sorted(int(m.group(1)) for k in keys if (m := re.match(r"mask_estimators\.0\.to_freqs\.0\.0\.(\d+)\.weight", k)))
    stems = 1 + max(int(m.group(1)) for k in keys if (m := re.match(r"mask_estimators\.(\d+)\.", k)))
    total = sum(sizes)
    mel = False
    channels = 2
    if total == 2 * 2 * 1025:
        channels = 2
    elif total == 2 * 1025:
        channels = 1
    else:
        mel = True
        ms = _mel_sizes(len(sizes))
        channels = 2 if sum(ms) * 4 == total else 1
    return {
        "dim": dim, "depth": depth, "linear": per_block == 3, "t_depth": t_depth, "f_depth": f_depth, "heads": heads,
        "dim_head": inner // heads, "ff": int(sd["layers.0.0.layers.0.1.net.1.weight"].shape[0]),
        "out_norm": "layers.0.0.norm.gamma" in sd, "final_norm": "final_norm.gamma" in sd, "sizes": sizes,
        "stems": stems, "mask_depth": len(lin),
        "mask_hidden": int(sd["mask_estimators.0.to_freqs.0.0.0.weight"].shape[0]), "mel": mel, "bands": len(sizes),
        "channels": channels,
    }


_CACHE: dict = {}


def release():
    _CACHE.clear()
    import gc

    gc.collect()


def _subset(sd: dict, keep: list) -> dict:
    pos = {int(i): j for j, i in enumerate(keep)}
    out = {}
    for k, v in sd.items():
        m = re.match(r"mask_estimators\.(\d+)\.(.*)", k)
        if m:
            i = int(m.group(1))
            if i in pos:
                out[f"mask_estimators.{pos[i]}.{m.group(2)}"] = v
        else:
            out[k] = v
    return out


def load(path: Path, device: str = "cpu", keep: list | None = None):
    key = (str(path), device, tuple(keep) if keep else None)
    if key in _CACHE:
        return _CACHE[key]
    _CACHE.clear()
    torch, _, _ = _torch()
    sd = torch.load(str(path), map_location="cpu", weights_only=True)
    if isinstance(sd, dict) and "state_dict" in sd:
        sd = sd["state_dict"]
    sd = {k[6:] if k.startswith("model.") else k: v for k, v in sd.items()}
    if keep:
        sd = _subset(sd, keep)
    spec = infer_spec(sd)
    net = _build_classes()(spec)
    res = net.load_state_dict(sd, strict=False)
    missing = [k for k in res.missing_keys if "rotary_embed" not in k]
    if missing or res.unexpected_keys:
        raise ValueError("Файл моделі не підходить: " + ", ".join((missing + res.unexpected_keys)[:4]))
    del sd
    net.eval().to(device)
    _CACHE[key] = net
    return net


def _fade(n: int, fade: int, first: bool, last: bool) -> np.ndarray:
    w = np.ones(n, np.float32)
    if not first:
        w[:fade] = np.linspace(0, 1, fade, dtype=np.float32)
    if not last:
        w[-fade:] = np.linspace(1, 0, fade, dtype=np.float32)
    return w


def run(net, audio: np.ndarray, sr: int, device: str = "cpu", chunk_s: float = 8.0, overlap: float = 2, progress=None) -> np.ndarray:
    torch, _, _ = _torch()
    y = np.atleast_2d(audio).astype(np.float32)
    mono_in = y.shape[0] == 1
    if sr != SR:
        import librosa

        y = librosa.resample(y, orig_sr=sr, target_sr=SR, axis=-1)
    if net.channels == 2 and y.shape[0] == 1:
        y = np.concatenate([y, y], 0)
    if net.channels == 1:
        y = y.mean(0, keepdims=True)
    y = y[: max(1, net.channels)]
    n = y.shape[1]
    C = int(chunk_s * SR)
    step = int(C / max(1.0, float(overlap)))
    fade = max(1, C // 10)
    border = C - step
    pad = np.pad(y, ((0, 0), (border, border + C)), mode="reflect" if n > border + C else "constant")
    stems = len(net.mask_estimators)
    out = np.zeros((stems, y.shape[0], pad.shape[1]), np.float32)
    cnt = np.zeros(pad.shape[1], np.float32)
    starts = list(range(0, n + 2 * border - (C - step), step)) or [0]
    with torch.inference_mode():
        for i, s in enumerate(starts):
            seg = pad[:, s:s + C]
            ln = seg.shape[1]
            if ln < C:
                seg = np.pad(seg, ((0, 0), (0, C - ln)))
            t = torch.from_numpy(seg[None]).to(device)
            try:
                r = net(t)[0].float().cpu().numpy()
            except RuntimeError:
                if device == "cpu":
                    raise
                r = net.to("cpu")(t.cpu())[0].float().numpy()
                device = "cpu"
            w = _fade(C, fade, i == 0, i == len(starts) - 1)[:ln]
            out[:, :, s:s + ln] += r[:, :, :ln] * w
            cnt[s:s + ln] += w
            if progress:
                progress((i + 1) / len(starts))
    res = out[:, :, border:border + n] / np.maximum(cnt[border:border + n], 1e-6)
    if sr != SR:
        import librosa

        res = librosa.resample(res, orig_sr=SR, target_sr=sr, axis=-1)
    if mono_in:
        res = res.mean(1, keepdims=True)
    return res.astype(np.float32)
