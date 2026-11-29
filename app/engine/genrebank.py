from __future__ import annotations

import shutil

import numpy as np

from . import samplegen as G
from . import soundbank as SB

VERSION = 1
NAMES = SB.NAMES

KITS = {
    "phonk": dict(kick=dict(f0=140, f1=42, tau=0.05, decay=0.55, click=0.6, drive=3.2), snare=dict(tone=220, noise_decay=0.14, mix=0.6), hat=dict(decay=0.03, tone=1.2, hp=8000), open=dict(decay=0.25), clap=dict(decay=0.2, bursts=4)),
    "drill": dict(kick=dict(f0=150, f1=40, tau=0.06, decay=0.7, click=0.4, drive=2.0), snare=dict(tone=240, noise_decay=0.11, mix=0.55, lo=1600), hat=dict(decay=0.03, tone=1.3, hp=9000), open=dict(decay=0.22), clap=dict(decay=0.15)),
    "rnb": dict(kick=dict(f0=130, f1=48, tau=0.05, decay=0.42, click=0.3, drive=1.3), snare=dict(tone=200, noise_decay=0.15, mix=0.5, hi=8000), hat=dict(decay=0.045, tone=1.0, hp=7000), open=dict(decay=0.2), clap=dict(decay=0.2, lo=1000, hi=4500)),
    "pop": dict(kick=dict(f0=160, f1=50, tau=0.04, decay=0.32, click=0.7, drive=1.6), snare=dict(tone=205, noise_decay=0.16, mix=0.6), hat=dict(decay=0.045, tone=1.1, hp=8000), open=dict(decay=0.2), clap=dict(decay=0.2, bursts=5)),
    "reggaeton": dict(kick=dict(f0=150, f1=48, tau=0.04, decay=0.35, click=0.6, drive=1.8), snare=dict(tone=260, noise_decay=0.1, mix=0.5, lo=1800), hat=dict(decay=0.035, tone=1.2, hp=9000), open=dict(decay=0.2), clap=dict(decay=0.14)),
    "afro": dict(kick=dict(f0=120, f1=55, tau=0.05, decay=0.3, click=0.4, drive=1.2), snare=dict(tone=280, noise_decay=0.09, mix=0.45, lo=2000), hat=dict(decay=0.05, tone=0.9, hp=6000), open=dict(decay=0.25), clap=dict(decay=0.16, bursts=3)),
    "synthwave": dict(kick=dict(f0=150, f1=52, tau=0.035, decay=0.3, click=0.8, drive=1.4), snare=dict(tone=185, noise_decay=0.35, mix=0.75, lo=900), hat=dict(decay=0.05, tone=1.0, hp=7000), open=dict(decay=0.3), clap=dict(decay=0.35, bursts=5)),
    "jazz": dict(kick=dict(f0=110, f1=55, tau=0.05, decay=0.25, click=0.3, drive=1.1), snare=dict(tone=210, noise_decay=0.12, mix=0.4, hi=7000), hat=dict(decay=0.06, tone=0.8, hp=5500), open=dict(decay=0.4, tone=0.8), clap=dict(decay=0.15)),
    "cine": dict(kick=dict(f0=100, f1=36, tau=0.08, decay=0.9, click=0.5, drive=2.0), snare=dict(tone=170, noise_decay=0.3, mix=0.75, lo=700), hat=dict(decay=0.06, tone=0.9, hp=6000), open=dict(decay=0.5), clap=dict(decay=0.3)),
}
SB.KITS.update({k: v for k, v in KITS.items() if k not in SB.KITS})


def _deg(mode, degs, sev=False):
    sc = [0, 2, 3, 5, 7, 8, 10] if mode == "minor" else [0, 2, 4, 5, 7, 9, 11]
    out = []
    for d in degs:
        tones = [sc[(d + i) % 7] + 12 * ((d + i) // 7) for i in ((0, 2, 4, 6) if sev else (0, 2, 4))]
        out.append(tones)
    return out


GENRES = [
    dict(id="trap", name="Трап", bpm=140, swing=0.0, kit="trap", key=(9, "minor"), perc=["rim", "snap"],
         pats=[{"k": "x.........x.....|..x.......x..x..", "s": "........x.......|........x.......", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.xxx.x.xx"},
               {"k": "x......x..x.....|x.....x...x.x...", "c": "........x.......|........x.......", "h": "xxx.x.xxx.x.xxxx|x.x.x.x.x.x.xxx."},
               {"k": "x.........x...x.|..x...x.........", "s": "........x.......|........x....x..", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.xxxxxx", "o": "..............x.|................"},
               {"k": "x..x......x.....|x.....x.x.......", "c": "........x.......|........x...x...", "h": "x.xxx.x.x.xxx.x.|xxxxx.x.x.x.xxxx"}],
         progs=[(_deg("minor", [0, 5, 2, 6]), "Concert Choir"), (_deg("minor", [0, 3, 4, 0]), "Grand Piano"), (_deg("minor", [0, 5, 3, 4]), "Pizzicato Strings")],
         bass="808", lead=("Flute", "trap"), fx=["riser", "impact"]),
    dict(id="drill", name="Дрилл", bpm=142, swing=0.0, kit="drill", key=(1, "minor"), perc=["rim", "woodblock"],
         pats=[{"k": "x.........x.....|...x......x.....", "s": "......x.......x.|....x.......x...", "h": "x..x..x.x..x..x.|x..x..x.x..x.xx."},
               {"k": "x......x........|x.x........x....", "s": "......x.......x.|......x.....x...", "h": "x..x..x..x..x.x.|x..x..x..x.x.xx."},
               {"k": "x.........x..x..|..x.......x.....", "s": "......x.......x.|....x.....x.x...", "h": "x..x..x.x..x..x.|x..x.xx.x..x..x."},
               {"k": "x...x.....x.....|...x......x..x..", "c": "......x.......x.|....x.......x...", "h": "x.xx..x.x.xx..x.|x..x..x.x..xxxx."}],
         progs=[(_deg("minor", [0, 5, 4, 0]), "Slow Strings"), (_deg("minor", [0, 2, 5, 4]), "Concert Choir"), (_deg("minor", [0, 6, 5, 4]), "Grand Piano")],
         bass="808", lead=("Grand Piano", "drill"), fx=["riser", "impact"]),
    dict(id="phonk", name="Фонк", bpm=130, swing=0.0, kit="phonk", key=(4, "minor"), perc=["cowbell", "cowbell"],
         pats=[{"k": "x.....x...x.....|x.....x...x...x.", "c": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.", "p": "x..x..x...x.x...|x..x..x...x.x..."},
               {"k": "x.........x.....|x.....x...x.....", "c": "....x.......x...|....x.......x...", "h": "xxxxxxxxxxxxxxxx|xxxxxxxxxxxxxxxx"},
               {"k": "x..x......x.....|x..x....x.x.....", "s": "....x.......x...|....x.......x.x.", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.xxx.x."},
               {"k": "x.....x.x.......|x.....x...x.x...", "c": "....x.......x...|....x..x....x...", "o": "..x...x...x...x.|..x...x...x...x."}],
         progs=[(_deg("minor", [0, 5, 6, 0]), "Synth Voice"), (_deg("minor", [0, 3, 0, 4]), "Tonewheel Organ"), (_deg("minor", [0, 6, 5, 4]), "Voice Oohs")],
         bass="808", lead=("Square Lead", "phonk"), fx=["impact", "vinyl"]),
    dict(id="boombap", name="Бум-бек", bpm=90, swing=0.18, kit="boom", key=(2, "minor"), perc=["shaker", "rim"],
         pats=[{"k": "x.......x.x.....|x..x....x.......", "s": "....x.......x...|....x.......x..x", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x..x......x.....|x.......x.x.....", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.xxx.", "o": "..............x.|................"},
               {"k": "x.........x..x..|x......x..x.....", "s": "....x.......x...|....x.......x...", "h": "x.xxx.x.x.xxx.x.|x.xxx.x.x.xxx.x."},
               {"k": "x.x.......x.....|x.x.....x..x....", "s": "....x.......x...|....x..x....x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
         progs=[(_deg("minor", [0, 3, 6, 4], True), "Tine Electric Piano"), (_deg("minor", [0, 5, 3, 4], True), "Jazz Guitar"), (_deg("minor", [0, 6, 5, 6], True), "Vibraphone")],
         bass="bass", lead=("Muted Trumpet", "boom"), fx=["vinyl", "impact"]),
    dict(id="lofi", name="Лоу-фай", bpm=80, swing=0.22, kit="lofi", key=(5, "major"), perc=["shaker", "snap"],
         pats=[{"k": "x.......x.......|x.....x...x.....", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x......x..x.....|x.........x.....", "s": "....x.......x...|....x.......x.x.", "h": "x.xxx.x.x.xxx.x.|x.xxx.x.x.xxx.x."},
               {"k": "x.........x.....|x......x..x.....", "s": "....x.......x...|....x.......x...", "h": "..x...x...x...x.|..x...x...x...x.", "p": "x..x..x...x..x..|x..x..x...x..x.."},
               {"k": "x..x......x.....|x...x.....x.....", "c": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.xxx.x."}],
         progs=[(_deg("major", [1, 4, 0, 5], True), "Tine Electric Piano"), (_deg("major", [3, 2, 1, 4], True), "Nylon Guitar"), (_deg("major", [0, 5, 1, 4], True), "Vibraphone")],
         bass="bass", lead=("Tine Electric Piano", "lofi"), fx=["vinyl", "riser"]),
    dict(id="rnb", name="R&B", bpm=92, swing=0.12, kit="rnb", key=(3, "major"), perc=["snap", "shaker"],
         pats=[{"k": "x......x..x.....|x.......x..x....", "c": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.xxx.x."},
               {"k": "x.........x.....|x.....x...x..x..", "s": "....x.......x...|....x.......x...", "h": "x.xxx.x.x.xxx.x.|x.x.x.x.x.x.xxxx"},
               {"k": "x..x....x.......|x..x....x.x.....", "c": "....x.......x...|....x.......x..x", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.", "o": "..............x.|................"},
               {"k": "x.......x.x.....|x......x..x.....", "c": "....x.......x...|....x.......x...", "p": "..x...x...x...x.|..x...x...x...x."}],
         progs=[(_deg("major", [1, 4, 0, 5], True), "FM Electric Piano"), (_deg("major", [3, 4, 2, 5], True), "Warm Pad"), (_deg("major", [0, 2, 3, 4], True), "Clean Guitar")],
         bass="bass", lead=("Synth Voice", "rnb"), fx=["riser", "impact"]),
    dict(id="pop", name="Поп", bpm=118, swing=0.0, kit="pop", key=(0, "major"), perc=["tamb", "shaker"],
         pats=[{"k": "x.......x.x.....|x.......x.......", "c": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x...x...x...x...|x...x...x...x...", "c": "....x.......x...|....x.......x...", "h": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x.......x..x....|x.......x.x.....", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.xxx.", "o": "..............x.|................"},
               {"k": "x.....x...x.....|x.....x...x.....", "c": "....x.......x...|....x.......x...", "p": "x.xxx.x.x.xxx.x.|x.xxx.x.x.xxx.x."}],
         progs=[(_deg("major", [0, 4, 5, 3]), "Grand Piano"), (_deg("major", [5, 3, 0, 4]), "Steel Guitar"), (_deg("major", [0, 5, 3, 4]), "Polysynth")],
         bass="bass", lead=("Saw Lead", "pop"), fx=["riser", "impact"]),
    dict(id="house", name="Хаус", bpm=124, swing=0.08, kit="house", key=(7, "minor"), perc=["shaker", "conga_hi"],
         pats=[{"k": "x...x...x...x...|x...x...x...x...", "c": "....x.......x...|....x.......x...", "o": "..x...x...x...x.|..x...x...x...x.", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x...x...x...x...|x...x...x...x...", "c": "....x.......x...|....x.......x...", "o": "..x...x...x...x.|..x...x...x...x.", "p": "...x..x....x..x.|.x....x....x..x."},
               {"k": "x...x...x...x...|x...x...x...x..x", "s": "....x.......x...|....x.......x...", "h": "xxxxxxxxxxxxxxxx|xxxxxxxxxxxxxxxx", "o": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x...x...x...x...|x...x...x...x...", "c": "....x.......x...|....x..x....x...", "o": "..x...x...x...x.|..x...x...x.x.x."}],
         progs=[(_deg("minor", [0, 3, 6, 5], True), "Tonewheel Organ"), (_deg("minor", [0, 5, 2, 6], True), "Polysynth"), (_deg("minor", [0, 3, 0, 4], True), "Grand Piano")],
         bass="bass", lead=("Saw Lead", "house"), fx=["riser", "whoosh"]),
    dict(id="techno", name="Техно", bpm=130, swing=0.0, kit="techno", key=(9, "minor"), perc=["rim", "clave"],
         pats=[{"k": "x...x...x...x...|x...x...x...x...", "o": "..x...x...x...x.|..x...x...x...x.", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.", "c": "....x.......x...|....x.......x..."},
               {"k": "x...x...x...x...|x...x...x...x...", "h": "xxxxxxxxxxxxxxxx|xxxxxxxxxxxxxxxx", "p": "..x..x....x..x..|..x..x....x...x."},
               {"k": "x...x...x...x...|x...x...x...x...", "o": "..x...x...x...x.|..x...x...x...x.", "p": "...x...x...x..x.|...x...x..x...x."},
               {"k": "x...x...x...x..x|x...x...x...x...", "c": "....x.......x...|....x.......x.x.", "h": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx"}],
         progs=[(_deg("minor", [0, 0, 5, 5]), "Synth Strings 1"), (_deg("minor", [0, 6, 0, 5]), "Atmosphere"), (_deg("minor", [0, 3, 0, 3]), "Polysynth")],
         bass="reese", lead=("Square Lead", "techno"), fx=["riser", "whoosh"]),
    dict(id="dnb", name="Драм-н-бейс", bpm=174, swing=0.0, kit="dnb", key=(4, "minor"), perc=["shaker", "rim"],
         pats=[{"k": "x.........x.....|..x.......x.....", "s": "....x.......x...|....x.......x..x", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.x.......x.....|..........x..x..", "s": "....x.......x...|....x..x....x...", "h": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx"},
               {"k": "x.........x.....|x.x.......x.....", "s": "....x..x....x...|....x.......x.x.", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.xxx.x.x.", "o": "..............x.|................"},
               {"k": "x.....x...x.....|..x.......x..x..", "s": "....x.......x...|....x.....x.x...", "p": "x..x..x...x.x...|x..x..x...x.x..."}],
         progs=[(_deg("minor", [0, 5, 2, 6]), "Slow Strings"), (_deg("minor", [0, 3, 5, 4]), "Warm Pad"), (_deg("minor", [0, 6, 5, 4]), "Tine Electric Piano")],
         bass="reese", lead=("Fantasia", "dnb"), fx=["riser", "impact"]),
    dict(id="reggaeton", name="Регетон", bpm=95, swing=0.0, kit="reggaeton", key=(11, "minor"), perc=["rim", "conga_lo"],
         pats=[{"k": "x...x...x...x...|x...x...x...x...", "s": "...x..x....x..x.|...x..x....x..x.", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x...x...x...x...|x...x...x...x...", "c": "...x..x....x..x.|...x..x....x..x.", "p": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x...x...x...x...|x...x...x...x...", "s": "...x..x....x..x.|...x..x...xx..x.", "h": "xxx.xxx.xxx.xxx.|xxx.xxx.xxx.xxx."},
               {"k": "x..xx...x..xx...|x..xx...x..xx...", "s": "...x..x....x..x.|...x..x....x..x.", "o": "..x.......x.....|..x.......x....."}],
         progs=[(_deg("minor", [0, 5, 2, 6]), "Nylon Guitar"), (_deg("minor", [0, 3, 6, 5]), "Polysynth"), (_deg("minor", [0, 6, 5, 6]), "Marimba")],
         bass="808", lead=("Pan Flute", "reggaeton"), fx=["riser", "whoosh"]),
    dict(id="afrobeat", name="Афробіт", bpm=105, swing=0.12, kit="afro", key=(8, "major"), perc=["conga_hi", "cowbell"],
         pats=[{"k": "x.....x...x.....|x.....x...x..x..", "s": "....x.......x...|....x.......x...", "p": "x..x..x...x.x...|x..x..x...x.x...", "h": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x.....x...x.....|x.....x...x.....", "c": "....x.......x...|....x.......x...", "h": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx", "p": "...x..x....x..x.|...x..x....x..x."},
               {"k": "x..x..x...x.....|x..x..x...x..x..", "s": "....x.......x...|....x.......x..x", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.....x...x.....|x.....x.x.x.....", "c": "....x.......x...|....x.......x...", "p": "x.x..x.x..x.x...|x.x..x.x..x.x..."}],
         progs=[(_deg("major", [0, 3, 4, 3]), "Clean Guitar"), (_deg("major", [5, 3, 0, 4]), "Marimba"), (_deg("major", [1, 4, 0, 0], True), "FM Electric Piano")],
         bass="bass", lead=("Kalimba", "afro"), fx=["whoosh", "riser"]),
    dict(id="synthwave", name="Синтвейв", bpm=100, swing=0.0, kit="synthwave", key=(11, "minor"), perc=["tamb", "clave"],
         pats=[{"k": "x.......x.......|x.......x.......", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.......x.x.....|x.......x.x.....", "c": "....x.......x...|....x.......x...", "h": "xxxxxxxxxxxxxxxx|xxxxxxxxxxxxxxxx"},
               {"k": "x...x...x...x...|x...x...x...x...", "s": "....x.......x...|....x.......x...", "o": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x.......x.......|x.......x...x...", "s": "....x.......x...|....x.......x.xx", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
         progs=[(_deg("minor", [0, 5, 2, 6]), "Polysynth"), (_deg("minor", [0, 6, 5, 4]), "Synth Brass 1"), (_deg("minor", [5, 6, 0, 0]), "Warm Pad")],
         bass="reese", lead=("Saw Lead", "synthwave"), fx=["riser", "impact"]),
    dict(id="rock", name="Рок", bpm=120, swing=0.0, kit="rock", key=(4, "minor"), perc=["tamb", "cowbell"],
         pats=[{"k": "x.......x.x.....|x.......x.x.....", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.x.....x.x.....|x.x.....x.x...x.", "s": "....x.......x...|....x.......x.xx", "o": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.....x.x.......|x.....x.x.....x.", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x...x...x...x...|x...x...x...x...", "s": "....x.......x...|....x.......xxxx", "o": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}],
         progs=[(_deg("minor", [0, 5, 6, 0]), "Overdrive Guitar"), (_deg("minor", [0, 3, 5, 6]), "Distortion Guitar"), (_deg("minor", [0, 2, 3, 4]), "Rock Organ")],
         bass="bass", lead=("Overdrive Guitar", "rock"), fx=["impact", "riser"]),
    dict(id="jazz", name="Джаз", bpm=110, swing=0.3, kit="jazz", key=(10, "major"), perc=["shaker", "rim"],
         pats=[{"k": "x.......x.......|x.......x.......", "p": "....x.......x...|....x.......x...", "o": "x..xx..xx..xx..x|x..xx..xx..xx..x"},
               {"k": "x.........x.....|x.......x.......", "s": "......x.......x.|....x.........x.", "o": "x..xx..xx..xx..x|x..xx..xx..xx..x"},
               {"k": "x.......x.......|x.......x.......", "p": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.....x.........|x.........x.....", "s": "....x.....x.....|..x.......x...x.", "o": "x..xx..xx..xx..x|x..xx..xx..xx..x"}],
         progs=[(_deg("major", [1, 4, 0, 0], True), "Grand Piano"), (_deg("major", [0, 5, 1, 4], True), "Jazz Guitar"), (_deg("major", [2, 5, 1, 4], True), "Vibraphone")],
         bass="bass", lead=("Tenor Sax", "jazz"), fx=["vinyl", "riser"]),
    dict(id="cinematic", name="Кіно й ембієнт", bpm=80, swing=0.0, kit="cine", key=(2, "minor"), perc=["thump", "triangle"],
         pats=[{"k": "x.......x.......|x.......x...x...", "s": "........x.......|........x.......", "p": "x...x...x...x...|x...x...x...x..."},
               {"k": "x.....x...x.....|x.....x...x.x...", "s": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."},
               {"k": "x.......x.......|x...x...x...x...", "c": "........x.......|........x...x...", "o": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x...............|x.......x.......", "s": "........x.......|........x.......", "p": "x..x..x..x..x..x|x..x..x..x..x..x"}],
         progs=[(_deg("minor", [0, 5, 2, 6]), "Slow Strings"), (_deg("minor", [0, 3, 5, 4]), "Concert Choir"), (_deg("minor", [0, 6, 5, 6]), "Halo Pad")],
         bass="reese", lead=("French Horns", "cine"), fx=["riser", "impact"]),
]
BY_ID = {g["id"]: g for g in GENRES}

RHYTHMS = {
    "trap": [(0, 0.75), (0.75, 0.75), (1.5, 0.5), (2, 1), (3, 0.5), (3.5, 0.5)],
    "drill": [(0, 0.5), (0.75, 0.5), (1.5, 0.5), (2.25, 0.75), (3, 1)],
    "phonk": [(0, 0.5), (0.5, 0.5), (1, 0.5), (1.5, 0.5), (2, 0.5), (2.5, 0.5), (3, 1)],
    "boom": [(0, 1.5), (2, 0.5), (2.5, 1.5)],
    "lofi": [(0, 1), (1.5, 0.5), (2, 1.5), (3.5, 0.5)],
    "rnb": [(0.5, 1), (1.5, 0.5), (2, 1), (3, 0.75)],
    "pop": [(0, 0.5), (0.5, 0.5), (1, 1), (2, 0.5), (2.5, 0.5), (3, 1)],
    "house": [(0.5, 0.25), (1.5, 0.25), (2.5, 0.25), (3, 0.25), (3.5, 0.25)],
    "techno": [(0, 0.25), (0.75, 0.25), (1.5, 0.25), (2.25, 0.25), (3, 0.25), (3.5, 0.25)],
    "dnb": [(0, 2), (2, 1), (3, 1)],
    "reggaeton": [(0, 0.75), (0.75, 0.75), (1.5, 0.5), (2, 0.75), (2.75, 0.75), (3.5, 0.5)],
    "afro": [(0, 0.5), (0.75, 0.5), (1.5, 0.5), (2.5, 0.5), (3, 0.5), (3.5, 0.5)],
    "synthwave": [(0, 0.5), (0.5, 0.5), (1, 0.5), (1.5, 0.5), (2, 1), (3, 1)],
    "rock": [(0, 1), (1, 0.5), (1.5, 0.5), (2, 1), (3, 1)],
    "jazz": [(0, 0.66), (0.66, 0.34), (1, 0.66), (1.66, 0.34), (2, 1), (3, 0.66), (3.66, 0.34)],
    "cine": [(0, 2), (2, 2)],
}


def _melody_loop(gs, inst, bpm, key, prog, rng, style):
    beat = 60 / bpm
    bar = 4 * beat
    total = bar * len(prog)
    buf = np.zeros((2, int((total + 2.0) * G.SR)))
    scale = [0, 2, 3, 5, 7, 8, 10] if key[1] == "minor" else [0, 2, 4, 5, 7, 9, 11]
    pool = sorted({60 + key[0] + s + o for s in scale for o in (-12, 0, 12) if 55 <= 60 + key[0] + s + o <= 84})
    cur = pool[len(pool) // 2]
    rh = RHYTHMS.get(style, RHYTHMS["pop"])
    for b, ch in enumerate(prog):
        tones = {(key[0] + iv) % 12 for iv in ch}
        pat = rh if b % 2 == 0 else [(p + (0.25 if style in ("trap", "drill") and i % 3 == 1 else 0), d) for i, (p, d) in enumerate(rh)]
        for i, (pos, ln) in enumerate(pat):
            strong = pos in (0, 2) or i == 0
            cands = [n for n in pool if (n % 12 in tones) or not strong]
            cands.sort(key=lambda n: abs(n - cur) + (0 if n % 12 in tones else 1.5) + rng.random() * 2.2)
            cur = cands[0] if strong or rng.random() < 0.6 else cands[min(len(cands) - 1, 1 + int(rng.random() * 2))]
            x = gs.note(inst, cur, int(78 + 20 * rng.random()), ln * beat * 0.95)
            if x is not None:
                SB._place(buf, x * 0.7, b * bar + pos * beat)
    tail = buf[:, int(total * G.SR):]
    loop = buf[:, :int(total * G.SR)].copy()
    loop[:, :tail.shape[1]] += tail[:, :min(tail.shape[1], loop.shape[1])]
    return loop


def _kit_hits(g, rng):
    kit = SB.KITS[g["kit"]]
    k, s, h = kit["kick"], kit["snare"], kit["hat"]
    out = []
    for i, m in enumerate((1.0, 0.85, 1.2)):
        kk = dict(k, f0=k.get("f0", 150) * m, decay=k.get("decay", 0.3) * (1.0, 1.4, 0.75)[i], drive=k.get("drive", 1.5) * (1.0, 0.8, 1.3)[i])
        out.append((f"Бочка {i + 1}", lambda r, a=kk: G.kick(r, **a), "kick"))
    for i, m in enumerate((1.0, 1.15)):
        ss = dict(s, tone=s.get("tone", 200) * m, noise_decay=s.get("noise_decay", 0.15) * (1.0, 1.3)[i])
        out.append((f"Малий {i + 1}", lambda r, a=ss: G.snare(r, **a), "snare"))
    out.append(("Клеп", lambda r, a=kit["clap"]: G.clap(r, **a), "snare"))
    for i, m in enumerate((1.0, 1.5)):
        hh = dict(h, decay=h.get("decay", 0.04) * m)
        out.append((f"Хет закритий {i + 1}", lambda r, a=hh: G.hat(r, **a), "hat"))
    out.append(("Хет відкритий", lambda r, a=dict(h, **kit["open"]): G.hat(r, **dict(a, dur=0.8)), "hat"))
    names = {"rim": "Рімшот", "snap": "Клацання", "shaker": "Шейкер", "cowbell": "Ковбел", "woodblock": "Вудблок", "conga_hi": "Конга", "conga_lo": "Конга низька",
             "tamb": "Тамбурин", "clave": "Клава", "thump": "Удар долонею", "triangle": "Трикутник", "bongo": "Бонго"}
    seen = set()
    for kind in g["perc"]:
        nm = names.get(kind, kind) + (" 2" if kind in seen else "")
        seen.add(kind)
        out.append((nm, lambda r, kk=kind: G.perc(r, kk), "perc"))
    return out


def pack_id(gid: str) -> str:
    return f"genre_{gid}"


def status() -> list:
    out = []
    for g in GENRES:
        items = SB._read_index(pack_id(g["id"]))
        out.append({"id": g["id"], "name": g["name"], "bpm": g["bpm"], "key": f"{NAMES[g['key'][0]]} {'мінор' if g['key'][1] == 'minor' else 'мажор'}",
                    "built": bool(items), "count": len(items)})
    return out


def build(gid: str, progress=None) -> list:
    g = BY_ID.get(gid)
    if not g:
        raise ValueError("Жанр не знайдено.")
    pk = pack_id(gid)
    d = SB.root() / pk
    with SB._LOCK:
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(sum(ord(c) * (i + 1) for i, c in enumerate(gid)))
        gs = SB._GS()
        name, bpm, key = g["name"], g["bpm"], g["key"]
        kname = f"{NAMES[key[0]]} {'мінор' if key[1] == 'minor' else 'мажор'}"
        kd = {"tonic": key[0], "mode": key[1]}
        jobs = []
        for nm, fn, pad in _kit_hits(g, rng):
            jobs.append(dict(name=f"{name} · {nm}", fn=fn, kind="hit", pad=pad, tags=f"{name} ударні"))
        for i, pat in enumerate(g["pats"]):
            jobs.append(dict(name=f"{name} · луп ударних {chr(65 + i)} · {bpm} BPM", fn=lambda r, a=pat: SB._drum_loop(g["kit"], bpm, g["swing"], a, r), kind="loop", bpm=bpm, drum=True, tags=f"{name} ударні луп"))
        top = {k: v for k, v in g["pats"][0].items() if k in ("h", "o", "p")} or {"h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}
        jobs.append(dict(name=f"{name} · хети й перкусія · {bpm} BPM", fn=lambda r: SB._drum_loop(g["kit"], bpm, g["swing"], top, r), kind="loop", bpm=bpm, drum=True, tags=f"{name} хети луп"))
        f0 = 440 * 2 ** ((36 + key[0] - (12 if key[0] > 6 else 0) - 69) / 12)
        bass_root = 36 + key[0] - (12 if key[0] > 6 else 0)
        if g["bass"] == "808":
            jobs.append(dict(name=f"{name} · 808 довгий", fn=lambda r: G.bass808(r, decay=1.6, f=f0, drive=1.8, dur=2.2), kind="note", root=bass_root, tags=f"{name} 808 бас"))
            jobs.append(dict(name=f"{name} · 808 з глайдом", fn=lambda r: G.bass808(r, decay=1.4, f=f0, drive=2.2, dur=2.0, glide=-12), kind="note", root=bass_root, tags=f"{name} 808 бас"))
        else:
            jobs.append(dict(name=f"{name} · бас-нота", fn=lambda r: G.reese(r, f=f0, dur=1.6) if g["bass"] == "reese" else G.bass808(r, decay=0.6, f=f0, drop=1.3, drive=1.2, dur=1.0), kind="note", root=bass_root, tags=f"{name} бас"))
        for i, (prog, inst) in enumerate(g["progs"][:2]):
            style = "808" if g["bass"] == "808" else "reese"
            jobs.append(dict(name=f"{name} · бас {chr(65 + i)} · {kname} · {bpm} BPM", fn=lambda r, a=prog, s=style: SB._bass_loop(bpm, key, a, r, s), kind="loop", bpm=bpm, key=kd, tags=f"{name} бас луп"))
        for i, (prog, inst) in enumerate(g["progs"]):
            jobs.append(dict(name=f"{name} · акорди {chr(65 + i)} ({inst}) · {kname} · {bpm} BPM", fn=lambda r, a=prog, ii=inst: SB._chord_loop(gs, ii, bpm, key, a, arp=False), kind="loop", bpm=bpm, key=kd, tags=f"{name} акорди луп"))
        lead, style = g["lead"]
        for i, (prog, inst) in enumerate(g["progs"][:2]):
            jobs.append(dict(name=f"{name} · мелодія {chr(65 + i)} ({lead}) · {kname} · {bpm} BPM", fn=lambda r, a=prog: _melody_loop(gs, lead, bpm, key, a, r, style), kind="loop", bpm=bpm, key=kd, tags=f"{name} мелодія луп"))
        jobs.append(dict(name=f"{name} · арпеджіо · {kname} · {bpm} BPM", fn=lambda r: SB._chord_loop(gs, g["progs"][0][1], bpm, key, g["progs"][0][0], arp=True), kind="loop", bpm=bpm, key=kd, tags=f"{name} арпеджіо луп"))
        fxn = {"riser": ("райзер", lambda r: G.riser(r, 4.0, "noise")), "impact": ("імпакт", lambda r: G.impact(r, 3.0)), "whoosh": ("свіш", lambda r: G.whoosh(r, 1.4)),
               "vinyl": ("вініловий шум", lambda r: G.vinyl(r, 6.0))}
        for f in g["fx"]:
            nm, fn = fxn[f]
            jobs.append(dict(name=f"{name} · {nm}", fn=fn, kind="hit", tags=f"{name} ефект"))
        items = []
        for k, j in enumerate(jobs):
            try:
                y = j["fn"](rng)
            except Exception:
                continue
            if y is None or not np.size(y):
                continue
            y = np.atleast_2d(y)
            if y.shape[0] == 1:
                y = G.stereo(y[0], 0.0)
            y = G._norm(y, 0.89)
            fname = f"{k:03d}.wav"
            SB._save(d / fname, y)
            rootn = j.get("root")
            items.append({"id": f"sb:{pk}/{fname}", "name": j["name"], "cat": name, "kind": j["kind"], "dur": round(y.shape[1] / G.SR, 3), "bpm": j.get("bpm"),
                          "key": j.get("key"), "root": rootn, "root_name": f"{NAMES[rootn % 12]}{rootn // 12 - 1}" if rootn is not None else None,
                          "tags": j.get("tags", ""), "pack": pk, "pad": j.get("pad"), "drum": bool(j.get("pad") or j.get("drum")), "genre": gid})
            if progress:
                progress((k + 1) / len(jobs))
        SB._write_index(pk, items, {"version": VERSION})
        return items


def remove(gid: str) -> dict:
    shutil.rmtree(SB.root() / pack_id(gid), ignore_errors=True)
    return {"ok": True}


def all_items() -> list:
    out = []
    for g in GENRES:
        out += SB._read_index(pack_id(g["id"]))
    return out
