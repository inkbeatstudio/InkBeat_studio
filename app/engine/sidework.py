from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

SONG_REPO = "ACE-Step/Ace-Step1.5"
SONG_PARTS = ["acestep-v15-turbo/*", "Qwen3-Embedding-0.6B/*", "vae/*"]
CLAP_REPO = "laion/clap-htsat-unfused"
ACCOMP_REPO = "stanford-crfm/music-medium-800k"


def clean(msg: str) -> str:
    import re

    for k in (SONG_REPO, CLAP_REPO, ACCOMP_REPO):
        msg = msg.replace(k, "модуль")
    msg = re.sub(r"https?://\S+", "сервер завантаження", msg)
    low = msg.lower()
    if any(w in low for w in ("connection", "timed out", "resolve", "network", "ssl", "proxy", "403", "404", "502", "503")):
        return "Не вдалося завантажити дані: перевірте інтернет і спробуйте ще раз."
    if "out of memory" in low or "cuda error" in low:
        return "Не вистачило пам'яті відеокарти. Зменште тривалість або закрийте інші програми й спробуйте ще раз."
    return msg


def say(f: float):
    print(f"@@P {f:.4f}", flush=True)


def device():
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def _watch(folder: Path, approx: float, lo: float, hi: float):
    stop = threading.Event()

    def loop():
        while not stop.wait(0.7):
            size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) if folder.exists() else 0
            say(lo + (hi - lo) * min(0.98, size / max(1.0, approx)))

    threading.Thread(target=loop, daemon=True).start()
    return stop


def fetch(a: dict) -> dict:
    from huggingface_hub import hf_hub_download, snapshot_download

    dst = Path(a["dir"])
    dst.mkdir(parents=True, exist_ok=True)
    stop = _watch(dst, float(a.get("approx") or 1e9), 0.0, 1.0)
    try:
        if a.get("file"):
            hf_hub_download(a["repo"], a["file"], local_dir=str(dst))
        else:
            snapshot_download(a["repo"], local_dir=str(dst / a["repo"]) if a.get("nest") else str(dst), allow_patterns=a.get("patterns") or None)
    finally:
        stop.set()
    return {"ok": True}


def _load_audio(path: str, sr: int, mono: bool = False):
    import librosa
    import numpy as np

    y, _ = librosa.load(path, sr=sr, mono=mono)
    y = np.atleast_2d(y)
    if not mono and y.shape[0] == 1:
        y = np.vstack([y, y])
    return y.astype("float32")


def song(a: dict) -> dict:
    import numpy as np
    import soundfile as sf
    import torch
    from diffsynth.core.loader.config import ModelConfig
    from diffsynth.pipelines.ace_step import AceStepPipeline

    root = a["models"]
    dev = device()
    dtype = torch.bfloat16 if dev == "cuda" else torch.float32
    low = dev == "cuda" and torch.cuda.get_device_properties(0).total_memory < 15.5 * 2 ** 30
    vram = {"offload_device": "cpu", "offload_dtype": dtype, "onload_device": "cpu", "onload_dtype": dtype,
            "preparing_device": dev, "preparing_dtype": dtype, "computation_device": dev, "computation_dtype": dtype} if low else {}
    cfg = lambda pat: ModelConfig(model_id=SONG_REPO, origin_file_pattern=pat, local_model_path=root, skip_download=True, **vram)
    say(0.02)
    pipe = AceStepPipeline.from_pretrained(
        torch_dtype=dtype, device=dev,
        model_configs=[cfg("acestep-v15-turbo/model.safetensors"), cfg("Qwen3-Embedding-0.6B/model.safetensors"), cfg("vae/diffusion_pytorch_model.safetensors")],
        text_tokenizer_config=ModelConfig(model_id=SONG_REPO, origin_file_pattern="Qwen3-Embedding-0.6B/", local_model_path=root, skip_download=True),
        silence_latent_config=ModelConfig(model_id=SONG_REPO, origin_file_pattern="acestep-v15-turbo/silence_latent.pt", local_model_path=root, skip_download=True),
        vram_limit=(torch.cuda.mem_get_info()[1] / 2 ** 30 - 0.8) if low else None,
    )
    say(0.15)
    steps = int(a.get("steps") or 8)

    def bar(it):
        items = list(it)
        for i, x in enumerate(items):
            say(0.15 + 0.8 * i / max(1, len(items)))
            yield x

    kw = dict(prompt=a.get("prompt") or "", lyrics=a.get("lyrics") or "[Instrumental]", duration=int(a.get("duration") or 60),
              bpm=int(a["bpm"]) if a.get("bpm") else None, keyscale=a.get("key") or None, timesignature=str(a.get("ts") or "4"),
              vocal_language=a.get("lang") or "unknown", seed=int(a["seed"]) if a.get("seed") not in (None, "") else None,
              num_inference_steps=steps, progress_bar_cmd=bar, cfg_scale=float(a.get("cfg") or 1.0), task_type=a.get("task") or "text2music")
    if a.get("src"):
        kw["src_audio"] = torch.from_numpy(_load_audio(a["src"], 48000))
    if kw["task_type"] == "cover":
        kw["audio_cover_strength"] = float(a.get("strength", 0.6))
        kw["denoising_strength"] = float(a.get("denoise", 1.0))
    if kw["task_type"] == "repaint":
        kw["repainting_ranges"] = [tuple(map(float, r)) for r in a.get("ranges") or []]
        kw["repainting_strength"] = float(a.get("strength", 1.0))
    with torch.no_grad():
        audio = pipe(**kw)
    y = audio.detach().float().cpu().numpy()
    while y.ndim > 2:
        y = y[0]
    if y.shape[0] > y.shape[-1]:
        y = y.T
    sf.write(a["out"], np.ascontiguousarray(y.T), 48000, subtype="PCM_24")
    say(1.0)
    return {"path": a["out"], "sr": 48000, "seconds": round(y.shape[-1] / 48000, 2)}


def _clap(a: dict):
    import torch
    from transformers import ClapModel, ClapProcessor

    model = ClapModel.from_pretrained(a["model"]).to(device()).eval()
    proc = ClapProcessor.from_pretrained(a["model"])
    return torch, model, proc


def _audio_vec(torch, model, proc, path: str):
    import numpy as np

    y = _load_audio(path, 48000, mono=True)[0]
    if y.size == 0:
        return None
    seg = 48000 * 10
    starts = list(range(0, max(1, y.size - seg // 2), seg))[:18] or [0]
    chunks = [y[s:s + seg] for s in starts]
    fusion = bool(getattr(model.config.audio_config, "enable_fusion", False))
    inp = proc.feature_extractor(chunks, sampling_rate=48000, return_tensors="pt", truncation="fusion" if fusion else "rand_trunc", padding="repeatpad")
    inp = {k: v.to(model.device) for k, v in inp.items()}
    with torch.no_grad():
        v = model.get_audio_features(**inp)
    v = torch.nn.functional.normalize(v, dim=-1).mean(0)
    v = torch.nn.functional.normalize(v, dim=-1)
    return np.asarray(v.cpu().numpy(), dtype="float32")


def clap_index(a: dict) -> dict:
    torch, model, proc = _clap(a)
    out = {}
    files = a.get("files") or []
    for i, f in enumerate(files):
        try:
            v = _audio_vec(torch, model, proc, f)
            if v is not None:
                out[f] = [round(float(x), 5) for x in v]
        except Exception:
            pass
        say((i + 1) / max(1, len(files)))
    return {"vectors": out}


def clap_text(a: dict) -> dict:
    torch, model, proc = _clap(a)
    texts = [str(t) for t in a.get("texts") or []]
    inp = proc.tokenizer(texts, return_tensors="pt", padding=True)
    inp = {k: v.to(model.device) for k, v in inp.items()}
    with torch.no_grad():
        v = torch.nn.functional.normalize(model.get_text_features(**inp), dim=-1)
    return {"vectors": [[round(float(x), 5) for x in row] for row in v.cpu().numpy()]}


def clap_tags(a: dict) -> dict:
    import numpy as np

    torch, model, proc = _clap(a)
    labels = a["labels"]
    inp = proc.tokenizer([l["en"] for l in labels], return_tensors="pt", padding=True)
    inp = {k: v.to(model.device) for k, v in inp.items()}
    with torch.no_grad():
        tv = torch.nn.functional.normalize(model.get_text_features(**inp), dim=-1).cpu().numpy()
    say(0.3)
    av = _audio_vec(torch, model, proc, a["src"])
    say(0.9)
    sims = tv @ av
    res = []
    for group in sorted({l["group"] for l in labels}):
        idx = [i for i, l in enumerate(labels) if l["group"] == group]
        s = np.array([sims[i] for i in idx]) * 100.0
        p = np.exp(s - s.max())
        p /= p.sum()
        order = np.argsort(-p)[:3]
        res.append({"group": group, "top": [{"id": labels[idx[k]]["id"], "p": round(float(p[k]), 3)} for k in order]})
    return {"tags": res}


def accomp(a: dict) -> dict:
    import torch
    from anticipation import ops
    from anticipation.convert import events_to_midi, midi_to_events
    from anticipation.sample import generate
    from anticipation.tokenize import extract_instruments
    from transformers import AutoModelForCausalLM

    dev = device()
    model = AutoModelForCausalLM.from_pretrained(a["model"]).to(dev).eval()
    say(0.1)
    events = midi_to_events(a["src"])
    start, end = float(a.get("start") or 0.0), float(a["end"])
    events, melody = extract_instruments(events, [int(x) for x in a.get("keep") or [0]])
    history = ops.clip(events, 0, start, clip_duration=False) if start > 0 else []
    stop = threading.Event()

    def tick():
        k = 0
        while not stop.wait(1.0):
            k += 1
            say(min(0.95, 0.1 + 0.85 * (1 - 0.97 ** k)))

    threading.Thread(target=tick, daemon=True).start()
    try:
        with torch.no_grad():
            out = generate(model, start, end, inputs=history, controls=melody, top_p=float(a.get("top_p") or 0.95))
    finally:
        stop.set()
    mid = events_to_midi(ops.combine(out, melody) if a.get("with_melody") else out)
    mid.save(a["out"])
    say(1.0)
    return {"path": a["out"]}


def probe(a: dict) -> dict:
    import importlib

    out = {}
    for name in a.get("modules") or []:
        try:
            m = importlib.import_module(name)
            out[name] = {"version": str(getattr(m, "__version__", "")), "file": str(getattr(m, "__file__", ""))}
        except Exception as e:
            out[name] = {"error": f"{type(e).__name__}: {e}"[-200:]}
    return {"modules": out}


TASKS = {"probe": probe, "fetch": fetch, "song": song, "clap_index": clap_index, "clap_text": clap_text, "clap_tags": clap_tags, "accomp": accomp}


def main():
    req = json.loads(sys.stdin.read() or "{}")
    try:
        res = TASKS[req["task"]](req.get("args") or {})
    except Exception as e:
        msg = str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__
        res = {"error": clean(msg)[-300:]}
    sys.stdout.write("@@R " + json.dumps(res, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    os._exit(0)
