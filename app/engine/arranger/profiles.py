from __future__ import annotations

import copy
import re


def gm(program, bank=0, name=""):
    return {"engine": "gm", "program": program, "bank": bank, "name": name}


def syn(preset):
    return {"engine": "synth", "preset": preset}


def se1(inst, preset="Аналоговий бас"):
    return {"engine": "synth", "preset": preset, "pack": ["se1", inst]}


def kit(kit_id, pk=None, gm_kit=None):
    return {"engine": "kit", "kit": kit_id, "pk": pk, "gm_kit": gm_kit}


def gmkit(program, name=""):
    return {"engine": "gmkit", "program": program, "name": name}


PROG = {
    "pop_minor": [["i", "VI", "III", "VII"], ["i", "iv", "VI", "V"], ["VI", "VII", "i", "i"], ["i", "VII", "VI", "VII"]],
    "pop_major": [["I", "V", "vi", "IV"], ["vi", "IV", "I", "V"], ["I", "vi", "IV", "V"], ["IV", "I", "V", "vi"]],
    "ballad_minor": [["i", "VI", "III", "VII"], ["i", "v", "VI", "III", "iv", "i", "iv", "V"], ["VI", "III", "VII", "i"]],
    "ballad_major": [["I", "V", "vi", "iii", "IV", "I", "IV", "V"], ["I", "iii", "vi", "IV"], ["IV", "V", "iii", "vi"]],
    "dark_minor": [["i", "VI", "iv", "V"], ["i", "i", "VI", "VII"], ["i", "iv", "i", "V"], ["i", "VI", "VII", "i"]],
    "trap_minor": [["i", "VI", "III", "VII"], ["i", "iv", "VI", "V"], ["i", "VI", "iv", "i"], ["i", "bII", "VI", "V"]],
    "sad_minor": [["i", "VI", "III", "VII"], ["VI", "VII", "i", "III"], ["i", "iv", "VI", "VII"], ["iv", "VI", "i", "VII"], ["i", "III", "VII", "VI"], ["i", "v", "VI", "iv"], ["VI", "i", "VII", "iv"]],
    "edm_minor": [["VI", "VII", "i", "i"], ["i", "VI", "III", "VII"], ["iv", "VI", "VII", "i"], ["VI", "III", "VII", "i"]],
    "house_minor": [["i7", "iv7", "VII", "III"], ["i7", "VI", "iv7", "V"], ["i9", "iv9", "i9", "VII"]],
    "house_major": [["IVmaj7", "iii7", "ii7", "Imaj7"], ["Imaj7", "vi7", "ii7", "V"], ["ii7", "V", "Imaj7", "vi7"]],
    "jazzy": [["ii7", "V7", "Imaj7", "vi7"], ["Imaj7", "vi7", "ii7", "V7"], ["iii7", "vi7", "ii7", "V7"]],
    "jazzy_minor": [["i7", "iv7", "VII7", "IIImaj7"], ["i9", "VImaj7", "ii", "V7"], ["iv7", "VII7", "IIImaj7", "VImaj7"]],
    "techno_minor": [["i", "i", "i", "VI"], ["i", "VII", "i", "VI"], ["i", "i", "iv", "i"]],
    "trance_minor": [["VI", "VII", "i", "III"], ["i", "VI", "III", "VII"], ["iv", "VI", "VII", "i"]],
    "rock_major": [["I", "V", "vi", "IV"], ["I", "IV", "vi", "V"], ["vi", "IV", "I", "V"]],
    "rock_minor": [["i", "VII", "VI", "VII"], ["i", "VI", "VII", "i"], ["i", "III", "VII", "VI"]],
    "folk_major": [["I", "IV", "I", "V"], ["vi", "IV", "I", "V"], ["I", "V", "IV", "IV"]],
    "folk_minor": [["i", "VII", "VI", "VII"], ["i", "iv", "VII", "III"], ["i", "VI", "VII", "i"]],
    "cine_minor": [["i", "VI", "III", "VII"], ["i", "iv", "VI", "V"], ["VI", "iv", "i", "V"], ["i", "VI", "iv", "VII"]],
    "latin_minor": [["i", "VI", "III", "VII"], ["i", "VII", "VI", "VII"], ["i", "iv", "VII", "III"]],
    "afro_major": [["I", "vi", "IV", "V"], ["ii7", "V", "Imaj7", "Imaj7"], ["IV", "V", "iii", "vi"]],
    "lofi": [["ii7", "V7", "Imaj7", "IVmaj7"], ["Imaj7", "iii7", "vi7", "IVmaj7"], ["IVmaj7", "iii7", "ii7", "Imaj7"]],
}

FORMS = {
    "song": [("intro", 0.30), ("verse", 0.50), ("prechorus", 0.65), ("chorus", 0.95), ("verse", 0.55), ("prechorus", 0.70), ("chorus", 1.0), ("bridge", 0.55), ("chorus", 1.0), ("outro", 0.30)],
    "club": [("intro", 0.35), ("build", 0.6), ("drop", 1.0), ("breakdown", 0.35), ("build", 0.7), ("drop", 1.0), ("outro", 0.35)],
    "bass": [("intro", 0.3), ("build", 0.65), ("drop", 1.0), ("breakdown", 0.3), ("build", 0.75), ("drop", 1.0), ("outro", 0.3)],
    "beat": [("intro", 0.35), ("verse", 0.62), ("chorus", 0.95), ("verse", 0.68), ("chorus", 1.0), ("breakdown", 0.45), ("chorus", 1.0), ("outro", 0.3)],
    "chill": [("intro", 0.3), ("verse", 0.55), ("chorus", 0.75), ("verse", 0.6), ("bridge", 0.5), ("chorus", 0.8), ("outro", 0.3)],
    "cine": [("intro", 0.2), ("verse", 0.45), ("build", 0.7), ("chorus", 1.0), ("breakdown", 0.4), ("build", 0.8), ("chorus", 1.0), ("outro", 0.25)],
    "ballad": [("intro", 0.25), ("verse", 0.4), ("chorus", 0.75), ("verse", 0.5), ("chorus", 0.85), ("bridge", 0.6), ("chorus", 1.0), ("outro", 0.25)],
}

FORM_VARIANTS = {
    "song": [
        FORMS["song"],
        [("intro", 0.30), ("verse", 0.50), ("chorus", 0.95), ("verse", 0.55), ("chorus", 1.0), ("bridge", 0.55), ("chorus", 1.0), ("outro", 0.30)],
        [("intro", 0.30), ("verse", 0.50), ("prechorus", 0.65), ("chorus", 0.95), ("verse", 0.55), ("prechorus", 0.70), ("chorus", 1.0), ("breakdown", 0.40), ("chorus", 1.0), ("outro", 0.30)],
        [("intro", 0.35), ("chorus", 0.80), ("verse", 0.55), ("prechorus", 0.70), ("chorus", 1.0), ("bridge", 0.50), ("chorus", 1.0), ("outro", 0.30)],
    ],
    "beat": [
        FORMS["beat"],
        [("intro", 0.35), ("chorus", 0.90), ("verse", 0.62), ("chorus", 0.95), ("verse", 0.68), ("chorus", 1.0), ("outro", 0.30)],
        [("intro", 0.35), ("verse", 0.62), ("chorus", 0.95), ("verse", 0.68), ("bridge", 0.50), ("chorus", 1.0), ("outro", 0.30)],
        [("intro", 0.30), ("verse", 0.58), ("verse", 0.62), ("chorus", 0.95), ("breakdown", 0.40), ("verse", 0.68), ("chorus", 1.0), ("outro", 0.30)],
    ],
    "club": [
        FORMS["club"],
        [("intro", 0.35), ("breakdown", 0.30), ("build", 0.6), ("drop", 1.0), ("breakdown", 0.35), ("build", 0.7), ("drop", 1.0), ("outro", 0.35)],
        [("intro", 0.35), ("drop", 0.8), ("breakdown", 0.35), ("build", 0.75), ("drop", 1.0), ("outro", 0.35)],
    ],
    "bass": [
        FORMS["bass"],
        [("intro", 0.3), ("build", 0.65), ("drop", 1.0), ("breakdown", 0.3), ("build", 0.75), ("drop", 1.0), ("breakdown", 0.35), ("drop", 1.0), ("outro", 0.3)],
        [("intro", 0.3), ("breakdown", 0.3), ("build", 0.7), ("drop", 1.0), ("breakdown", 0.3), ("build", 0.8), ("drop", 1.0), ("outro", 0.3)],
    ],
    "chill": [
        FORMS["chill"],
        [("intro", 0.3), ("verse", 0.55), ("chorus", 0.75), ("bridge", 0.5), ("verse", 0.6), ("chorus", 0.8), ("outro", 0.3)],
        [("intro", 0.3), ("chorus", 0.7), ("verse", 0.55), ("chorus", 0.8), ("bridge", 0.5), ("chorus", 0.8), ("outro", 0.3)],
    ],
    "cine": [
        FORMS["cine"],
        [("intro", 0.2), ("build", 0.6), ("chorus", 0.95), ("breakdown", 0.4), ("verse", 0.5), ("build", 0.8), ("chorus", 1.0), ("outro", 0.25)],
    ],
    "ballad": [
        FORMS["ballad"],
        [("intro", 0.25), ("verse", 0.4), ("verse", 0.5), ("chorus", 0.8), ("bridge", 0.6), ("chorus", 1.0), ("outro", 0.25)],
        [("intro", 0.25), ("verse", 0.4), ("prechorus", 0.55), ("chorus", 0.8), ("verse", 0.5), ("prechorus", 0.6), ("chorus", 0.9), ("bridge", 0.6), ("chorus", 1.0), ("outro", 0.25)],
    ],
}
HOOK_FIRST = {"song": 3, "beat": 1, "chill": 2}

ACTIVE = {
    "song": {"intro": ["chords", "pad", "lead"], "verse": ["drums", "bass", "chords", "lead"], "prechorus": ["drums", "bass", "chords", "pad", "arp", "fx"],
             "chorus": ["drums", "perc", "bass", "chords", "pad", "lead", "arp", "counter", "fx"], "postchorus": ["drums", "perc", "bass", "chords", "pad", "lead", "arp"], "bridge": ["chords", "pad", "bass", "lead"],
             "outro": ["chords", "pad", "lead"]},
    "club": {"intro": ["drums", "perc", "fx"], "verse": ["drums", "perc", "bass", "chords", "pad"], "build": ["drums", "perc", "chords", "pad", "arp", "fx"],
             "drop": ["drums", "perc", "bass", "chords", "lead", "arp", "fx"], "breakdown": ["pad", "chords", "lead", "fx"], "outro": ["drums", "perc", "bass"]},
    "bass": {"intro": ["pad", "arp", "fx"], "build": ["drums", "pad", "arp", "chords", "fx"], "drop": ["drums", "perc", "bass", "chords", "lead", "fx"],
             "breakdown": ["pad", "chords", "lead", "fx"], "outro": ["pad", "arp"]},
    "beat": {"intro": ["chords", "lead"], "verse": ["drums", "bass", "chords", "lead"], "chorus": ["drums", "perc", "bass", "chords", "lead", "pad", "counter", "fx"],
             "postchorus": ["drums", "perc", "bass", "chords", "lead"], "breakdown": ["chords", "pad", "lead"], "outro": ["chords", "lead"]},
    "chill": {"intro": ["chords", "pad"], "verse": ["drums", "bass", "chords", "lead", "fx"], "chorus": ["drums", "perc", "bass", "chords", "pad", "lead", "counter"],
              "bridge": ["chords", "pad", "lead", "fx"], "outro": ["chords", "pad"]},
    "cine": {"intro": ["pad"], "verse": ["pad", "chords", "lead"], "build": ["pad", "chords", "bass", "drums", "arp", "fx"],
             "chorus": ["pad", "chords", "bass", "drums", "perc", "lead", "counter", "fx"], "breakdown": ["pad", "lead"], "outro": ["pad", "chords"]},
    "ballad": {"intro": ["chords"], "verse": ["chords", "lead", "bass"], "chorus": ["chords", "pad", "bass", "drums", "lead", "counter"],
               "bridge": ["chords", "pad", "lead", "bass"], "outro": ["chords", "lead"]},
}

ARCH = {
    "pop": dict(bpm=(116, 124), modes=("minor", "major"), keys=["A minor", "F# minor", "C minor", "C major", "G major"], swing=0.0, form="song", hr=1,
                prog={"minor": "pop_minor", "major": "pop_major"}, drums="pop", bass="pop", chords="piano_pop", pad="hold", arp="pluck16", lead="pop", counter="pad_top",
                inst={"drums": kit("909", "pop", 25), "perc": kit("perc", None, 25), "bass": syn("Аналоговий бас"), "chords": gm(0, 0, "Grand Piano"), "pad": syn("Суперсо-пад"),
                      "arp": syn("Фьюче-плак"), "lead": gm(27, 0, "Clean Guitar"), "counter": gm(49, 0, "Slow Strings"), "fx": syn("Райзер (шум)")},
                alts={"lead": [gm(27, 0, "Clean Guitar"), gm(0, 0, "Grand Piano"), gm(73, 0, "Flute"), syn("Суперсо-лід")],
                      "arp": [syn("Фьюче-плак"), gm(24, 0, "Nylon Guitar"), gm(45, 0, "Pizzicato Strings")]}),
    "ballad": dict(bpm=(68, 82), modes=("minor", "major"), keys=["C major", "A minor", "E minor", "G major"], swing=0.0, form="ballad", hr=1,
                   prog={"minor": "ballad_minor", "major": "ballad_major"}, drums="ballad", bass="ballad", chords="piano_ballad", pad="hold", arp="none", lead="ballad", counter="strings_line",
                   inst={"drums": gmkit(0, "Standard"), "perc": gmkit(0, "Standard"), "bass": gm(33, 0, "Finger Bass"), "chords": gm(0, 0, "Grand Piano"), "pad": gm(49, 0, "Slow Strings"),
                         "arp": gm(0, 0, "Grand Piano"), "lead": gm(73, 0, "Flute"), "counter": gm(42, 0, "Cello"), "fx": syn("Вітер")}),
    "house": dict(bpm=(122, 126), modes=("minor",), keys=["A minor", "F minor", "G minor"], swing=0.0, form="club", hr=2,
                  prog={"minor": "house_minor", "major": "house_major"}, drums="house", bass="offbeat", chords="stab_offbeat", pad="hold", arp="pluck16", lead="hook", counter="none",
                  inst={"drums": kit("909", "house", 25), "perc": kit("perc", None, 25), "bass": syn("Хаус-бас (орган)"), "chords": syn("Хаус-орган"), "pad": syn("Теплий пад"),
                        "arp": syn("Плак"), "lead": syn("Акорд-стаб"), "counter": syn("Скляний пад"), "fx": syn("Райзер (шум)")},
                  alts={"lead": [syn("Акорд-стаб"), syn("Синк-лід"), gm(11, 0, "Vibraphone")]}),
    "techno": dict(bpm=(128, 134), modes=("minor",), keys=["F minor", "A minor", "E minor"], swing=0.0, form="club", hr=4,
                   prog={"minor": "techno_minor", "major": "techno_minor"}, drums="techno", bass="rolling", chords="stab_sparse", pad="hold", arp="hypno", lead="hypno", counter="none",
                   inst={"drums": kit("909", "techno", 25), "perc": kit("electro", None, 25), "bass": syn("Ейсід (303)"), "chords": syn("Акорд-стаб"), "pad": syn("Темний пад"),
                         "arp": syn("Синк-лід"), "lead": syn("Транс-лід"), "counter": syn("Космос"), "fx": syn("Райзер (шум)")}),
    "trance": dict(bpm=(136, 140), modes=("minor",), keys=["A minor", "F# minor", "D minor"], swing=0.0, form="club", hr=2,
                   prog={"minor": "trance_minor", "major": "trance_minor"}, drums="house", bass="trance", chords="supersaw", pad="hold", arp="trance", lead="anthem", counter="none",
                   inst={"drums": kit("909", "house", 25), "perc": kit("perc", None, 25), "bass": se1("round"), "chords": syn("Суперсо-пад"), "pad": syn("Свіп-пад"),
                         "arp": syn("Плак"), "lead": syn("Суперсо-лід"), "counter": syn("Скляний пад"), "fx": syn("Райзер (шум)")}),
    "trap": dict(bpm=(138, 146), modes=("minor",), keys=["C minor", "F minor", "G# minor", "A minor"], swing=0.0, form="beat", hr=2,
                 prog={"minor": "trap_minor", "major": "trap_minor"}, drums="trap", bass="808", chords="bells_sparse", pad="hold", arp="none", lead="trap", counter="pad_top",
                 inst={"drums": kit("trap", "trap", 25), "perc": kit("trap", None, 25), "bass": syn("808 з глайдом"), "chords": gm(0, 0, "Grand Piano"), "pad": syn("Темний пад"),
                       "arp": gm(45, 0, "Pizzicato Strings"), "lead": gm(0, 0, "Grand Piano"), "counter": gm(49, 0, "Slow Strings"), "fx": syn("Удар (імпакт)")},
                 alts={"lead": [gm(0, 0, "Grand Piano"), gm(73, 0, "Flute"), gm(46, 0, "Harp"), gm(24, 0, "Nylon Guitar"), syn("Плак")],
                       "chords": [gm(0, 0, "Grand Piano"), gm(4, 0, "Tine Electric Piano"), gm(49, 0, "Slow Strings")],
                       "arp": [gm(45, 0, "Pizzicato Strings"), gm(46, 0, "Harp"), gm(24, 0, "Nylon Guitar"), syn("Плак")],
                       "pad": [syn("Темний пад"), gm(49, 0, "Slow Strings"), syn("Теплий пад")]}),
    "dnb": dict(bpm=(172, 175), modes=("minor",), keys=["F minor", "A minor", "D minor"], swing=0.0, form="bass", hr=2,
                prog={"minor": "edm_minor", "major": "edm_minor"}, drums="dnb", bass="reese", chords="pad_stabs", pad="hold", arp="pluck16", lead="hook", counter="none",
                inst={"drums": kit("electro", "dnb", 24), "perc": kit("perc", None, 24), "bass": syn("Reese"), "chords": syn("Аналогові струнні"), "pad": syn("Ембієнт"),
                      "arp": syn("Фьюче-плак"), "lead": syn("Суперсо-лід"), "counter": syn("Скляний пад"), "fx": syn("Райзер (шум)")}),
    "dubstep": dict(bpm=(140, 150), modes=("minor",), keys=["F minor", "G minor", "F# minor"], swing=0.0, form="bass", hr=2,
                    prog={"minor": "edm_minor", "major": "edm_minor"}, drums="halftime", bass="wobble", chords="supersaw", pad="hold", arp="pluck16", lead="hook", counter="none",
                    inst={"drums": kit("electro", "dnb", 24), "perc": kit("electro", None, 24), "bass": syn("Вобл-бас"), "chords": syn("Суперсо-пад"), "pad": syn("Ембієнт"),
                          "arp": syn("Фьюче-плак"), "lead": syn("Суперсо-лід"), "counter": syn("Скляний пад"), "fx": syn("Райзер (шум)")}),
    "rock": dict(bpm=(120, 140), modes=("major", "minor"), keys=["E minor", "D major", "A major", "B minor"], swing=0.0, form="song", hr=1,
                 prog={"minor": "rock_minor", "major": "rock_major"}, drums="rock", bass="rock8", chords="power", pad="hold", arp="twin", lead="rock", counter="gtr_lead",
                 inst={"drums": gmkit(16, "Power"), "perc": gmkit(16, "Power"), "bass": gm(34, 0, "Pick Bass"), "chords": gm(30, 0, "Distortion Guitar"), "pad": gm(48, 0, "Fast Strings"),
                       "arp": gm(30, 0, "Distortion Guitar"), "lead": gm(30, 0, "Distortion Guitar"), "counter": gm(27, 0, "Clean Guitar"), "fx": syn("Удар (імпакт)")},
                 alts={"pad": [gm(48, 0, "Fast Strings"), gm(49, 0, "Slow Strings")], "counter": [gm(27, 0, "Clean Guitar"), gm(29, 0, "Overdrive Guitar")], "lead": [gm(30, 0, "Distortion Guitar"), gm(29, 0, "Overdrive Guitar")]}),
    "rnb": dict(bpm=(70, 86), modes=("minor", "major"), keys=["Eb major", "F minor", "Bb major"], swing=0.12, form="chill", hr=1,
                prog={"minor": "jazzy_minor", "major": "jazzy"}, drums="rnb", bass="rnb", chords="rhodes", pad="hold", arp="none", lead="soul", counter="pad_top",
                inst={"drums": kit("808", "rnb", 25), "perc": kit("808", None, 25), "bass": syn("808"), "chords": gm(4, 0, "Tine Electric Piano"), "pad": syn("Теплий пад"),
                      "arp": gm(4, 0, "Tine Electric Piano"), "lead": gm(73, 0, "Flute"), "counter": gm(49, 0, "Slow Strings"), "fx": syn("Вітер")},
                 alts={"lead": [gm(73, 0, "Flute"), gm(26, 0, "Jazz Guitar"), gm(0, 0, "Grand Piano")], "chords": [gm(4, 0, "Tine Electric Piano"), gm(0, 0, "Grand Piano")]}),
    "lofi": dict(bpm=(72, 86), modes=("major",), keys=["F major", "D minor", "Eb major"], swing=0.18, form="chill", hr=1,
                 prog={"minor": "jazzy_minor", "major": "lofi"}, drums="lofi", bass="rnb", chords="rhodes", pad="hold", arp="none", lead="soul", counter="none",
                 inst={"drums": kit("lofi", "lofi", 25), "perc": kit("lofi", None, 25), "bass": gm(32, 0, "Acoustic Bass"), "chords": gm(4, 0, "Tine Electric Piano"), "pad": syn("Лоу-фай пад"),
                       "arp": gm(11, 0, "Vibraphone"), "lead": gm(11, 0, "Vibraphone"), "counter": syn("Лоу-фай пад"), "fx": syn("Вітер")},
                 alts={"lead": [gm(11, 0, "Vibraphone"), gm(26, 0, "Jazz Guitar"), gm(0, 0, "Grand Piano")], "chords": [gm(4, 0, "Tine Electric Piano"), gm(0, 0, "Grand Piano")]}),
    "cine": dict(bpm=(80, 100), modes=("minor",), keys=["D minor", "C minor"], swing=0.0, form="cine", hr=2,
                 prog={"minor": "cine_minor", "major": "ballad_major"}, drums="cine", bass="cine", chords="strings_ost", pad="hold", arp="ostinato", lead="theme", counter="brass",
                 inst={"drums": gmkit(48, "Orchestral"), "perc": gmkit(48, "Orchestral"), "bass": gm(42, 0, "Cello"), "chords": gm(48, 0, "Fast Strings"), "pad": gm(49, 0, "Slow Strings"),
                       "arp": gm(48, 0, "Fast Strings"), "lead": gm(60, 0, "French Horns"), "counter": gm(52, 0, "Concert Choir"), "fx": syn("Удар (імпакт)")}),
    "latin": dict(bpm=(88, 98), modes=("minor",), keys=["A minor", "G minor", "C# minor"], swing=0.0, form="beat", hr=1,
                  prog={"minor": "latin_minor", "major": "pop_major"}, drums="dembow", bass="latin", chords="guitar_latin", pad="hold", arp="none", lead="latin", counter="none",
                  inst={"drums": kit("808", "reggaeton", 25), "perc": kit("perc", None, 25), "bass": syn("808"), "chords": gm(24, 0, "Nylon Guitar"), "pad": syn("Теплий пад"),
                        "arp": gm(12, 0, "Marimba"), "lead": gm(12, 0, "Marimba"), "counter": gm(24, 0, "Nylon Guitar"), "fx": syn("Удар (імпакт)")},
                 alts={"lead": [gm(12, 0, "Marimba"), gm(73, 0, "Flute"), gm(27, 0, "Clean Guitar")]}),
    "afro": dict(bpm=(100, 110), modes=("major",), keys=["F major", "G major", "A minor"], swing=0.08, form="beat", hr=1,
                 prog={"minor": "latin_minor", "major": "afro_major"}, drums="afro", bass="afro", chords="guitar_highlife", pad="hold", arp="none", lead="latin", counter="none",
                 inst={"drums": kit("perc", "afrobeat", 25), "perc": kit("perc", None, 25), "bass": syn("Саб-бас"), "chords": gm(27, 0, "Clean Guitar"), "pad": syn("Теплий пад"),
                       "arp": gm(12, 0, "Marimba"), "lead": gm(12, 0, "Marimba"), "counter": gm(108, 0, "Kalimba"), "fx": syn("Удар (імпакт)")},
                 alts={"lead": [gm(12, 0, "Marimba"), gm(73, 0, "Flute"), gm(108, 0, "Kalimba")]}),
    "folk": dict(bpm=(92, 112), modes=("major", "minor"), keys=["G major", "C major", "A minor"], swing=0.0, form="song", hr=1,
                 prog={"minor": "folk_minor", "major": "folk_major"}, drums="folk", bass="ballad", chords="strum", pad="hold", arp="none", lead="folk", counter="strings_line",
                 inst={"drums": gmkit(40, "Brush"), "perc": gmkit(40, "Brush"), "bass": gm(32, 0, "Acoustic Bass"), "chords": gm(25, 0, "Steel Guitar"), "pad": gm(49, 0, "Slow Strings"),
                       "arp": gm(24, 0, "Nylon Guitar"), "lead": gm(73, 0, "Flute"), "counter": gm(42, 0, "Cello"), "fx": syn("Вітер")}),
}


def P(arch, name, **over):
    d = copy.deepcopy(ARCH[arch])
    inst = over.pop("inst", None)
    alts = over.pop("alts", None)
    d.update(over)
    if inst:
        d["inst"].update(inst)
        d["alts"] = {r: v for r, v in (d.get("alts") or {}).items() if r not in inst}
    if alts:
        d["alts"] = {**(d.get("alts") or {}), **alts}
    d["arch"] = arch
    d["name"] = name
    return d


PROFILES = {
    "ua_pop": P("pop", "Український поп-хіт", keys=["A minor", "F# minor", "C minor"], modes=("minor",)),
    "ethno": P("house", "Етно-електроніка", bpm=(120, 124), keys=["D minor", "E minor", "G minor"], prog={"minor": "folk_minor", "major": "folk_major"},
               inst={"lead": gm(75, 0, "Pan Flute"), "counter": gm(52, 0, "Concert Choir"), "chords": gm(46, 0, "Harp"), "pad": syn("Ембієнт")}, lead="folk"),
    "ua_poprap": P("trap", "Мелодійний поп-реп", bpm=(82, 104), keys=["A minor", "C minor", "D minor", "F# minor", "G minor"], drums="trap_slow", bass="808_sparse",
                   prog={"minor": "sad_minor", "major": "sad_minor"}, inst={"chords": gm(0, 0, "Grand Piano"), "drums": kit("trap", "rnb", 25), "pad": syn("Теплий пад")}),
    "ua_pophouse": P("house", "Меланхолійний поп-хаус", bpm=(120, 126), keys=["A minor", "C minor", "E minor", "F# minor", "G minor"], form="song", hr=2, prog={"minor": "sad_minor", "major": "sad_minor"},
                     inst={"chords": gm(0, 0, "Grand Piano"), "bass": se1("round"), "pad": syn("Теплий пад"), "lead": syn("Вокальний синт"), "counter": gm(49, 0, "Slow Strings")}, counter="pad_top"),
    "ua_slap": P("house", "Танцювальний ремікс", bpm=(122, 128), keys=["C minor", "F minor", "G minor", "A minor", "D minor"], form="club", hr=2, drums="techhouse", bass="techhouse", prog={"minor": "sad_minor", "major": "sad_minor"},
                 inst={"chords": syn("Плак"), "bass": se1("punch"), "pad": syn("Темний пад"), "lead": syn("Вокальний синт")}),
    "ua_wave": P("pop", "Інді-поп, нова хвиля", bpm=(128, 154), keys=["E minor", "A minor", "B minor", "D minor", "F# minor"], modes=("minor",), drums="synthwave", bass="eighths_drive", chords="gtr_arp", arp="none", lead="hook",
                 prog={"minor": "sad_minor", "major": "sad_minor"}, inst={"chords": gm(27, 0, "Clean Guitar"), "bass": gm(33, 0, "Finger Bass"), "pad": syn("Ностальгійний пад"), "lead": gm(27, 0, "Clean Guitar"),
                                                                         "drums": kit("909", "synthwave", 25), "counter": syn("Аналогові струнні")}),
    "ua_rap": P("trap", "Український реп", bpm=(86, 94), drums="boombap", bass="808_sparse", inst={"chords": gm(0, 0, "Grand Piano"), "drums": kit("808", "boombap", 25)}, swing=0.08),
    "poprock": P("rock", "Поп-рок гімн"),
    "rock": P("rock", "Рок", bpm=(118, 136), keys=["E minor", "A minor", "D major", "G major"]),
    "hardrock": P("rock", "Хард-рок", bpm=(104, 126), modes=("minor",), keys=["E minor", "A minor", "D minor"], drums="hardrock",
                  inst={"chords": gm(30, 0, "Distortion Guitar"), "lead": gm(29, 0, "Overdrive Guitar"), "counter": gm(30, 0, "Distortion Guitar")}),
    "indierock": P("rock", "Інді-рок", bpm=(120, 138), keys=["D major", "A major", "B minor", "F# minor"], drums="indierock", chords="strum",
                   inst={"chords": gm(27, 0, "Clean Guitar"), "lead": gm(27, 0, "Clean Guitar"), "arp": gm(27, 0, "Clean Guitar"), "counter": gm(29, 0, "Overdrive Guitar"),
                         "pad": syn("Теплий пад")}),
    "poppunk": P("rock", "Поп-панк", bpm=(160, 180), modes=("major",), keys=["D major", "E major", "A major"], drums="punk"),
    "metal": P("rock", "Метал", bpm=(132, 160), modes=("minor",), keys=["E minor", "D minor", "C# minor"], drums="metal", bass="eighths_drive",
               inst={"chords": gm(30, 0, "Distortion Guitar"), "lead": gm(30, 0, "Distortion Guitar"), "counter": gm(29, 0, "Overdrive Guitar"), "pad": gm(52, 0, "Concert Choir"),
                     "arp": gm(30, 0, "Distortion Guitar")}),
    "rnb": P("rnb", "Ліричний R&B"),
    "indie_folk": P("folk", "Інді-фолк"),
    "dance_pop": P("pop", "Світовий поп-хіт", bass="disco", inst={"chords": syn("Акорд-стаб"), "bass": se1("fat"), "counter": gm(48, 0, "Fast Strings")}, chords="stab_disco"),
    "synthwave": P("pop", "Синтвейв 80-х", bpm=(96, 110), keys=["A minor", "E minor", "D minor"], modes=("minor",), form="club", drums="synthwave", bass="eighths_drive",
                   chords="pad_stabs", arp="up16", lead="anthem", inst={"bass": se1("mid"), "chords": syn("Суперсо-пад"), "arp": syn("Плак"), "lead": syn("Гувер"),
                                                                     "drums": kit("909", "synthwave", 25), "pad": syn("Свіп-пад")}),
    "reggaeton": P("latin", "Реггетон"),
    "afrobeats": P("afro", "Афробіти"),
    "kpop": P("pop", "K-pop", bpm=(120, 130), keys=["C# minor", "F minor", "A minor"], modes=("minor",), bass="808_pop", inst={"bass": syn("Дисторшн 808"), "lead": syn("Синк-лід")}),
    "house": P("house", "Клубний хаус", chords="piano_house", inst={"chords": gm(0, 0, "Grand Piano")}),
    "techhouse": P("house", "Тек-хаус", bpm=(125, 128), bass="techhouse", chords="stab_sparse", inst={"bass": se1("punch"), "chords": syn("Акорд-стаб")}, drums="techhouse"),
    "melodic_techno": P("techno", "Мелодик техно", bpm=(120, 124), arp="melodic_seq", inst={"arp": syn("Плак"), "lead": syn("Суперсо-лід"), "bass": se1("round")}, bass="rolling_soft"),
    "techno": P("techno", "Техно", alts={"bass": [syn("Ейсід (303)"), se1("drive"), se1("punch")]}),
    "afrohouse": P("house", "Афро-хаус", bpm=(120, 123), drums="afrohouse", inst={"lead": gm(108, 0, "Kalimba"), "chords": gm(12, 0, "Marimba"), "perc": kit("perc", None, 25)}, lead="folk"),
    "trance": P("trance", "Транс"),
    "edm": P("trance", "Фестивальний EDM", bpm=(126, 128), keys=["F minor", "G minor"], prog={"minor": "edm_minor", "major": "edm_minor"}, lead="hook",
             inst={"lead": syn("Синк-лід"), "bass": syn("Дисторшн 808")}, bass="edm"),
    "deephouse": P("house", "Діп-хаус", bpm=(118, 122), prog={"minor": "house_minor", "major": "house_major"}, chords="rhodes_house",
                   inst={"chords": gm(4, 0, "Tine Electric Piano"), "bass": syn("Саб-бас"), "lead": gm(73, 0, "Flute")}, lead="soul"),
    "ukgarage": P("house", "UK garage", bpm=(130, 134), drums="garage", bass="garage", chords="stab_offbeat", inst={"bass": syn("Саб-бас"), "chords": syn("Хаус-орган")}, swing=0.1),
    "lounge_rap": P("trap", "Кальянний реп", bpm=(74, 86), drums="trap_slow", inst={"lead": gm(73, 0, "Flute"), "chords": gm(0, 0, "Grand Piano"), "pad": syn("Теплий пад"),
                                                                               "counter": gm(24, 0, "Nylon Guitar")}, lead="oriental", prog={"minor": "dark_minor", "major": "dark_minor"}),
    "trap": P("trap", "Трап"),
    "drill": P("trap", "Дрилл", bpm=(140, 144), drums="drill", bass="808_drill", inst={"chords": gm(49, 0, "Slow Strings"), "lead": gm(0, 0, "Grand Piano"), "pad": gm(52, 0, "Concert Choir"),
                                                                                       "drums": kit("trap", "drill", 25)}, prog={"minor": "dark_minor", "major": "dark_minor"}),
    "phonk": P("trap", "Фонк", bpm=(130, 150), drums="phonk", inst={"lead": syn("Дзвіночок (FM)"), "chords": syn("Хор (ааа)"), "drums": kit("trap", "phonk", 25), "bass": syn("Дисторшн 808")},
               lead="phonk", prog={"minor": "dark_minor", "major": "dark_minor"}),
    "boombap": P("trap", "Бум-бек", bpm=(86, 94), drums="boombap", bass="boombap", swing=0.16, chords="rhodes", inst={"chords": gm(4, 0, "Tine Electric Piano"), "bass": gm(32, 0, "Acoustic Bass"),
                                                                                                          "drums": kit("808", "boombap", 25), "lead": gm(56, 0, "Trumpet")}, lead="soul", prog={"minor": "jazzy_minor", "major": "jazzy"}),
    "hiphop": P("trap", "Хіп-хоп", bpm=(84, 98), modes=("minor", "minor", "major"), keys=["A minor", "C minor", "D minor", "E minor", "F minor", "G minor", "Bb minor", "F major", "G major", "Bb major"], drums="hiphop", bass="boombap",
                swing=0.1, chords="rhodes", lead="soul", chop=True, prog={"minor": "jazzy_minor", "major": "jazzy"},
                inst={"chords": gm(0, 0, "Grand Piano"), "bass": gm(33, 0, "Finger Bass"), "drums": kit("808", "boombap", 25), "lead": gm(65, 0, "Alto Sax"), "counter": gm(49, 0, "Slow Strings"), "pad": syn("Хор (ааа)")},
                alts={"drums": [kit("808", "boombap", 25), kit("808", "boombap", 25), kit("808", "rnb", 25)], "bass": [gm(33, 0, "Finger Bass"), gm(32, 0, "Acoustic Bass"), se1("round"), syn("808")],
                      "pad": [syn("Хор (ааа)"), gm(49, 0, "Slow Strings"), syn("Лоу-фай пад")]}),
    "hiphop_old": P("trap", "Хіп-хоп: стара школа", bpm=(90, 104), modes=("minor", "minor", "major"), keys=["A minor", "C minor", "D minor", "E minor", "G minor", "F major", "Bb major"], drums="oldschool", bass="boombap",
                    swing=0.12, chords="rhodes", lead="soul", chop=True, prog={"minor": "jazzy_minor", "major": "jazzy"},
                    inst={"chords": gm(4, 0, "Tine Electric Piano"), "bass": gm(33, 0, "Finger Bass"), "drums": kit("808", "boombap", 25), "lead": gm(73, 0, "Flute"), "counter": gm(49, 0, "Slow Strings"), "pad": gm(49, 0, "Slow Strings")},
                    alts={"bass": [gm(33, 0, "Finger Bass"), gm(32, 0, "Acoustic Bass"), gm(33, 0, "Finger Bass")], "pad": [gm(49, 0, "Slow Strings"), syn("Лоу-фай пад")]}),
    "hiphop_new": P("trap", "Хіп-хоп: нова школа", bpm=(140, 160), keys=["C minor", "C# minor", "F minor", "F# minor", "G minor", "A minor"], drums="newschool", bass="808", chords="bells_sparse", lead="trap",
                    prog={"minor": "sad_minor", "major": "sad_minor"},
                    inst={"chords": syn("Полісинт 80-х"), "bass": syn("Дисторшн 808"), "drums": kit("trap", "trap", 25), "lead": syn("Синк-лід"), "counter": syn("Дзвіночок (FM)"), "pad": syn("Ембієнт")},
                    alts={"bass": [syn("Дисторшн 808"), syn("808 з глайдом"), syn("Ковзний 808")], "pad": [syn("Ембієнт"), syn("Скляний пад")]}),
    "emorap": P("trap", "Емо-реп", keys=["E minor", "B minor"], chords="gtr_arp", inst={"chords": gm(25, 0, "Steel Guitar"), "lead": gm(27, 0, "Clean Guitar")}),
    "dnb": P("dnb", "Драм-енд-бейс"),
    "liquid": P("dnb", "Ліквід DnB", keys=["Eb major", "F minor", "Bb major"], modes=("major", "minor"), prog={"minor": "jazzy_minor", "major": "house_major"}, bass="sub_roll",
                chords="rhodes", inst={"chords": gm(0, 0, "Grand Piano"), "bass": syn("Саб-бас"), "lead": gm(73, 0, "Flute"), "pad": gm(49, 0, "Slow Strings")}, lead="soul"),
    "neuro": P("dnb", "Нейрофанк", keys=["F minor", "E minor"], bass="neuro", inst={"bass": syn("Вобл-бас"), "lead": syn("Синк-лід")}, prog={"minor": "dark_minor", "major": "dark_minor"}),
    "dubstep": P("dubstep", "Дабстеп"),
    "melodic_bass": P("dubstep", "Мелодик бас", inst={"bass": syn("Reese")}, bass="reese_half"),
    "future_bass": P("dubstep", "Фьюче бас", bpm=(140, 160), keys=["C major", "A minor"], modes=("major", "minor"), prog={"minor": "edm_minor", "major": "pop_major"}, chords="futurebass",
                     inst={"bass": syn("Саб-бас"), "chords": syn("Суперсо-пад")}, bass="sub_half"),
    "dnb_rave": P("dnb", "Драм-енд-бейс: драйв", bpm=(174, 176), keys=["F minor", "E minor", "G minor", "A minor"], drums="rave", bass="neuro", chords="stab_offbeat", lead="anthem",
                  inst={"bass": syn("Вобл-бас"), "chords": syn("Рейв-стаб"), "lead": syn("Гувер")}, alts={"bass": [syn("Вобл-бас"), syn("Reese"), syn("Дисторшн 808")]}),
    "dnb_trap": P("dnb", "Трап + драм-енд-бейс", bpm=(170, 174), keys=["F minor", "C minor", "G minor", "A minor"], drums="trapdnb", bass="808", prog={"minor": "trap_minor", "major": "trap_minor"}, chords="bells_sparse", lead="trap",
                  inst={"bass": syn("Дисторшн 808"), "chords": gm(0, 0, "Grand Piano"), "lead": syn("Синк-лід"), "pad": syn("Темний пад")}, alts={"bass": [syn("Дисторшн 808"), syn("808 з глайдом")]}),
    "drumstep": P("dnb", "Драмстеп: DnB + дабстеп", bpm=(170, 175), keys=["F minor", "E minor", "F# minor", "G minor"], drums="drumstep", bass="wobble", chords="supersaw", lead="hook",
                  inst={"bass": syn("Вобл-бас"), "chords": syn("Суперсо-пад")}, alts={"bass": [syn("Вобл-бас"), syn("Reese")]}),
    "breakbeat": P("dnb", "Брейкбіт", bpm=(128, 136), drums="breaks", bass="acid", inst={"bass": syn("Ейсід (303)")}),
    "lofi": P("lofi", "Лоу-фай хіп-хоп"),
    "chillout": P("lofi", "Чілаут", bpm=(90, 105), keys=["C major", "G major"], drums="chill", swing=0.0, inst={"chords": gm(24, 0, "Nylon Guitar"), "lead": gm(73, 0, "Flute"),
                                                                                                           "pad": syn("Ембієнт")}, chords="gtr_arp"),
    "cinematic": P("cine", "Кіно і трейлер"),
    "ballad": P("ballad", "Фортепіанна балада"),
}

PRESET_MAP = {
    "Мелодійний поп-реп": "ua_poprap", "Меланхолійний поп-хаус": "ua_pophouse", "Танцювальний ремікс": "ua_slap", "Інді-поп, нова хвиля": "ua_wave",
    "Український поп-хіт": "ua_pop", "Етно-електроніка": "ethno", "Український реп": "ua_rap", "Поп-рок гімн": "poprock", "Ліричний R&B": "rnb",
    "Інді-фолк": "indie_folk", "Рок": "rock", "Хард-рок": "hardrock", "Інді-рок": "indierock", "Поп-панк": "poppunk", "Метал": "metal", "Світовий поп-хіт": "dance_pop", "Синтвейв 80-х": "synthwave", "Реггетон": "reggaeton", "Афробіти": "afrobeats",
    "K-pop": "kpop", "Клубний хаус": "house", "Тек-хаус": "techhouse", "Мелодик техно": "melodic_techno", "Техно": "techno", "Афро-хаус": "afrohouse",
    "Транс": "trance", "Фестивальний EDM": "edm", "Діп-хаус": "deephouse", "UK garage": "ukgarage", "Кальянний реп": "lounge_rap", "Трап": "trap",
    "Дрилл": "drill", "Фонк": "phonk", "Бум-бек": "boombap", "Хіп-хоп": "hiphop", "Емо-реп": "emorap", "Драм-енд-бейс": "dnb", "Ліквід DnB": "liquid", "Нейрофанк": "neuro",
    "Дабстеп": "dubstep", "Мелодик бас": "melodic_bass", "Фьюче бас": "future_bass", "Брейкбіт": "breakbeat", "Лоу-фай хіп-хоп": "lofi", "Чілаут": "chillout",
    "Кіно і трейлер": "cinematic", "Хіп-хоп: стара школа": "hiphop_old", "Хіп-хоп: нова школа": "hiphop_new", "Драм-енд-бейс: драйв": "dnb_rave", "Трап + драм-енд-бейс": "dnb_trap", "Драмстеп: DnB + дабстеп": "drumstep",
}
KIN = {"hiphop_old": "boombap", "hiphop_new": "trap", "dnb_rave": "dnb", "dnb_trap": "dnb", "drumstep": "dubstep"}


def adopt(table):
    if isinstance(table, dict):
        for new, old in KIN.items():
            if old in table:
                table.setdefault(new, table[old])
        return table
    return type(table)(list(table) + [new for new, old in KIN.items() if old in table and new not in table])


KEYWORDS = [
    (("стара школа", "старої школи", "старій школі", "стару школу", "олдскул", "old school", "oldschool", "old-school"), "hiphop_old"),
    (("нова школа", "нової школи", "новій школі", "нову школу", "ньюскул", "new school", "newschool", "new-school", "плаг", "plugg", "rage beat", "рейдж"), "hiphop_new"),
    (("драмстеп", "drumstep"), "drumstep"), (("трап-днб", "трап днб", "trap dnb", "trapstep dnb"), "dnb_trap"),
    (("енергійний драм", "енергійний днб", "jump up", "jump-up", "рейв", "rave", "джангл", "jungle", "amen"), "dnb_rave"),
    (("лоу-фай", "лофай", "lo-fi", "lofi"), "lofi"), (("український реп", "українського репу", "ukrainian rap", "ukrainian hip"), "ua_rap"),
    (("поп-реп", "поп реп", "попреп", "pop rap", "pop-rap", "мелодійний реп", "ліричний реп", "сумний реп", "kavabanga", "кавабанга"), "ua_poprap"),
    (("поп-хаус", "поп хаус", "pop house", "pop-house", "сумний хаус", "меланхолійний хаус", "ліричний хаус"), "ua_pophouse"),
    (("ремікс", "remix", "слеп-хаус", "слеп хаус", "slap house", "slap-house", "bass house"), "ua_slap"),
    (("інді-поп", "інді поп", "indie pop", "нова хвиля", "new wave", "пост-панк", "постпанк", "post-punk", "post punk", "дарквейв", "darkwave", "shmiska", "golubenko"), "ua_wave"),
    (("нейрофанк", "neurofunk", "neuro"), "neuro"), (("ліквід", "liquid"), "liquid"), (("драм-енд-бейс", "драм енд бейс", "драм-н-бейс", "drum and bass", "drum & bass", "dnb", "днб"), "dnb"),
    (("дабстеп", "dubstep"), "dubstep"), (("фьюче", "future bass"), "future_bass"), (("мелодик бас", "melodic bass"), "melodic_bass"), (("брейкбіт", "breakbeat", "breaks"), "breakbeat"),
    (("дрилл", "дріл", "drill"), "drill"), (("фонк", "phonk"), "phonk"), (("кальян",), "lounge_rap"), (("емо", "emo rap"), "emorap"), (("бум-бек", "бумбек", "boom bap", "boombap"), "boombap"),
    (("трап", "trap"), "trap"), (("хіп-хоп", "хіп хоп", "хіпхоп", "хип-хоп", "хип хоп", "hip hop", "hip-hop", "hiphop"), "hiphop"), (("реп", "rap"), "ua_rap"), (("тек-хаус", "tech house", "techhouse"), "techhouse"),
    (("мелодик техно", "melodic techno"), "melodic_techno"), (("техно", "techno"), "techno"), (("афро-хаус", "afro house"), "afrohouse"), (("діп", "deep house"), "deephouse"),
    (("гараж", "garage", "2-step"), "ukgarage"), (("хаус", "house"), "house"), (("транс", "trance"), "trance"), (("edm", "фестиваль", "big room"), "edm"),
    (("синтвейв", "synthwave", "retrowave", "80-х", "80s"), "synthwave"), (("реггетон", "регетон", "reggaeton", "латин"), "reggaeton"), (("афро", "afrobeat"), "afrobeats"),
    (("k-pop", "кпоп", "к-поп"), "kpop"), (("метал", "metal", "металкор"), "metal"), (("панк", "punk"), "poppunk"), (("хард-рок", "хард рок", "hard rock"), "hardrock"),
    (("інді-рок", "інді рок", "indie rock", "інді"), "indierock"), (("поп-рок", "pop rock", "гімн"), "poprock"), (("рок", "rock"), "rock"), (("r&b", "rnb", "ар-н-бі", "соул", "soul"), "rnb"), (("фолк", "folk", "акустич"), "indie_folk"),
    (("етно", "ethno", "народн"), "ethno"), (("лоу-фай", "лофай", "lo-fi", "lofi"), "lofi"), (("чіл", "chill", "ембієнт", "ambient"), "chillout"),
    (("кіно", "трейлер", "cinematic", "оркестр", "orchestra", "епічн", "epic"), "cinematic"), (("балад", "ballad", "фортепіан", "піаніно", "piano"), "ballad"),
    (("поп", "pop"), "ua_pop"),
]


PURPOSE = [
    (("подорож", "гори", "горах", "природ", "космос", "море", "океан", "пригод", "фільм", "для гри", "travel", "nature", "space", "movie"), "cinematic"),
    (("навчан", "вчитис", "вчити", "кав'ярн", "кавʼярн", "дощ", "для робот", "зосередж", "study", "coffee", "rain"), "lofi"),
    (("тренуван", "спортзал", "для спорт", "біг", "workout", "gym"), "phonk"), (("вечірк", "клуб", "танц", "танец", "party", "club", "dance"), "house"),
    (("сон", "сну", "медитац", "релакс", "розслаб", "відпочин", "sleep", "relax", "meditat"), "chillout"), (("кохан", "романтич", "весіл", "ніжн", "love", "romantic", "wedding"), "ballad"),
    (("літо", "літн", "пляж", "summer", "beach"), "reggaeton"), (("вулиц", "качає", "street"), "trap"), (("драйв", "гітарн", "guitar"), "rock"),
]
WHOLE = {"емо", "біг", "сон", "сну"}


def _find(low: str) -> str | None:
    for words, pid in KEYWORDS:
        if any(re.search(r"(?<!\w)" + re.escape(w) + (r"(?!\w)" if w in WHOLE else ""), low) for w in words):
            return pid
    for words, pid in KEYWORDS:
        if any(len(w) > 3 and w in low for w in words):
            return pid
    for words, pid in PURPOSE:
        if any(re.search(r"(?<!\w)" + re.escape(w) + (r"(?!\w)" if w in WHOLE else ""), low) for w in words):
            return pid
    return None


def match(text: str | None, preset: str | None = None) -> str:
    if preset and preset in PRESET_MAP:
        return PRESET_MAP[preset]
    if preset and preset in PROFILES:
        return preset
    return _find((text or "").lower()) or "ua_pop"


def has_genre(text: str | None) -> bool:
    return _find((text or "").lower()) is not None


def get(pid: str) -> dict:
    return copy.deepcopy(PROFILES.get(pid) or PROFILES["ua_pop"])


FLUTE, VIOLIN, CELLO, SAX, HORN = gm(73, 0, "Flute"), gm(40, 0, "Violin"), gm(42, 0, "Cello"), gm(65, 0, "Alto Sax"), gm(60, 0, "French Horns")
PIANO, CLEAN, NYLON, JAZZ = gm(0, 0, "Grand Piano"), gm(27, 0, "Clean Guitar"), gm(24, 0, "Nylon Guitar"), gm(26, 0, "Jazz Guitar")
VOX, SYNC, SAW = syn("Вокальний синт"), syn("Синк-лід"), syn("Суперсо-лід")
VOICES = {"flute": [FLUTE], "violin": [VIOLIN], "cello": [CELLO], "sax": [SAX], "piano": [PIANO], "guitar": [CLEAN, NYLON, JAZZ], "vox": [{"engine": "synth", "preset": "Вокальний синт", "pack": ["fxkit", "chop"]}],
          "synth": [SYNC, SAW, syn("Синтвейв-лід"), syn("Квадрат-лід")], "bells": [syn("Дзвіночок (FM)"), gm(11, 0, "Vibraphone"), gm(12, 0, "Marimba"), syn("Плак")]}
RHODES, VIBES, GLOCK, MARIMBA, BRASS = gm(4, 0, "Tine Electric Piano"), gm(11, 0, "Vibraphone"), gm(9, 0, "Glockenspiel"), gm(12, 0, "Marimba"), gm(56, 0, "Trumpet")
LEADS = {
    "ua_poprap": [PIANO, CLEAN, GLOCK, NYLON], "ua_pophouse": [PIANO, VOX, SYNC, CLEAN], "ua_slap": [VOX, SYNC, SAW], "ua_wave": [CLEAN, syn("Синтвейв-лід"), VOX],
    "ua_pop": [PIANO, CLEAN, NYLON, SAW], "dance_pop": [CLEAN, SAW, VOX, PIANO], "kpop": [SYNC, SAW, VOX], "ballad": [PIANO, NYLON, CELLO],
    "indie_folk": [NYLON, gm(25, 0, "Steel Guitar"), PIANO], "rnb": [CLEAN, JAZZ, RHODES], "lofi": [RHODES, JAZZ, VIBES, PIANO], "chillout": [NYLON, RHODES, VIBES],
    "trap": [PIANO, NYLON, RHODES, CLEAN], "ua_rap": [PIANO, NYLON, RHODES, GLOCK], "drill": [PIANO, GLOCK, syn("Темні дзвони")],
    "phonk": [syn("Фонк-лід"), syn("Фонк-ковбел"), VOX], "emorap": [CLEAN, NYLON, PIANO], "boombap": [VIBES, BRASS, RHODES, PIANO], "hiphop": [PIANO, RHODES, CLEAN, VIBES, BRASS], "lounge_rap": [NYLON, RHODES, JAZZ],
    "hiphop_old": [RHODES, PIANO, JAZZ, BRASS], "hiphop_new": [SYNC, GLOCK, syn("Дзвіночок (FM)"), PIANO, syn("Синтвейв-лід")],
    "dnb_rave": [syn("Гувер"), SYNC, syn("Ейсід-лід"), VOX], "dnb_trap": [SYNC, GLOCK, syn("Дзвіночок (FM)")], "drumstep": [SAW, SYNC, VOX],
    "house": [PIANO, VOX, SYNC, SAW], "techhouse": [SYNC, VOX], "ukgarage": [VOX, SYNC, syn("Хаус-орган")], "deephouse": [RHODES, VOX, PIANO], "afrohouse": [gm(108, 0, "Kalimba"), MARIMBA, VOX],
    "edm": [SYNC, SAW, VOX], "future_bass": [SAW, VOX], "melodic_bass": [SAW, VOX], "dnb": [SAW, VOX, SYNC], "liquid": [PIANO, RHODES, VOX], "synthwave": [syn("Синтвейв-лід"), syn("Гувер")],
    "techno": [syn("Ейсід-лід"), syn("Транс-лід")], "reggaeton": [NYLON, CLEAN, PIANO], "afrobeats": [CLEAN, NYLON, MARIMBA],
}
BRIGHT = {"engine": "synth", "preset": "Суперсо-лід", "pack": ["obx", "heverlybills"]}
CHOPS = {"engine": "synth", "preset": "Вокальний синт", "pack": ["fxkit", "chop"]}
SUNG = ("ua_pophouse", "ua_slap", "house", "deephouse", "dance_pop", "future_bass", "edm", "kpop", "techhouse", "ukgarage", "trap", "drill", "phonk", "emorap", "ua_poprap", "ua_rap", "afrohouse", "hiphop", "hiphop_new", "dnb_trap")
for _g, _v in LEADS.items():
    LEADS[_g] = [(CHOPS if _g in SUNG else BRIGHT) if a is VOX else a for a in _v if a.get("preset") != "Трап-флейта"]
for _g, _v in LEADS.items():
    if _g in PROFILES:
        PROFILES[_g]["alts"] = {**(PROFILES[_g].get("alts") or {}), "lead": copy.deepcopy(_v)}
        PROFILES[_g]["inst"]["lead"] = copy.deepcopy(_v[0])
for _p in PROFILES.values():
    if _p["inst"]["arp"].get("preset") in ("Плак", "Фьюче-плак") and _p["arch"] in ("house", "dnb", "dubstep", "pop"):
        _p["alts"] = {**(_p.get("alts") or {}), "arp": [_p["inst"]["arp"], syn("Полісинт 80-х"), syn("Теплі клавіші"), gm(24, 0, "Nylon Guitar") if _p["arch"] == "pop" else syn("Синтвейв-лід")]}
for _g, _v in {"ethno": [gm(46, 0, "Harp"), gm(24, 0, "Nylon Guitar"), syn("Аналогові струнні")], "dance_pop": [syn("Акорд-стаб"), gm(0, 0, "Grand Piano"), syn("Полісинт 80-х")],
               "afrohouse": [gm(12, 0, "Marimba"), gm(4, 0, "Tine Electric Piano"), syn("Хаус-орган")]}.items():
    PROFILES[_g]["alts"]["chords"] = _v
TINE, STEEL, ORGAN = gm(4, 0, "Tine Electric Piano"), gm(25, 0, "Steel Guitar"), syn("Хаус-орган")
POLY, WARM, STAB = syn("Полісинт 80-х"), syn("Теплі клавіші"), syn("Акорд-стаб")
KEYS_ALT = {
    "ua_pop": [PIANO, WARM, NYLON, CLEAN], "kpop": [PIANO, POLY, WARM], "ua_wave": [CLEAN, POLY, WARM], "ballad": [PIANO, WARM, NYLON, TINE], "rnb": [TINE, PIANO, WARM, NYLON],
    "indie_folk": [STEEL, NYLON, PIANO], "reggaeton": [NYLON, PIANO, WARM], "afrobeats": [CLEAN, TINE, gm(12, 0, "Marimba")], "synthwave": [syn("Суперсо-пад"), POLY, WARM],
    "house": [PIANO, ORGAN, STAB, WARM], "techhouse": [STAB, ORGAN, WARM], "deephouse": [TINE, WARM, ORGAN], "ukgarage": [ORGAN, TINE, WARM],
    "trance": [syn("Суперсо-пад"), POLY], "edm": [syn("Суперсо-пад"), POLY, PIANO], "future_bass": [syn("Суперсо-пад"), POLY, WARM], "melodic_bass": [syn("Суперсо-пад"), PIANO, POLY],
    "dnb": [syn("Аналогові струнні"), PIANO, WARM], "liquid": [PIANO, TINE, WARM], "breakbeat": [syn("Аналогові струнні"), ORGAN, WARM], "lofi": [TINE, PIANO, NYLON, WARM], "chillout": [NYLON, TINE, WARM],
}
for _g, _v in KEYS_ALT.items():
    if _g in PROFILES:
        PROFILES[_g]["alts"] = {**(PROFILES[_g].get("alts") or {}), "chords": copy.deepcopy(_v)}
RIFF_KEYS = {
    "ua_poprap": [PIANO, NYLON, CLEAN, gm(4, 0, "Tine Electric Piano")],
    "ua_pophouse": [PIANO, syn("Теплі клавіші"), CLEAN, NYLON],
    "ua_slap": [syn("Плак"), PIANO, syn("Полісинт 80-х"), NYLON],
    "trap": [PIANO, CLEAN, NYLON, PIANO, gm(4, 0, "Tine Electric Piano")],
    "drill": [PIANO, gm(45, 0, "Pizzicato Strings"), CLEAN, PIANO],
    "emorap": [CLEAN, gm(25, 0, "Steel Guitar"), NYLON, PIANO],
    "lounge_rap": [NYLON, PIANO, CLEAN],
    "ua_rap": [PIANO, NYLON, CLEAN, gm(4, 0, "Tine Electric Piano")],
    "boombap": [PIANO, gm(4, 0, "Tine Electric Piano"), JAZZ],
    "hiphop_old": [PIANO, JAZZ, gm(4, 0, "Tine Electric Piano"), PIANO],
    "hiphop_new": [syn("Плак"), syn("Теплі клавіші"), syn("Плак"), PIANO],
    "hiphop": [PIANO, gm(4, 0, "Tine Electric Piano"), NYLON, PIANO, JAZZ],
}
for _g, _v in RIFF_KEYS.items():
    PROFILES[_g]["riff"] = True
    PROFILES[_g]["alts"] = {**(PROFILES[_g].get("alts") or {}), "chords": copy.deepcopy(_v)}
    PROFILES[_g]["inst"]["chords"] = copy.deepcopy(_v[0])


def obx(inst, preset):
    return {"engine": "synth", "preset": preset, "pack": ["obx", inst]}


ANALOG = {
    "Теплий пад": ["rich", "vintageswell", "settling"], "Темний пад": ["wastelandtwo", "cythrata"], "Ембієнт": ["unfolding", "waveling"], "Скляний пад": ["justapad", "unfolding"], "Свіп-пад": ["sweeprise"],
    "Ностальгійний пад": ["vintageswell", "waveling"], "Лоу-фай пад": ["waveling", "settling"], "Хор (ааа)": ["choiraah2", "tremolochoir"], "Плак": ["j60sawpluck", "riffstructure"], "Фьюче-плак": ["j60pwmpluck", "smallsteps"],
    "Полісинт 80-х": ["j60neonmain", "santoritime"], "Теплі клавіші": ["epiano4", "spacekies"], "Синтвейв-лід": ["streethawk", "heverlybills"], "Синк-лід": ["halogenic", "heverlybills"], "Аналоговий бас": ["backtothefuture", "rollingbass"],
}
CHOP = {"engine": "synth", "preset": "Вокальний синт", "pack": ["fxkit", "chop"]}
CHOP_GENRES = ("ua_pophouse", "ua_slap", "house", "deephouse", "dance_pop", "future_bass", "edm", "kpop", "techhouse", "ukgarage")
FXKIT = {"engine": "synth", "preset": "Райзер (шум)", "pack": ["fxkit", "kit"]}


def analog(refs: list) -> list:
    out = []
    for r in refs:
        kinds = ANALOG.get(r.get("preset") or "") if r.get("engine") == "synth" and not r.get("pack") else None
        out += [obx(k, r["preset"]) for k in kinds] + ([r] if len(kinds) < 2 else []) if kinds else [r]
    return out


for _g, _p in PROFILES.items():
    _al = _p.setdefault("alts", {})
    if _p["arch"] in ("trap", "pop", "rnb") and _p["inst"]["counter"].get("program") in (40, 42, 48, 49):
        _al["counter"] = [copy.deepcopy(RHODES), copy.deepcopy(VIBES)]
    if _g in ("hiphop", "hiphop_old", "boombap", "ua_rap", "trap"):
        _al["pad"] = [syn("Теплий пад"), syn("Лоу-фай пад")]
    for _r in ("pad", "arp", "lead", "chords", "counter", "bass"):
        _al[_r] = analog(_al.get(_r) or [_p["inst"][_r]])
        _p["inst"][_r] = copy.deepcopy(_al[_r][0])
    if _g in CHOP_GENRES and _p.get("arp") != "none":
        _al["arp"] = [CHOP] + _al["arp"][:3]
    _p["inst"]["fx"] = dict(FXKIT, preset=_p["inst"]["fx"].get("preset") or FXKIT["preset"])
    _al.pop("fx", None)
