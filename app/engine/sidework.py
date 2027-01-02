from __future__ import annotations

import json
import re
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
        if a.get("items"):
            for it in a["items"]:
                cache = dst / it.get("cache", "")
                for name in it.get("files") or []:
                    hf_hub_download(it["repo"], name, cache_dir=str(cache))
        elif a.get("file"):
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
    if ram >= (7 if dev == "cpu" else 9):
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
                raise ValueError(f"Пошкоджений файл моделі: {os.path.basename(self.path)}. Видаліть модуль «Створення пісень» і встановіть його знову.")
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
                raise ValueError(f"Файл моделі обрізаний: {os.path.basename(self.path)}. Видаліть модуль «Створення пісень» і встановіть його знову.")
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
    if plan != "gpu" and getattr(pipe, "vae", None) is not None:
        pipe.vae.encode = chunked(pipe.vae.encode)
    if plan not in ("gpu", "full"):
        cdt = _gpu_dtype(torch) if dev == "cuda" else torch.float32
        for v in pipe_models(pipe):
            fix_roots(v, dev, cdt)
    return pipe


PARTS = {"text_encoder": ("ace_step_text_encoder", "Qwen3-Embedding-0.6B/model.safetensors"), "conditioner": ("ace_step_conditioner", "acestep-v15-turbo/model.safetensors"),
         "dit": ("ace_step_dit", "acestep-v15-turbo/model.safetensors"), "tokenizer_model": ("ace_step_tokenizer", "acestep-v15-turbo/model.safetensors"),
         "vae": ("ace_step_vae", "vae/diffusion_pytorch_model.safetensors")}


def hollow(model) -> None:
    import torch

    for p in list(model.parameters()) + list(model.buffers()):
        p.data = torch.empty(0)


def give_back() -> None:
    import ctypes
    import gc

    gc.collect()
    if sys.platform.startswith("linux"):
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass


def staged(pipe, make) -> None:
    keep = {"vae"}
    pipe.vae = make("vae")

    def run(names):
        want = [n for n in names if n in PARTS]
        for n in PARTS:
            m = getattr(pipe, n, None)
            if m is None or n in want or n in keep:
                continue
            if n == "conditioner" and want == ["text_encoder"]:
                continue
            hollow(m)
            setattr(pipe, n, None)
        give_back()
        for n in want:
            if getattr(pipe, n, None) is None:
                setattr(pipe, n, make(n))
        if "dit" in want:
            give_back()

    pipe.load_models_to_device = run


BIG_PARTS = ("conditioner", "dit", "tokenizer_model")


def big_files(folder: str | None) -> list:
    import glob

    return sorted(glob.glob(os.path.join(folder, "*.safetensors"))) if folder else []


def _song_pipe_staged(root: str, plan: str, big: str | None = None):
    import torch
    from diffsynth.core.loader.config import ModelConfig
    from diffsynth.models import model_loader as ML
    from diffsynth.pipelines.ace_step import AceStepPipeline

    patch_safetensors()
    patch_torch_devices()
    pipe = AceStepPipeline.from_pretrained(
        torch_dtype=torch.float32, device="cpu", model_configs=[],
        text_tokenizer_config=ModelConfig(model_id=SONG_REPO, origin_file_pattern="Qwen3-Embedding-0.6B/", local_model_path=root, skip_download=True),
        silence_latent_config=ModelConfig(model_id=SONG_REPO, origin_file_pattern="acestep-v15-turbo/silence_latent.pt", local_model_path=root, skip_download=True), vram_limit=None)
    every = list(ML.MODEL_CONFIGS)

    def make(part):
        name, pat = PARTS[part]
        ram = _vram(plan, "cpu", torch, part == "vae")
        if part == "tokenizer_model":
            ram = {k: torch.float32 if k.endswith("dtype") else x for k, x in ram.items()}
        if big and part in BIG_PARTS:
            c = ModelConfig(path=big_files(big), **ram)
        else:
            c = ModelConfig(model_id=SONG_REPO, origin_file_pattern=pat, local_model_path=root, skip_download=True, **ram)
            c.download_if_necessary()
        v = c.vram_config()
        v["computation_dtype"], v["computation_device"] = v["computation_dtype"] or torch.float32, v["computation_device"] or "cpu"
        ML.MODEL_CONFIGS = [x for x in every if x["model_name"] == name]
        try:
            pool = ML.ModelPool()
            pool.auto_load_model(c.path, vram_config=v)
            m = pool.fetch_model(name)
        finally:
            ML.MODEL_CONFIGS = every
        if m is None:
            raise RuntimeError(f"{name} missing")
        if part == "vae":
            m.remove_weight_norm()
            m.encode = chunked(m.encode)
        fix_roots(m, "cpu", torch.float32)
        give_back()
        return m

    staged(pipe, make)
    return pipe


HOP = 1920


def chunked(encode, seconds: float = 3.0, margin: int = 10):
    import torch

    step = int(seconds * 48000 / HOP)

    def run(x, *args, **kw):
        n = x.shape[-1] // HOP
        if n <= step + 2 * margin:
            return encode(x, *args, **kw)
        out = []
        for a in range(0, n, step):
            b = n if n - a - step < margin else min(n, a + step)
            lo, hi = max(0, a - margin), min(n, b + margin)
            z = encode(x[..., lo * HOP:x.shape[-1] if hi == n else hi * HOP], *args, **kw)
            out.append(z[..., a - lo:z.shape[-1] if hi == n else b - lo].clone())
            del z
            if b == n:
                break
        return torch.cat(out, dim=-1)

    return run


def low_memory(e: BaseException) -> bool:
    t = f"{type(e).__name__} {e}".lower()
    return isinstance(e, MemoryError) or any(w in t for w in ("1455", "paging file", "out of memory", "can't allocate", "cannot allocate", "not enough memory", "defaultcpuallocator", "bad_alloc"))


def hold(pipe, audio, ranges: list) -> None:
    import torch

    unit = next(u for u in pipe.units if type(u).__name__ == "AceStepUnit_ContextLatentBuilder")
    build = unit.process

    def process(pipe, *args, **kw):
        got = build(pipe, *args, **kw)
        fresh = got["src_latents"]
        pipe.load_models_to_device(unit.onload_model_names)
        kept = pipe.vae.encode(torch.clamp(audio, -1, 1).unsqueeze(0).to(dtype=pipe.torch_dtype, device=pipe.device)).transpose(1, 2)
        n = fresh.shape[1]
        kept = kept[:, :n] if kept.shape[1] >= n else torch.cat([kept, fresh[:, kept.shape[1]:]], dim=1)
        mask = torch.zeros((1, n, 1), dtype=pipe.torch_dtype, device=pipe.device)
        for x, y in ranges:
            mask[:, max(0, int(x * 48000 / HOP)):int(y * 48000 / HOP)] = 1
        got.update(src_latents=kept * (1 - mask) + fresh * mask, denoise_mask=mask)
        return got

    unit.process = process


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
    if a.get("codes"):
        kw["task_type"] = "cover"
        kw["audio_code_string"] = "".join(f"<|audio_code_{int(c)}|>" for c in a["codes"])
    ref_audio = None
    if a.get("ref") and os.path.exists(a["ref"]):
        r = _load_audio(a["ref"], 48000)
        ref_audio = torch.from_numpy(r[:, : 48000 * 30].copy())
    if kw["task_type"] == "cover":
        kw["audio_cover_strength"] = float(a.get("strength", 0.6))
        kw["denoising_strength"] = float(a.get("denoise", 1.0))
    if kw["task_type"] == "repaint":
        kw["repainting_ranges"] = [tuple(map(float, r)) for r in a.get("ranges") or []]
        kw["repainting_strength"] = float(a.get("strength", 1.0))
    audio, last = None, None
    big = a.get("big") if big_files(a.get("big")) and order[0][1] == "cpu" else None
    if big:
        order = [("big", "cpu")] + order
    for step, sdev in order:
        pipe = None
        try:
            print(f"plan {step} on {sdev}", file=sys.stderr, flush=True)
            kw["tile_size"], kw["tile_stride"] = (512, 448) if step in ("gpu", "full") else (128, 96)
            pipe = _song_pipe_staged(root, "fp8", big) if step == "big" else _song_pipe_staged(root, step) if sdev == "cpu" and step in ("half", "fp8") else _song_pipe(root, sdev, step)
            if ref_audio is not None:
                import inspect

                if "reference_audios" in inspect.signature(pipe.__call__).parameters:
                    kw["reference_audios"] = [ref_audio]
            if a.get("keep"):
                hold(pipe, torch.from_numpy(_load_audio(a["keep"], 48000)), a["ranges"])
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


PLAN_SYSTEM = "# Instruction\nExpand the user's input into a more detailed and specific musical description:\n\n"
PLAN_FORCE = ("duration", "language")


def plan_device():
    import torch

    if torch.cuda.is_available():
        p = torch.cuda.get_device_properties(0)
        if p.total_memory >= GPU_MIN_GB * 2 ** 30 and (p.major, p.minor) >= (7, 0):
            return "cuda", torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    return "cpu", torch.float32


def plan_prompt(tok, query: str, instrumental: bool) -> str:
    user = f"{query.strip() or 'NO USER INPUT'}\n\ninstrumental: {'true' if instrumental else 'false'}"
    msgs = [{"role": "system", "content": PLAN_SYSTEM}, {"role": "user", "content": user}]
    return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True) + "<think>\n"


def plan_parse(text: str) -> dict:
    head, _, tail = text.partition("</think>")
    meta: dict = {}
    key, buf = None, []

    def flush():
        if key and buf:
            meta[key] = " ".join(x.strip() for x in buf).strip()

    for line in head.replace("<think>", "").split("\n"):
        if line and not line[0].isspace() and ":" in line:
            flush()
            k, v = line.split(":", 1)
            key, buf = k.strip().lower(), ([v] if v.strip() else [])
        elif line[:1] in (" ", "\t") and key:
            buf.append(line)
    flush()
    lyr = re.sub(r"^\s*#\s*lyrics?\s*\n", "", tail.strip(), flags=re.I)
    lyr = re.sub(r"<\|[^|]*\|>", "", lyr).strip()
    meta["lyrics"] = lyr
    return meta


def plan_loop(model, tok, prompt: str, force: dict, max_new: int, temperature: float = 0.85, top_p: float = 0.92,
              seed: int | None = None, block=None, on_step=None, eos=None) -> str:
    import torch

    gen = torch.Generator().manual_seed(int(seed)) if seed is not None else None
    dev = next(model.parameters()).device
    ids = tok(prompt, return_tensors="pt", add_special_tokens=False)["input_ids"].to(dev)
    eos = set(eos or []) or {tok.eos_token_id}
    out_ids: list[int] = []
    text = ""
    pending = ids
    past = None
    done_force: set = set()
    think_closed = False
    with torch.inference_mode():
        for step in range(max_new):
            res = model(input_ids=pending, past_key_values=past, use_cache=True)
            past = res.past_key_values
            logits = res.logits[0, -1].float()
            if block is not None:
                logits[block[0]:block[1]] = float("-inf")
            if temperature <= 0:
                nxt = int(torch.argmax(logits))
            else:
                probs = torch.softmax(logits / temperature, dim=-1)
                sp, si = torch.sort(probs, descending=True)
                keep = torch.cumsum(sp, 0) - sp < top_p
                sp = sp * keep
                nxt = int(si[torch.multinomial(sp / sp.sum(), 1, generator=gen)])
            if nxt in eos:
                break
            out_ids.append(nxt)
            text = tok.decode(out_ids, skip_special_tokens=False)
            pending = torch.tensor([[nxt]], device=dev)
            if not think_closed:
                if "</think>" in text:
                    think_closed = True
                for k, v in force.items():
                    if k in done_force or think_closed:
                        continue
                    if re.search(r"(^|\n)" + k + r":$", text):
                        inj = f" {v}\n"
                        add = tok(inj, add_special_tokens=False)["input_ids"]
                        out_ids.extend(add)
                        text = tok.decode(out_ids, skip_special_tokens=False)
                        pending = torch.tensor([add], device=dev)
                        done_force.add(k)
                        break
            elif len(text) > 400 and _looping(text):
                break
            if on_step:
                on_step(step, text)
    return text


def _looping(text: str) -> bool:
    tail = text[-180:]
    lines = [x.strip() for x in tail.split("\n") if x.strip()]
    return len(lines) >= 6 and len(set(lines[-6:])) <= 2


def plan_model(root: str, dtype, dev: str):
    import torch
    from transformers import AutoConfig, AutoModelForCausalLM

    cfg = AutoConfig.from_pretrained(root)
    model = AutoModelForCausalLM.from_config(cfg, torch_dtype=dtype)
    own = model.state_dict()
    for f in sorted(Path(root).glob("*.safetensors")):
        st = StFile(f)
        for k in st.keys():
            name = k if k in own else ("model." + k if "model." + k in own else None)
            if name is None:
                continue
            with torch.no_grad():
                own[name].copy_(st.get_tensor(k).to(own[name].dtype))
    model.tie_weights()
    return model.to(dev).eval()


def plan(a: dict) -> dict:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    root = a["models"]
    dev, dtype = plan_device()
    if dev == "cpu":
        try:
            torch.set_num_threads(max(1, min(8, (os.cpu_count() or 4) // 2 or 1)))
        except Exception:
            pass
    say(0.03)
    tok = AutoTokenizer.from_pretrained(root)
    model = plan_model(root, dtype, dev)
    say(0.15)
    lo = tok.convert_tokens_to_ids("<|audio_code_0|>")
    block = (lo, model.config.vocab_size) if isinstance(lo, int) and 0 < lo < model.config.vocab_size else None
    force = {}
    if a.get("duration"):
        force["duration"] = int(a["duration"])
    lang = (a.get("lang") or "").strip()
    if lang and lang != "unknown" and not a.get("instrumental"):
        force["language"] = lang
    dur = int(a.get("duration") or 120)
    cot = bool(a.get("cot_only"))
    max_new = 260 if a.get("instrumental") or cot else int(min(1600, 320 + dur * 6))
    eos = [tok.eos_token_id] + [t for t in (tok.convert_tokens_to_ids("<|im_end|>"),) if isinstance(t, int)]
    if cot:
        end = tok.convert_tokens_to_ids("</think>")
        if isinstance(end, int) and end != tok.unk_token_id:
            eos.append(end)
    tries = 1 if cot else int(a.get("tries") or (2 if lang == "uk" else 1))
    best = None
    for k in range(tries):
        seed = a.get("seed")
        seed = None if seed in (None, "") else int(seed) + k
        text = plan_loop(model, tok, plan_prompt(tok, a.get("query") or "", bool(a.get("instrumental"))), force, max_new,
                         float(a.get("temperature") or 0.85), 0.92, seed, block,
                         on_step=lambda i, t: say(0.15 + 0.8 * (k + min(1.0, i / max_new)) / tries) if i % 8 == 0 else None, eos=eos)
        meta = plan_parse(text)
        bad = lang == "uk" and bool(re.search(r"[ыэъё]", meta.get("lyrics", ""), re.I))
        best = meta
        if not bad:
            break
        best["mixed_lang"] = True
    say(1.0)
    return best or {}


COMPOSE_SYSTEM = "# Instruction\nGenerate audio semantic tokens based on the given conditions:\n\n"
CODES = 64000
HEAD_STEP = 16384


def light_composer(root: str, say_part=None):
    import warnings

    import torch
    from transformers import AutoConfig, AutoModelForCausalLM

    warnings.filterwarnings("ignore")
    files = [StFile(f) for f in sorted(Path(root).glob("*.safetensors"))]
    where = {k: f for f in files for k in f.keys()}
    cut = "" if any(k.startswith("model.") for k in where) else "model."

    def load(name, dtype=torch.float32):
        name = name[len(cut):] if cut else name
        return where[name].get_tensor(name).to(dtype)

    def pack(mod):
        return torch.ao.quantization.quantize_dynamic(mod, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)

    def fill(mod, name):
        for n, _ in list(mod.named_parameters()):
            *path, last = n.split(".")
            at = mod
            for x in path:
                at = getattr(at, x)
            at._parameters[last] = torch.nn.Parameter(load(f"{name}.{n}"), requires_grad=False)

    class Words(torch.nn.Module):
        def __init__(self, w):
            super().__init__()
            self.w = w

        def forward(self, ids):
            return self.w[ids].to(torch.float32)

    class Head(torch.nn.Module):
        def __init__(self, parts):
            super().__init__()
            self.parts = torch.nn.ModuleList(parts)

        def forward(self, x):
            x = x[:, -1:]
            return torch.cat([p(x) for p in self.parts], -1)

    cfg = AutoConfig.from_pretrained(root)
    with torch.device("meta"):
        model = AutoModelForCausalLM.from_config(cfg)
    words = load("model.embed_tokens.weight", torch.bfloat16)
    parts = []
    for a in range(0, words.shape[0], HEAD_STEP):
        w = words[a:a + HEAD_STEP].to(torch.float32)
        lin = torch.nn.Linear(w.shape[1], w.shape[0], bias=False, device="meta")
        lin._parameters["weight"] = torch.nn.Parameter(w, requires_grad=False)
        parts.append(pack(torch.nn.Sequential(lin))[0])
        del w, lin
        give_back()
    model.lm_head = Head(parts)
    model.model.embed_tokens = Words(words)
    layers = model.model.layers
    for i in range(len(layers)):
        fill(layers[i], f"model.layers.{i}")
        pack(layers[i])
        give_back()
        if say_part:
            say_part((i + 1) / len(layers))
    fill(model.model.norm, "model.norm")
    model.model.rotary_emb = type(model.model.rotary_emb)(config=cfg)
    return model.eval()


def two_minds(model, tok, yes: str, no: str, gen, most: int, only=None, ban=None, stop=(), after=None, cfg: float = 2.0, temperature: float = 0.85, top_p: float = 0.9, tick=None) -> list[int]:
    import torch

    dev = next(iter(model.model.norm.parameters())).device
    ids = [tok(x, add_special_tokens=False)["input_ids"] for x in (yes, no)]
    size = max(len(x) for x in ids)
    fill = tok.pad_token_id or 0
    feed = torch.tensor([[fill] * (size - len(x)) + x for x in ids], device=dev)
    mask = torch.tensor([[0] * (size - len(x)) + [1] * len(x) for x in ids], device=dev)
    place = (mask.cumsum(-1) - 1).clamp(min=0)
    past, out = None, []
    with torch.inference_mode():
        while len(out) < most:
            r = model(input_ids=feed, attention_mask=mask, position_ids=place, past_key_values=past, use_cache=True)
            past = r.past_key_values
            a, b = r.logits[:, -1].float()
            logits = b + cfg * (a - b)
            if only:
                keep = logits[only[0]:only[1]].clone()
                logits = torch.full_like(logits, -1e9)
                logits[only[0]:only[1]] = keep
            if ban:
                logits[ban[0]:ban[1]] = -1e9
            probs = torch.softmax(logits / temperature, -1)
            vals, order = torch.sort(probs, descending=True)
            vals = vals * ((torch.cumsum(vals, 0) - vals) < top_p)
            nxt = int(order[torch.multinomial((vals / vals.sum()).cpu(), 1, generator=gen)])
            out.append(nxt)
            if tick and len(out) % 8 == 0:
                tick(len(out) / most)
            if nxt in stop:
                break
            more = [nxt] + (after(out) if after else [])
            out += more[1:]
            feed = torch.tensor([more, more], device=dev)
            mask = torch.cat([mask, torch.ones((2, len(more)), dtype=mask.dtype, device=dev)], -1)
            place = place[:, -1:] + torch.arange(1, len(more) + 1, device=dev)[None]
    return out


def compose(a: dict) -> dict:
    import torch
    from transformers import AutoTokenizer

    root = a["models"]
    if not torch.cuda.is_available():
        try:
            torch.set_num_threads(max(2, min(8, (os.cpu_count() or 4) // 2)))
        except Exception:
            pass
    say(0.02)
    tok = AutoTokenizer.from_pretrained(root)
    if a.get("full"):
        dev, dtype = plan_device()
        model = plan_model(root, dtype, dev)
    else:
        model = light_composer(root, lambda f: say(0.02 + 0.28 * f))
    lo = tok.convert_tokens_to_ids("<|audio_code_0|>")
    end = tok.convert_tokens_to_ids("</think>")
    seconds = int(a["seconds"])
    seed = int(a["seed"])
    gen = torch.Generator().manual_seed(seed)
    caption, words = str(a["caption"]), str(a.get("lyrics") or "[Instrumental]")

    def chat(text):
        return tok.apply_chat_template([{"role": "system", "content": COMPOSE_SYSTEM}, {"role": "user", "content": text}], tokenize=False, add_generation_prompt=True)

    ask = f"# Caption\n{caption}\n\n# Lyric\n{words}\n"
    force = {"duration": f" {seconds}\n", **{k: f" {a[k]}\n" for k in ("bpm", "keyscale") if a.get(k)}}
    if a.get("opening"):
        force["caption"] = " " + str(a["opening"]).strip()

    def after(out):
        text = tok.decode(out[-12:])
        for k in list(force):
            if text.endswith(k + ":"):
                return tok(force.pop(k), add_special_tokens=False)["input_ids"]
        return []

    text = tok.decode(two_minds(model, tok, chat(ask), chat(f"# Lyric\n{words}\n"), gen, 380, ban=(lo, lo + CODES), stop=(end,), after=after, tick=lambda f: say(0.3 + 0.2 * f)))
    got = {k: v for k, v in plan_parse(text if "</think>" in text else text + "</think>").items() if k in ("bpm", "caption", "keyscale", "timesignature")}
    got["duration"] = str(seconds)
    got["caption"] = re.sub(r"\s+", " ", got.get("caption") or caption).strip()[:1100]
    if a.get("bpm"):
        got["bpm"] = str(a["bpm"])
    bpm = re.search(r"\d+", str(got.get("bpm") or ""))
    got["bpm"] = str(max(40, min(220, int(bpm.group(0))))) if bpm else "120"
    got["timesignature"] = "4"
    tone = re.match(r"\s*([A-G][#b♯♭]?) (major|minor)", str(a.get("keyscale") or got.get("keyscale") or ""))
    got["keyscale"] = f"{tone.group(1)} {tone.group(2)}" if tone else ""
    body = [f"bpm: {got['bpm']}", "caption: " + json.dumps(got["caption"], ensure_ascii=False) if re.search(r":\s|#|^['\"]", got["caption"]) else "caption: " + got["caption"], f"duration: {seconds}"]
    if got["keyscale"]:
        body.append("keyscale: " + got["keyscale"])
    body += ["language: unknown", f"timesignature: {got['timesignature']}"]
    think = "<think>\n" + "\n".join(body) + "\n</think>\n\n"
    codes = two_minds(model, tok, chat(ask) + think, chat("NO USER INPUT") + "<think>\n\n</think>\n\n", gen, 5 * seconds, only=(lo, lo + CODES), tick=lambda f: say(0.5 + 0.5 * f))
    say(1.0)
    return {"plan": got, "codes": [c - lo for c in codes]}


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


def ear(a: dict) -> dict:
    import numpy as np
    import torch
    from audiobox_aesthetics.model.aes import AesMultiOutput
    from safetensors.torch import load_file

    root = a["model"]
    with open(os.path.join(root, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    net = AesMultiOutput(**cfg)
    net.load_state_dict(load_file(os.path.join(root, "model.safetensors")))
    net.eval()
    norm = cfg["target_transform"]
    names = {"joy": "CE", "useful": "CU", "clean": "PQ"}
    size = 160000
    files = a.get("files") or []
    out = {}
    for i, name in enumerate(files):
        y = _load_audio(name, 16000, mono=True)[0]
        parts = [y[k:k + size] for k in range(0, max(1, y.size), size)]
        parts = [p for p in parts if p.size > size // 2] or parts[:1]
        rows = []
        for p in parts[:24]:
            x = np.zeros(size, "float32")
            x[:p.size] = p
            mask = np.zeros(size, bool)
            mask[:p.size] = True
            with torch.inference_mode():
                r = net({"wav": torch.from_numpy(x)[None, None], "mask": torch.from_numpy(mask)[None, None]})
            rows.append([float(r[k].reshape(-1)[0]) * norm[k]["std"] + norm[k]["mean"] for k in names.values()])
        out[name] = {k: round(float(v), 3) for k, v in zip(names, np.mean(rows, 0))}
        say((i + 1) / max(1, len(files)))
    return {"scores": out}


def styles(a: dict) -> dict:
    import numpy as np
    import torch
    from transformers import ASTFeatureExtractor, ASTForAudioClassification

    net = ASTForAudioClassification.from_pretrained(a["model"]).eval()
    prep = ASTFeatureExtractor.from_pretrained(a["model"])
    ids = {v: int(k) for k, v in net.config.id2label.items()}
    want = [x for x in a.get("labels") or [] if x in ids]
    size = 163840
    files = a.get("files") or []
    out = {}
    for i, name in enumerate(files):
        y = _load_audio(name, 16000, mono=True)[0]
        parts = [y[k:k + size] for k in range(0, max(1, y.size - size // 2), size)][:12] or [y]
        rows = []
        for p in parts:
            with torch.inference_mode():
                rows.append(torch.sigmoid(net(**prep(p, sampling_rate=16000, return_tensors="pt")).logits)[0].numpy())
        v = np.mean(rows, 0)
        out[name] = {x: round(float(v[ids[x]]), 4) for x in want}
        say((i + 1) / max(1, len(files)))
    return {"scores": out}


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


TASKS = {"probe": probe, "fetch": fetch, "song": song, "plan": plan, "compose": compose, "clap_index": clap_index, "ear": ear, "styles": styles, "clap_text": clap_text, "clap_tags": clap_tags, "accomp": accomp}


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
