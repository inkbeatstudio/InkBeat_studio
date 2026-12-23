from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from importlib import metadata
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
ALWAYS_SHARED = {"torch", "torchvision", "torchaudio", "triton", "numpy", "scipy", "filelock", "setuptools", "sympy", "mpmath", "networkx",
                 "jinja2", "markupsafe", "fsspec", "typing-extensions", "pip", "wheel", "certifi", "soundfile", "librosa", "numba", "llvmlite"}
_LOCKS: dict[str, threading.Lock] = {}


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def base() -> Path:
    from .extra_models import folder

    d = folder() / "envs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def env_dir(key: str) -> Path:
    return base() / key


def ready(key: str) -> bool:
    return (env_dir(key) / "inkbeat_env.json").exists()


def _uv() -> str | None:
    from .modules import _installer

    head = _installer()
    return head[0] if head and head[0] != sys.executable else None


def _installed() -> dict[str, str]:
    out = {}
    for d in metadata.distributions():
        try:
            out[_norm(d.metadata["Name"])] = d.version
        except Exception:
            continue
    return out


TORCH_TIED = ("torchvision", "torchaudio")


def _torch_local(have: dict) -> str:
    v = have.get("torch") or ""
    return v.split("+", 1)[1] if "+" in v else ""


def _torch_pin(have: dict) -> tuple[list[str], list[str]]:
    v = have.get("torch")
    if not v:
        return [], []
    return [f"torch=={v.split('+', 1)[0]}"], []


def _run(cmd: list[str], timeout: float = 3600, env: dict | None = None) -> str:
    e = dict(os.environ, PYTHONUTF8="1", PIP_DEFAULT_TIMEOUT="120", PIP_DISABLE_PIP_VERSION_CHECK="1")
    if env:
        e.update(env)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=_flags(), env=e, timeout=timeout)
    if r.returncode != 0:
        out = r.stdout + "\n" + r.stderr
        tail = [x for x in out.strip().splitlines() if x.strip()]
        if "ResolutionImpossible" in out or "No solution found" in out or "conflict" in out.lower():
            raise RuntimeError("Не вдалося підібрати сумісні версії пакетів для цього модуля. Оновіть InkBeat і спробуйте ще раз.")
        if any(w in out for w in ("Could not fetch", "ConnectionError", "Failed to fetch", "timed out", "Network")):
            raise RuntimeError("Немає зв'язку із сервером пакетів. Перевірте інтернет і спробуйте ще раз.")
        raise RuntimeError((tail[-1] if tail else "встановлення не вдалося")[-300:])
    return r.stdout


def resolve(specs: list[str]) -> list[tuple[str, str, str]]:
    have = _installed()
    pins, extra = _torch_pin(have)
    try:
        return _resolve(list(specs) + pins, extra)
    except RuntimeError:
        if not pins:
            raise
        return _resolve(list(specs), extra)


def _resolve(reqs: list[str], extra: list[str]) -> list[tuple[str, str, str]]:
    uv = _uv()
    rows: list[tuple[str, str, str]] = []
    with tempfile.TemporaryDirectory() as td:
        req = Path(td) / "req.txt"
        req.write_text("\n".join(reqs) + "\n", encoding="utf-8")
        if uv:
            out = _run([uv, "pip", "compile", str(req), "--python", sys.executable, "--no-header", "--no-annotate", "--quiet", *extra])
            for line in out.splitlines():
                line = line.split("#", 1)[0].strip()
                if not line or line.startswith("-"):
                    continue
                if " @ " in line:
                    name, url = line.split(" @ ", 1)
                    rows.append((_norm(name.split("[")[0]), "", url.strip()))
                elif "==" in line:
                    name, ver = line.split("==", 1)
                    rows.append((_norm(name.split("[")[0]), ver.split(";")[0].strip(), ""))
        else:
            rep = Path(td) / "report.json"
            _run([sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet", "--report", str(rep), "-r", str(req), *extra])
            for it in json.loads(rep.read_text(encoding="utf-8")).get("install", []):
                name = _norm(it["metadata"]["name"])
                info = it.get("download_info") or {}
                direct = it.get("is_direct") and info.get("url")
                rows.append((name, "" if direct else it["metadata"]["version"], info.get("url", "") if direct else ""))
    return rows


def plan(rows: list[tuple[str, str, str]], have: dict | None = None) -> list[str]:
    have = _installed() if have is None else have
    todo = []
    torch_here = "torch" in have
    for name, ver, url in rows:
        cur = have.get(name)
        if torch_here and (name in ("torch", "triton") or name.startswith(("nvidia-", "cuda-"))):
            continue
        if cur is not None and (name in ALWAYS_SHARED or cur.split("+")[0] == ver.split("+")[0]):
            continue
        todo.append(f"{name} @ {url}" if url else f"{name}=={ver}")
    return todo


def install(key: str, specs: list[str], progress=None, bare: list[str] | None = None) -> Path:
    lock = _LOCKS.setdefault(key, threading.Lock())
    with lock:
        d = env_dir(key)
        mark = d / "inkbeat_env.json"
        want = list(specs) + [f"bare:{b}" for b in bare or []]
        if mark.exists() and json.loads(mark.read_text(encoding="utf-8")).get("specs") == (want if bare else specs):
            return d
        if progress:
            progress(0.05)
        todo = plan(resolve(specs))
        if progress:
            progress(0.25)
        tmp = d.with_name(d.name + ".new")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        uv = _uv()
        cmd = ([uv, "pip", "install", "--python", sys.executable, "--target", str(tmp), "--no-deps", "--quiet"] if uv
               else [sys.executable, "-m", "pip", "install", "--target", str(tmp), "--no-deps", "--quiet", "--no-warn-script-location"])
        if todo:
            have = _installed()
            local = _torch_local(have)
            tied = [t for t in todo if t.split("==")[0] in TORCH_TIED]
            rest = [t for t in todo if t not in tied]
            if rest:
                _run(cmd + rest)
            for t in tied:
                if local:
                    try:
                        _run(cmd + [f"{t}+{local}", "--index-url", f"https://download.pytorch.org/whl/{local}"])
                        continue
                    except RuntimeError:
                        pass
                _run(cmd + [t])
        if bare:
            _run(cmd + list(bare))
        (tmp / "inkbeat_env.json").write_text(json.dumps({"specs": want if bare else specs, "installed": todo + list(bare or []), "time": time.time()}, ensure_ascii=False), encoding="utf-8")
        shutil.rmtree(d, ignore_errors=True)
        tmp.replace(d)
        if progress:
            progress(1.0)
        return d


def remove(key: str):
    shutil.rmtree(env_dir(key), ignore_errors=True)


class CrashError(RuntimeError):
    def __init__(self, msg: str, stage: str = ""):
        super().__init__(msg)
        self.stage = stage


BOOT = ("import sys,json,faulthandler\n"
        "faulthandler.enable(file=sys.stderr, all_threads=False)\n"
        "sys.path[:0]=[{env!r},{root!r}]\n"
        "from app.engine.sidework import main\n"
        "main()\n")


def run(key: str, task: str, args: dict, progress=None, timeout: float = 6 * 3600, env: dict | None = None) -> dict:
    if not ready(key):
        raise RuntimeError("Модуль ще не встановлено.")
    code = BOOT.format(env=str(env_dir(key)), root=str(ROOT_DIR))
    e = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false", HF_HUB_DISABLE_TELEMETRY="1")
    if env:
        e.update(env)
    p = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", creationflags=_flags(), env=e, cwd=str(ROOT_DIR))
    err: list[str] = []
    stage = [""]

    def drain():
        for line in p.stderr:
            if line.startswith("plan "):
                stage[0] = line[5:].strip()
            err.append(line.rstrip())
            del err[:-40]

    threading.Thread(target=drain, daemon=True).start()
    p.stdin.write(json.dumps({"task": task, "args": args}, ensure_ascii=False))
    p.stdin.close()
    result = None
    t0 = time.time()
    for line in p.stdout:
        if line.startswith("@@P "):
            try:
                if progress:
                    progress(min(1.0, max(0.0, float(line[4:]))))
            except ValueError:
                pass
        elif line.startswith("@@R "):
            result = json.loads(line[4:])
        if time.time() - t0 > timeout:
            p.kill()
            raise RuntimeError("Обробка триває задовго й була зупинена.")
    p.wait()
    if result is None:
        noise = re.compile(r'^\s*(File "|Fatal Python error|Current thread|Thread 0x|Windows fatal exception|Stack \(most recent|Extension modules:|<no Python frame>)')
        try:
            log = Path.home() / ".inkbeat" / "logs"
            log.mkdir(parents=True, exist_ok=True)
            (log / f"crash-{key}.log").write_text(time.strftime("%Y-%m-%d %H:%M:%S ") + f"{task} exit={p.returncode}\n" + "".join(x if x.endswith("\n") else x + "\n" for x in err[-200:]), encoding="utf-8")
        except Exception:
            pass
        tail = [x for x in err if x.strip() and not x.startswith("plan ") and not noise.match(x)]
        code = p.returncode
        hint = f" (код {code & 0xFFFFFFFF:#x})" if code else ""
        low = " ".join(tail).lower()
        if any(w in low for w in ("1455", "paging file", "memoryerror", "bad_alloc", "out of memory", "not enough memory")) or (code or 0) & 0xFFFFFFFF in (0xC0000017, 0xC000012D, 0xE06D7363, 0xC0000409) or code in (-9, 137):
            raise CrashError("Процес закрився через нестачу пам'яті" + hint + ".", stage[0])
        raise CrashError(("Обробка несподівано зупинилась" + hint + ". ") + (tail[-1][-240:] if tail else ""), stage[0])
    if result.get("error"):
        if "пам'яті" in result["error"]:
            raise CrashError(result["error"], stage[0])
        raise RuntimeError(result["error"])
    return result


def run_cli(key: str, code: str, argv: list[str], progress=None, cwd: str | None = None, env: dict | None = None,
            expect: float = 600.0, timeout: float = 6 * 3600) -> list[str]:
    if not ready(key):
        raise RuntimeError("Модуль ще не встановлено.")
    e = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false", HF_HUB_DISABLE_TELEMETRY="1",
             PYTHONPATH=str(env_dir(key)), PYTHONNOUSERSITE="1")
    if env:
        e.update(env)
    head = f"import sys as _s, site as _t\n_e = {str(env_dir(key))!r}\n_t.addsitedir(_e)\n_s.path[:] = [_e] + [x for x in _s.path if x != _e]\ndel _s, _t, _e\n"
    p = subprocess.Popen([sys.executable, "-c", head + code, *argv], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace", creationflags=_flags(), env=e, cwd=cwd or str(env_dir(key)))
    out: list[str] = []
    done = threading.Event()
    t0 = time.time()

    def tick():
        import math

        while not done.wait(1.0):
            if progress:
                progress(min(0.95, 1 - math.exp(-(time.time() - t0) / max(30.0, expect))))
            if time.time() - t0 > timeout:
                p.kill()

    threading.Thread(target=tick, daemon=True).start()
    try:
        for line in p.stdout:
            out.append(line.rstrip())
            del out[:-200]
        p.wait()
    finally:
        done.set()
    if p.returncode != 0:
        try:
            log = Path.home() / ".inkbeat" / "logs"
            log.mkdir(parents=True, exist_ok=True)
            (log / f"crash-{key}.log").write_text(time.strftime("%Y-%m-%d %H:%M:%S ") + f"exit={p.returncode}\n" + "\n".join(out[-200:]) + "\n", encoding="utf-8")
        except Exception:
            pass
        low = " ".join(out[-40:]).lower()
        code_ = (p.returncode or 0) & 0xFFFFFFFF
        if any(w in low for w in ("1455", "paging file", "memoryerror", "bad_alloc", "out of memory", "not enough memory")) or code_ in (0xC0000017, 0xC000012D, 0xE06D7363, 0xC0000409) or p.returncode in (-9, 137):
            raise CrashError("Процес закрився через нестачу пам'яті. Закрийте інші програми й спробуйте ще раз.")
        tail = [x for x in out if x.strip() and not x.startswith(("  File ", "Traceback"))]
        raise CrashError("Обробка несподівано зупинилась. " + (tail[-1][-240:] if tail else f"(код {code_:#x})"))
    if progress:
        progress(1.0)
    return out
