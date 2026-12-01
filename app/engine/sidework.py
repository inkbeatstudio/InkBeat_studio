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
    if "cuda" in low and ("out of memory" in low or "cuda error" in low):
        return "Не вистачило пам'яті відеокарти. Зменште тривалість або закрийте інші програми й спробуйте ще раз."
    if any(w in low for w in ("1455", "paging file", "out of memory", "can't allocate", "cannot allocate", "not enough memory", "defaultcpuallocator", "bad_alloc", "memoryerror")):
        return "Не вистачило оперативної пам'яті навіть в економному режимі. Закрийте браузер та інші програми або збільште файл підкачки Windows (Параметри → Система → Про систему → Додаткові параметри системи → Швидкодія → Параметри → Додатково → Віртуальна пам'ять: «Розмір за вибором системи» або 16 ГБ) і спробуйте ще раз."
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


def ram_gb() -> float:
    try:
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return min(m.ullAvailPhys + 2 * 2 ** 30, m.ullAvailPageFile) / 2 ** 30
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2 ** 30
    except Exception:
        return 8.0


GPU_MIN_GB = 3.5
LADDER_CPU = ["full", "half", "fp8"]
LADDER_GPU = ["gpu", "gpu_low", "gpu_fp8"]


def song_device(allow_gpu: bool = True):
    import torch

    if allow_gpu and torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        if p.total_memory >= GPU_MIN_GB * 2 ** 30 and (p.major, p.minor) >= (6, 0):
            return "cuda", p.total_memory / 2 ** 30
        return "cpu", 0.0
    mps = getattr(torch.backends, "mps", None)
    if mps is not None and mps.is_available():
        return "mps", 0.0
    return "cpu", 0.0


def memory_plan(dev: str, vram_gb: float, ram: float) -> str:
    if dev == "cuda":
        if vram_gb >= 15.5 and ram >= 9:
            return "gpu"
        return "gpu_low" if ram >= 9 else "gpu_fp8"
    if ram >= 22:
        return "full"
    if ram >= 9:
        return "half"
    return "fp8"


def _gpu_dtype(torch):
    return torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float32


def _vram(plan: str, dev: str, torch, light: bool = False):
    bf, f32, f8 = torch.bfloat16, torch.float32, torch.float8_e4m3fn
    if plan == "gpu":
        return {}
    if plan in ("gpu_low", "gpu_fp8"):
        c = _gpu_dtype(torch)
        store = bf if plan == "gpu_low" or light else f8
        return {"offload_device": "cpu", "offload_dtype": store, "onload_device": "cpu", "onload_dtype": store,
                "preparing_device": "cpu", "preparing_dtype": store, "computation_device": dev, "computation_dtype": c}
    if plan in ("half", "fp8"):
        store = bf if plan == "half" or light else f8
        return {"offload_device": "cpu", "offload_dtype": store, "onload_device": "cpu", "onload_dtype": store,
                "preparing_device": "cpu", "preparing_dtype": store, "computation_device": dev, "computation_dtype": f32}
    return {}


def fix_roots(model, dev, dtype):
    import torch
    from diffsynth.core.vram.layers import AutoTorchModule

    def walk(m):
        if isinstance(m, AutoTorchModule):
            inner = getattr(m, "module", None)
            if isinstance(inner, torch.nn.Module) and not any(True for _ in inner.parameters()):
                for k in ("offload_dtype", "onload_dtype", "preparing_dtype", "computation_dtype"):
                    if getattr(m, k, None) not in (None, "disk"):
                        setattr(m, k, torch.float32)
                for sub in inner.modules():
                    for name, buf in list(sub.named_buffers(recurse=False)):
                        if buf is not None and buf.device.type != "meta" and buf.is_floating_point():
                            sub._buffers[name] = buf.to(dtype=torch.float32)
            return
        for name, prm in list(m.named_parameters(recurse=False)):
            if prm.device.type == "meta":
                continue
            if prm.device != torch.device(dev) or prm.dtype != dtype and prm.is_floating_point():
                m._parameters[name] = torch.nn.Parameter(prm.detach().to(device=dev, dtype=dtype if prm.is_floating_point() else prm.dtype), requires_grad=False)
        for name, buf in list(m.named_buffers(recurse=False)):
            if buf is None or buf.device.type == "meta":
                continue
            m._buffers[name] = buf.to(device=dev, dtype=dtype if buf.is_floating_point() else buf.dtype)
        for c in m.children():
            walk(c)

    walk(model)
    return model


ST_TYPES = {"F64": "float64", "F32": "float32", "F16": "float16", "BF16": "bfloat16", "I64": "int64", "I32": "int32", "I16": "int16", "I8": "int8",
            "U8": "uint8", "BOOL": "bool", "F8_E4M3": "float8_e4m3fn", "F8_E5M2": "float8_e5m2"}


class StSlice:
    def __init__(self, shape):
        self.shape = list(shape)

    def get_shape(self):
        return list(self.shape)


class StFile:
    def __init__(self, path, framework="pt", device="cpu"):
        import struct

        self.path, self.device = str(path), str(device or "cpu")
        with open(self.path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            if n <= 0 or n > 100 * 2 ** 20:
                raise ValueError(f"Пошкоджений файл моделі: {os.path.basename(self.path)}. Видаліть модуль «Генерація пісень» і встановіть його знову.")
            head = json.loads(f.read(n).decode("utf-8"))
        self.base = 8 + n
        self.meta = head.pop("__metadata__", None) or {}
        self.info = head

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def keys(self):
        return list(self.info.keys())

    def metadata(self):
        return dict(self.meta)

    def get_slice(self, name):
        return StSlice(self.info[name]["shape"])

    def get_tensor(self, name):
        import torch

        d = self.info[name]
        dt = getattr(torch, ST_TYPES[d["dtype"]])
        a, b = d["data_offsets"]
        shape = list(d["shape"])
        if b <= a:
            t = torch.empty(shape, dtype=dt)
        else:
            with open(self.path, "rb") as f:
                f.seek(self.base + a)
                buf = bytearray(b - a)
                got = f.readinto(buf)
            if got != b - a:
                raise ValueError(f"Файл моделі обрізаний: {os.path.basename(self.path)}. Видаліть модуль «Генерація пісень» і встановіть його знову.")
            t = torch.frombuffer(buf, dtype=dt).reshape(shape)
        return t if self.device == "cpu" else t.to(self.device)


def sys_memory():
    try:
        if os.name == "nt":
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return int(m.ullAvailPhys), int(m.ullTotalPhys)
        page = os.sysconf("SC_PAGE_SIZE")
        return os.sysconf("SC_AVPHYS_PAGES") * page, os.sysconf("SC_PHYS_PAGES") * page
    except Exception:
        return 8 * 2 ** 30, 16 * 2 ** 30


def patch_torch_devices():
    import torch

    def no_cache():
        return None

    def mem_info(device=None):
        return sys_memory()

    for name in ("cpu", "mps"):
        ns = getattr(torch, name, None)
        if ns is None:
            continue
        if not callable(getattr(ns, "empty_cache", None)):
            ns.empty_cache = no_cache
        if not callable(getattr(ns, "mem_get_info", None)):
            ns.mem_get_info = mem_info
        if not callable(getattr(ns, "synchronize", None)):
            ns.synchronize = no_cache


def patch_safetensors():
    import diffsynth.core.loader.file as lf
    import diffsynth.core.vram.disk_map as dm

    dm.safe_open = StFile
    lf.safe_open = StFile


def pipe_models(pipe):
    import torch

    seen, out = set(), []
    found = list(pipe.named_children()) if isinstance(pipe, torch.nn.Module) else []
    found += list(vars(pipe).items())
    for _, v in found:
        if isinstance(v, torch.nn.Module) and id(v) not in seen:
            seen.add(id(v))
            out.append(v)
    return out


def _song_pipe(root: str, dev: str, plan: str):
    import torch
    from diffsynth.core.loader.config import ModelConfig
    from diffsynth.pipelines.ace_step import AceStepPipeline

    patch_safetensors()
    patch_torch_devices()

    dtype = _gpu_dtype(torch) if dev == "cuda" else torch.float32
    cfg = lambda pat, light=False: ModelConfig(model_id=SONG_REPO, origin_file_pattern=pat, local_model_path=root, skip_download=True, **_vram(plan, dev, torch, light))
    pipe = AceStepPipeline.from_pretrained(
        torch_dtype=dtype, device=dev,
        model_configs=[cfg("acestep-v15-turbo/model.safetensors"), cfg("Qwen3-Embedding-0.6B/model.safetensors"), cfg("vae/diffusion_pytorch_model.safetensors", True)],
        text_tokenizer_config=ModelConfig(model_id=SONG_REPO, origin_file_pattern="Qwen3-Embedding-0.6B/", local_model_path=root, skip_download=True),
        silence_latent_config=ModelConfig(model_id=SONG_REPO, origin_file_pattern="acestep-v15-turbo/silence_latent.pt", local_model_path=root, skip_download=True),
        vram_limit=None,
    )
    if plan not in ("gpu", "full"):
        cdt = _gpu_dtype(torch) if dev == "cuda" else torch.float32
        for v in pipe_models(pipe):
            fix_roots(v, dev, cdt)
    return pipe


def low_memory(e: BaseException) -> bool:
    t = f"{type(e).__name__} {e}".lower()
    return isinstance(e, MemoryError) or any(w in t for w in ("1455", "paging file", "out of memory", "can't allocate", "cannot allocate", "not enough memory", "defaultcpuallocator", "bad_alloc"))


def song(a: dict) -> dict:
    import gc

    import numpy as np
    import soundfile as sf
    import torch

    root = a["models"]
    want = a.get("plan")
    dev, vram_gb = song_device(allow_gpu=want not in LADDER_CPU)
    if want in LADDER_GPU and dev != "cuda":
        return {"skip": True}
    ram = ram_gb()
    if want in LADDER_GPU or want in LADDER_CPU:
        plan = want
    else:
        plan = memory_plan(dev, vram_gb, ram)
    order = []
    if plan in LADDER_GPU:
        order += [(x, dev) for x in LADDER_GPU[LADDER_GPU.index(plan):]]
        cpu = memory_plan("cpu", 0.0, ram)
        order += [(x, "cpu") for x in LADDER_CPU[LADDER_CPU.index(cpu):]]
    else:
        order += [(x, "cpu" if dev == "cuda" else dev) for x in LADDER_CPU[LADDER_CPU.index(plan):]]
    say(0.02)
    steps = int(a.get("steps") or 8)

    def bar(it):
        items = list(it)
        for i, x in enumerate(items):
            say(0.15 + 0.8 * i / max(1, len(items)))
            yield x

    kw = dict(prompt=a.get("prompt") or "", lyrics=a.get("lyrics") or "[Instrumental]", duration=int(a.get("duration") or 60),
              bpm=int(a["bpm"]) if a.get("bpm") else None, keyscale=a.get("key") or None, timesignature=str(a.get("ts") or "4"),
              vocal_language=a.get("lang") or "unknown", seed=int(a["seed"]) if a.get("seed") not in (None, "") else None,
              num_inference_steps=steps, progress_bar_cmd=bar, cfg_scale=float(a.get("cfg") or 1.0), task_type=a.get("task") or "text2music",
              tiled=True, tile_size=512 if plan in ("gpu", "full") else 128, tile_stride=448 if plan in ("gpu", "full") else 96)
    if a.get("src"):
        kw["src_audio"] = torch.from_numpy(_load_audio(a["src"], 48000))
    if kw["task_type"] == "cover":
        kw["audio_cover_strength"] = float(a.get("strength", 0.6))
        kw["denoising_strength"] = float(a.get("denoise", 1.0))
    if kw["task_type"] == "repaint":
        kw["repainting_ranges"] = [tuple(map(float, r)) for r in a.get("ranges") or []]
        kw["repainting_strength"] = float(a.get("strength", 1.0))
    audio, last = None, None
    for step, sdev in order:
        pipe = None
        try:
            print(f"plan {step} on {sdev}", file=sys.stderr, flush=True)
            kw["tile_size"], kw["tile_stride"] = (512, 448) if step in ("gpu", "full") else (128, 96)
            pipe = _song_pipe(root, sdev, step)
            say(0.15)
            with torch.no_grad():
                audio = pipe(**kw)
            plan = step
            break
        except ValueError:
            raise
        except Exception as e:
            last = e
            print(f"fallback after {step}: {type(e).__name__}: {e}"[:400], file=sys.stderr, flush=True)
            pipe = None
            gc.collect()
            if sdev == "cuda":
                torch.cuda.empty_cache()
            say(0.03)
    if audio is None:
        if last is not None and low_memory(last):
            raise MemoryError(str(last))
        raise RuntimeError(str(last) if last else "generation failed")
    y = audio.detach().float().cpu().numpy()
    while y.ndim > 2:
        y = y[0]
    if y.shape[0] > y.shape[-1]:
        y = y.T
    sf.write(a["out"], np.ascontiguousarray(y.T), 48000, subtype="PCM_24")
    say(1.0)
    return {"path": a["out"], "sr": 48000, "seconds": round(y.shape[-1] / 48000, 2), "plan": plan}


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
    except BaseException as e:
        msg = str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__
        if isinstance(e, MemoryError):
            msg = "MemoryError " + msg
        res = {"error": clean(msg)[-600:]}
    sys.stdout.write("@@R " + json.dumps(res, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    os._exit(0)
