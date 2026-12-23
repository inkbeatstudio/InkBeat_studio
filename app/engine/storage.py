from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path

KINDS = {"library": "InkBeat Library", "models": "InkBeat Models"}
_LOCK = threading.Lock()


def _cfg() -> Path:
    d = Path.home() / ".inkbeat"
    d.mkdir(parents=True, exist_ok=True)
    return d / "storage.json"


def config() -> dict:
    try:
        data = json.loads(_cfg().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data: dict):
    tmp = _cfg().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _cfg())


def default_models() -> Path:
    return Path(os.environ.get("INKBEAT_DEFAULT_TORCH_HOME") or (Path.home() / ".cache" / "torch"))


def default_library() -> Path:
    from .project import workspace

    return workspace() / "_library"


APP_DIR = Path(__file__).resolve().parents[2]
WINDOWS = os.name == "nt"


def app_home() -> Path | None:
    if not WINDOWS or os.environ.get("INKBEAT_NO_APP_HOME"):
        return None
    d = APP_DIR / "data"
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / ".inkbeat_write_test"
        t.write_bytes(b"ok")
        t.unlink()
        return d
    except OSError:
        return None


def _has_files(p: Path) -> bool:
    try:
        return p.is_dir() and any(f.is_file() for f in p.rglob("*"))
    except OSError:
        return False


def _old_content(kind: str) -> bool:
    if kind == "models":
        m = default_models()
        return _has_files(m / "inkbeat") or _has_files(m / "hub")
    return _has_files(default_library())


def _place_defaults():
    home = app_home()
    if home is None:
        return
    cfg = config()
    changed = False
    for kind, name in KINDS.items():
        if cfg.get(kind) or cfg.get(f"{kind}_kept"):
            continue
        if _old_content(kind):
            continue
        d = home / name
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        cfg[kind] = str(d)
        changed = True
    if changed:
        _save(cfg)


def suggest() -> dict:
    home = app_home()
    if home is None:
        return {}
    cfg = config()
    out = {}
    for kind in KINDS:
        if cfg.get(kind) or cfg.get(f"{kind}_kept") or not _old_content(kind):
            continue
        out[kind] = str(home)
    return out


def keep(kind: str):
    cfg = config()
    cfg[f"{kind}_kept"] = True
    _save(cfg)


def apply():
    if "INKBEAT_DEFAULT_TORCH_HOME" not in os.environ:
        os.environ["INKBEAT_DEFAULT_TORCH_HOME"] = os.environ.get("TORCH_HOME") or str(Path.home() / ".cache" / "torch")
    try:
        _place_defaults()
    except Exception:
        pass
    home = app_home()
    if home is not None:
        cache = home / "cache"
        os.environ.setdefault("UV_CACHE_DIR", str(cache / "uv"))
        os.environ.setdefault("PIP_CACHE_DIR", str(cache / "pip"))
    m = config().get("models")
    if m and Path(m).is_dir():
        os.environ["TORCH_HOME"] = str(m)
    elif "TORCH_HOME" in os.environ and os.environ["TORCH_HOME"] != os.environ["INKBEAT_DEFAULT_TORCH_HOME"]:
        os.environ["TORCH_HOME"] = os.environ["INKBEAT_DEFAULT_TORCH_HOME"]


def library_base() -> Path:
    p = config().get("library")
    if p and Path(p).is_dir():
        return Path(p)
    d = default_library()
    d.mkdir(parents=True, exist_ok=True)
    return d


def models_base() -> Path:
    p = config().get("models")
    if p and Path(p).is_dir():
        return Path(p)
    return default_models()


def current(kind: str) -> Path:
    return library_base() if kind == "library" else models_base()


def _tree(p: Path) -> tuple[int, int]:
    n = size = 0
    if not p.exists():
        return 0, 0
    for f in p.rglob("*"):
        try:
            if f.is_file() and not f.is_symlink():
                n += 1
                size += f.stat().st_size
        except OSError:
            pass
    return n, size


def _inside(a: Path, b: Path) -> bool:
    try:
        a.resolve().relative_to(b.resolve())
        return True
    except ValueError:
        return False


def check(kind: str, dest: str) -> dict:
    if kind not in KINDS:
        raise ValueError("Невідомий тип сховища.")
    raw = str(dest or "").strip().strip('"')
    if not raw:
        raise ValueError("Вкажіть папку.")
    base = Path(raw).expanduser()
    if not base.is_absolute():
        raise ValueError("Потрібен повний шлях, наприклад D:\\Музика.")
    target = base if base.name == KINDS[kind] else base / KINDS[kind]
    src = current(kind)
    if target.resolve() == src.resolve():
        raise ValueError("Бібліотека вже лежить у цій папці.")
    if _inside(target, src) or _inside(src, target):
        raise ValueError("Нова папка не може бути всередині старої або навпаки.")
    if target.exists() and any(target.iterdir()):
        raise ValueError(f"Папка «{target}» уже існує й не порожня. Виберіть іншу.")
    probe = base
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    if not probe.exists():
        raise ValueError("Такого диска немає.")
    files, size = _tree(src)
    free = shutil.disk_usage(str(probe)).free
    need = int(size * 1.05) + (64 << 20)
    if free < need:
        raise ValueError(f"На диску замало місця: потрібно {need / 2 ** 30:.1f} ГБ, вільно {free / 2 ** 30:.1f} ГБ.")
    return {"kind": kind, "from": str(src), "to": str(target), "files": files, "bytes": size, "free": free}


def move(kind: str, dest: str, progress=None, cancel=None) -> dict:
    with _LOCK:
        info = check(kind, dest)
        src, target = Path(info["from"]), Path(info["to"])
        made = not target.exists()
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".inkbeat_write_test"
        try:
            probe.write_bytes(b"ok")
            probe.unlink()
        except OSError:
            if made:
                shutil.rmtree(target, ignore_errors=True)
            raise ValueError("У цю папку не можна записувати. Виберіть іншу.")
        total = max(1, info["bytes"])
        done = 0
        copied: list[Path] = []
        try:
            for f in sorted(src.rglob("*")):
                if cancel is not None and cancel():
                    raise InterruptedError("Перенесення скасовано.")
                rel = f.relative_to(src)
                out = target / rel
                if f.is_dir():
                    out.mkdir(parents=True, exist_ok=True)
                    continue
                if f.is_symlink() or not f.is_file():
                    continue
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, out)
                copied.append(out)
                done += f.stat().st_size
                if progress:
                    progress(0.95 * done / total, f"Копіюю {rel}")
            n2, s2 = _tree(target)
            if n2 != info["files"] or s2 != info["bytes"]:
                raise IOError(f"Перевірка копії не збіглася: {n2} файлів / {s2} байт замість {info['files']} / {info['bytes']}.")
        except BaseException:
            if made:
                shutil.rmtree(target, ignore_errors=True)
            else:
                for f in copied:
                    try:
                        f.unlink()
                    except OSError:
                        pass
            raise
        data = config()
        prev = data.get(kind)
        data[kind] = str(target)
        data.setdefault("history", []).append({"kind": kind, "from": str(src), "to": str(target), "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        data["history"] = data["history"][-20:]
        _save(data)
        if kind == "models":
            os.environ["TORCH_HOME"] = str(target)
        if progress:
            progress(0.97, "Видаляю стару копію")
        left = []
        try:
            for f in sorted(src.rglob("*"), reverse=True):
                try:
                    if f.is_dir():
                        f.rmdir()
                    else:
                        f.unlink()
                except OSError:
                    left.append(str(f))
            if src != default_library() and src != default_models() and not left:
                try:
                    src.rmdir()
                except OSError:
                    pass
        except OSError:
            pass
        return {"kind": kind, "path": str(target), "previous": prev, "files": info["files"], "bytes": info["bytes"], "left": len(left)}


def reset(kind: str, progress=None, cancel=None) -> dict:
    if kind not in KINDS:
        raise ValueError("Невідомий тип сховища.")
    if not config().get(kind):
        raise ValueError("Бібліотека вже на звичному місці.")
    src = current(kind)
    dst = default_library() if kind == "library" else default_models()
    if dst.exists() and any(dst.iterdir()):
        raise ValueError(f"На звичному місці «{dst}» уже є файли. Перенесіть їх вручну або виберіть іншу папку.")
    dst.mkdir(parents=True, exist_ok=True)
    tmp = config()
    tmp.pop(kind, None)
    tmp[f"{kind}_kept"] = True
    files, size = _tree(src)
    total = max(1, size)
    done = 0
    try:
        for f in sorted(src.rglob("*")):
            if cancel is not None and cancel():
                raise InterruptedError("Перенесення скасовано.")
            out = dst / f.relative_to(src)
            if f.is_dir():
                out.mkdir(parents=True, exist_ok=True)
            elif f.is_file() and not f.is_symlink():
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, out)
                done += f.stat().st_size
                if progress:
                    progress(0.95 * done / total, f"Копіюю {f.relative_to(src)}")
        if _tree(dst) != (files, size):
            raise IOError("Перевірка копії не збіглася.")
    except BaseException:
        shutil.rmtree(dst, ignore_errors=True)
        raise
    _save(tmp)
    if kind == "models":
        os.environ["TORCH_HOME"] = str(dst)
    shutil.rmtree(src, ignore_errors=True)
    return {"kind": kind, "path": str(dst), "files": files, "bytes": size}


def status() -> dict:
    out = {"suggest": suggest(), "app_home": str(app_home() or "")}
    for k in KINDS:
        p = current(k)
        try:
            u = shutil.disk_usage(str(p if p.exists() else p.parent))
            free, total = u.free, u.total
        except OSError:
            free = total = 0
        out[k] = {"path": str(p), "custom": bool(config().get(k)), "free": free, "disk": total}
    return out


def drives() -> list[dict]:
    out = []
    if os.name == "nt":
        import string

        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:\\")
            try:
                if root.exists():
                    u = shutil.disk_usage(str(root))
                    out.append({"path": str(root), "free": u.free, "total": u.total})
            except OSError:
                pass
    else:
        seen = set()
        for root in [Path.home(), Path("/"), Path("/media"), Path("/mnt"), Path("/Volumes")]:
            try:
                if root.exists():
                    u = shutil.disk_usage(str(root))
                    key = (u.total, u.free // (1 << 30))
                    if key in seen:
                        continue
                    seen.add(key)
                    out.append({"path": str(root), "free": u.free, "total": u.total})
            except OSError:
                pass
    return out
