from __future__ import annotations

import re

ROLES = {
    "drums": ("барабан", "ударн", "біт", "біта", "drum", "beat"), "bass": ("бас", "808", "bass"), "chords": ("акорд", "акомпан", "супров", "chord", "accomp"),
    "pad": ("пад", "підкладк", "підклад", "фон", "pad", "background"), "lead": ("мелоді", "лід", "соло", "lead", "melod", "solo"), "arp": ("арпедж", "arp"),
    "counter": ("підголос", "контрмелод", "counter"), "perc": ("перкус", "шейкер", "бубн", "perc", "shaker"), "fx": ("перехід", "переход", "райзер", "riser", "transition"),
    "vocals": ("вокал", "голос", "спів", "vocal", "voice", "singing"),
}
WHOLE = {"біт", "біта", "пад", "пади", "лід", "фон", "pad", "arp", "solo"}
DRUMS = {"kick": (("бочк", "кік", "kick"), (35, 36)), "snare": (("малий барабан", "малого барабан", "снейр", "клеп", "snare", "clap"), (37, 38, 39, 40)),
         "hats": (("хет", "хай-хет", "хайхет", "hi-hat", "hihat", "hat"), (42, 44, 46)), "cymbals": (("тарілк", "креш", "райд", "cymbal", "crash", "ride"), (49, 51, 52, 53, 55, 57, 59))}
VOICES = {
    "violin": ("скрипк", "violin", "fiddle"), "cello": ("віолончел", "cello"), "flute": ("флейт", "сопілк", "flute"), "sax": ("саксофон", "сакс", "sax"),
    "piano": ("піаніно", "фортепіан", "роял", "клавіш", "piano", "keys"), "guitar": ("гітар", "guitar"), "bells": ("дзвіноч", "маримб", "вібрафон", "bell", "marimba"),
    "synth": ("синтезатор", "синт", "synth"), "vox": ("вокальний синт", "вокальним синт", "vocal synth"), "strings": ("струнн", "strings"),
    "choir": ("хор", "choir"), "brass": ("мідн", "труб", "brass", "trumpet"), "organ": ("орган", "organ"),
}
IN_NAME = {
    "violin": ("violin", "скрипк"), "cello": ("cello", "віолончел"), "flute": ("flute", "флейт"), "sax": ("sax", "саксофон"), "piano": ("piano", "rhodes", "піаніно", "рояль", "клавіш"),
    "guitar": ("guitar", "гітар", "strat", "emily"), "bells": ("bell", "дзвін", "marimba", "vibra", "kalimba"), "synth": ("synth", "saw", "лід", "синт", "суперсо", "плак", "пад"),
    "vox": ("вокальний", "vox"), "strings": ("string", "струнн", "violin", "cello", "скрипк"), "choir": ("choir", "хор"), "brass": ("brass", "trumpet", "horn"), "organ": ("organ", "орган"),
}
SECTIONS = {
    "prechorus": ("пре-приспів", "преприспів", "передприспів", "pre-chorus", "prechorus"), "postchorus": ("пост-приспів", "постприспів", "post-chorus"),
    "chorus": ("приспів", "приспіві", "приспіву", "хук", "chorus", "hook"), "verse": ("куплет", "verse"), "intro": ("інтро", "вступ", "початк", "початок", "intro", "beginning"),
    "outro": ("аутро", "кінц", "кінець", "закінчен", "outro", "ending", "the end"), "bridge": ("бридж", "bridge"), "drop": ("дроп", "drop"), "break": ("брейк", "break"),
    "build": ("нарощуван", "білд", "build"),
}
SAME = {"chorus": ("chorus", "drop", "hook"), "drop": ("drop", "chorus"), "break": ("break", "breakdown"), "bridge": ("bridge", "break", "breakdown")}
ORDER = (("перш", 0), ("друг", 1), ("трет", 2), ("четверт", 3), ("останн", -1), ("first", 0), ("second", 1), ("third", 2), ("last", -1))
B = r"(?<![\w'])"


def _has(low: str, words) -> int:
    best = -1
    for w in words:
        m = re.search(B + re.escape(w) + (r"(?![\w'])" if w in WHOLE else ""), low)
        if m and (best < 0 or m.start() < best):
            best = m.start()
    return best


def _any(low: str, *words) -> bool:
    return _has(low, words) >= 0


def _amount(low: str) -> float:
    if _any(low, "трохи", "трішки", "ледь", "злегка", "ледве", "slightly", "a bit", "a little"):
        return 0.5
    if _any(low, "набагато", "значно", "дуже", "сильно", "вдвічі", "much", "a lot", "way "):
        return 2.0
    return 1.0


def _sections(low: str, secs: list) -> tuple[list | None, bool]:
    text = re.sub(r"(?:перед|до|before)\s+(?:the\s+)?(?:\w+\s+)?(?=приспів|дроп|хук|chorus|drop|hook)", "", low)
    before = text != low
    kinds = []
    rest = text
    for kind, words in SECTIONS.items():
        if _has(rest, words) >= 0:
            kinds.append(kind)
            for w in sorted(words, key=len, reverse=True):
                rest = re.sub(B + re.escape(w) + r"\w*", " ", rest)
    if not kinds:
        return None, before
    out = []
    for kind in kinds:
        hit = [s for s in secs if s.get("kind") == kind] or [s for s in secs if s.get("kind") in SAME.get(kind, ())]
        if not hit and kind == "intro" and secs:
            hit = [secs[0]]
        if not hit and kind == "outro" and secs:
            hit = [secs[-1]]
        for w, k in ORDER:
            if _any(text, w) and hit:
                hit = [hit[k]] if -len(hit) <= k < len(hit) else [hit[-1]]
                break
        else:
            m = re.search(r"(?:" + "|".join(re.escape(w) for w in SECTIONS[kind]) + r")\w*\s*(?:№|#)?\s*(\d)(?!\d|\s*(?:дб|db|%|bpm|бпм))", text)
            if m and hit:
                hit = [hit[min(len(hit), max(1, int(m.group(1)))) - 1]]
        out += [s["i"] for s in hit]
    return sorted(set(out)), before


def _targets(low: str, tracks: list) -> tuple[list, list, list]:
    ids, pads, voices = [], [], []
    for name, (words, notes) in DRUMS.items():
        if _has(low, words) >= 0:
            pads += [p for p in notes if p not in pads]
            low = re.sub("|".join(B + re.escape(w) + r"\w*" for w in sorted(words, key=len, reverse=True)), " ", low)
    for v, words in VOICES.items():
        if _has(low, words) >= 0 and not (v == "synth" and "vox" in voices):
            if v == "violin" and "cello" in voices and _has(low, ("скрипк",)) < 0:
                continue
            voices.append(v)
    if "vox" in voices and "synth" in voices:
        voices.remove("synth")
    for role, words in ROLES.items():
        if role == "vocals" and "vox" in voices:
            continue
        if _has(low, words) >= 0:
            ids += [t["id"] for t in tracks if (t.get("role") == role or (role == "vocals" and t.get("kind") == "vocals")) and t["id"] not in ids]
            if not any(t.get("role") == role or (role == "vocals" and t.get("kind") == "vocals") for t in tracks):
                ids.append(f"?{role}")
    for t in tracks:
        nm = str(t.get("name") or "").lower()
        if len(nm) > 3 and nm in low and t["id"] not in ids:
            ids.append(t["id"])
    return ids, pads, voices


def _of_voice(v: str, tracks: list) -> list:
    keys = IN_NAME.get(v, (v,))
    hit = [t["id"] for t in tracks if any(k in str(t.get("inst") or "").lower() for k in keys)]
    lead = [t["id"] for t in tracks if t["id"] in hit and t.get("role") == "lead"]
    return lead if lead and v in ("violin", "cello", "flute", "sax") else hit


def _action(low: str, voices: list, has_target: bool, before: bool, bass: bool = False) -> dict | None:
    k = _amount(low)
    m = re.search(r"(?:на|by|\+|-)?\s*(\d+(?:[.,]\d+)?)\s*(?:дб|db|децибел)", low)
    db = float(m.group(1).replace(",", ".")) if m else None
    m = re.search(r"(?:на|by)\s*(\d{1,3})\s*(?:%|відсот|percent)", low)
    pct = float(m.group(1)) / 100 if m else None
    if _any(low, "скасуй", "відміни", "поверни як було", "поверни назад", "undo"):
        return {"op": "undo"}
    if _any(low, "напруг", "нарост", "райзер", "підведи", "tension", "riser", "build up", "build-up"):
        return {"op": "tension", "amount": k}
    m = re.search(r"(?:темп\w*|bpm|tempo)\D{0,12}(\d{2,3})(?!\s*%)|(\d{2,3})\s*(?:bpm|бпм)", low)
    if m and pct is None:
        return {"op": "tempo", "bpm": float(m.group(1) or m.group(2))}
    if not has_target and _any(low, "швидше", "швидш", "прискор", "faster", "speed up"):
        return {"op": "tempo", "rel": round(1 + (pct if pct is not None else 0.06 * k), 4)}
    if not has_target and _any(low, "повільніш", "сповільн", "уповільн", "slower", "slow down"):
        return {"op": "tempo", "rel": round(1 - (pct if pct is not None else 0.06 * k), 4)}
    if _any(low, "октав", "octave"):
        return {"op": "shift", "semis": -12 if _any(low, "нижч", "вниз", "опусти", "lower", "down") else 12}
    m = re.search(r"(\d+|пів|на)\s*(півтон|полутон|тон|semitone|tone)", low)
    if _any(low, "тональн", "транспон", "півтон", "тоном", "на тон", "key", "transpose", "semitone") or (m and _any(low, "вищ", "нижч", "підніми", "опусти")):
        from .prompt import parse

        to = parse(low).get("key")
        if to:
            return {"op": "key", "to": to}
        n = re.search(r"(\d+)\s*(півтон|полутон|semitone)", low)
        t = re.search(r"(\d+)\s*(?:тон|tone)", low)
        s = int(n.group(1)) if n else 2 * int(t.group(1)) if t else 1 if "півтон" in low or "semitone" in low else 2
        return {"op": "key", "semis": -s if _any(low, "нижч", "вниз", "опусти", "lower", "down") else s}
    if _any(low, "по колу", "зацикл", "цикл", "loop"):
        return {"op": "loop"}
    if _any(low, "зіграй", "програй", "увімкни пісню", "слухати", "послухат", "грай", "play"):
        return {"op": "play"}
    if _any(low, "зупини", "стоп", "пауза", "stop", "pause"):
        return {"op": "stop"}
    if _any(low, "замін", "зміни інструмент", "нехай грає", "хай грає", "постав", "replace", "swap", "change to", "played by") and voices:
        return {"op": "inst", "voice": voices[-1]}
    if _any(low, "додай", "добав", "add") and (voices or has_target) and not _any(low, "ревер", "відлун", "простор", "гучн", "низ", "верх", "яскрав", "reverb", "echo", "bass boost"):
        return {"op": "add"}
    if _any(low, "ревер", "відлун", "луна", "простор", "просторо", "reverb", "echo", "space", "spacious", "wet"):
        less = _any(low, "менш", "прибер", "без", "сухі", "less", "remove", "dry", "no ")
        return {"op": "space", "db": round((-8 if less else 6) * k, 1)}
    if _any(low, "сухіш", "ближч", "dry", "closer"):
        return {"op": "space", "db": round(-8 * k, 1)}
    if _any(low, "інш", "перепиш", "нову", "нова", "новий", "нові", "заново", "different", "another", "rewrite", "new "):
        return {"op": "regen"}
    if _any(low, "простіш", "простий", "прості", "спрости", "менше нот", "рідш", "simpler", "simplify", "fewer notes", "sparser"):
        return {"op": "dense", "v": 0.15}
    if _any(low, "складніш", "насичен", "рухлив", "щільніш", "більше нот", "багатш", "busier", "denser", "richer", "more complex"):
        return {"op": "dense", "v": 0.9}
    if _any(low, "яскравіш", "дзвінкіш", "світліш", "чіткіш", "розбірлив", "більше верх", "brighter", "crisper", "clearer", "more treble"):
        return {"op": "tone", "v": round(3 * k, 1)}
    if _any(low, "тепліш", "глухіш", "темніш", "м'якіш", "мʼякш", "м'якш", "менше верх", "різк", "warmer", "darker", "softer tone", "less harsh", "harsh"):
        return {"op": "tone", "v": round(-3 * k, 1)}
    if not bass and _any(low, "більше бас", "більше низ", "глибш", "more bass", "more low", "deeper"):
        return {"op": "low", "v": round(3 * k, 1)}
    if not bass and _any(low, "менше бас", "менше низ", "less bass", "less low"):
        return {"op": "low", "v": round(-3 * k, 1)}
    if _any(low, "потужніш", "сильніш", "енергійніш", "драйв", "масштабніш", "bigger", "powerful", "punchier", "more energy", "energetic"):
        return {"op": "power", "db": round(1.5 * k, 1)}
    if _any(low, "спокійніш", "calmer", "less energy"):
        return {"op": "power", "db": round(-2 * k, 1)}
    if _any(low, "згас", "затих", "плавне закінч", "плавно закінч", "fade out", "fade-out"):
        return {"op": "fade"}
    if _any(low, "ліворуч", "вліво", "лівіше", "left"):
        return {"op": "pan", "v": round(-0.35 * k, 2)}
    if _any(low, "праворуч", "вправо", "правіше", "right"):
        return {"op": "pan", "v": round(0.35 * k, 2)}
    if _any(low, "по центру", "в центр", "center", "centre"):
        return {"op": "pan", "v": 0, "abs": True}
    if _any(low, "гучніш", "голосніш", "підсил", "додай гучн", "підніми", "louder", "turn up", "boost", "raise", "more "):
        return {"op": "vol", "db": round(db if db is not None else 3 * k, 1)}
    if _any(low, "тихіш", "тихш", "приглуш", "зменш гучн", "послаб", "опусти", "quieter", "softer", "turn down", "lower", "less "):
        return {"op": "vol", "db": -round(db if db is not None else 3 * k, 1)}
    if _any(low, "більше"):
        return {"op": "vol", "db": round(db if db is not None else 3 * k, 1)}
    if _any(low, "менше"):
        return {"op": "vol", "db": -round(db if db is not None else 3 * k, 1)}
    if _any(low, "поверни", "увімкни", "включи", "unmute", "turn on", "bring back"):
        return {"op": "on"}
    if _any(low, "лише", "тільки", "залиш", "only", "solo"):
        return {"op": "solo"}
    if _any(low, "прибер", "вимкни", "видали", "забери", "без", "заглуши", "remove", "mute", "delete", "without", "no ", "turn off", "get rid"):
        return {"op": "off"}
    if has_target and voices and _any(low, "на", "to", "on"):
        return {"op": "inst", "voice": voices[-1]}
    return {"op": "tension", "amount": k} if before and not has_target else None


NEEDS = {"vol", "on", "off", "solo", "tone", "low", "space", "pan", "shift", "inst", "add", "regen", "dense"}


def parse(text: str, tracks: list | None = None, sections: list | None = None, scope: list | None = None) -> dict:
    tracks, sections = tracks or [], sections or []
    ops, unknown = [], []
    low_all = str(text or "")[:400].lower().replace("ʼ", "'").replace("’", "'").replace("ё", "е")
    for w, d in (("один", 1), ("два", 2), ("дві", 2), ("три", 3), ("чотири", 4), ("one", 1), ("two", 2), ("three", 3)):
        low_all = re.sub(B + w + r"(?=\s+(?:пів)?(?:тон|дб|децибел|semi|tone|db))", str(d), low_all)
    for sent in re.split(r"[;\n!?]|\.(?!\d)", low_all):
        carry: dict = {"ids": [], "pads": [], "voices": [], "text": ""}
        prev: dict = {}
        sec_keep = None
        parts = [p.strip() for p in re.split(r",(?!\d)|\s+(?:і|й|та|а|але|потім|and|then|but)\s+", sent) if p and p.strip()]
        for part in parts:
            sec, before = _sections(part, sections)
            sec = sec if sec is not None else sec_keep
            sec_keep = sec
            ids, pads, voices = _targets(part, tracks)
            act = _action(part, voices, bool(ids or pads or voices), before, any(t["id"] in ids and t.get("role") == "bass" for t in tracks))
            if act is None:
                carry["ids"] += [i for i in ids if i not in carry["ids"]]
                carry["pads"] += pads
                carry["voices"] += voices
                carry["text"] = (carry["text"] + " " + part).strip()
                continue
            ids, pads, voices = carry["ids"] + [i for i in ids if i not in carry["ids"]], carry["pads"] + pads, carry["voices"] + voices
            carry = {"ids": [], "pads": [], "voices": [], "text": ""}
            op = dict(act)
            if op["op"] == "inst":
                ids = ids or [t["id"] for t in tracks if t.get("role") == "lead"]
                others = [v for v in voices if v != op["voice"]]
                for v in others:
                    ids = _of_voice(v, tracks) or ids
            elif op["op"] == "add":
                op["voices"] = voices
                op["roles"] = [i[1:] for i in ids if i.startswith("?")]
                have = [i for i in ids if not i.startswith("?")]
                if have and not op["roles"] and not voices:
                    op = {"op": "on", "alt": "vol"}
                ids = have
            elif voices and not ids and not pads:
                for v in voices:
                    ids += [i for i in _of_voice(v, tracks) if i not in ids]
                if not ids and op["op"] in NEEDS:
                    unknown.append(part)
                    continue
            if op["op"] in NEEDS and not (ids or pads) and op["op"] not in ("add",) and prev.get("ids") is not None and (prev.get("ids") or prev.get("pads")):
                ids, pads = list(prev["ids"]), list(prev["pads"])
            missing = [i[1:] for i in ids if i.startswith("?")]
            ids = [i for i in ids if not i.startswith("?")]
            if op["op"] in NEEDS and op["op"] != "add" and missing and not ids and not pads:
                unknown.append(part)
                continue
            if op["op"] in ("off", "on", "solo", "pan", "shift", "inst") and not (ids or pads):
                unknown.append(part)
                continue
            op["ids"], op["pads"] = ids, sorted(set(pads))
            op["sec"] = sec if sec is not None else scope
            op["text"] = part
            ops.append(op)
            prev = {"ids": ids, "pads": pads}
        if carry["text"]:
            unknown.append(carry["text"])
    return {"ops": ops, "unknown": unknown}
