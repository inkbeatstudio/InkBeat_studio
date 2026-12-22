from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import time

GPU_MIN_GB = 3.5
_CACHE: dict = {"t": 0.0, "v": None}

TIERS = ("eco", "standard", "best")
PLANNERS = {"song_plan": 0.6, "song_plan_17": 1.7, "song_plan_4b": 4.0}


def cpu_name() -> str:
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        if sys.platform == "darwin":
            r = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True, timeout=5)
            if r.stdout.strip():
                return r.stdout.strip()
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return platform.processor() or platform.machine()


def memory() -> tuple[float, float]:
    from .sidework import sys_memory

    avail, total = sys_memory()
    return avail / 2 ** 30, total / 2 ** 30


def _smi() -> list[dict]:
    exe = shutil.which("nvidia-smi")
    if not exe and sys.platform == "win32":
        cand = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "nvidia-smi.exe")
        exe = cand if os.path.exists(cand) else None
    if not exe:
        return []
    out = []
    for fields in ("name,memory.total,compute_cap", "name,memory.total"):
        try:
            r = subprocess.run([exe, f"--query-gpu={fields}", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10,
                               encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            return []
        if r.returncode != 0 or not r.stdout.strip():
            continue
        for line in r.stdout.strip().splitlines():
            parts = [x.strip() for x in line.split(",")]
            try:
                cc = float(parts[2]) if len(parts) > 2 and parts[2] not in ("", "[N/A]") else None
                out.append({"name": parts[0], "vram": round(float(parts[1]) / 1024, 1), "cc": cc})
            except (ValueError, IndexError):
                continue
        if out:
            break
    return out


def gpus() -> list[dict]:
    found = _smi()
    if found:
        for g in found:
            g["vendor"] = "nvidia"
        return found
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return [{"name": "Apple Silicon", "vram": None, "cc": None, "vendor": "apple"}]
    return []


def usable_gpu(g: dict | None) -> bool:
    if not g or g.get("vendor") != "nvidia":
        return False
    cc = g.get("cc")
    return (g.get("vram") or 0) >= GPU_MIN_GB and (cc is None or cc >= 6.0)


def _planner_for(tier: str, gpu_ok: bool, vram: float, ram_total: float, cc: float | None) -> str:
    fast = gpu_ok and (cc is None or cc >= 7.0)
    if tier == "eco":
        return "song_plan"
    if tier == "standard":
        return "song_plan_17" if (fast and vram >= 6) or ram_total >= 15.5 else "song_plan"
    if fast and vram >= 11.5:
        return "song_plan_4b"
    if (fast and vram >= 6) or ram_total >= 15.5:
        return "song_plan_17"
    return "song_plan"


def analyze(force: bool = False) -> dict:
    if not force and _CACHE["v"] and time.time() - _CACHE["t"] < 20:
        return _CACHE["v"]
    avail, total = memory()
    gs = gpus()
    g = next((x for x in gs if usable_gpu(x)), None)
    first = gs[0] if gs else None
    apple = bool(first and first.get("vendor") == "apple")
    vram = float(g["vram"]) if g else 0.0
    cc = g.get("cc") if g else None
    tiers = {}
    for t in TIERS:
        if t == "eco":
            plan = "gpu_fp8" if g else "fp8"
            need_ram = 5.5
            ok = True
            fast = bool(g) or apple
        elif t == "standard":
            plan = "gpu_low" if g else "half"
            need_ram = 9.0
            ok = total >= need_ram + 1 and (not g or vram >= GPU_MIN_GB)
            fast = bool(g) or apple
        else:
            plan = "gpu" if g and vram >= 15.5 else "full"
            need_ram = 9.0 if plan == "gpu" else 22.0
            ok = (plan == "gpu" and total >= 10) or (plan == "full" and total >= need_ram + 1)
            fast = plan == "gpu" or apple
        planner = _planner_for(t, bool(g), vram, total, cc)
        status = "ok" if ok and fast else ("slow" if ok else "risky")
        tiers[t] = {"plan": plan, "planner": planner, "planner_b": PLANNERS[planner], "steps": {"eco": 8, "standard": 12, "best": 20}[t],
                    "status": status, "need_ram": need_ram, "tile": 512 if plan in ("gpu", "full") else 128}
    order = [t for t in TIERS if tiers[t]["status"] != "risky"]
    rec = order[-1] if order else "eco"
    if not g and not apple and rec != "eco" and total < 15.5:
        rec = "eco"
    res = {"cpu": cpu_name(), "cores": os.cpu_count() or 1, "ram_total": round(total, 1), "ram_avail": round(avail, 1),
           "gpu": first, "gpu_used": bool(g) or apple, "gpus": gs, "tiers": tiers, "recommended": rec,
           "note": note(first, g, apple, total)}
    _CACHE.update(t=time.time(), v=res)
    return res


def note(first, g, apple, total) -> str:
    if g:
        return f"Відеокарта {g['name']} ({g['vram']:g} ГБ) — обчислення йде на ній, це найшвидше."
    if apple:
        return "Процесор Apple Silicon — обчислення йде на вбудованій графіці, спільна пам'ять."
    if first and first.get("vendor") == "nvidia":
        return (f"Відеокарта {first['name']} ({(first.get('vram') or 0):g} ГБ) — для обчислень замало відеопам'яті, тому все рахується на процесорі. "
                "На таких картах генерація часто аварійно зупиняється, а на процесорі працює стабільно.")
    return "Відповідної відеокарти немає — обчислення йде на процесорі. Це повільніше, але працює."


def tier_check(tier: str, info: dict | None = None) -> dict:
    info = info or analyze()
    t = info["tiers"].get(tier) or info["tiers"]["eco"]
    warn = ""
    if t["status"] == "risky":
        warn = (f"Цей режим потребує приблизно {t['need_ram']:g} ГБ оперативної пам'яті" + (" і відеокарту від 16 ГБ" if tier == "best" else "")
                + f", а на комп'ютері {info['ram_total']:g} ГБ. Генерація може дуже сповільнитися або аварійно зупинитися — тоді програма сама перейде на легший режим.")
    elif t["status"] == "slow":
        warn = ("Відеокарти, яку можна використати, немає, тому пісня створюється на процесорі — це працює стабільно, але повільніше: хвилина музики займає кілька хвилин."
                if tier == "eco" else "Цей режим працює на процесорі: якість вища, ніж у «Легкому», але створення пісні займе помітно більше часу.")
    return {"tier": tier, "warn": warn, **t}
