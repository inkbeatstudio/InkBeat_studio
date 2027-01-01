from __future__ import annotations

import importlib
import os
import ssl
import shutil
import threading
import time
import urllib.request
from pathlib import Path

GH = "https://github.com"
CATALOG = {
    "vocal": {
        "title": "Студійний вокал",
        "about": "Найчистіше відділення голосу від музики. Використовується в режимі розбору «Студія» і для очищення вокалу.",
        "url": "https://huggingface.co/KimberleyJSN/melbandroformer/resolve/main/MelBandRoformer.ckpt",
        "file": "ib_vocal_b.ckpt", "size": 0, "approx": 913100000,
    },
    "allinst": {
        "title": "Усі інструменти",
        "about": "Розкладає пісню не лише на вокал, барабани, бас, гітару й клавішні, а й окремо на головний і бек-вокал, струнні, мідні та дерев'яні духові, синтезатор і орган. Режим розбору «Усі інструменти». Великий модуль: на процесорі розбір триває 2–4 рази довше за «Максимум», потрібно від 4 ГБ вільної пам'яті.",
        "url": f"{GH}/ZFTurbo/Music-Source-Separation-Training/releases/download/v1.0.21/mvsep_mega_model_bs_roformer_53_stems_v1.ckpt",
        "file": "ib_allinst_a.ckpt", "size": 1368919887, "manual": True,
    },
    "denoise": {
        "title": "Музичне шумоочищення",
        "about": "Прибирає шипіння, фон і шум із музики та співу, не зачіпаючи тембр. Метод «Точний» в реставрації та шумоприбиранні.",
        "url": f"{GH}/ZFTurbo/Music-Source-Separation-Training/releases/download/v.1.0.7/denoise_mel_band_roformer_aufr33_sdr_27.9959.ckpt",
        "file": "ib_denoise_a.ckpt", "size": 913097300,
    },
    "dereverb": {
        "title": "Прибирання реверберації",
        "about": "Робить запис «сухим»: прибирає відлуння кімнати. Метод «Точний» у прибиранні реверберації.",
        "url": "https://huggingface.co/anvuew/dereverb_mel_band_roformer/resolve/main/dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt",
        "file": "ib_dereverb_a.ckpt", "size": 0,
    },
    "beats": {
        "title": "Точний ритм",
        "about": "Точніше знаходить долі, сильні долі й темп під час розбору — особливо в піснях зі складним ритмом, синкопами й паузами.",
        "url": "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt",
        "file": "ib_beats_a.ckpt", "size": 0, "approx": 110000000, "pip": ["beat-this==1.1.0", "soxr>=0.3"], "module": "beat_this",
    },
    "drums": {
        "title": "Точні барабани",
        "about": "Розкладає барабани на бочку, малий барабан, томи й тарілки окремим модулем — ноти барабанів у MIDI виходять значно точнішими.",
        "url": f"{GH}/ZFTurbo/Music-Source-Separation-Training/releases/download/v1.0.5/model_drumsep.th",
        "file": "ib_drums_a.th", "size": 167400043,
    },
    "lyrics": {
        "title": "Синхронізація тексту",
        "about": "Розчуває слова у вокалі й сама розставляє рядки та кожне слово тексту під голос — для субтитрів у відео й караоке.",
        "url": "", "hf": "Systran/faster-whisper-small", "file": "ib_lyrics_small", "size": 0, "approx": 520000000,
        "pip": ["faster-whisper>=1.0"], "module": "faster_whisper",
    },
    "lyrics_pro": {
        "title": "Розпізнавання співу",
        "about": "Великий модуль, який розбирає слова навіть у швидкому, тихому чи розспіваному вокалі: сам записує текст пісні, ділить його на куплети й приспіви та робить синхронні субтитри до кожного слова.",
        "url": "", "hf": "deepdml/faster-whisper-large-v3-turbo-ct2", "file": "ib_lyrics_turbo", "size": 0, "approx": 1620000000,
        "pip": ["faster-whisper>=1.0"], "module": "faster_whisper",
    },
    "pitch": {
        "title": "Точна висота голосу",
        "about": "Точніше відстежує мелодію вокалу й сольних інструментів: для автотюну, зміни висоти, вокалу в MIDI та караоке.",
        "url": "", "file": "", "size": 75000000, "pip": ["torchcrepe==0.0.24"], "module": "torchcrepe",
    },
    "piano": {
        "title": "Точні ноти фортепіано",
        "about": "Записує фортепіано й клавішні в MIDI з точністю до мілісекунд: сила натиску, тривалість кожної ноти й педаль. Кнопка «Точні ноти фортепіано» в меню доріжки.",
        "url": "https://zenodo.org/record/4034264/files/CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth?download=1",
        "file": "ib_piano_a.pth", "size": 0, "approx": 172000000,
        "pip": ["piano-transcription-inference==0.0.6", "torchlibrosa>=0.1.0", "matplotlib>=3.5", "audioread>=3.0"], "module": "piano_transcription_inference",
        "import_check": True,
    },
    "clap": {
        "title": "Пошук звуків за описом",
        "about": "Розуміє звучання: знаходить семпли, стеми й проєкти за словами на кшталт «темний бас» чи «весела гітара», а також сам підписує жанр, настрій та інструменти.",
        "url": "", "file": "ib_clap", "size": 0, "approx": 640000000,
        "env": ["transformers>=4.40,<4.58", "huggingface_hub>=0.23", "safetensors>=0.4"],
        "fetch": {"repo": "laion/clap-htsat-unfused", "patterns": ["*.json", "*.txt", "*.safetensors"]}, "probe": ["transformers"],
    },
    "ear": {
        "title": "Слухач: вибір найкращого",
        "about": "Прослуховує варіанти композиції та спроби живого звучання й обирає ті, які приємніше слухати й чистіше зроблено. Працює на процесорі, кілька секунд на варіант.",
        "url": "", "file": "ib_ear", "size": 0, "approx": 417000000,
        "env": ["huggingface_hub>=0.23", "safetensors>=0.5"], "bare": ["audiobox-aesthetics==0.0.4"],
        "fetch": {"repo": "facebook/audiobox-aesthetics", "patterns": ["config.json", "model.safetensors"]}, "check": "model.safetensors", "probe": ["audiobox_aesthetics.model.aes"],
    },
    "ear_style": {
        "title": "Слухач: розпізнавання жанру",
        "about": "Перевіряє на слух, чи схожа композиція на свій жанр, і допомагає автопродюсеру виправити те, що збиває зі стилю. Працює на процесорі разом із модулем «Слухач: вибір найкращого».",
        "url": "", "file": "ib_ear_style", "size": 0, "approx": 347000000,
        "env": ["transformers>=4.40,<4.58", "huggingface_hub>=0.23", "safetensors>=0.4"],
        "fetch": {"repo": "MIT/ast-finetuned-audioset-10-10-0.4593", "patterns": ["config.json", "preprocessor_config.json", "model.safetensors"]}, "check": "model.safetensors", "probe": ["transformers"],
    },
    "accomp": {
        "title": "Акомпанемент до мелодії",
        "about": "Дописує супровід до вашої мелодії: бас, акорди, контрмелодії — у стилі та ритмі пісні. Меню «Інструменти» → «Акомпанемент до мелодії».",
        "url": "", "file": "ib_accomp", "size": 0, "approx": 1460000000,
        "env": ["anticipation @ https://github.com/jthickstun/anticipation/archive/refs/heads/main.zip", "transformers>=4.40,<4.58", "mido>=1.2", "huggingface_hub>=0.23"],
        "fetch": {"repo": "stanford-crfm/music-medium-800k", "patterns": ["*.json", "*.safetensors"]}, "probe": ["anticipation.sample", "transformers"],
    },
    "song": {
        "title": "Створення пісень",
        "about": "Створює пісню з вокалом за вашим текстом і описом стилю, інструменталки без слів, кавери на вже готовий трек і перезапис окремого фрагмента. Потрібна відеокарта (від 4 ГБ); на процесорі працює, але дуже повільно.",
        "url": "", "file": "ib_song", "size": 0, "approx": 6200000000, "gpu": True,
        "env": ["diffsynth==2.2.0", "transformers>=4.51,<4.58", "huggingface_hub>=0.30,<1.0", "soundfile>=0.12"],
        "fetch": {"repo": "ACE-Step/Ace-Step1.5", "patterns": ["acestep-v15-turbo/*", "Qwen3-Embedding-0.6B/*", "vae/*"], "nest": True}, "probe": ["diffsynth.pipelines.ace_step"],
    },
    "song_plan": {
        "title": "Пісня з одного рядка",
        "about": "Модуль, який з короткого опису («сумна пісня про осінній Київ, інді-поп») сам складає пісню: текст із куплетами й приспівом, стиль, темп і тональність. Працює і на слабких ноутбуках — на процесорі. Потрібен модуль «Створення пісень», він встановиться разом.",
        "url": "", "file": "ib_song_plan", "size": 0, "approx": 1350000000, "gpu": True, "env_of": "song",
        "fetch": {"repo": "ACE-Step/acestep-5Hz-lm-0.6B", "patterns": ["*.json", "*.txt", "*.jinja", "*.safetensors"]},
    },
    "song_plan_17": {
        "title": "Пісня з одного рядка — кращі тексти",
        "about": "Більший модуль для складання пісень: кращі тексти, зокрема українською, точніший стиль. Потрібна відеокарта від 6 ГБ або від 16 ГБ оперативної пам'яті. Використовується в режимах «Стандарт» і «Найкращий».",
        "url": "", "file": "ib_song_plan17", "size": 0, "approx": 3700000000, "gpu": True, "env_of": "song", "sub": "acestep-5Hz-lm-1.7B", "manual": True,
        "fetch": {"repo": "ACE-Step/Ace-Step1.5", "patterns": ["acestep-5Hz-lm-1.7B/*"]},
    },
    "song_plan_4b": {
        "title": "Пісня з одного рядка — найкращі тексти",
        "about": "Найбільший модуль для складання пісень: найкращі тексти й опис стилю. Потрібна відеокарта від 12 ГБ. Використовується в режимі «Найкращий» на потужних комп'ютерах.",
        "url": "", "file": "ib_song_plan4b", "size": 0, "approx": 8200000000, "gpu": True, "env_of": "song", "manual": True,
        "fetch": {"repo": "ACE-Step/acestep-5Hz-lm-4B", "patterns": ["*.json", "*.txt", "*.jinja", "*.safetensors"]},
    },
    "coauthor": {
        "title": "Співавтор: дописати ноти",
        "about": "Модуль, навчений лише на вільних від авторських прав MIDI-файлах, дописує або переписує вибрані такти будь-яких MIDI-доріжок з урахуванням решти пісні: мелодію, бас, акорди, ударні. Працює на процесорі без інтернету, без додаткових бібліотек. Меню «Інструменти» → «Співавтор: дописати ноти…» або меню доріжки.",
        "url": "https://github.com/m-malandro/composers-assistant-REAPER/releases/download/v2.1.0/composers.assistant.v.2.1.0.zip",
        "file": "ib_coauthor", "size": 716231513, "approx": 716231513, "unpack": "coauthor", "manual": True,
    },
    "voice": {
        "title": "Мій голос",
        "about": "Перетворює вокал так, ніби його заспівали ви: достатньо 10–30 секунд вашого співу, без навчання. Працює з піснями зі Студії пісень і з вокальними доріжками проєкту. Окремий модуль з відкритою ліцензією GPL-3.0, працює в окремому процесі. Використовуйте лише власний голос або голос людини, яка дала згоду.",
        "url": "", "file": "ib_voice", "size": 0, "approx": 2600000000, "manual": True,
        "env": ["transformers>=4.46,<4.58", "huggingface_hub>=0.28,<1.0", "munch>=4.0", "einops>=0.7", "pyyaml>=6.0", "tqdm", "matplotlib",
                "julius", "ffmpy", "flatten-dict", "rich", "randomname", "importlib-resources", "soundfile>=0.12", "librosa>=0.10.2"],
        "bare": ["seed-vc==0.4.3"],
        "probe": ["transformers", "munch", "einops", "julius", "flatten_dict", "rich", "randomname", "matplotlib"],
        "probe_cli": "import seed_vc._entry as E;E._ensure_local_imports();import seed_vc.modules.commons,seed_vc.modules.rmvpe,seed_vc.modules.bigvgan.bigvgan,seed_vc.modules.campplus.DTDNN,seed_vc.modules.length_regulator,seed_vc.modules.flow_matching",
        "fetch": {"items": [
            {"repo": "Plachta/Seed-VC", "files": ["DiT_seed_v2_uvit_whisper_base_f0_44k_bigvgan_pruned_ft_ema_v2.pth", "config_dit_mel_seed_uvit_whisper_base_f0_44k.yml"], "cache": "checkpoints"},
            {"repo": "lj1995/VoiceConversionWebUI", "files": ["rmvpe.pt"], "cache": "checkpoints"},
            {"repo": "funasr/campplus", "files": ["campplus_cn_common.bin"], "cache": "checkpoints"},
            {"repo": "nvidia/bigvgan_v2_44khz_128band_512x", "files": ["config.json", "bigvgan_generator.pt"], "cache": "checkpoints/hf_cache"},
            {"repo": "openai/whisper-small", "files": ["config.json", "preprocessor_config.json", "model.safetensors"], "cache": "checkpoints/hf_cache"},
        ]},
        "check": "*.pth",
    },
}
STATE: dict = {}
_LOCK = threading.Lock()


RETIRED = ("ib_vocal_a.ckpt",)


def folder() -> Path:
    d = Path(os.environ.get("TORCH_HOME") or (Path.home() / ".cache" / "torch")) / "inkbeat"
    d.mkdir(parents=True, exist_ok=True)
    for name in RETIRED:
        old = d / name
        if old.exists():
            try:
                old.unlink()
            except OSError:
                pass
    return d


_QUICK = threading.local()


def _has_module(it: dict) -> bool:
    from importlib.util import find_spec

    from .modules import refresh_imports

    if not it.get("module"):
        return True
    quick = getattr(_QUICK, "on", False)
    if not quick:
        refresh_imports()
    try:
        if find_spec(it["module"]) is None:
            return False
        if it.get("import_check") and not quick:
            from . import modules

            if not modules.engine_check(wait=False):
                return False
            os.environ.setdefault("MPLBACKEND", "Agg")
            importlib.import_module(it["module"])
        return True
    except Exception:
        return False


def _why_missing(it: dict) -> str:
    import subprocess
    import sys
    from importlib.util import find_spec

    from . import modules

    modules.refresh_imports()
    try:
        spec = find_spec(it["module"])
    except Exception:
        spec = None
    if spec is None:
        return "Пакет не встановився. Перевірте інтернет і спробуйте ще раз."
    if it.get("import_check") and not modules.engine_check(wait=True):
        return "Пакет встановлено, але обчислювальний рушій не запускається: " + modules.reason() + ". Відновіть модуль у розділі «Розбір пісні» й спробуйте ще раз."
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run([sys.executable, "-c", f"import {it['module']}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                           creationflags=flags, env=dict(os.environ, PYTHONUTF8="1", MPLBACKEND="Agg"))
    except Exception as e:
        return f"Пакет встановлено, але його не вдалося перевірити: {e}"
    if r.returncode == 0:
        return ""
    tail = [x for x in (r.stderr or r.stdout or "").strip().splitlines() if x.strip()]
    return "Пакет встановлено, але він не запускається: " + (tail[-1][-300:] if tail else f"код {r.returncode}")


def path(key: str) -> Path | None:
    it = CATALOG.get(key)
    if not it or (STATE.get(key) or {}).get("running"):
        return None
    if not it["file"]:
        return folder() if _has_module(it) else None
    p = folder() / it["file"]
    if it.get("env_of"):
        from . import sidecar

        return p if (p / "ready.json").exists() and sidecar.ready(it["env_of"]) and path(it["env_of"]) is not None else None
    if it.get("env"):
        from . import sidecar

        return p if (p / "ready.json").exists() and sidecar.ready(key) else None
    if it.get("hf"):
        return p if (p / "model.bin").exists() and _has_module(it) else None
    if it.get("unpack"):
        from . import coauthor

        return p if coauthor.ready(p) else None
    return p if p.exists() and p.stat().st_size > 1_000_000 and _has_module(it) else None


def _pip(specs: list, progress=None, lo=0.02, hi=0.3, expect=120.0, extra=None) -> str:
    import subprocess
    import sys

    from .modules import _installer

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ, PYTHONUTF8="1", PIP_DEFAULT_TIMEOUT="120", PIP_RETRIES="10")
    out = ""
    bases = [_installer(), [sys.executable, "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check"]]
    if bases[0] == bases[1]:
        bases = bases[:1]
    for base in bases:
        p = subprocess.Popen(base + list(extra or []) + specs, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                             creationflags=flags, env=env)
        t0, lines = time.time(), []

        def creep():
            while p.poll() is None:
                if progress:
                    progress(lo + (hi - lo) * min(0.97, 1 - pow(2.718, -(time.time() - t0) / expect)))
                time.sleep(0.5)

        th = threading.Thread(target=creep, daemon=True)
        th.start()
        for line in p.stdout:
            lines.append(line.rstrip())
            del lines[:-60]
        p.wait()
        out = "\n".join(lines)
        if p.returncode == 0:
            if progress:
                progress(hi)
            return out
    tail = [x for x in out.strip().splitlines() if x.strip()]
    raise RuntimeError("Не вдалося встановити пакет: " + (tail[-1][-300:] if tail else "pip"))


def _locate(module: str) -> str:
    import subprocess
    import sys

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    code = f"import importlib.util as u; s = u.find_spec({module!r}); print('IBLOC' + (s.origin or '') if s else 'IBLOC')"
    try:
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                           creationflags=flags, env=dict(os.environ, PYTHONUTF8="1"))
    except Exception:
        return ""
    for line in (r.stdout or "").splitlines():
        if line.startswith("IBLOC"):
            return line[5:].strip()
    return ""


def _sites_file() -> Path:
    return Path.home() / ".inkbeat" / "extra_sites.json"


def _load_sites():
    import json
    import site
    import sys

    try:
        for d in json.loads(_sites_file().read_text(encoding="utf-8")):
            if Path(d).is_dir() and d not in sys.path:
                site.addsitedir(d)
    except Exception:
        pass


def _remember_site(d: str):
    import json

    try:
        f = _sites_file()
        have = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
        if d not in have:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(have + [d], ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _make_visible(it: dict) -> bool:
    import site
    import sys
    from importlib.util import find_spec

    from .modules import refresh_imports

    refresh_imports()
    try:
        if find_spec(it["module"]) is not None:
            return True
    except Exception:
        pass
    loc = _locate(it["module"])
    if not loc:
        return False
    pkg = Path(loc).parent
    base = pkg.parent if pkg.name == it["module"].split(".")[0] else pkg
    if str(base) not in sys.path:
        site.addsitedir(str(base))
        _remember_site(str(base))
    refresh_imports()
    try:
        return find_spec(it["module"]) is not None
    except Exception:
        return False


def _install_pip(key: str, progress=None, hi=0.3):
    it = CATALOG[key]
    st = STATE.setdefault(key, {})
    st["stage"] = "Встановлюю пакет"
    out = _pip(it["pip"], progress, 0.02, hi, 90.0)
    if _make_visible(it):
        return
    st["stage"] = "Перевстановлюю пакет"
    out2 = _pip([it["pip"][0]], progress, hi * 0.5, hi, 30.0, ["--force-reinstall", "--no-deps"])
    if _make_visible(it):
        return
    note = [x for x in (out2 or out).splitlines() if x.strip()]
    user = any("user installation" in x or "not writeable" in x or "not writable" in x for x in (out + "\n" + out2).splitlines())
    if user:
        raise RuntimeError("Папка програми захищена від запису, тому пакет встановився не туди, де його шукає InkBeat. Запустіть InkBeat один раз від імені адміністратора або перевстановіть програму в папку, куди можна записувати, і спробуйте ще раз.")
    raise RuntimeError("Пакет не встановився: " + (note[-1][-240:] if note else "невідома причина") + ". Надішліть звіт про помилку — у ньому буде видно подробиці.")


def has_engine(wait: bool = True) -> bool:
    from . import modules

    return modules.engine_check(wait=wait)


_STATUS = {"t": 0.0, "data": None}
_STATUS_LOCK = threading.Lock()


def status() -> dict:
    with _STATUS_LOCK:
        if _STATUS["data"] is not None and time.time() - _STATUS["t"] < 1.0:
            return _STATUS["data"]
        from .modules import refresh_imports

        refresh_imports()
        _QUICK.on = True
        try:
            data = _status()
        finally:
            _QUICK.on = False
        _STATUS.update(t=time.time(), data=data)
        return data


def _status() -> dict:
    out = {}
    for k, it in CATALOG.items():
        st = STATE.get(k) or {}
        out[k] = {"title": it["title"], "about": it["about"], "size": it["size"] or it.get("approx", 0), "ready": path(k) is not None, "removable": bool(it["file"]),
                  "running": bool(st.get("running")), "progress": st.get("progress", 0.0), "stage": st.get("stage") if st.get("running") else None, "error": st.get("error"), "gpu": bool(it.get("gpu")),
                  "auto": k in auto_list()}
    return {"models": out, "where": str(folder().parent), "order": list(CATALOG), "install": auto_list(), "engine": has_engine(False), "sounds": sounds_ready(), "sounds_error": (STATE.get("sounds") or {}).get("error"), "auto": auto_state(), "gpu": gpu_ok(), "free": free_bytes()}


def _ctx():
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _need_bytes(key: str) -> int:
    it = CATALOG[key]
    return int((it["size"] or it.get("approx", 0)) * (2.8 if it.get("unpack") else 1.15) + (1_500_000_000 if it.get("env") else 200_000_000))


def free_bytes() -> int:
    import shutil

    try:
        return shutil.disk_usage(folder()).free
    except OSError:
        return 1 << 50


def gpu_ok() -> bool:
    from . import modules

    if not modules.engine_check(wait=False):
        return False
    return bool(modules.engine_info().get("gpu_ok"))


def _env_download(key: str, progress=None) -> Path:
    import json

    from . import sidecar

    it = CATALOG[key]
    dst = folder() / it["file"]
    sidecar.install(key, it["env"], (lambda f: progress(0.3 * f)) if progress else None, bare=it.get("bare"))
    if it.get("probe"):
        bad = {k: v["error"] for k, v in sidecar.run(key, "probe", {"modules": it["probe"]})["modules"].items() if v.get("error")}
        if bad:
            sidecar.remove(key)
            raise RuntimeError("Модуль встановився з помилкою: " + "; ".join(bad.values())[:240])
    if it.get("probe_cli"):
        try:
            sidecar.run_cli(key, it["probe_cli"], [], env={"CUDA_VISIBLE_DEVICES": ""})
        except RuntimeError as e:
            sidecar.remove(key)
            raise RuntimeError("Модуль встановився з помилкою: " + str(e)[:240])
    args = dict(it["fetch"], dir=str(dst), approx=it.get("approx", 0))
    sidecar.run(key, "fetch", args, (lambda f: progress(0.3 + 0.69 * f)) if progress else None, env={"HF_HUB_ENABLE_HF_TRANSFER": "0"})
    if it.get("check") and not any(dst.rglob(it["check"])):
        raise RuntimeError("Модель не завантажилась повністю. Перевірте інтернет і спробуйте ще раз.")
    (dst / "ready.json").write_text(json.dumps({"key": key, "time": time.time()}), encoding="utf-8")
    return dst


def _shared_download(key: str, progress=None) -> Path:
    import json

    from . import sidecar

    it = CATALOG[key]
    base = it["env_of"]
    lo = 0.0
    if path(base) is None:
        span = CATALOG[base].get("approx", 1) / max(1, CATALOG[base].get("approx", 1) + it.get("approx", 0))
        download(base, (lambda f: progress(span * f)) if progress else None)
        lo = span
    dst = folder() / it["file"]
    args = dict(it["fetch"], dir=str(dst), approx=it.get("approx", 0))
    sidecar.run(base, "fetch", args, (lambda f: progress(lo + (0.99 - lo) * f)) if progress else None, env={"HF_HUB_ENABLE_HF_TRANSFER": "0"})
    if not any(dst.rglob("*.safetensors")):
        raise RuntimeError("Модель не завантажилась повністю. Перевірте інтернет і спробуйте ще раз.")
    (dst / "ready.json").write_text(json.dumps({"key": key, "time": time.time()}), encoding="utf-8")
    return dst


def download(key: str, progress=None):
    it = CATALOG[key]
    if free_bytes() < _need_bytes(key):
        need = _need_bytes(key) / 1e9
        raise RuntimeError(f"Не вистачає місця на диску: потрібно приблизно {need:.1f} ГБ вільного місця. Звільніть місце й спробуйте ще раз.")
    if it.get("env"):
        return _env_download(key, progress)
    if it.get("env_of"):
        return _shared_download(key, progress)
    if it.get("pip") and not _has_module(it):
        if progress:
            progress(0.02)
        _install_pip(key, progress, 0.3 if it["file"] else 0.95)
        if not _has_module(it):
            why = _why_missing(it)
            if why or not _has_module(it):
                raise RuntimeError(why or "Пакет встановлено, але програма поки не бачить його. Перезапустіть InkBeat.")
    if not it["file"]:
        return folder()
    STATE.setdefault(key, {})["stage"] = "Завантажую модель"
    dst = folder() / it["file"]
    lo = 0.3 if it.get("pip") else 0.0
    if progress and lo:
        outer = progress
        progress = lambda f: outer(lo + (1 - lo) * f)
    if it.get("hf"):
        return _hf(it, dst, progress)
    if it.get("unpack"):
        from . import coauthor

        arc = folder() / (it["file"] + ".zip")
        _fetch_url(it, arc, (lambda f: progress(0.8 * f)) if progress else None)
        try:
            coauthor.unpack(arc, dst, (lambda f: progress(0.8 + 0.19 * f)) if progress else None)
        except Exception:
            shutil.rmtree(dst, ignore_errors=True)
            raise
        finally:
            arc.unlink(missing_ok=True)
        return dst
    return _fetch_url(it, dst, progress)


def _fetch_url(it: dict, dst: Path, progress=None) -> Path:
    tmp = dst.with_suffix(".part")
    have = tmp.stat().st_size if tmp.exists() else 0
    req = urllib.request.Request(it["url"], headers={"User-Agent": "InkBeat", **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(req, context=_ctx(), timeout=60) as r:
        if have and r.status != 206:
            have = 0
        total = int(r.headers.get("Content-Length") or 0) + have or it["size"]
        done = have
        last = 0.0
        with open(tmp, "ab" if have else "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress and time.time() - last > 0.3:
                    last = time.time()
                    progress(done / total if total else 0.0)
    if it["size"] and tmp.stat().st_size != it["size"]:
        raise RuntimeError("Файл завантажився не повністю. Спробуйте ще раз — завантаження продовжиться з місця зупинки.")
    tmp.replace(dst)
    return dst


def _hf(it: dict, dst: Path, progress=None) -> Path:
    from huggingface_hub import snapshot_download

    stop = threading.Event()

    def watch():
        while not stop.wait(0.5):
            size = sum(f.stat().st_size for f in dst.rglob("*") if f.is_file()) if dst.exists() else 0
            if progress:
                progress(min(0.98, 0.05 + 0.93 * size / max(1, it.get("approx", 1))))

    th = threading.Thread(target=watch, daemon=True)
    th.start()
    try:
        snapshot_download(it["hf"], local_dir=str(dst), allow_patterns=["*.bin", "*.json", "*.txt"])
    finally:
        stop.set()
    if not (dst / "model.bin").exists():
        raise RuntimeError("Модель не завантажилась повністю. Спробуйте ще раз.")
    return dst


def _worker(key: str):
    st = STATE[key]
    try:
        download(key, lambda f: st.update(progress=round(max(st.get("progress", 0.0), f), 4)))
        st.update(progress=1.0, error=None)
    except Exception as e:
        st["error"] = str(e)[-300:]
        try:
            from . import reports

            if "перевірте інтернет" not in str(e):
                reports.record_exception(e, f"модуль {key}")
        except Exception:
            pass
    finally:
        st["running"] = False
        st["stage"] = None


def start(key: str) -> dict:
    if key not in CATALOG:
        raise ValueError("Невідомий модуль")
    with _LOCK:
        st = STATE.setdefault(key, {})
        if not st.get("running") and path(key) is None:
            st.update(running=True, progress=0.0, error=None)
            threading.Thread(target=_worker, args=(key,), daemon=True).start()
    return status()


def remove(key: str) -> dict:
    if not CATALOG[key]["file"]:
        return status()
    p = path(key) or (folder() / CATALOG[key]["file"])
    if CATALOG[key].get("env"):
        from . import sidecar

        sidecar.remove(key)
    if p.is_dir():
        import shutil

        shutil.rmtree(p, ignore_errors=True)
    elif p.exists():
        p.unlink()
    part = folder() / (CATALOG[key]["file"].rsplit(".", 1)[0] + ".part")
    if part.exists():
        part.unlink()
    return status()


def device() -> str:
    from .separation import device_name

    return device_name()


def apply(key: str, y, sr: int, progress=None, overlap: float | None = None):
    import numpy as np

    from . import bandnet

    p = path(key)
    if p is None:
        raise ValueError(f"Спершу встановіть модуль «{CATALOG[key]['title']}»: Налаштування → Додаткові модулі.")
    if not has_engine():
        raise ValueError("Потрібен модуль розбору пісні (обчислювальний рушій). Встановіть його в «Налаштування» → «Розбір пісні».")
    dev = device()
    net = bandnet.load(p, dev)
    if overlap is None:
        overlap = 2 if dev != "cpu" else 1.25
    out = bandnet.run(net, np.atleast_2d(y), sr, dev, overlap=overlap, progress=progress)
    return out[0]


ORDER = ["pitch", "beats", "drums", "lyrics", "lyrics_pro", "piano", "vocal", "allinst", "denoise", "dereverb", "ear", "ear_style", "clap", "accomp", "coauthor", "song", "song_plan", "song_plan_17", "song_plan_4b", "voice"]


def auto_list() -> list[str]:
    return [k for k in ORDER if (not CATALOG[k].get("gpu") or gpu_ok()) and not CATALOG[k].get("manual")]
AUTO = {"running": False, "current": None, "done": 0, "total": 0, "errors": [], "stage": ""}


def _cfg() -> Path:
    d = Path.home() / ".inkbeat"
    d.mkdir(parents=True, exist_ok=True)
    return d / "extra_modules.json"


def auto_enabled() -> bool:
    import json

    try:
        return bool(json.loads(_cfg().read_text(encoding="utf-8")).get("auto", True))
    except Exception:
        return True


def set_auto(on: bool) -> dict:
    import json

    _cfg().write_text(json.dumps({"auto": bool(on)}), encoding="utf-8")
    if on:
        auto_start()
    return status()


def auto_state() -> dict:
    cur = AUTO.get("current")
    st = STATE.get(cur) or {}
    title = CATALOG[cur]["title"] if cur in CATALOG else {"engine": "Обчислювальний рушій", "sounds": "Звуки для інструменталу", "plugins": "Безкоштовні плагіни"}.get(cur, "")
    stage = st.get("stage") or ""
    prog = st.get("progress", 0.0)
    if cur == "engine":
        from . import modules

        stage = modules.STATE.get("stage") or stage
        prog = modules.STATE.get("progress", prog)
    return {"enabled": auto_enabled(), "running": AUTO["running"], "current": cur, "title": title, "stage": stage, "done": AUTO["done"],
            "total": AUTO["total"], "progress": prog, "errors": AUTO["errors"][-3:],
            "engine_progress": (STATE.get("engine") or {}).get("progress", 0.0)}


def _sound_todo() -> list:
    try:
        from . import content as CT
        from .arranger import adapter as AD

        return [x for x in AD.CORE_SOUNDS if not AD._installed(*x) or CT.outdated(x[0])]
    except Exception:
        return []


def sounds_ready() -> bool:
    return not _sound_todo()


def _auto_sounds():
    from . import content as CT

    todo = _sound_todo()
    if not todo:
        return
    groups: dict = {}
    for pack, inst in todo:
        groups.setdefault(pack, []).append(inst)
    st = STATE["sounds"] = {"running": True, "progress": 0.0, "error": None}
    AUTO.update(current="sounds")
    packs = list(groups.items())
    try:
        for i, (pack, only) in enumerate(packs):
            CT.install(pack, progress=lambda f, i=i: st.update(progress=round((i + float(f)) / len(packs), 4)), only=only)
        st["progress"] = 1.0
    except Exception as e:
        st["error"] = str(e)[-300:]
        AUTO["errors"].append(f"Звуки для інструменталу: {st['error'][:160]}")
    finally:
        st["running"] = False


def _auto_plugins():
    from . import plugstore as PS

    for k in PS.todo():
        if not auto_enabled():
            return
        AUTO.update(current="plugins")
        try:
            PS.install(k)
        except Exception as e:
            AUTO["errors"].append(f"{PS.CATALOG[k]['title']}: {str(e)[:160]}")


def _plugins_ready() -> bool:
    try:
        from . import plugstore as PS

        return not PS.todo()
    except Exception:
        return True


def _auto_run(include_engine: bool):
    try:
        _auto_sounds()
        if not has_engine():
            if not include_engine:
                return
            AUTO.update(current="engine", stage="engine")
            STATE["engine"] = {"progress": 0.0}
            from . import modules

            if not modules.STATE.get("running"):
                threading.Thread(target=modules.install_separation, args=(None,), daemon=True).start()
                time.sleep(1)
            while modules.STATE.get("running"):
                STATE["engine"]["progress"] = float(modules.STATE.get("progress", 0.0))
                time.sleep(1)
            if not has_engine():
                AUTO["errors"].append("Обчислювальний рушій не встановився. Його можна встановити вручну: Налаштування → Розбір пісні.")
                return
        todo = [k for k in auto_list() if path(k) is None]
        AUTO.update(total=len(todo), done=0)
        for k in todo:
            if not auto_enabled():
                break
            AUTO["current"] = k
            st = STATE.setdefault(k, {})
            if st.get("running"):
                while st.get("running"):
                    time.sleep(1)
            else:
                st.update(running=True, progress=0.0, error=None)
                _worker(k)
            if st.get("error"):
                AUTO["errors"].append(f"{CATALOG[k]['title']}: {st['error'][:160]}")
            AUTO["done"] += 1
        _auto_plugins()
    finally:
        AUTO.update(running=False, current=None)


def auto_start(include_engine: bool = True) -> bool:
    with _LOCK:
        if AUTO["running"] or not auto_enabled():
            return False
        from . import modules

        if sounds_ready() and modules.present() and not modules.engine_bad() and all(path(k) is not None for k in auto_list()) and _plugins_ready():
            return False
        AUTO.update(running=True, done=0, total=0, errors=[], current=None)
    threading.Thread(target=_auto_run, args=(include_engine,), daemon=True).start()
    return True


_load_sites()
