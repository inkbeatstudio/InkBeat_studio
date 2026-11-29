from __future__ import annotations

MODES = {
    "gentle": {"name": "Делікатне відновлення", "desc": "Мінімальне втручання: лише підтверджені дефекти середньої й вищої серйозності, обережні налаштування. Звучання майже не змінюється.",
               "certainty": {"confirmed"}, "min_sev": 2, "scale": 0.6},
    "advanced": {"name": "Розширене відновлення", "desc": "Комплексне відновлення підтверджених і ймовірних дефектів зі стандартними налаштуваннями.",
                 "certainty": {"confirmed", "probable"}, "min_sev": 1, "scale": 1.0},
    "experimental": {"name": "Експериментальне відновлення", "desc": "Додає реконструкцію верхніх частот і нейромережеві методи. Можливі спотворення й нові, неоригінальні деталі — уважно порівнюйте результат.",
                     "certainty": {"confirmed", "probable"}, "min_sev": 1, "scale": 1.0, "experimental": True},
}

ORDER = ["dc", "phasefix", "balance", "declip", "dropfill", "declick", "decrackle", "depop", "dehum", "denoise", "dehiss", "deess", "resonance", "dereverb",
         "monobass", "debleed", "transient", "bwext", "lowpass", "tplimit"]


def plan(analysis: dict, kind: str, mode: str, others: dict | None = None) -> list:
    cfg = MODES[mode]
    arts = [a for a in analysis.get("artifacts", []) if a["certainty"] in cfg["certainty"] and a["severity"] >= cfg["min_sev"]]
    by = {}
    for a in arts:
        by.setdefault(a["type"], []).append(a)
    sc = cfg["scale"]
    steps = []

    def add(algo, params, reason, types, sel=None):
        steps.append({"algo": algo, "params": params, "reason": reason, "types": types, "artifacts": [a["id"] for t in types for a in by.get(t, [])], "sel": sel})

    if "dc_offset" in by:
        add("dc", {}, "Зміщення нуля", ["dc_offset"])
    if "polarity" in by:
        add("phasefix", {"mode": "auto"}, "Інвертована полярність каналу", ["polarity"])
    elif "phase" in by and mode != "gentle":
        add("phasefix", {"mode": "narrow", "amount": 0.5 * sc}, "Протифазна складова", ["phase"])
    if "imbalance" in by and kind == "mix":
        add("balance", {"db": 0}, "Дисбаланс каналів", ["imbalance"])
    if "clipping" in by:
        add("declip", {"thr": 0.998, "ceiling": -1.0}, "Цифрове перевантаження", ["clipping"])
    if "dropout" in by:
        add("dropfill", {"thr": -70}, "Випадіння звуку", ["dropout"])
    if "click" in by or "discontinuity" in by:
        add("declick", {"sens": 0.9 * sc + 0.1, "maxlen": 3}, "Клацання й розриви", ["click", "discontinuity"])
    if "crackle" in by:
        add("decrackle", {"sens": 1.2 + 0.4 * sc}, "Тріск", ["crackle"])
    if "pop" in by:
        add("depop", {"sens": 0.9 * sc + 0.1, "maxlen": 20}, "Хлопки", ["pop"])
    if "hum" in by:
        h = by["hum"][0]
        add("dehum", {"base": str(int(h["f_c"] or 50)), "harm": 8}, f"Гул {int(h['f_c'] or 50)} Гц", ["hum"])
    if "noise" in by or "musical_noise" in by or "quantization" in by:
        add("denoise", {"amount": round(8 + 8 * sc, 1), "sens": 1.8 - 0.3 * sc}, "Фоновий шум", ["noise", "musical_noise", "quantization"])
    elif "hiss" in by:
        add("dehiss", {"amount": round(8 + 6 * sc, 1), "hiss": 1.0}, "Шипіння", ["hiss"])
    if "sibilance" in by:
        add("deess", {"lo": 5000, "hi": 10000, "thr": -12 + 2 * (1 - sc), "max": round(6 + 4 * sc, 1)}, "Шиплячість", ["sibilance"])
    if "resonance" in by and mode != "gentle":
        seen = set()
        for r in by["resonance"]:
            fc = r.get("f_c")
            if not fc or round(fc, -1) in seen:
                continue
            seen.add(round(fc, -1))
            steps.append({"algo": "resonance", "params": {"freq": fc, "width": 0.12, "thr": 8, "max": round(6 + 4 * sc, 1)}, "reason": f"Резонанс {fc:.0f} Гц",
                          "types": ["resonance"], "artifacts": [r["id"]], "sel": None})
            if len(seen) >= 4:
                break
    if "reverb" in by and mode != "gentle":
        t60 = (by["reverb"][0].get("extra") or {}).get("t60_s", 1.5)
        add("dereverb", {"t60": t60, "amount": 0.4 + 0.2 * sc, "floor": 10}, "Надмірне відлуння", ["reverb"])
    if "lf_phase" in by and mode != "gentle":
        add("monobass", {"freq": 120}, "Розфазований бас", ["lf_phase"])
    if "bleed" in by and mode != "gentle":
        src = (by["bleed"][0].get("extra") or {}).get("source")
        if src:
            add("debleed", {"mode": "ref", "source": src, "amount": 0.5 * sc}, "Протікання іншої доріжки", ["bleed"])
    if ("transient_smear" in by or "pre_echo" in by) and mode != "gentle":
        add("transient", {"attack": round(2 + 2 * sc, 1), "sustain": 0, "hf": True}, "Розмиті атаки", ["transient_smear", "pre_echo"])
    if "aliasing" in by and mode == "experimental":
        lo = min(a.get("f_lo") or 20000 for a in by["aliasing"])
        add("lowpass", {"freq": max(14000, lo - 300)}, "Тони біля межі частот", ["aliasing"])
    if cfg.get("experimental"):
        if "bandwidth" in by:
            cut = by["bandwidth"][0].get("f_lo") or 16000
            add("bwext", {"cutoff": cut, "amount": -9, "slope": 8}, "Обмежена смуга (приблизна реконструкція)", ["bandwidth"])
        if kind in ("vocals", "backing") and ("noise" in by or "bleed" in by or "musical_noise" in by):
            steps.append({"algo": "neuralvocal", "params": {"keep": 0.08}, "reason": "Нейро-очищення вокалу", "types": ["noise", "bleed"], "artifacts": [], "sel": None, "neural": True})
    if "true_peak" in by or "clipping" in by:
        add("tplimit", {"ceiling": -1.0, "release": 80}, "Справжній пік вище 0 dBTP", ["true_peak"])
    steps.sort(key=lambda s: ORDER.index(s["algo"]) if s["algo"] in ORDER else 99)
    return steps
