from __future__ import annotations

import re

UA_NOTES = {"до": 0, "ре": 2, "мі": 4, "фа": 5, "соль": 7, "сіль": 7, "ля": 9, "сі": 11}
ROLE_WORDS = {
    "drums": ("барабан", "ударн", "drums", "drum"), "bass": ("бас", "bass", "808"), "lead": ("мелоді", "лід", "lead", "melody"),
    "pad": ("пад", "pad", "хор", "choir"), "arp": ("арпедж", "arp"), "chords": ("акорд", "піаніно", "гітар", "chords", "piano", "guitar"),
    "perc": ("перкус", "perc", "шейкер"), "counter": ("струнн", "strings", "контрмелод"), "fx": ("райзер", "ефект", "переход", "fx", "riser"),
}
VOICE_WORDS = {
    "cello": ("віолончел", "cello"), "violin": ("скрипк", "скрипал", "violin", "fiddle"), "flute": ("флейт", "сопілк", "flute"), "sax": ("саксофон", "sax"),
    "piano": ("піаніно", "фортепіан", "роял", "клавіш", "piano"), "guitar": ("гітар", "guitar"), "bells": ("дзвіночк", "маримб", "вібрафон", "bells", "marimba"),
    "synth": ("синтезатор", "synth lead"),
}


def parse(text: str) -> dict:
    t = (text or "").strip()
    low = t.lower()
    out: dict = {}
    m = re.search(r"(\d{2,3})\s*(?:bpm|бпм|уд\.?\s*/?\s*хв|ударів)", low) or re.search(r"(?:bpm|темп)\s*[:=]?\s*(\d{2,3})", low)
    if m:
        out["bpm"] = int(m.group(1))
    m = re.search(r"\b([a-g])\s*(#|b|♯|♭)?\s*(minor|major|min|maj|moll|dur|m)\b", low)
    if m:
        acc = {"♯": "#", "♭": "b"}.get(m.group(2) or "", m.group(2) or "")
        mode = "minor" if m.group(3) in ("minor", "min", "moll", "m") else "major"
        out["key"] = f"{m.group(1).upper()}{acc} {mode}"
    else:
        m = re.search(r"\b(до|ре|мі|фа|соль|сіль|ля|сі)\s*(дієз|бемоль)?\s*(мінор|мажор)", low)
        if m:
            pc = (UA_NOTES[m.group(1)] + (1 if m.group(2) == "дієз" else -1 if m.group(2) == "бемоль" else 0)) % 12
            names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
            out["key"] = f"{names[pc]} {'minor' if m.group(3) == 'мінор' else 'major'}"
    m = re.search(r"\b(\d{1,2}):([0-5]\d)\b", low)
    if m and not re.search(r"\b\d{1,2}:[0-5]\d\s*(?:am|pm|год)", low):
        out["seconds"] = int(m.group(1)) * 60 + int(m.group(2))
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(хв|min|хвилин)\w*\.?(?:\s*(?:і|та|and)?\s*(\d{1,2})\s*(с|сек|секунд|s|sec)\w*)?", low)
    if m and "seconds" not in out:
        out["seconds"] = float(m.group(1).replace(",", ".")) * 60 + (float(m.group(3)) if m.group(3) else 0)
    m2 = re.search(r"(\d{1,3})\s*(с|сек|секунд|s|sec)\w*\b", low)
    if m2 and "seconds" not in out:
        out["seconds"] = float(m2.group(1))
    m = re.search(r"\b(12|[2-7])\s*/\s*([248])\b", low)
    if m:
        out["meter"] = [int(m.group(1)), int(m.group(2))]
    if any(w in low for w in ("спокійн", "повільн", "slow", "ніжн", "м'як", "мʼяк", "calm", "soft", "chill", "сумн")):
        out["energy"] = 0.45
    if any(w in low for w in ("енергійн", "швидк", "fast", "драйв", "агресив", "потужн", "важк", "aggressive", "energetic", "hard", "heavy", "бойов")):
        out["energy"] = 0.9
    if any(w in low for w in ("мрійлив", "dreamy", "ейфорі")):
        out.setdefault("energy", 0.55)
    if any(w in low for w in ("сумн", "темн", "меланхол", "трагі", "sad", "dark", "melanchol")):
        out["mode"] = "minor"
    elif any(w in low for w in ("радісн", "весел", "світл", "щаслив", "happy", "joyful", "bright")):
        out["mode"] = "major"
    if any(w in low for w in ("радісн", "весел", "щаслив", "happy", "joyful")):
        out.setdefault("energy", 0.8)
    if any(w in low for w in ("темн", "dark")):
        out.setdefault("energy", 0.7)
    if any(w in low for w in ("простий", "простіш", "мінімал", "minimal", "simple")):
        out["complexity"] = 0.3
    if any(w in low for w in ("складн", "насичен", "багат", "complex", "rich")):
        out["complexity"] = 0.8
    excl = []
    for role, words in ROLE_WORDS.items():
        for w in words:
            if re.search(r"(?<!\w)(без|no|without)\s+(\w+\s+)?" + re.escape(w), low):
                excl.append(role)
                break
    if "drums" in excl:
        excl.append("perc")
    for name, words in VOICE_WORDS.items():
        hit = next((m for m in (re.search(r"(?<!\w)" + re.escape(w), low) for w in words) if m), None)
        if hit and not re.search(r"(?:без|no|without)\s+(?:\w+\s+)?$", low[: hit.start()]):
            out["voice"] = name
            break
    if excl:
        out["exclude"] = sorted(set(excl))
    if re.search(r"hook (?:at|in) the (?:start|beginning)|start(?:s|ing)? with (?:the |a )?(?:hook|chorus)|hook first|з приспіву|почина\w* з (?:приспіву|хука|хуку)|хук на початку|приспів на початку", low):
        out["hook_first"] = True
    m = re.search(r"(?:два|2|two)\s+(?:дропи|drops)", low)
    if m:
        out["drops"] = 2
    return out
