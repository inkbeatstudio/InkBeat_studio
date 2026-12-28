from __future__ import annotations

import random
import re

from . import contracts as K
from . import theory as T
from .harmony import chord_at

UA_V = set("аеєиіїоуюяАЕЄИІЇОУЮЯ")
EN_V = set("aeiouyAEIOUY")
HEADERS = [
    (r"(пре-?\s*приспів|pre-?\s*chorus)", "prechorus"),
    (r"(після\s+приспіву|пост-?\s*приспів|post-?\s*chorus)", "postchorus"),
    (r"(приспів|chorus|хук|hook|refrain)", "chorus"),
    (r"(куплет|verse)", "verse"),
    (r"(бридж|брідж|bridge|міст)", "bridge"),
    (r"(інтро|вступ|intro)", "intro"),
    (r"(аутро|кінцівка|закінчення|outro)", "outro"),
]
EN_WEAK = set("a an the and or but of to in on at for with by from as is am are was were be been my your his her its our their me you him us them it i we he she they this that than so do does did not no if".split())
UA_WEAK = set("і й та а але чи як що де не ні ж же би б в у з із зі до на по за під над при від без для про через мій моя моє мої твій твоя твоє твої свій своя наш ваш його її їх ми ви ти я він вона воно вони це той та те".split())
RANGES = {"low_male": (43, 62), "male": (47, 67), "female": (55, 74), "high_female": (60, 79)}
RANGE_NAMES = {"low_male": "Низький чоловічий (бас, баритон)", "male": "Чоловічий (баритон, тенор)", "female": "Жіночий (альт, мецо)", "high_female": "Високий жіночий (сопрано)"}


def _is_ua(w: str) -> bool:
    return bool(re.search(r"[а-яіїєґ]", w, re.I))


def split_word(w: str) -> list[str]:
    if _is_ua(w):
        idx = [i for i, ch in enumerate(w) if ch in UA_V]
        if len(idx) <= 1:
            return [w]
        out, start = [], 0
        for j in range(len(idx) - 1):
            gap = sum(1 for ch in w[idx[j] + 1: idx[j + 1]] if ch not in "'’ʼ")
            cut = idx[j] + 1 + (1 if gap >= 2 else 0)
            out.append(w[start:cut])
            start = cut
        out.append(w[start:])
        return out
    low = re.sub(r"[^a-z]", "", w.lower())
    body = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", low)
    body = re.sub(r"^y", "", body)
    n = max(1, len(re.findall(r"[aeiouy]{1,2}", body)))
    if n <= 1:
        return [w]
    parts = re.findall(r"[^aeiouy]*[aeiouy]+(?:[^aeiouy]*$|[^aeiouy](?=[^aeiouy]))?", w, re.I)
    return parts if len(parts) == n and "".join(parts) == w else [w]


def _stress_index(word: str, parts: list[str], table: dict) -> int:
    n = len(parts)
    if n == 1:
        return 0
    plain = word.lower()
    if "+" in word:
        pos = word.index("+")
        before = word[:pos].replace("+", "")
        return max(0, sum(1 for ch in before if ch in UA_V or ch in EN_V) - 1)
    caps = [i for i, ch in enumerate(word) if i > 0 and ch.isupper() and (ch in UA_V or ch in EN_V)]
    if caps and word != word.upper():
        return sum(1 for ch in word[: caps[0]] if ch in UA_V or ch in EN_V)
    if _is_ua(word):
        k = table.get(re.sub(r"[^а-яіїєґ']", "", plain), -1)
        if isinstance(k, int) and k >= 0:
            return min(n - 1, sum(1 for ch in plain[:k] if ch in UA_V))
        return max(0, n - 2)
    return 0 if n == 2 else n - 2


def parse(text: str, stress_table: dict | None = None) -> list[dict]:
    table = stress_table or {}
    blocks, cur, kind = [], [], None
    for raw in str(text or "").replace("\r", "").split("\n"):
        line = raw.strip()
        head = re.sub(r"^[\[(]+|[\])]+$|[:.]$", "", line).strip()
        hk = None
        if line and len(head) <= 40 and (line.startswith("[") or line.endswith(":") or re.fullmatch(r"[^\d\s]+\s*\d*", head)):
            for pat, k in HEADERS:
                if re.fullmatch(rf"\s*{pat}\s*\d*\s*", head, re.I):
                    hk = k
                    break
        if hk:
            if cur:
                blocks.append((kind, cur))
            cur, kind = [], hk
            continue
        if not line:
            if cur:
                blocks.append((kind, cur))
                cur, kind = [], None
            continue
        cur.append(line)
    if cur:
        blocks.append((kind, cur))
    norm = lambda ls: "|".join(re.sub(r"[^\wа-яіїєґ]+", " ", x.lower()).strip() for x in ls)
    seen = {}
    for _, ls in blocks:
        seen[norm(ls)] = seen.get(norm(ls), 0) + 1
    out = []
    for k, ls in blocks:
        if k is None:
            if seen[norm(ls)] > 1:
                k = "chorus"
            else:
                k = "verse"
        lines = []
        for l in ls:
            syl, stress, words = [], [], []
            for w in re.findall(r"[A-Za-zА-Яа-яІіЇїЄєҐґ'’ʼ+]+", l):
                clean = w.replace("+", "")
                parts = split_word(clean)
                si = _stress_index(w, parts, table)
                weak = clean.lower() in (UA_WEAK | EN_WEAK) and len(parts) == 1
                for j, p in enumerate(parts):
                    syl.append(p + ("-" if j < len(parts) - 1 else ""))
                    stress.append(2 if j == si and not weak else 0 if weak or len(parts) > 1 else 1)
                words.append(clean)
            if syl:
                lines.append({"text": l, "syl": syl, "stress": stress})
        if lines:
            out.append({"kind": k, "lines": lines})
    return out


def stress_words(text: str) -> list[str]:
    return sorted({re.sub(r"[^а-яіїєґ']", "", w.lower()) for w in re.findall(r"[А-Яа-яІіЇїЄєҐґ'’ʼ]+", str(text or "")) if len(w) > 1})


def form(sections: list[dict], bar_e: int) -> list[dict]:
    items = []
    if not sections or sections[0]["kind"] != "intro":
        items.append({"kind": "intro", "bars": 4, "lines": []})
    for s in sections:
        if s["kind"] in ("intro", "outro") and not s["lines"]:
            items.append({"kind": s["kind"], "bars": 4, "lines": []})
            continue
        most = max(len(l["syl"]) for l in s["lines"])
        per = 1 if most <= bar_e - 1 else 2 if most <= 2 * bar_e - 1 else 4
        bars = len(s["lines"]) * per
        bars += (-bars) % 2 if bars >= 2 else 0
        items.append({"kind": s["kind"], "bars": bars, "lines": s["lines"], "per_line": per})
    if items[-1]["kind"] != "outro":
        items.append({"kind": "outro", "bars": 4, "lines": []})
    return items


def _align(stress: list[int], slots: int, bpb_eighths: int, beat_e: int = 2) -> list[int] | None:
    n = len(stress)
    last = slots - 2 if slots >= 4 else slots - 1
    if n == 0 or n > last + 1:
        return None
    NEG = -1e9
    best = [[NEG] * (last + 1) for _ in range(n)]
    back = [[-1] * (last + 1) for _ in range(n)]

    def place(i: int, p: int) -> float:
        s = stress[i]
        strong = p % bpb_eighths == 0
        beat = p % beat_e == 0
        half = bpb_eighths >= 4 * beat_e and p % (bpb_eighths // 2) == 0
        if s == 2:
            return 4.0 if strong or half else 2.0 if beat else -3.0
        if s == 1:
            return 1.0 if beat else 0.0
        return -1.5 if strong else -0.3 if beat else 0.3

    for p in range(0, min(3, last + 1)):
        best[0][p] = place(0, p) - 0.5 * p
    for i in range(1, n):
        for p in range(i, last + 1):
            cand = NEG
            arg = -1
            for q in range(max(0, p - 4), p):
                if best[i - 1][q] <= NEG / 2:
                    continue
                gap = p - q
                v = best[i - 1][q] - (0.0 if gap <= 2 else 1.2 * (gap - 2))
                if v > cand:
                    cand, arg = v, q
            if arg >= 0:
                best[i][p] = cand + place(i, p)
                back[i][p] = arg
    end = max(range(last + 1), key=lambda p: best[n - 1][p] - 0.4 * max(0, (last - 2) - p))
    if best[n - 1][end] <= NEG / 2:
        return None
    pos = [end]
    for i in range(n - 1, 0, -1):
        pos.append(back[i][pos[-1]])
    return pos[::-1]


def melody(spec: dict, items: list[dict], vrange: str, seed: int) -> tuple[list, list]:
    lo, hi = RANGES.get(vrange) or RANGES["male"]
    rng = random.Random(seed ^ 0x564F43)
    ppq = spec["ppq"]
    bpb = spec["meter"]["numerator"]
    compound = spec["meter"].get("denominator") == 8
    eighth = ppq // 2
    beat_e = 3 if compound else 2
    bar_t = K.bar_ticks(spec)
    bar_e = bar_t // eighth
    tonic, mode = spec["key"]["tonic"], spec["key"]["mode"]
    scale = T.scale_pcs(tonic, mode)
    mod = spec.get("modulation") or {}
    notes, syls, memo = [], [], {}
    sec_by_index = spec["sections"]
    for idx, it in enumerate(items):
        s = sec_by_index[idx]
        if not it.get("lines"):
            continue
        per = it.get("per_line", 2)
        center = (lo + hi) // 2 + (3 if it["kind"] in ("chorus", "postchorus") else -2 if it["kind"] == "verse" else 0)
        for li, line in enumerate(it["lines"]):
            t0 = s["start_tick"] + li * per * bar_t
            slots = per * bar_e
            grid = eighth
            pos = _align(line["stress"], slots, bar_e, beat_e)
            if pos is None:
                grid = eighth // 2
                pos = _align(line["stress"], slots * 2, bar_e * 2, beat_e * 2)
            if pos is None:
                pos = [min(i, slots * 2 - 1) for i in range(len(line["stress"]))]
                grid = max(1, (per * bar_t) // max(1, len(pos) + 1))
            key = (line["text"].lower().strip(), it["kind"])
            shape = memo.get(key)
            pitches = []
            if shape and len(shape) == len(pos):
                pitches = list(shape)
            else:
                rise = rng.choice([1, 1, -1])
                p = T.nearest(center + rng.choice([-2, 0, 2]), scale, lo, hi)
                for i, st in enumerate(line["stress"]):
                    at = t0 + pos[i] * grid
                    c = chord_at(spec["chords"], at)
                    tones = T.chord_pcs(c["root"], c["quality"])
                    frac = i / max(1, len(pos) - 1)
                    target = center + rise * (4 * (1 - abs(2 * frac - 1)) - 1)
                    if i == len(pos) - 1:
                        p = T.nearest(p, [c["root"] % 12, tones[1] if len(tones) > 1 else c["root"] % 12], lo, hi)
                    elif st == 2:
                        p = T.nearest(0.5 * p + 0.5 * target + rng.choice([-1, 0, 1]), tones, lo, hi)
                    else:
                        step = rng.choice([-2, -1, 1, 2]) if abs(p - target) < 3 else (2 if target > p else -2)
                        p = T.nearest(p + step, scale, lo, hi)
                    pitches.append(p)
                memo[key] = list(pitches)
            for i in range(len(pos)):
                at = t0 + pos[i] * grid
                nxt = t0 + pos[i + 1] * grid if i + 1 < len(pos) else t0 + per * bar_t - eighth
                du = max(grid // 2, nxt - at - 20)
                pitch = pitches[i] + (mod["semitones"] if mod and at >= mod["start_tick"] else 0)
                vel = 100 if line["stress"][i] == 2 else 84 if line["stress"][i] == 1 else 74
                notes.append([int(at), int(du), int(pitch), vel])
                syls.append([round(at / K.beat_ticks(spec), 4), line["syl"][i]])
    return notes, syls


def build(text: str, req: dict, stress_table: dict | None = None) -> dict:
    from . import engine as E

    secs = parse(text, stress_table)
    if not secs:
        raise K.SpecError("У тексті немає рядків, з яких можна скласти пісню.")
    plan0 = E.plan(dict(req, seconds=60))
    bar_e = K.bar_ticks(plan0) // (plan0["ppq"] // 2)
    items = form(secs, bar_e)
    exclude = sorted(set((req.get("exclude") or []) + ["lead", "counter"]))
    spec = E.generate(dict(req, sections_exact=[{"kind": x["kind"], "bars": x["bars"]} for x in items], exclude=exclude))
    vrange = str(req.get("voice") or "male")
    notes, syls = melody(spec, items, vrange, spec["seed"])
    tid = "arr_vocal"
    from . import mixplan as MP
    from . import profiles as PR

    from . import mood as MD

    prof = MD.profile(spec["genre"], spec.get("mood"))
    ref = dict(prof["inst"]["lead"])
    mix = dict(MP.ROLE_MIX["lead"])
    spec["tracks"].append({"id": tid, "role": "lead", "name": "Вокальна мелодія", "color": "#ec4899", "instrument_ref": ref,
                           "notes": [{"id": f"{tid}_{i}", "start_tick": n[0], "duration_tick": n[1], "pitch": n[2], "velocity": n[3]} for i, n in enumerate(notes)],
                           "fx": MP.chain("lead", prof["arch"], ref), "mix": {"vol": mix["vol"], "pan": 0.0}, "sends": {"bus_rev": mix["rev"], "bus_dly": mix["dly"]},
                           "automation": {}, "glide": False})
    if req.get("harmony", True):
        spans = [(x["start_tick"], x["end_tick"]) for x in spec["sections"] if x["kind"] in ("chorus", "postchorus")]
        scale = sorted(T.scale_pcs(spec["key"]["tonic"], spec["key"]["mode"]))
        lo = RANGES.get(vrange, RANGES["male"])[0] - 5

        def third_below(p0):
            q, k = p0, 0
            while k < 2 and q > 0:
                q -= 1
                if q % 12 in scale:
                    k += 1
            return q

        hn = []
        for n in notes:
            if any(a <= n[0] < b for a, b in spans):
                q = third_below(n[2])
                if q >= lo:
                    hn.append([n[0], n[1], q, max(40, int(n[3] * 0.72))])
        if len(hn) >= 8:
            hid = "arr_vocal_harm"
            href = PR.gm(52, 0, "Choir Aahs")
            hmix = dict(MP.ROLE_MIX["counter"])
            spec["tracks"].append({"id": hid, "role": "counter", "name": "Бек-вокал (терція)", "color": "#f472b6", "instrument_ref": href,
                                   "notes": [{"id": f"{hid}_{i}", "start_tick": n[0], "duration_tick": n[1], "pitch": n[2], "velocity": n[3]} for i, n in enumerate(hn)],
                                   "fx": MP.chain("counter", prof["arch"], href), "mix": {"vol": hmix["vol"], "pan": 0.25}, "sends": {"bus_rev": hmix["rev"] + 3, "bus_dly": hmix["dly"]},
                                   "automation": {}, "glide": False})
    spec["syl"] = {tid: syls}
    spec["lyrics"] = {"text": str(text), "voice": vrange, "sections": [{"kind": x["kind"], "bars": x["bars"], "lines": len(x.get("lines") or [])} for x in items]}
    spec["warnings"] = K.validate(spec)
    return spec
