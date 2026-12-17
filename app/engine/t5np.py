from __future__ import annotations

import math
import pickle
import zipfile
from pathlib import Path

import numpy as np

_DTYPES = {"FloatStorage": np.float32, "HalfStorage": np.float16, "LongStorage": np.int64, "IntStorage": np.int32}


def load_torch_zip(path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        return _load_torch(z)


def _load_torch(z: zipfile.ZipFile) -> dict:
    root = z.namelist()[0].split("/")[0]

    class Loader(pickle.Unpickler):
        def find_class(self, mod, name):
            if mod == "torch._utils" and name == "_rebuild_tensor_v2":
                def rebuild(storage, offset, size, stride, *rest):
                    if not size:
                        return storage[offset:offset + 1].reshape(())
                    return np.lib.stride_tricks.as_strided(storage[offset:], shape=tuple(size), strides=[s * storage.itemsize for s in stride]).copy()
                return rebuild
            if mod == "torch" and name in _DTYPES:
                return name
            if mod == "collections" and name == "OrderedDict":
                import collections

                return collections.OrderedDict
            raise pickle.UnpicklingError(f"{mod}.{name}")

        def persistent_load(self, pid):
            _, cls, key, _, _ = pid
            return np.frombuffer(z.read(f"{root}/data/{key}"), dtype=_DTYPES[cls])

    with z.open(f"{root}/data.pkl") as f:
        return Loader(f).load()


def _bucket(rel, bidirectional, nb, maxd):
    ret = np.zeros_like(rel)
    if bidirectional:
        nb //= 2
        ret += (rel > 0).astype(rel.dtype) * nb
        n = np.abs(rel)
    else:
        n = np.maximum(-rel, 0)
    me = nb // 2
    small = n < me
    big = me + (np.log(np.maximum(n, 1) / me) / math.log(maxd / me) * (nb - me)).astype(rel.dtype)
    big = np.minimum(big, nb - 1)
    return ret + np.where(small, n, big)


def _rms(x, w):
    return w * (x / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-6))


def _gelu(x):
    return 0.5 * x * (1.0 + np.tanh(0.7978845608028654 * (x + 0.044715 * x * x * x)))


def _softmax(x):
    x = x - x.max(-1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(-1, keepdims=True)


class T5:
    def __init__(self, weights: dict, cfg: dict):
        self.w = {k: np.ascontiguousarray(v, dtype=np.float32) for k, v in weights.items()}
        self.H = int(cfg["num_heads"])
        self.dk = int(cfg["d_kv"])
        self.L = int(cfg["num_layers"])
        self.Ld = int(cfg.get("num_decoder_layers") or self.L)
        self.nb = int(cfg["relative_attention_num_buckets"])
        self.maxd = int(cfg["relative_attention_max_distance"])
        self.dm = int(cfg["d_model"])
        self.tied = bool(cfg.get("tie_word_embeddings", True))
        self.emb = self.w["shared.weight"]
        self.head = self.emb if self.tied or "lm_head.weight" not in self.w else self.w["lm_head.weight"]

    def _heads(self, x):
        return x.reshape(x.shape[0], self.H, self.dk).transpose(1, 0, 2)

    def _bias(self, prefix, q_pos, k_pos, bidirectional):
        rel = (k_pos[None, :] - q_pos[:, None]).astype(np.int64)
        return self.w[prefix + "relative_attention_bias.weight"][_bucket(rel, bidirectional, self.nb, self.maxd)].transpose(2, 0, 1)

    def _ffn(self, p, x):
        h = _rms(x, self.w[p + "layer_norm.weight"])
        a = _gelu(h @ self.w[p + "DenseReluDense.wi_0.weight"].T) * (h @ self.w[p + "DenseReluDense.wi_1.weight"].T)
        return x + a @ self.w[p + "DenseReluDense.wo.weight"].T

    def encode(self, ids):
        x = self.emb[np.asarray(ids, dtype=np.int64)]
        n = x.shape[0]
        pos = np.arange(n)
        bias = self._bias("encoder.block.0.layer.0.SelfAttention.", pos, pos, True)
        for i in range(self.L):
            p = f"encoder.block.{i}.layer.0."
            h = _rms(x, self.w[p + "layer_norm.weight"])
            q = self._heads(h @ self.w[p + "SelfAttention.q.weight"].T)
            k = self._heads(h @ self.w[p + "SelfAttention.k.weight"].T)
            v = self._heads(h @ self.w[p + "SelfAttention.v.weight"].T)
            att = _softmax(q @ k.transpose(0, 2, 1) + bias)
            x = x + (att @ v).transpose(1, 0, 2).reshape(n, -1) @ self.w[p + "SelfAttention.o.weight"].T
            x = self._ffn(f"encoder.block.{i}.layer.1.", x)
        return _rms(x, self.w["encoder.final_layer_norm.weight"])

    def _start(self, enc):
        st = {"t": 0, "k": [], "v": [], "ck": [], "cv": []}
        for i in range(self.Ld):
            p = f"decoder.block.{i}.layer.1.EncDecAttention."
            st["ck"].append(self._heads(enc @ self.w[p + "k.weight"].T))
            st["cv"].append(self._heads(enc @ self.w[p + "v.weight"].T))
            st["k"].append(np.zeros((self.H, 0, self.dk), np.float32))
            st["v"].append(np.zeros((self.H, 0, self.dk), np.float32))
        return st

    def _step(self, st, tok):
        x = self.emb[[tok]]
        t = st["t"]
        bias = self._bias("decoder.block.0.layer.0.SelfAttention.", np.array([t]), np.arange(t + 1), False)
        for i in range(self.Ld):
            p = f"decoder.block.{i}.layer.0."
            h = _rms(x, self.w[p + "layer_norm.weight"])
            q = self._heads(h @ self.w[p + "SelfAttention.q.weight"].T)
            st["k"][i] = np.concatenate([st["k"][i], self._heads(h @ self.w[p + "SelfAttention.k.weight"].T)], 1)
            st["v"][i] = np.concatenate([st["v"][i], self._heads(h @ self.w[p + "SelfAttention.v.weight"].T)], 1)
            att = _softmax(q @ st["k"][i].transpose(0, 2, 1) + bias)
            x = x + (att @ st["v"][i]).transpose(1, 0, 2).reshape(1, -1) @ self.w[p + "SelfAttention.o.weight"].T
            p = f"decoder.block.{i}.layer.1."
            h = _rms(x, self.w[p + "layer_norm.weight"])
            q = self._heads(h @ self.w[p + "EncDecAttention.q.weight"].T)
            att = _softmax(q @ st["ck"][i].transpose(0, 2, 1))
            x = x + (att @ st["cv"][i]).transpose(1, 0, 2).reshape(1, -1) @ self.w[p + "EncDecAttention.o.weight"].T
            x = self._ffn(f"decoder.block.{i}.layer.2.", x)
        x = _rms(x, self.w["decoder.final_layer_norm.weight"])
        if self.tied:
            x = x * (self.dm ** -0.5)
        st["t"] = t + 1
        return (x @ self.head.T)[0]

    def generate(self, ids, start_id, eos_id, max_new=2000, min_len=10, top_p=0.85, temperature=1.0, seed=None, on_step=None, cancel=None):
        rng = np.random.default_rng(seed)
        st = self._start(self.encode(ids))
        out = []
        tok = start_id
        for i in range(max_new):
            if cancel and cancel():
                raise InterruptedError("cancelled")
            logits = self._step(st, tok).astype(np.float64)
            if len(out) < min_len:
                logits[eos_id] = -np.inf
            if temperature <= 0:
                tok = int(np.argmax(logits))
            else:
                pr = _softmax(logits / temperature)
                order = np.argsort(-pr)
                keep = order[: int(np.searchsorted(np.cumsum(pr[order]), top_p) + 1)]
                tok = int(rng.choice(keep, p=pr[keep] / pr[keep].sum()))
            if tok == eos_id:
                break
            out.append(tok)
            if on_step:
                on_step(i)
        return out
