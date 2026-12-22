from __future__ import annotations

import shutil

import numpy as np

from . import samplegen as G
from . import soundbank as SB

VERSION = 3
PAD_PEAK = {"kick": 0.89, "snare": 0.7, "clap": 0.63, "hat": 0.22, "open": 0.28, "crash": 0.3, "ride": 0.26, "perc": 0.45}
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
GENRES += [
    dict(id="amapiano", name="Амапіано", bpm=112, swing=0.1, kit="afro", key=(2, "minor"), perc=["shaker", "log"],
         pats=[{"k": "x...x...x...x...|x...x...x...x...", "z": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx", "r": "...x..x....x..x.|...x..x....x..x.", "l": "x.....x...x.....|......x.x...x..."},
               {"k": "x...x...x...x...|x...x...x...x...", "z": "xxxxxxxxxxxxxxxx|xxxxxxxxxxxxxxxx", "c": "........x.......|........x.......", "l": "x..x......x.....|x.....x...x..x.."},
               {"k": "x.......x.......|x.......x.......", "z": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx", "r": "...x..x....x..x.|...x..x....x..x.", "l": "..x...x...x...x.|..x...x...x.x.x."},
               {"k": "x...x...x...x...|x...x...x...x...", "h": "..x...x...x...x.|..x...x...x...x.", "c": "....x.......x...|....x.......x...", "l": "x.....x.x.......|x..x....x.x....."}],
         progs=[(_deg("minor", [0, 3, 6, 5], True), "Grand Piano"), (_deg("minor", [0, 5, 3, 4], True), "Warm Pad"), (_deg("minor", [5, 6, 0, 0], True), "FM Electric Piano")],
         bass="log", lead=("Grand Piano", "afro"), fx=["riser", "whoosh"]),
    dict(id="etno", name="Етно-поп", bpm=108, swing=0.0, kit="pop", key=(9, "minor"), perc=["tamb", "conga"],
         pats=[{"k": "x.......x.x.....|x.......x.......", "c": "....x.......x...|....x.......x...", "h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x.", "p": "..x..x....x..x..|..x..x....x..x.."},
               {"k": "x...x...x...x...|x...x...x...x...", "c": "....x.......x...|....x.......x...", "o": "..x...x...x...x.|..x...x...x...x."},
               {"k": "x.....x...x.....|x.....x...x.....", "s": "....x.......x...|....x.......x..x", "h": "x.xxx.xxx.xxx.xx|x.xxx.xxx.xxx.xx"},
               {"k": "x.......x.......|x...x...x.......", "c": "....x.......x...|....x.......x.x.", "p": "x..x..x.x..x..x.|x..x..x.x..x..x."}],
         progs=[(_deg("minor", [0, 3, 6, 4]), "Grand Piano"), (_deg("minor", [0, 5, 6, 0]), "Slow Strings"), (_deg("minor", [5, 3, 0, 4]), "Nylon Guitar")],
         bass="sub", lead=("Pan Flute", "pop"), fx=["riser", "impact"]),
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


from . import sounddesign as S

LABEL = {"ep": "Електропіано", "keys": "Родс", "bell": "Дзвіночки", "glass": "Скляні дзвони", "kalimba": "Калімба", "marimba": "Марімба", "pluck": "Плак",
         "pad": "Пад", "darkpad": "Темний пад", "supersaw": "Супер-сейв", "lead": "Лід", "square": "Квадратний лід", "organ": "Орган", "brass": "Синт-духові",
         "flute": "Флейта", "guitar": "Гітара", "bandura": "Бандура", "sopilka": "Сопілка", "vox": "Вокальні чопи", "cowbell": "Ковбел",
         "Grand Piano": "Рояль", "Slow Strings": "Струнні", "Concert Choir": "Хор", "Nylon Guitar": "Нейлонова гітара", "Jazz Guitar": "Джаз-гітара",
         "Clean Guitar": "Чиста гітара", "Vibraphone": "Вібрафон", "Overdrive Guitar": "Гітара з овердрайвом", "Distortion Guitar": "Дисторшн-гітара",
         "Rock Organ": "Рок-орган", "Tenor Sax": "Тенор-саксофон", "French Horns": "Валторни", "Muted Trumpet": "Труба з сурдиною", "Warm Pad": "Теплий пад",
         "FM Electric Piano": "FM-піано", "Pan Flute": "Флейта Пана", "Acoustic Bass": "Контрабас", "Halo Pad": "Ореол-пад"}
PROGRAM = {"ep": 4, "keys": 4, "bell": 14, "glass": 14, "kalimba": 108, "marimba": 12, "pluck": 84, "pad": 89, "darkpad": 95, "supersaw": 81, "lead": 81,
           "square": 80, "organ": 16, "brass": 62, "flute": 73, "guitar": 25, "bandura": 46, "sopilka": 72, "vox": 54, "cowbell": 113, "Grand Piano": 0,
           "Slow Strings": 49, "Concert Choir": 52, "Nylon Guitar": 24, "Jazz Guitar": 26, "Clean Guitar": 27, "Vibraphone": 11, "Overdrive Guitar": 29,
           "Distortion Guitar": 30, "Rock Organ": 18, "Tenor Sax": 66, "French Horns": 60, "Muted Trumpet": 59, "Warm Pad": 89, "FM Electric Piano": 5,
           "Pan Flute": 75, "Halo Pad": 94}

SUS = [(0, 3.9)]
CH_RH = {
    "sus": SUS, "half": [(0, 1.9), (2, 1.9)], "pop": [(0, 1.4), (1.5, 0.9), (2.5, 1.4)], "stab": [(0.5, 0.3), (1.5, 0.3), (2.5, 0.3), (3.5, 0.3)],
    "dembow": [(0, 0.7), (0.75, 0.7), (1.5, 0.4), (2, 0.7), (2.75, 0.7), (3.5, 0.4)], "afro": [(0, 0.4), (0.75, 0.4), (1.5, 0.6), (2.5, 0.4), (3, 0.6)],
    "soul": [(0, 1.9), (2.25, 1.6)], "amapiano": [(0, 0.3), (0.75, 0.3), (1.5, 0.3), (2.25, 0.3), (3, 0.6)], "drive": [(0, 0.9), (1, 0.9), (2, 0.9), (3, 0.9)],
    "eighths": [(i * 0.5, 0.45) for i in range(8)], "techno": [(0.5, 0.25), (1.75, 0.25), (3, 0.25)], "drill": [(0, 1.4), (1.5, 0.5), (2, 1.9)],
}

STYLE = {
    "trap": dict(kit=dict(kick=dict(f0=230, f1=48, ptau=0.03, decay=0.35, click=0.5, knock=0.25, drive=1.8), snare=dict(tone=210, decay=0.09, ndecay=0.14, nmix=0.75, bright=1.15, snap=0.7, room=0.12),
                          clap=dict(decay=0.18, f=1500, room=0.3), hat=dict(decay=0.035, pitch=1.05, bright=1.1), open=dict(decay=0.25), perc=dict(fn="rim")),
                 chords=["pad", "bell", "Grand Piano"], crh="sus", lead=["bell", "flute"], arp="glass", bass="808", rolls=True, vox="ah", percs=["rim", "snap", "shaker", "triangle"],
                 fx=["riser", "impact", "reverse", "subdrop", "laser", "downlifter"], mix=dict()),
    "drill": dict(kit=dict(kick=dict(f0=200, f1=45, ptau=0.04, decay=0.5, click=0.4, drive=1.6), snare=dict(tone=240, decay=0.07, ndecay=0.11, nmix=0.8, bright=1.3, snap=0.9, room=0.2),
                           clap=dict(decay=0.14, f=1700, room=0.25), hat=dict(decay=0.03, pitch=1.15, bright=1.2), open=dict(decay=0.22), perc=dict(fn="woodblock")),
                  chords=["Slow Strings", "darkpad", "Grand Piano"], crh="drill", lead=["Grand Piano", "bell"], arp="glass", bass="808", rolls=True, vox="oh", percs=["rim", "woodblock", "snap", "shaker"],
                  fx=["riser", "impact", "reverse", "subdrop", "whoosh", "downlifter"], mix=dict()),
    "phonk": dict(kit=dict(kick=dict(f0=180, f1=42, ptau=0.045, decay=0.6, click=0.7, knock=0.4, drive=4.0), snare=dict(tone=200, decay=0.1, ndecay=0.16, nmix=0.7, bright=0.9, room=0.15, drive=2.5),
                           clap=dict(decay=0.2, f=1300, room=0.2), hat=dict(decay=0.03, pitch=0.95), open=dict(decay=0.22), perc=dict(fn="cowbell")),
                  chords=["darkpad", "organ", "Concert Choir"], crh="sus", lead=["cowbell", "square"], arp="cowbell", bass="808", rolls=True, vox="oh", percs=["cowbell", "rim", "shaker", "snap"],
                  fx=["riser", "impact", "reverse", "vinyl", "subdrop", "laser"], mix=dict(lofi=0.3, drums_lofi=0.25, drive808=3.5)),
    "boombap": dict(kit=dict(kick=dict(f0=150, f1=55, ptau=0.03, decay=0.3, click=0.8, knock=0.5, drive=2.2), snare=dict(tone=180, decay=0.12, ndecay=0.2, nmix=0.65, bright=0.8, room=0.3),
                             clap=dict(decay=0.2, f=1200, room=0.3), hat=dict(decay=0.05, pitch=0.9, bright=0.8, nmix=0.5), open=dict(decay=0.3), perc=dict(fn="shaker")),
                    chords=["keys", "Jazz Guitar", "ep"], crh="soul", lead=["Muted Trumpet", "flute"], arp="Vibraphone", bass="sub", vox="ah", percs=["shaker", "rim", "tamb", "snap"],
                    fx=["vinyl", "impact", "reverse", "whoosh", "downlifter", "riser"], mix=dict(lofi=0.4, drums_lofi=0.45)),
    "lofi": dict(kit=dict(kick=dict(f0=140, f1=52, ptau=0.04, decay=0.3, click=0.3, knock=0.4, drive=1.4), snare=dict(tone=180, decay=0.1, ndecay=0.18, nmix=0.6, bright=0.7, room=0.25, snap=0.2),
                          clap=dict(decay=0.18, f=1100, room=0.3, bright=0.7), hat=dict(decay=0.05, pitch=0.85, bright=0.7, nmix=0.5), open=dict(decay=0.28), perc=dict(fn="shaker")),
                 chords=["keys", "ep", "Nylon Guitar"], crh="soul", lead=["keys", "kalimba"], arp="glass", bass="sub", vox="oo", percs=["shaker", "snap", "rim", "triangle"],
                 fx=["vinyl", "reverse", "whoosh", "riser", "impact", "downlifter"], mix=dict(lofi=0.65, drums_lofi=0.6)),
    "rnb": dict(kit=dict(kick=dict(f0=170, f1=48, ptau=0.04, decay=0.42, click=0.3, knock=0.3, drive=1.4), snare=dict(tone=220, decay=0.08, ndecay=0.12, nmix=0.6, bright=1.0, room=0.3, snap=0.4),
                         clap=dict(decay=0.2, f=1300, room=0.35), hat=dict(decay=0.04, pitch=1.0, bright=0.9), open=dict(decay=0.22), perc=dict(fn="snap")),
                chords=["ep", "pad", "Clean Guitar"], crh="soul", lead=["vox", "bell"], arp="bell", bass="808", vox="oh", percs=["snap", "shaker", "rim", "triangle"],
                fx=["riser", "reverse", "impact", "whoosh", "downlifter", "subdrop"], mix=dict()),
    "pop": dict(kit=dict(kick=dict(f0=210, f1=52, ptau=0.03, decay=0.3, click=0.7, knock=0.3, drive=1.7), snare=dict(tone=205, decay=0.1, ndecay=0.16, nmix=0.65, bright=1.1, room=0.25),
                         clap=dict(decay=0.2, f=1500, bursts=5, room=0.3), hat=dict(decay=0.045, pitch=1.05), open=dict(decay=0.22), perc=dict(fn="tamb")),
                chords=["Grand Piano", "supersaw", "pluck"], crh="pop", lead=["pluck", "vox"], arp="pluck", bass="pluck", vox="ah", percs=["tamb", "shaker", "snap", "clave"],
                fx=["riser", "impact", "reverse", "whoosh", "downlifter", "subdrop"], mix=dict(pump=0.25)),
    "house": dict(kit=dict(kick=dict(f0=180, f1=52, ptau=0.025, decay=0.32, click=0.6, knock=0.2, drive=1.6), snare=dict(tone=200, decay=0.1, ndecay=0.14, nmix=0.6),
                           clap=dict(decay=0.22, f=1400, bursts=4, room=0.35), hat=dict(decay=0.04, pitch=1.15, bright=1.1), open=dict(decay=0.18, pitch=1.15), perc=dict(fn="conga")),
                  chords=["organ", "pad", "keys"], crh="stab", lead=["pluck", "vox"], arp="pluck", bass="pluck", vox="ah", percs=["conga", "shaker", "rim", "clave"],
                  fx=["riser", "impact", "reverse", "whoosh", "downlifter", "laser"], mix=dict(pump=0.55)),
    "techno": dict(kit=dict(kick=dict(f0=200, f1=46, ptau=0.025, decay=0.42, click=0.7, knock=0.3, drive=2.6, sub=0.4), snare=dict(tone=220, decay=0.08, ndecay=0.1, nmix=0.7, room=0.2),
                            clap=dict(decay=0.25, f=1600, room=0.4), hat=dict(decay=0.03, pitch=1.25, bright=1.2), open=dict(decay=0.14, pitch=1.25), perc=dict(fn="rim")),
                   chords=["darkpad", "square", "supersaw"], crh="techno", lead=["square", "pluck"], arp="square", bass="sub", vox="oh", percs=["rim", "clave", "shaker", "cowbell"],
                   fx=["riser", "impact", "reverse", "laser", "downlifter", "subdrop"], mix=dict(pump=0.6, drum_room=0.25)),
    "dnb": dict(kit=dict(kick=dict(f0=240, f1=55, ptau=0.02, decay=0.22, click=0.9, drive=1.6), snare=dict(tone=230, decay=0.09, ndecay=0.13, nmix=0.65, bright=1.3, snap=0.8, room=0.2),
                         clap=dict(decay=0.15, f=1700), hat=dict(decay=0.035, pitch=1.15), open=dict(decay=0.2), perc=dict(fn="shaker")),
                chords=["pad", "ep", "glass"], crh="sus", lead=["supersaw", "bell"], arp="glass", bass="reese", vox="ah", percs=["shaker", "rim", "tamb", "snap"],
                fx=["riser", "impact", "reverse", "laser", "downlifter", "subdrop"], mix=dict()),
    "reggaeton": dict(kit=dict(kick=dict(f0=200, f1=50, ptau=0.03, decay=0.35, click=0.6, drive=1.8), snare=dict(tone=260, decay=0.07, ndecay=0.1, nmix=0.55, bright=1.2, snap=0.6, room=0.15),
                               clap=dict(decay=0.14, f=1600, room=0.2), hat=dict(decay=0.035, pitch=1.1), open=dict(decay=0.2), perc=dict(fn="bongo")),
                      chords=["pluck", "guitar", "Nylon Guitar"], crh="dembow", lead=["flute", "vox"], arp="marimba", bass="808", vox="eh", percs=["bongo", "rim", "shaker", "tamb"],
                      fx=["riser", "whoosh", "reverse", "impact", "laser", "downlifter"], mix=dict()),
    "afrobeat": dict(kit=dict(kick=dict(f0=160, f1=55, ptau=0.035, decay=0.3, click=0.4, knock=0.3, drive=1.3), snare=dict(tone=280, decay=0.06, ndecay=0.09, nmix=0.45, bright=1.0, room=0.2),
                              clap=dict(decay=0.16, f=1400, bursts=3), hat=dict(decay=0.05, pitch=0.95, bright=0.9), open=dict(decay=0.25), perc=dict(fn="conga")),
                     chords=["guitar", "marimba", "ep"], crh="afro", lead=["kalimba", "flute"], arp="marimba", bass="sub", vox="eh", percs=["conga", "shaker", "cowbell", "log"],
                     fx=["whoosh", "riser", "reverse", "impact", "downlifter", "laser"], mix=dict()),
    "synthwave": dict(kit=dict(kick=dict(f0=200, f1=52, ptau=0.025, decay=0.3, click=0.8, drive=1.5), snare=dict(tone=185, decay=0.12, ndecay=0.3, nmix=0.75, bright=0.9, room=0.55),
                               clap=dict(decay=0.35, bursts=5, room=0.5), hat=dict(decay=0.05, pitch=1.0), open=dict(decay=0.3), perc=dict(fn="tamb")),
                      chords=["supersaw", "brass", "pad"], crh="drive", lead=["lead", "glass"], arp="square", bass="pluck", vox="ah", percs=["tamb", "clave", "shaker", "cowbell"],
                      fx=["riser", "impact", "reverse", "laser", "whoosh", "downlifter"], mix=dict(pump=0.3)),
    "rock": dict(kit=dict(kick=dict(f0=170, f1=58, ptau=0.025, decay=0.25, click=1.0, knock=0.5, drive=1.4), snare=dict(tone=200, decay=0.14, ndecay=0.22, nmix=0.66, bright=1.0, room=0.35),
                          clap=dict(decay=0.2), hat=dict(decay=0.07, pitch=0.9, nmix=0.5), open=dict(decay=0.35), perc=dict(fn="tamb")),
                 chords=["Overdrive Guitar", "Distortion Guitar", "Rock Organ"], crh="eighths", lead=["Overdrive Guitar", "Rock Organ"], arp="Clean Guitar", bass="pluck", vox="ah",
                 percs=["tamb", "cowbell", "shaker", "clave"], fx=["impact", "riser", "reverse", "whoosh", "downlifter", "subdrop"], mix=dict(drum_room=0.25)),
    "jazz": dict(kit=dict(kick=dict(f0=130, f1=58, ptau=0.03, decay=0.25, click=0.3, knock=0.4, drive=1.1), snare=dict(tone=210, decay=0.1, ndecay=0.15, nmix=0.45, bright=0.8, room=0.35),
                          clap=dict(decay=0.15), hat=dict(decay=0.06, pitch=0.8, nmix=0.5, bright=0.7), open=dict(decay=0.45), perc=dict(fn="shaker")),
                 chords=["Grand Piano", "Jazz Guitar", "Vibraphone"], crh="soul", lead=["Tenor Sax", "Vibraphone"], arp="Vibraphone", bass="gs:Acoustic Bass", vox="oo",
                 percs=["shaker", "rim", "triangle", "snap"], fx=["vinyl", "riser", "reverse", "whoosh", "impact", "downlifter"], mix=dict(drum_room=0.3, lofi=0.15)),
    "cinematic": dict(kit=dict(kick=dict(f0=120, f1=38, ptau=0.06, decay=0.9, click=0.5, knock=0.6, drive=2.0, sub=0.5), snare=dict(tone=170, decay=0.15, ndecay=0.3, nmix=0.75, bright=0.8, room=0.6),
                               clap=dict(decay=0.3, room=0.5), hat=dict(decay=0.06, pitch=0.9), open=dict(decay=0.5), perc=dict(fn="tom", f=90, decay=0.6)),
                      chords=["Slow Strings", "Concert Choir", "darkpad"], crh="sus", lead=["French Horns", "glass"], arp="glass", bass="sub", vox="oo", percs=["tom", "triangle", "tamb", "clave"],
                      fx=["impact", "riser", "reverse", "subdrop", "whoosh", "downlifter"], mix=dict(drum_room=0.5)),
    "amapiano": dict(kit=dict(kick=dict(f0=170, f1=50, ptau=0.03, decay=0.3, click=0.4, drive=1.4), snare=dict(tone=230, decay=0.08, ndecay=0.12, nmix=0.55, room=0.25),
                              clap=dict(decay=0.18, f=1400, room=0.3), hat=dict(decay=0.04, pitch=1.0), open=dict(decay=0.22), perc=dict(fn="shaker"),
                              shaker=dict(dur=0.1, f=7500), log=dict(f=52, decay=0.42)),
                     chords=["Grand Piano", "pad", "ep"], crh="amapiano", lead=["Grand Piano", "vox"], arp="bell", bass="log", vox="ah", percs=["shaker", "rim", "log", "conga"],
                     fx=["riser", "whoosh", "reverse", "impact", "downlifter", "laser"], mix=dict()),
    "etno": dict(kit=dict(kick=dict(f0=200, f1=52, ptau=0.03, decay=0.32, click=0.6, drive=1.6), snare=dict(tone=210, decay=0.1, ndecay=0.15, nmix=0.6, room=0.3),
                          clap=dict(decay=0.2, f=1400, room=0.35), hat=dict(decay=0.045), open=dict(decay=0.25), perc=dict(fn="tamb")),
                 chords=["Grand Piano", "Slow Strings", "bandura"], crh="pop", lead=["sopilka", "bandura"], arp="bandura", bass="sub", vox="oh", percs=["tamb", "conga", "shaker", "woodblock"],
                 fx=["riser", "impact", "reverse", "whoosh", "downlifter", "subdrop"], mix=dict()),
}
STYLE_RH = {"amapiano": "afro", "etno": "pop", "boombap": "boom", "afrobeat": "afro", "cinematic": "cine"}


def inst_cowbell(rng, m, vel, dur):
    f = S.hz(m)
    n = S.ns(min(dur, 0.6) + 0.4)
    y = (S.square(f, n) + S.square(f * 1.48, n)) * 0.5
    y = S.filt(y, "bp", f * 2.2, 1.2)
    e = 0.6 * S.env_exp(n, 0.04) + 0.4 * S.env_exp(n, 0.3)
    return S.st(S.sat(y * e * 2.4, 1.5) * vel)


S.SYNTH["cowbell"] = inst_cowbell
S.FX["cowbell"] = dict(reverb=(1.2, 0.18), sat=1.4)

FX_MAKE = {"riser": ("Райзер", lambda r, b: S.riser(r, 8 * 60 / b, "synth")), "impact": ("Імпакт", lambda r, b: S.impact(r)), "reverse": ("Реверс тарілки", lambda r, b: S.reverse_crash(r, 4 * 60 / b)),
           "subdrop": ("Саб-дроп", lambda r, b: S.st(S.subdrop(r))), "laser": ("Лазер", lambda r, b: S.laser(r)), "downlifter": ("Спуск", lambda r, b: S.downlifter(r, 4 * 60 / b)),
           "whoosh": ("Свіш", lambda r, b: S.whoosh(r)), "vinyl": ("Вініловий шум", lambda r, b: S.vinyl(r, 8 * 60 / b))}
PERC_NAME = {"rim": "Рімшот", "snap": "Клацання пальцями", "shaker": "Шейкер", "triangle": "Трикутник", "woodblock": "Вудблок", "cowbell": "Ковбел", "tamb": "Тамбурин",
             "conga": "Конга", "bongo": "Бонго", "clave": "Клава", "log": "Лог-драм", "tom": "Том"}




def _variants(rng, base, n, spread):
    out = []
    for i in range(n):
        if i == 0:
            out.append(dict(base))
            continue
        d = dict(base)
        for k, (lo, hi) in spread.items():
            if k in d or k in ("f0", "decay", "drive", "tone", "pitch"):
                v = d.get(k, {"f0": 220, "decay": 0.35, "drive": 1.5, "tone": 200, "pitch": 1.0}[k])
                d[k] = v * rng.uniform(lo, hi)
        out.append(d)
    return out


TAKES = {"kick": 3, "snare": 4, "clap": 4, "hat": 6, "open": 3}
TAKE_FN = {"kick": "kick", "snare": "snare", "clap": "clap", "hat": "hat", "open": "hat"}
TAKE_PITCH = {"f0", "f1", "tone", "pitch", "f"}
TAKE_FIXED = {"bursts", "fn"}


def _take_params(rng, base):
    d = dict(base)
    for k, v in base.items():
        if k in TAKE_FIXED or isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        d[k] = float(v) * (rng.uniform(0.985, 1.015) if k in TAKE_PITCH else rng.uniform(0.95, 1.05))
    return d


def _take_jobs(J, kit_spec, seed):
    trng = np.random.default_rng(seed)
    first = {}
    for i, j in enumerate(J):
        if j.get("kind") == "hit" and j.get("role") in TAKES and j["role"] not in first:
            first[j["role"]] = i
    out = []
    for role, n in TAKES.items():
        if role not in first:
            continue
        base = dict(kit_spec["hat"], **kit_spec["open"]) if role == "open" else kit_spec[role]
        fn = getattr(S, TAKE_FN[role])
        for t in range(1, n):
            p = _take_params(trng, base)
            out.append(dict(name=f"{J[first[role]]['name']} · дубль {t + 1}", fn=lambda r, a=p, f=fn: f(r, **a), kind="take", pad=role, role=role, of_job=first[role]))
    return out


def _roots(g, prog):
    tonic = g["key"][0]
    return [tonic + ch[0] for ch in prog]


def _chords(g, prog, center=62):
    tonic = g["key"][0]
    raw = [[48 + tonic + iv for iv in ch] for ch in prog]
    return S.voice_lead(raw, center)


def _bass_root(m):
    while m > 40:
        m -= 12
    while m < 28:
        m += 12
    return m


def _bass_notes(rng, g, st, prog, pat, bars=4):
    kind = st["bass"]
    roots = [_bass_root(r) for r in _roots(g, prog)]
    notes = []
    if kind in ("808", "sub") or kind.startswith("gs:"):
        kl = (pat.get("k") or "x.......x.......|x.......x.......").replace("|", "")
        hits = [i for i, ch in enumerate(kl[:32]) if ch in "xX"] or [0, 16]
        for bar in range(bars):
            r = roots[bar % len(roots)]
            hb = [h for h in hits if (h // 16) == (bar % 2)]
            hb = [h % 16 for h in hb] or [0]
            for j, h in enumerate(hb):
                nxt = hb[j + 1] if j + 1 < len(hb) else 16
                d = max(0.25, min(2.0, (nxt - h) / 4 - 0.02))
                m = r + (12 if (kind == "808" and d <= 0.5 and rng.random() < 0.35) else 0)
                if kind == "808" and j == len(hb) - 1 and rng.random() < 0.3:
                    m = r + rng.choice([-2, 3, 5, 7])
                notes.append((bar * 4 + h / 4, d, m, 1.0))
    elif kind == "pluck":
        for bar in range(bars):
            r = roots[bar % len(roots)] + 12
            for k in range(8):
                pos = k * 0.5
                if g["id"] in ("house", "techno") and k % 2 == 0:
                    continue
                m = r + (12 if (g["id"] == "synthwave" and k % 2 == 1) else 0)
                notes.append((bar * 4 + pos, 0.42, m, 0.9 if k % 2 else 0.8))
    elif kind == "reese":
        for bar in range(bars):
            r = roots[bar % len(roots)]
            notes += [(bar * 4, 2.4, r, 1.0), (bar * 4 + 2.5, 1.4, r + (rng.choice([0, 3, 7]) if bar % 2 else 0), 0.9)]
    elif kind == "log":
        ll = (pat.get("l") or "x.....x...x.....|......x.x...x...").replace("|", "")
        hits = [i for i, ch in enumerate(ll[:32]) if ch in "xX"]
        for bar in range(bars):
            r = roots[bar % len(roots)] + 12
            for j, h in enumerate([h % 16 for h in hits if h // 16 == bar % 2]):
                notes.append((bar * 4 + h / 4, 0.5, r + [0, 7, 12, 10, 5][j % 5], 0.95))
    return notes


def _render_bass(rng, gs, st, notes, bpm, beats):
    kind = st["bass"]
    if kind.startswith("gs:"):
        return S.render_notes(rng, notes, kind[3:], bpm, beats, gs, dict(reverb=(1.0, 0.1)))
    if kind == "log":
        beat = 60 / bpm
        n = S.ns(beats * beat)
        buf = np.zeros((2, n + S.ns(2)))
        for b, d, m, v in notes:
            S.place(buf, S.st(S.logdrum(rng, S.hz(m), 0.38)), b * beat, 0.8 * v)
        return S.wrap_tail(S.reverb(buf, 0.9, 0.12), n)
    drive = st["mix"].get("drive808", 1.8)
    return S.render_808(rng, notes, bpm, beats, kind, drive)


def _chord_notes(chords, rh):
    out = []
    for bar, ch in enumerate(chords):
        for pos, ln in rh:
            for p in ch:
                out.append((bar * 4 + pos, ln, p, 0.7))
    return out


def _arp_notes(rng, chords, rate=0.25, up=True):
    out = []
    for bar, ch in enumerate(chords):
        seq = sorted(ch) + [sorted(ch)[0] + 12]
        if not up:
            seq = seq[::-1]
        k = 0
        pos = 0.0
        while pos < 4 - 1e-6:
            out.append((bar * 4 + pos, rate * 0.9, seq[k % len(seq)] + 12, 0.8 if k % 4 == 0 else 0.62))
            k += 1
            pos += rate
    return out


def _vox_notes(rng, chords):
    out = []
    pat = [(0, 0.4), (0.75, 0.25), (1.5, 0.5), (2.5, 0.25), (3, 0.6)]
    for bar, ch in enumerate(chords):
        tones = sorted(ch)
        for i, (pos, ln) in enumerate(pat):
            if rng.random() < 0.2 and i:
                continue
            out.append((bar * 4 + pos, ln, tones[(i + bar) % len(tones)] + 12, 0.85))
    return out


def _mix_music(rng, y, st, bpm, pump=True):
    mx = st["mix"]
    if pump and mx.get("pump"):
        y = S.pump(y, bpm, mx["pump"])
    if mx.get("lofi"):
        y = S.lofi(y, rng, mx["lofi"])
    return y


def _midi(path, notes, bpm, program=0, drums=False):
    from .compose import write_midi

    beat = 60.0 / bpm
    write_midi(path, [{"notes": [(b * beat, d * beat, int(m), int(np.clip(v * 127, 1, 127))) for b, d, m, v in notes], "program": program, "drums": drums}], bpm)


DRUM_GM = {"k": 36, "s": 38, "c": 39, "h": 42, "o": 46, "p": 64, "r": 37, "t": 45, "y": 51, "x": 49, "b": 56, "l": 61, "z": 70}


def _pattern_notes(pat, bars=2):
    out = []
    for key, line in pat.items():
        steps = line.replace("|", "")
        for i, ch in enumerate(steps[:bars * 16]):
            if ch in "xX-":
                out.append((i / 4, 0.12, DRUM_GM.get(key, 38), 1.0 if ch == "X" else 0.45 if ch == "-" else 0.85))
    return out


def _fill(pat):
    p = dict(pat)
    sk = "s" if "s" in p else "c"
    line = p.get(sk, "........x.......|........x.......").replace("|", "")
    line = line[:28] + "xxxx"
    p[sk] = line[:16] + "|" + line[16:32]
    p["t"] = "................|............x.x."
    return p


def _top(pat):
    t = {k: v for k, v in pat.items() if k in ("h", "o", "z", "r")}
    return t or {"h": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}


def _perc_pat(gid):
    if gid in ("afrobeat", "amapiano", "reggaeton", "house"):
        return {"p": "x..x..x...x.x...|x..x..x...x..x..", "z": "-x-x-x-x-x-x-x-x|-x-x-x-x-x-x-x-x", "r": "...x.......x....|...x.......x..x."}
    if gid in ("trap", "drill", "phonk"):
        return {"p": "..x.....x...x...|..x.....x.x.....", "z": "x.x.x.x.x.x.x.x.|x.x.x.x.x.x.x.x."}
    return {"p": "..x...x...x...x.|..x...x...x.x.x.", "z": "-x-x-x-x-x-x-x-x|-x-x-x-x-x-x-x-x"}


def _jobs(g, st, rng, gs):
    gid, name, bpm, key = g["id"], g["name"], g["bpm"], g["key"]
    tonic, mode = key
    kname = f"{NAMES[tonic]} {'мінор' if mode == 'minor' else 'мажор'}"
    kd = {"tonic": tonic, "mode": mode}
    kit_spec = st["kit"]
    kit = S.Kit(rng, kit_spec)
    mx = st["mix"]
    J = []

    def hit(nm, fn, pad, role, root=None, tags=""):
        J.append(dict(name=f"{name} · {nm}", fn=fn, kind="note" if root is not None else "hit", pad=pad, role=role, root=root, tags=f"{name} {tags}".strip()))

    for i, p in enumerate(_variants(rng, kit_spec["kick"], 5, {"f0": (0.85, 1.2), "decay": (0.7, 1.5), "drive": (0.8, 1.5)})):
        hit(f"Бочка {i + 1}", lambda r, a=p: S.kick(r, **a), "kick", "kick", tags="ударні бочка")
    for i, p in enumerate(_variants(rng, kit_spec["snare"], 3, {"tone": (0.9, 1.2), "decay": (0.8, 1.3)})):
        hit(f"Малий {i + 1}", lambda r, a=p: S.snare(r, **a), "snare", "snare", tags="ударні малий")
    for i, p in enumerate(_variants(rng, kit_spec["clap"], 3, {"decay": (0.8, 1.5)})):
        hit(f"Клеп {i + 1}", lambda r, a=p: S.clap(r, **a), "clap", "clap", tags="ударні клеп")
    for i, p in enumerate(_variants(rng, kit_spec["hat"], 3, {"decay": (0.7, 1.6), "pitch": (0.9, 1.15)})):
        hit(f"Хет закритий {i + 1}", lambda r, a=p: S.hat(r, **a), "hat", "hat", tags="ударні хет")
    for i, p in enumerate(_variants(rng, dict(kit_spec["hat"], **kit_spec["open"]), 2, {"decay": (0.8, 1.6)})):
        hit(f"Хет відкритий {i + 1}", lambda r, a=p: S.hat(r, **a), "open", "open", tags="ударні хет відкритий")
    hit("Тарілка", lambda r: S.cymbal(r, 1.8), "crash", "crash", tags="ударні тарілка")
    if gid in ("house", "techno", "jazz", "rock", "synthwave"):
        hit("Райд", lambda r: S.cymbal(r, 1.2, 1.0, "ride"), "ride", "ride", tags="ударні райд")
    for pn in st["percs"]:
        hit(PERC_NAME.get(pn, pn), lambda r, f=pn: S.PERC[f](r), "perc", "perc", tags="перкусія")
    for f in st["fx"]:
        nm, fn = FX_MAKE[f]
        hit(nm, lambda r, ff=fn: ff(r, bpm), "fx", "fx", tags="ефект перехід")
    vr = 60 + tonic if 60 + tonic <= 66 else 48 + tonic
    for i, (lab, vw) in enumerate((("Вокал «а»", "a"), ("Вокал «о»", "o"), ("Вокал «е»", "e"))):
        hit(lab, lambda r, v=vw: S.chain(S.st(S.vox(r, vr, 0.6, v)), S.FX["vox"], bpm), "vox", "vox", root=vr, tags="вокал чоп")
    br = _bass_root(36 + tonic)
    hit("808 довгий", lambda r: S.st(S.bass808(r, br, 1.8, mx.get("drive808", 1.8))), "808", "808", root=br, tags="808 бас")
    hit("808 короткий", lambda r: S.st(S.bass808(r, br, 0.45, mx.get("drive808", 1.8) * 1.3, punch=0.9)), "808", "808", root=br, tags="808 бас")
    hit("808 з глайдом", lambda r: S.st(S.bass808(r, br, 1.6, 2.4, glide_to=br - 5, glide_at=0.45)), "808", "808", root=br, tags="808 бас")
    hit("Рісовий бас (Reese)", lambda r: S.st(S.reese(r, br, 1.6)), "808", "808", root=br, tags="бас")
    sr0 = 48 + tonic if tonic < 6 else 36 + tonic
    stab = [sr0 + 12 + iv for iv in S.chord_tones(0, mode, 0, 4)]
    ci = st["chords"][0]
    hit(f"Акорд-стаб ({LABEL.get(ci, ci)})", lambda r: S.render_notes(r, [(0, 1.0, p, 0.8) for p in stab], ci, bpm, 4, gs), "stab", "stab", root=sr0 + 12, tags="акорд мелодичний")
    hit("Плак-нота", lambda r: S.chain(S.inst_pluck(r, sr0 + 24, 0.9, 0.5), S.FX["pluck"], bpm), "stab", "stab", root=sr0 + 24, tags="мелодичний плак")
    hit("Дзвін-нота", lambda r: S.chain(S.inst_bell(r, sr0 + 24, 0.9, 0.5), S.FX["bell"], bpm), "stab", "stab", root=sr0 + 24, tags="мелодичний дзвін")

    def loop(nm, fn, role, drum=False, tags="", midi=None, bars=2):
        J.append(dict(name=f"{name} · {nm} · {bpm} BPM" if drum else f"{name} · {nm} · {kname} · {bpm} BPM", fn=fn, kind="loop", bpm=bpm, drum=drum,
                      key=None if drum else kd, role=role, tags=f"{name} {tags}".strip(), midi=midi, bars=bars))

    swing = g["swing"]
    room = mx.get("drum_room", 0.0)
    dl = mx.get("drums_lofi", 0.0)
    rolls = st.get("rolls", False)
    for i, pat in enumerate(g["pats"]):
        p2 = dict(pat)
        if rolls and "h" in p2 and i in (1, 3):
            h = p2["h"].replace("|", "")
            h = h[:14] + "r." + h[16:30] + "rr"
            p2["h"] = h[:16] + "|" + h[16:32]
        loop(f"Луп ударних {chr(65 + i)}", lambda r, a=p2: S.drum_loop(r, kit, bpm, a, 2, swing, rolls=rolls, room=room, lofi_amt=dl), "drums", True, "ударні луп",
             midi=("drums", _pattern_notes(p2)))
    loop("Луп ударних з брейком", lambda r: S.drum_loop(r, kit, bpm, _fill(g["pats"][0]), 2, swing, rolls=rolls, room=room, lofi_amt=dl), "drums", True, "ударні луп брейк",
         midi=("drums", _pattern_notes(_fill(g["pats"][0]))))
    nok = {k: v for k, v in g["pats"][0].items() if k != "k"}
    loop("Ударні без бочки", lambda r: S.drum_loop(r, kit, bpm, nok, 2, swing, rolls=rolls, room=room, lofi_amt=dl), "drums", True, "ударні луп", midi=("drums", _pattern_notes(nok)))
    tp = _top(g["pats"][1] if len(g["pats"]) > 1 else g["pats"][0])
    loop("Хети", lambda r: S.drum_loop(r, kit, bpm, tp, 2, swing, rolls=rolls, room=room, lofi_amt=dl), "top", True, "хети луп", midi=("drums", _pattern_notes(tp)))
    pp = _perc_pat(gid)
    loop("Перкусія", lambda r: S.drum_loop(r, kit, bpm, pp, 2, swing, room=room, lofi_amt=dl), "perc_loop", True, "перкусія луп", midi=("drums", _pattern_notes(pp)))
    progs = g["progs"]
    bars = 4
    beats = bars * 4
    for i in range(min(2, len(progs))):
        prog = progs[i][0]
        bn = _bass_notes(rng, g, st, prog, g["pats"][i % len(g["pats"])], bars)
        bl = "808" if st["bass"] == "808" else "Бас"
        loop(f"{bl} {chr(65 + i)}", lambda r, n=bn: _render_bass(r, gs, st, n, bpm, beats), "bass", False, "бас луп", midi=("bass", bn, 38 if st["bass"] != "808" else 38), bars=bars)
    crh = CH_RH.get(st["crh"], SUS)
    for i, inst in enumerate(st["chords"][:3]):
        prog = progs[i % len(progs)][0]
        ch = _chords(g, prog, 60 if inst not in ("pad", "darkpad") else 57)
        notes = _chord_notes(ch, crh if inst not in ("pad", "darkpad", "Slow Strings", "Concert Choir") else SUS)
        loop(f"Акорди {chr(65 + i)} ({LABEL.get(inst, inst)})", lambda r, n=notes, ii=inst: _mix_music(r, S.render_notes(r, n, ii, bpm, beats, gs), st, bpm), "chords", False, "акорди луп",
             midi=("inst", notes, PROGRAM.get(inst, 0)), bars=bars)
    rk = STYLE_RH.get(gid, gid)
    rh = RHYTHMS.get(rk, RHYTHMS["pop"])
    for i, inst in enumerate(st["lead"][:2]):
        prog = progs[i % len(progs)][0]
        ch = _chords(g, prog, 66)
        lo = 64 if inst not in ("flute", "sopilka", "Tenor Sax", "Muted Trumpet", "French Horns") else 60
        mel = S.motif(rng, 60 + tonic if tonic < 6 else 48 + tonic, mode, ch, rh, bars, lo, lo + 19)
        loop(f"Мелодія {chr(65 + i)} ({LABEL.get(inst, inst)})", lambda r, n=mel, ii=inst: _mix_music(r, S.render_notes(r, n, ii, bpm, beats, gs), st, bpm, False), "melody", False, "мелодія луп",
             midi=("inst", mel, PROGRAM.get(inst, 0)), bars=bars)
    ch0 = _chords(g, progs[0][0], 60)
    an = _arp_notes(rng, ch0, 0.25 if bpm < 150 else 0.5)
    ai = st["arp"]
    loop(f"Арпеджіо ({LABEL.get(ai, ai)})", lambda r: _mix_music(r, S.render_notes(r, an, ai, bpm, beats, gs), st, bpm), "arp", False, "арпеджіо луп", midi=("inst", an, PROGRAM.get(ai, 0)), bars=bars)
    vn = _vox_notes(rng, _chords(g, progs[min(1, len(progs) - 1)][0], 62))
    loop("Вокальні чопи", lambda r: _mix_music(r, S.render_notes(r, vn, "vox", bpm, beats, gs), st, bpm, False), "vox_loop", False, "вокал чопи луп", midi=("inst", vn, 54), bars=bars)
    pn = _chord_notes(_chords(g, progs[-1][0], 55), SUS)
    loop("Атмосфера (пад)", lambda r: _mix_music(r, S.render_notes(r, pn, "darkpad", bpm, beats, gs), st, bpm), "pad", False, "атмосфера пад луп", midi=("inst", pn, 95), bars=bars)

    def full(r):
        dr = S.drum_loop(r, kit, bpm, g["pats"][0], 2, swing, rolls=rolls, room=room, lofi_amt=dl)
        dr = np.concatenate([dr, dr], axis=1)
        bn = _bass_notes(r, g, st, progs[0][0], g["pats"][0], bars)
        bs = _render_bass(r, gs, st, bn, bpm, beats)
        chn = _chord_notes(_chords(g, progs[0][0], 60), crh)
        cs = _mix_music(r, S.render_notes(r, chn, st["chords"][0], bpm, beats, gs), st, bpm)
        ml = S.motif(r, 60 + tonic if tonic < 6 else 48 + tonic, mode, _chords(g, progs[0][0], 66), rh, bars, 64, 83)
        ms = S.render_notes(r, ml, st["lead"][0], bpm, beats, gs)
        n = dr.shape[1]
        y = S.fit(S.normalize(dr, 0.8), n) * 0.85 + S.fit(S.normalize(bs, 0.8), n) * 0.65 + S.fit(S.normalize(cs, 0.6), n) * 0.5 + S.fit(S.normalize(ms, 0.6), n) * 0.45
        return S.glue(S.normalize(y, 0.85), 0.6, 1.6, 1.0)

    loop("Готовий біт", full, "full", False, "готовий біт луп", bars=bars)
    return J + _take_jobs(J, kit_spec, sum(ord(c) for c in gid) + 4049)


def pack_id(gid: str) -> str:
    return f"genre_{gid}"


_STATE = {"building": None, "progress": 0.0, "queue": []}


def _version(gid):
    try:
        import json

        return json.loads(SB._index_path(pack_id(gid)).read_text(encoding="utf-8")).get("version")
    except Exception:
        return None


def takes(gid: str) -> dict:
    try:
        import json

        d = json.loads(SB._index_path(pack_id(gid)).read_text(encoding="utf-8"))
        return (d.get("takes") or {}) if d.get("version") == VERSION else {}
    except Exception:
        return {}


def status() -> list:
    out = []
    for g in GENRES:
        items = SB._read_index(pack_id(g["id"]))
        v = _version(g["id"])
        out.append({"id": g["id"], "name": g["name"], "bpm": g["bpm"], "key": f"{NAMES[g['key'][0]]} {'мінор' if g['key'][1] == 'minor' else 'мажор'}",
                    "built": bool(items) and v == VERSION, "old": bool(items) and v != VERSION, "count": len(items) if v == VERSION else 0,
                    "building": _STATE["building"] == g["id"], "progress": _STATE["progress"] if _STATE["building"] == g["id"] else 0, "takes": takes(g["id"])})
    return out


def _save(path, y):
    import soundfile as sf

    y = np.atleast_2d(y)
    sf.write(str(path), np.clip(y.T, -1, 1), S.SR, format="FLAC", subtype="PCM_16")


def build(gid: str, progress=None, limit=None, pause=0.0) -> list:
    import time

    g = BY_ID.get(gid)
    if not g:
        raise ValueError("Жанр не знайдено.")
    st = STYLE.get(gid) or STYLE["pop"]
    pk = pack_id(gid)
    d = SB.root() / pk
    with SB._LOCK:
        _STATE["building"], _STATE["progress"] = gid, 0.0
        try:
            tmp = SB.root() / f".{pk}.tmp"
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True, exist_ok=True)
            rng = np.random.default_rng(sum(ord(c) * (i + 1) for i, c in enumerate(gid)) + 2024)
            gs = SB._GS()
            jobs = _jobs(g, st, rng, gs)
            if limit:
                jobs = jobs[:limit]
            items = []
            takes = {}
            job_ids = {}
            for k, j in enumerate(jobs):
                try:
                    y = j["fn"](rng)
                except Exception as e:
                    print("genre", gid, j["name"], e)
                    continue
                if y is None or not np.size(y):
                    continue
                y = S.st(y)
                if j["kind"] == "take":
                    base = job_ids.get(j["of_job"])
                    if base is None:
                        continue
                    y = S.trim(S.finish(y, PAD_PEAK.get(j.get("pad") or j.get("role"), 0.89)))
                    fname = f"{k:03d}.flac"
                    _save(tmp / fname, y)
                    takes.setdefault(base, []).append(f"sb:{pk}/{fname}")
                    _STATE["progress"] = (k + 1) / len(jobs)
                    if progress:
                        progress((k + 1) / len(jobs))
                    continue
                if j["kind"] != "loop":
                    y = S.trim(S.finish(y, PAD_PEAK.get(j.get("pad") or j.get("role"), 0.89)))
                else:
                    y = S.normalize(S.softclip(S.normalize(y, 1.0), 0.99), 0.89)
                fname = f"{k:03d}.flac"
                _save(tmp / fname, y)
                rootn = j.get("root")
                it = {"id": f"sb:{pk}/{fname}", "name": j["name"], "cat": g["name"], "kind": j["kind"], "dur": round(y.shape[1] / S.SR, 3), "bpm": j.get("bpm"),
                      "key": j.get("key"), "root": rootn, "root_name": f"{NAMES[rootn % 12]}{rootn // 12 - 1}" if rootn is not None else None,
                      "tags": j.get("tags", ""), "pack": pk, "pad": j.get("pad"), "drum": bool(j.get("pad") in ("kick", "snare", "clap", "hat", "open", "perc", "crash", "ride") or j.get("drum")),
                      "genre": gid, "role": j.get("role"), "bars": j.get("bars")}
                md = j.get("midi")
                if md:
                    mname = f"{k:03d}.mid"
                    try:
                        if md[0] == "drums":
                            _midi(tmp / mname, md[1], g["bpm"], 0, True)
                        else:
                            _midi(tmp / mname, md[1], g["bpm"], md[2] if len(md) > 2 else 0)
                        it["midi"] = f"sb:{pk}/{mname}"
                        it["notes"] = [[round(b, 4), round(dd, 4), int(m), round(float(v), 3)] for b, dd, m, v in md[1]][:600]
                    except Exception as e:
                        print("midi", e)
                items.append(it)
                job_ids[k] = it["id"]
                _STATE["progress"] = (k + 1) / len(jobs)
                if progress:
                    progress((k + 1) / len(jobs))
                if pause:
                    time.sleep(pause)
            import json

            (tmp / "index.json").write_text(json.dumps({"items": [dict(x, id=x["id"]) for x in items], "takes": takes, "at": time.time(), "version": VERSION}, ensure_ascii=False), encoding="utf-8")
            shutil.rmtree(d, ignore_errors=True)
            tmp.rename(d)
            _noauto(False)
            return items
        finally:
            _STATE["building"], _STATE["progress"] = None, 0.0


def add_takes(gid: str) -> int:
    import json

    g = BY_ID.get(gid)
    if not g or _version(gid) != VERSION:
        return 0
    pk = pack_id(gid)
    d = SB.root() / pk
    ip = SB._index_path(pk)
    with SB._LOCK:
        data = json.loads(ip.read_text(encoding="utf-8"))
        if data.get("takes"):
            return 0
        st = STYLE.get(gid) or STYLE["pop"]
        rng = np.random.default_rng(sum(ord(c) * (i + 1) for i, c in enumerate(gid)) + 2024)
        jobs = _jobs(g, st, rng, SB._GS())
        have = {it["id"] for it in data.get("items") or []}
        takes = {}
        for k, j in enumerate(jobs):
            if j.get("kind") != "take":
                continue
            base = f"sb:{pk}/{j['of_job']:03d}.flac"
            if base not in have:
                continue
            try:
                y = S.trim(S.finish(S.st(j["fn"](rng)), PAD_PEAK.get(j.get("pad") or j.get("role"), 0.89)))
            except Exception as e:
                print("take", gid, j["name"], e)
                continue
            fname = f"{k:03d}.flac"
            _save(d / fname, y)
            takes.setdefault(base, []).append(f"sb:{pk}/{fname}")
        data["takes"] = takes
        tmp = ip.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ip)
        return sum(len(v) for v in takes.values())


def _flag():
    return SB.root() / ".noauto"


def _noauto(on: bool):
    try:
        if on:
            _flag().write_text("1", encoding="utf-8")
        else:
            _flag().unlink(missing_ok=True)
    except Exception:
        pass


def remove(gid: str) -> dict:
    shutil.rmtree(SB.root() / pack_id(gid), ignore_errors=True)
    _noauto(True)
    return {"ok": True}


def all_items() -> list:
    out = []
    for g in GENRES:
        if _version(g["id"]) == VERSION:
            out += [{k: v for k, v in it.items() if k != "notes"} | ({"has_notes": True} if it.get("notes") else {}) for it in SB._read_index(pack_id(g["id"]))]
    return out


def notes(spec: str) -> dict | None:
    if not spec.startswith("sb:genre_"):
        return None
    pk = spec[3:].split("/")[0]
    for it in SB._read_index(pk):
        if it.get("id") == spec or it.get("midi") == spec:
            return {"id": it["id"], "notes": it.get("notes") or [], "bpm": it.get("bpm"), "key": it.get("key"), "bars": it.get("bars"), "drum": it.get("drum"), "name": it.get("name")}
    return None


AUTO_FIRST = ["trap", "pop", "lofi", "house", "drill", "rnb", "phonk", "afrobeat", "amapiano", "etno", "reggaeton", "boombap", "dnb", "techno", "synthwave", "cinematic", "jazz", "rock"]


def autobuild(delay=25.0):
    import time

    time.sleep(delay)
    order = [x for x in AUTO_FIRST if x in BY_ID] + [g["id"] for g in GENRES if g["id"] not in AUTO_FIRST]
    for gid in order:
        if _version(gid) == VERSION:
            try:
                add_takes(gid)
            except Exception as e:
                print("takes", gid, e)
    if _flag().exists():
        return
    for gid in order:
        if _flag().exists():
            return
        if _version(gid) == VERSION:
            continue
        try:
            build(gid, pause=0.01)
        except Exception as e:
            print("autobuild", gid, e)
        time.sleep(2.0)
