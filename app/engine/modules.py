from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

_IMP_LOCK = threading.Lock()


def refresh_imports() -> None:
    with _IMP_LOCK:
        for _ in range(3):
            try:
                importlib.invalidate_caches()
                return
            except (KeyError, RuntimeError):
                continue

TORCH = "2.6.0"
DEMUCS = "demucs==4.0.1"
STATE: dict = {"running": False, "progress": 0.0, "stage": "", "error": None, "done": False, "log": []}
_LOCK = threading.Lock()
_CHECK_LOCK = threading.Lock()
CHECK: dict = {"stamp": None, "ok": False, "out": "", "info": {}, "busy": False}
VC = {"tried": False}
PROBE = ("import json, torch, torchaudio\n"
         "d = {'v': torch.__version__, 'cuda': False, 'gpu_ok': False, 'name': '', 'mps': False}\n"
         "if torch.cuda.is_available():\n"
         "    p = torch.cuda.get_device_properties(0)\n"
         "    d.update(cuda=True, name=p.name, gpu_ok=p.total_memory >= 5.5 * 2 ** 30 and (p.major, p.minor) >= (7, 0))\n"
         "m = getattr(torch.backends, 'mps', None)\n"
         "if m is not None and m.is_available():\n"
         "    d.update(mps=True, gpu_ok=True)\n"
         "print('IBOK' + json.dumps(d))\n")


def _spec_dir(name: str) -> Path | None:
    from importlib.util import find_spec

    try:
        s = find_spec(name)
    except Exception:
        return None
    if s is None or not s.origin or s.origin in ("built-in", "frozen"):
        return None
    return Path(s.origin).parent


def present() -> bool:
    refresh_imports()
    return _spec_dir("torch") is not None and _spec_dir("torchaudio") is not None


def _stamp() -> str | None:
    refresh_imports()
    parts = []
    for name in ("torch", "torchaudio"):
        d = _spec_dir(name)
        if d is None:
            return None
        try:
            parts.append(f"{d}:{d.stat().st_mtime_ns}:{(d / 'lib').stat().st_mtime_ns if (d / 'lib').exists() else 0}")
        except OSError:
            return None
    try:
        from importlib.metadata import version

        parts.append(version("torch") + "/" + version("torchaudio"))
    except Exception:
        pass
    return "|".join(parts)


def _probe() -> bool:
    st = _stamp()
    if st is None:
        CHECK.update(stamp=None, ok=False, out="", info={})
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    info, ok, out = {}, False, ""
    try:
        r = subprocess.run([sys.executable, "-c", PROBE], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                           creationflags=flags, env=dict(os.environ, PYTHONUTF8="1"))
        out = (r.stdout or "") + (r.stderr or "")
        for line in (r.stdout or "").splitlines():
            if line.startswith("IBOK"):
                info = json.loads(line[4:])
                ok = r.returncode == 0
    except Exception as e:
        out = str(e)
    CHECK.update(stamp=st, ok=ok, out=out[-3000:], info=info)
    return ok


def engine_check(wait: bool = True, force: bool = False) -> bool:
    if STATE["running"]:
        return False
    st = _stamp()
    if st is None:
        CHECK.update(stamp=None, ok=False, out="", info={})
        return False
    if not force and CHECK["stamp"] == st:
        return CHECK["ok"]
    if not wait:
        if not CHECK["busy"]:
            CHECK["busy"] = True

            def bg():
                try:
                    with _CHECK_LOCK:
                        if CHECK["stamp"] != _stamp():
                            _probe()
                finally:
                    CHECK["busy"] = False

            threading.Thread(target=bg, daemon=True).start()
        return False
    with _CHECK_LOCK:
        if force or CHECK["stamp"] != st:
            _probe()
        return CHECK["ok"]


def engine_bad() -> bool:
    st = _stamp()
    if st is None:
        return True
    if CHECK["stamp"] != st:
        engine_check(wait=False)
        return False
    return not CHECK["ok"]


def engine_info() -> dict:
    return dict(CHECK["info"]) if CHECK["ok"] else {}


def reason() -> str:
    lines = [x.strip() for x in CHECK["out"].splitlines() if x.strip()]
    for x in reversed(lines):
        if "Error" in x or "error" in x:
            return x[-300:]
    return lines[-1][-300:] if lines else "невідома причина"


def ensure_engine(progress=None, log=None):
    said = False
    while STATE["running"]:
        if not said and log:
            log("Обчислювальний рушій ще встановлюється — продовжу, щойно він буде готовий…")
            said = True
        if progress:
            progress(0)
        time.sleep(1)
    if engine_check(wait=True):
        return
    if not present():
        raise RuntimeError("Обчислювальний рушій не встановлено. Встановіть його: Налаштування → Розбір пісні.")
    if log:
        log("Обчислювальний рушій не запускається — лагоджу його (це роблю один раз)…")
    th = threading.Thread(target=install_separation, args=(None,), daemon=True)
    th.start()
    time.sleep(0.2)
    while th.is_alive() or STATE["running"]:
        if progress:
            progress(0)
        time.sleep(1)
    if not engine_check(wait=True, force=True):
        raise RuntimeError("Обчислювальний рушій не запускається: " + reason() + ". Надішліть звіт про помилку — ми розберемося.")


def _torch_spec(use_gpu: bool):
    if sys.platform == "darwin":
        return [f"torch=={TORCH}", f"torchaudio=={TORCH}"], []
    if use_gpu:
        return [f"torch=={TORCH}+cu124", f"torchaudio=={TORCH}+cu124"], ["--index-url", "https://download.pytorch.org/whl/cu124"]
    return [f"torch=={TORCH}+cpu", f"torchaudio=={TORCH}+cpu"], ["--index-url", "https://download.pytorch.org/whl/cpu"]


def _installed_variant() -> bool | None:
    try:
        from importlib.metadata import version

        v = version("torch")
    except Exception:
        return None
    return "+cu" in v


def _vc_redist() -> bool:
    if sys.platform != "win32" or VC["tried"]:
        return False
    VC["tried"] = True
    import platform
    import tempfile
    import urllib.request

    STATE["stage"] = "Встановлюю системні бібліотеки Microsoft Visual C++"
    arch = "arm64" if platform.machine().upper() == "ARM64" else "x64"
    dst = Path(tempfile.gettempdir()) / f"inkbeat_vc_redist.{arch}.exe"
    try:
        from .extra_models import _ctx

        with urllib.request.urlopen(f"https://aka.ms/vs/17/release/vc_redist.{arch}.exe", timeout=120, context=_ctx()) as r, open(dst, "wb") as f:
            shutil.copyfileobj(r, f)
        path = str(dst).replace("'", "''")
        ps = f"$p = Start-Process -FilePath '{path}' -ArgumentList '/install','/quiet','/norestart' -Verb RunAs -Wait -PassThru; exit $p.ExitCode"
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True, timeout=900,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode in (0, 1638, 3010)
    except Exception:
        return False
    finally:
        try:
            dst.unlink()
        except OSError:
            pass


def _repair(base, use_gpu: bool):
    if _probe():
        return
    if sys.platform == "win32" and "Visual C++" in CHECK["out"] and _vc_redist() and _probe():
        return
    variant = _installed_variant()
    spec, extra = _torch_spec(use_gpu if variant is None else variant)
    pip = [sys.executable, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]
    tries = [base + ["--reinstall", "--no-deps"] + spec + extra] if base[0] != sys.executable else []
    tries.append(pip + ["--force-reinstall", "--no-deps", "--no-cache-dir"] + spec + extra)
    for args in tries:
        try:
            _run(args, 0.86, 0.95, "Лагоджу обчислювальний рушій", 300)
            break
        except Exception:
            continue
    if _probe():
        return
    if sys.platform == "win32" and "DLL load failed" in CHECK["out"] and _vc_redist() and _probe():
        return
    raise RuntimeError("Обчислювальний рушій не запускається: " + reason())


def status() -> dict:
    refresh_imports()
    have_torch = present()
    have_demucs = _spec_dir("demucs") is not None
    model = False
    try:
        hub = Path(os.environ.get("TORCH_HOME") or Path.home() / ".cache" / "torch") / "hub" / "checkpoints"
        model = any(hub.glob("*.th")) if hub.exists() else False
    except Exception:
        pass
    return {"torch": have_torch, "demucs": have_demucs, "model": model, "ready": have_torch and have_demucs and not STATE["running"] and not engine_bad(),
            "running": STATE["running"], "progress": STATE["progress"], "stage": STATE["stage"], "error": STATE["error"],
            "gpu": has_nvidia(), "platform": sys.platform}


def has_nvidia() -> bool:
    if sys.platform == "darwin":
        return False
    if shutil.which("nvidia-smi"):
        try:
            r = subprocess.run(["nvidia-smi", "-L"], capture_output=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return r.returncode == 0
        except Exception:
            return False
    return sys.platform == "win32" and Path(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "nvidia-smi.exe").exists()


def _installer():
    root = Path(sys.executable).resolve().parent
    for cand in (root / "uv.exe", root / "uv", root / "Scripts" / "uv.exe"):
        if cand.exists():
            return [str(cand), "pip", "install", "--python", sys.executable]
    uv = shutil.which("uv")
    if uv and os.environ.get("INKBEAT_NO_UV") != "1":
        return [uv, "pip", "install", "--python", sys.executable]
    return [sys.executable, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]


def _run(args, lo, hi, label, expect_s):
    STATE["stage"] = label
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ, PYTHONUTF8="1", PIP_DEFAULT_TIMEOUT="120", PIP_RETRIES="10")
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                         creationflags=flags, env=env)
    t0 = time.time()
    tail = []

    def creep():
        while p.poll() is None:
            f = 1 - pow(2.718, -(time.time() - t0) / max(5.0, expect_s))
            STATE["progress"] = max(STATE["progress"], lo + (hi - lo) * min(0.97, f))
            time.sleep(0.5)

    th = threading.Thread(target=creep, daemon=True)
    th.start()
    for line in p.stdout:
        line = line.rstrip()
        if not line:
            continue
        tail.append(line)
        del tail[:-40]
        m = re.search(r"(Downloading|Collecting|Installing|Prepared|Installed|Downloaded)\s+(\S+)", line)
        if m:
            STATE["stage"] = f"{label}: {m.group(2)[:60]}"
    p.wait()
    STATE["log"] = tail
    if p.returncode != 0:
        raise RuntimeError("\n".join(tail[-6:]) or f"код {p.returncode}")
    STATE["progress"] = hi


def install_separation(gpu: bool | None = None):
    with _LOCK:
        if STATE["running"]:
            return
        STATE.update(running=True, progress=0.01, stage="Готую встановлення…", error=None, done=False)
    try:
        st = status()
        use_gpu = st["gpu"] if gpu is None else bool(gpu)
        base = _installer()
        if not st["torch"]:
            spec, extra = _torch_spec(use_gpu)
            try:
                _run(base + spec + extra, 0.02, 0.7, "Обчислювальний рушій", 600 if use_gpu else 150)
            except Exception:
                if base[0] != sys.executable:
                    base = [sys.executable, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]
                    _run(base + spec + extra, 0.02, 0.7, "Обчислювальний рушій", 600 if use_gpu else 200)
                else:
                    try:
                        if not use_gpu:
                            raise RuntimeError("cpu index")
                        _run(base + [f"torch=={TORCH}+cpu", f"torchaudio=={TORCH}+cpu", "--index-url", "https://download.pytorch.org/whl/cpu"],
                             0.02, 0.7, "Обчислювальний рушій", 200)
                    except Exception:
                        _run(base + [f"torch=={TORCH}", f"torchaudio=={TORCH}"], 0.02, 0.7, "Обчислювальний рушій", 800)
        STATE["progress"] = max(STATE["progress"], 0.7)
        if not status()["demucs"]:
            _run(base + [DEMUCS], 0.7, 0.85, "Модуль розділення", 60)
        refresh_imports()
        _repair(base, use_gpu)
        _run([sys.executable, "-c", "from demucs.pretrained import get_model; get_model('htdemucs_6s'); print('ok')"], 0.95, 1.0,
             "Модель розділення", 90)
        STATE.update(progress=1.0, stage="Готово", done=True)
        try:
            from . import extra_models

            extra_models.auto_start(False)
        except Exception:
            pass
    except Exception as e:
        STATE["error"] = str(e)[-600:]
        STATE["stage"] = "Помилка"
    finally:
        STATE["running"] = False
        CHECK["stamp"] = None


def start(gpu: bool | None = None) -> dict:
    if not STATE["running"]:
        threading.Thread(target=install_separation, args=(gpu,), daemon=True).start()
        time.sleep(0.05)
    return status()
