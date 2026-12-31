from __future__ import annotations

import random

LEVEL = {"X": 1.0, "x": 0.84, "o": 0.6, "-": 0.34}
BASE = {"k": 114, "s": 112, "c": 100, "h": 88, "o": 80, "r": 92, "y": 80, "p": 80, "g": 100, "t1": 100, "t2": 100, "t3": 104, "t4": 108}
BACK = "....X.......X..."
HALF = "........X......."
EIGHT = "x.o.x.o.x.o.x.o."
SIXT = "x-o-x-o-x-o-x-o-"
OFF = "..x...x...x...x."
FLOOR = "X...X...X...X..."

BOOK = {
    "pop": {"k": ["X.....x.X.......|X.....x.X...x...", "X.......X.x.....|X.......X.x...x.", "X..x..x.X.......|X..x..x.X...x...", "X.......X..x....|X.....x.X.......", "X......xX.......|X......xX.x....."],
            "K": [FLOOR, "X.....x.X.x.....|X.....x.X.x.x...", "X..x..x.X.x.....|X..x..x.X...x.x.", "X.......X.x...x.|X.....x.X.x....."],
            "s": [BACK], "h": [EIGHT, "x.o.x.o.x.o.x.oo|x.o.x.o.x.oox.o.", SIXT, "..o...o...o...o."], "H": [SIXT, EIGHT, "x.oox.oox.oox.oo"], "O": ["", "..............x.", OFF], "g": ["", "", ".......-........|..............-."], "c": 0.8},
    "ballad": {"k": ["X.........x.....|X.......x.......", "X.......x.......|X......xx.......", "X.........x.....|X.....x...x....."],
               "K": ["X.......x.x.....|X.....x.x.......", "X......xx.......|X......xx.x.....", "X.......X.x.....|X.x.....X.x....."],
               "s": [BACK], "v": "r", "h": [EIGHT, "x...o...x...o...", "o.-.o.-.o.-.o.-."], "H": [EIGHT, "x.o.x.o.x.o.x.oo"], "Y": 0.5, "O": ["", "..............x."], "g": ["", ".........-......|.......-........"], "c": 0.0},
    "folk": {"k": ["X.......x.......", "X.......x.x.....|X.......x.......", "X.....x.x.......|X.......x......."], "K": ["X...o...X...o...", "X.......X.x.....|X.x.....X.x....."],
             "s": [BACK, "....x.......X..."], "v": "r", "h": [EIGHT, "x.oox.oox.oox.oo"], "H": [EIGHT, "x-o-x-o-x-o-x-o-"], "p": ["....x.......x...", ""], "O": [""], "g": ["", ".......-........|..........-....."], "c": 0.0},
    "rock": {"k": ["X.......X.x.....|X.......X.x...x.", "X.x.....X.......|X.x.....x.x.....", "X......xX.......|X......xX.x.....", "X.....x.X.......|X.....x.X.x....."],
             "K": ["X.x.....X.x.....|X.x...x.X.x.....", "X.....x.X.x.....|X.....x.X.x...x.", "X.......X.x.....|X.x.....X.x...x."], "s": [BACK], "h": ["X.o.X.o.X.o.X.o.", "X.x.X.x.X.x.X.x."], "H": ["X.o.X.o.X.o.X.o."], "Y": 0.6, "O": ["", "..............x."], "g": ["", ".......-.-......|.......-......--"], "c": 0.0},
    "hardrock": {"k": ["X.......X.x.....|X.......X.x.....", "X.x.....X.x.....|X.x.....x...x.x."], "K": ["X.x...x.X.x.....|X.x...x.X.x...x.", "X.x.....X.x.....|X.x...x.X.x....."], "s": [BACK], "h": ["X.x.X.x.X.x.X.x.", "X.o.X.o.X.o.X.o."], "H": ["X.x.X.x.X.x.X.x."], "Y": 0.5, "OO": True, "O": [""], "g": ["", "..............--"], "c": 0.0},
    "indierock": {"k": [FLOOR, "X.....x.x.......|X.....x.x...x...", "X.......X.x.....|X..x....X.x....."], "K": [FLOOR, "X.....x.X.x.....|X.....x.X.x...x."], "s": [BACK], "h": [EIGHT, OFF, "x.oox.oox.oox.oo"], "H": ["X.o.X.o.X.o.X.o.", "x.oox.oox.oox.oo"], "Y": 0.4, "O": ["", OFF], "g": ["", ".......-........|.............-.."], "c": 0.0, "p": ["", "....x.......x..."]},
    "punk": {"k": ["X.......X.x.....|X.......X.x.....", "X.x.....X.x.....|X.x...x.X.x....."], "K": ["X.....x.X.....x.|X.....x.X.x...x.", "X.x...x.X.x...x."], "s": [BACK, "..X...X...X...X."], "h": ["X.x.X.x.X.x.X.x."], "H": ["X.x.X.x.X.x.X.x."], "Y": 0.5, "OO": True, "O": [""], "g": [""], "c": 0.0},
    "metal": {"k": ["X.x.X.x.X.x.X.x.", "X.xxX.xxX.xxX.xx", "X..xX..xX..xX..x|X..xX..xX.xxX.xx"], "K": ["XxxxXxxxXxxxXxxx", "X.xxX.xxX.xxX.xx|XxxxXxxxX.xxX.xx"], "s": [BACK, HALF], "h": ["X...X...X...X..."], "H": ["X...X...X...X..."], "Y": 0.7, "OO": True, "O": [""], "g": [""], "c": 0.0},
    "trap": {"k": ["X.........x.....|X.....x.....x...", "X......x..x.....|X..x......x.....", "X..x......x.....|X..x..x...x.....", "X.............x.|X.....x...x.....", "X.....x.........|X..x......x..x.."],
             "K": ["X..x..x...x.....|X.....x...x..x..", "X......x..x...x.|X..x...x..x.....", "X.....x...x..x..|X..x..x...x....."], "s": [HALF], "h": [EIGHT, "x.oox.o.x.oox.o.", "x.o.x.oox.o.x.oo", "x..ox..ox..ox.o."], "H": ["x.oox.oox.oox.o.", "xoo.xoo.xoo.xoo.", EIGHT], "O": ["", "..............x.", "......x........."], "g": [""], "c": 0.85, "p": ["", "..........x.....|................", "...x............|.............x.."]},
    "trap_slow": {"k": ["X......x..x.....|X..x...x..x.....", "X.........x.....|X.x.......x..x..", "X.....x...x.....|X.....x..x......"], "K": ["X..x...x..x.....|X..x...x..x..x..", "X.....x...x..x..|X.x...x...x....."], "s": [BACK], "h": ["xoxoxoxoxoxoxoxo", "x-o-x-o-x-o-x-o-", "x.oox.oox.oox.oo"], "H": ["xoxoxoxoxoxoxoxo", "xooxxooxxooxxoxo"], "O": ["", "..............x."], "g": [""], "c": 0.85, "p": ["", ".......x........|................"]},
    "drill": {"k": ["X.....x.........|X..x......x.....", "X..x............|X.....x.........", "X.........x.....|..x...x........."], "K": ["X.....x...x.....|X..x..x.........", "X..x......x.....|X.....x...x....."], "s": ["........X.......|............X..."], "h": ["x..o..x.x..o..x.", "x..x..o.x..x..o.", "x..o..xox..o..x."], "H": ["x..o..x.x..o..xo", "x..x..xox..x..xo"], "O": ["", "......x........."], "g": ["", "................|......-........."], "c": 0.6, "p": ["", "...x.......x....|...x............"]},
    "phonk": {"k": ["X.....x...x.....|X..x..x...x.....", "X..x......x.....|X..x..x...x..x..", "X.......x.x.....|X.....x...x....."], "K": ["X..x..x...x..x..|X..x..x...x..x..", "X...X...X...X...|X...X...X..xX..."], "s": [BACK], "h": [EIGHT, "x-o-x-o-x-o-x-o-"], "H": ["xoxoxoxoxoxoxoxo", EIGHT], "O": ["", OFF], "g": [""], "c": 0.9},
    "boombap": {"k": ["X.....x.x.......|X.x.....x.x.....", "X......xx.......|X..x...x..x.....", "X.x.......x.....|X.x....x..x.....", "X.........x.....|X..x......xx...."], "K": ["X.x...x.x.......|X.x....x..x.....", "X......xx.x.....|X..x...xx.x....."], "s": [BACK], "h": [EIGHT, "x.o.x.oox.o.x.o."], "H": [EIGHT, "x.oox.o.x.oox.o."], "O": ["", "..............x."], "g": [".......-.-......|...............-", ".......-........|.........-......", ""], "c": 0.25},
    "hiphop": {"k": ["X..x......x.....|X..x..x...x.....", "X.......x.x.....|X......xx.......", "X.x...x...x.....|X.x.......x..x..", "X......x..x.....|X..x......xx....", "X.........xx....|X..x......x.....", "X.....xx..x.....|X.....x...x....."],
               "K": ["X..x..x...x.....|X..x..x...x..x..", "X.x....x..x.....|X.x....xx.x.....", "X......xx.x.....|X..x...xx..x...."], "s": [BACK], "h": [EIGHT, "x.o.x.oox.o.x.o.", "x-o.x-o.x-o.x-o.", "x.oox.o.x.oox.o."], "H": [EIGHT, "x.oox.oox.oox.oo", "x-o-x-o-x-o-x-o-"],
               "O": ["", "..............x.", "......x........."], "g": [".......-........|.........-......", "", ".........-.....-|.......-........"], "c": 0.45, "p": ["", "..........x.....|...x............", "..x...x...x...x."]},
    "oldschool": {"k": ["X.X.......xx....|X.x.......x.....", "X..x...x..x.....|X.X....x.xx.....", "X.x...x.X.......|X.x...x.xx......", "X......xx.x.....|X.x....x..x....."],
                  "K": ["X.X.......xx....|X.X....x..x..x..", "X.x..x..x.x.....|X.x..x.xx.x.....", "X..x..x.X.x.....|X..x..xx..x..x.."], "s": [BACK, "....X.......X...|....X..x....X..."], "h": ["X.o.X.o.X.o.X.o.", "x-o.x-o.x-o.x-o.", EIGHT], "H": ["X.x.X.x.X.x.X.x.", "x-o-x-o-x-o-x-o-"], "O": ["..............x.", "......x........."],
                  "g": [".......-.-......|.......-.-.....-", ".........-......|.......-.......-"], "c": 0.15, "p": ["", "x.x.x.x.x.x.x.x.", "....x.......x..."]},
    "newschool": {"k": ["X.....x...x.....|X..x..x......x..", "X..x....x.x.....|X..x..x...x..x..", "X......x..x..x..|X..x......xx....", "X.....x.....x...|X..x..x..x......"], "K": ["X..x..x...x..x..|X..x..x..xx..x..", "X.x...x..xx.....|X..x..x...x.x.x.", "X.....x..x..x...|X..x..x.x..x..x."],
                  "s": [HALF], "h": ["xoxoxoxoxoxoxoxo", "xooxooxoxooxooxo", "x.oxx.oox.oxx.oo"], "H": ["xoxoxoxoxoxoxoxo", "xooxooxooxooxoxo", "xoxxxoxoxoxxxoxo"], "O": ["......x.........", "..............x.", "..x.......x....."], "g": ["", "..............-.|......-........."], "c": 1.0, "p": ["", "...x......x.....|......x......x..", "..........x....."]},
    "rave": {"k": ["X.X.......X.....|X.X.......X..x..", "X.X.......XX....|X.X....x..X.....", "X.........X.....|X.X......xX....."], "K": ["X.X.......X.....|X.X...x...X..x..", "X.X....x..XX....|X.X.......X..X..", "X.X.......X.x...|X.X.x.....XX...."], "s": [BACK, "....X.......X...|....X.......X..x"], "h": ["X-x-X-x-X-x-X-x-"], "H": ["XxxxXxxxXxxxXxxx", "X-x-X-x-X-x-X-x-"], "O": ["..x...x...x...x.", "..............x."],
             "Y": 0.6, "g": [".......-.-.....-|.......-.-....-.", ".......-.-......|..-....-.-....-."], "c": 0.5, "p": ["x.x.x.x.x.x.x.x.", "..x...x...x...x."]},
    "trapdnb": {"k": ["X......x..x.....|X..x......x..x..", "X.....x...x.....|X..x..x.....x..."], "K": ["X.X.......X.....|X.X.......X..x..", "X.X.......XX....|X.X...x...X....."], "s": [HALF], "S": [BACK], "h": ["x.oxx.oox.oxx.oo", "xoxoxoxoxoxoxoxo", "xooxooxooxooxoxo"], "H": ["XxxxXxxxXxxxXxxx", "X-x-X-x-X-x-X-x-"], "O": ["..............x.", "......x........."], "g": [".......-.-......|.......-.-.....-", ""], "c": 1.0, "p": ["", "..........x....."]},
    "drumstep": {"k": ["X..x......x.....|X.....x...x.....", "X.........X..x..|X..x......X....."], "K": ["X.x...x...X.....|X..x..x...X..x..", "X..x..X...x.x...|X.x...X...x..X.."], "s": [HALF], "h": ["X-x-X-x-X-x-X-x-", "x-o-x-o-x-o-x-o-"], "H": ["XxxxXxxxXxxxXxxx", "XxxoXxxoXxxoXxxo"], "O": ["..............x.", "......x.......x."], "g": ["..............-.|............-.-.", ""], "c": 1.0, "p": ["", "....x.......x..."]},
    "lofi": {"k": ["X......x..x.....|X.........x.....", "X.....x...x.....|X.x.......x.....", "X.........x.....|X......x..x....."], "K": ["X......x..x.....|X.x....x..x.....", "X.....x...x.....|X..x..x...x....."], "s": [BACK], "v": "r", "h": [EIGHT, "x.o.x.oox.o.x.o."], "H": [EIGHT, "x-o.x-o.x-o.x-o."], "O": ["", "..............o."], "g": ["", ".........-......|.......-........"], "c": 0.0, "soft": 0.86},
    "rnb": {"k": ["X......x..x.....|X..x...x..x.....", "X.........x.....|X......x..x..x..", "X..x......x.....|X..x...x..x....."], "K": ["X..x...x..x.....|X..x...x..x..x..", "X......x..x..x..|X.x....x..x....."], "s": [BACK], "h": ["x-o-x-o-x-o-x-o-", "xo.oxo.oxo.oxo.o", EIGHT], "H": ["xooxxoxoxooxxoxo", "x-o-x-oox-o-x-oo"], "O": ["", "..............x."], "g": ["", ".......-........|.............-.."], "c": 0.8, "p": ["", "...x............|..........x....."]},
    "chill": {"k": ["X.......x.x.....|X.....x.x.......", "X.........x.....|X......x..x....."], "K": ["X.....x.x.......|X.....x.x.x.....", FLOOR], "s": [BACK], "v": "r", "h": [EIGHT, OFF, "x-o-x-o-x-o-x-o-"], "H": [EIGHT, "x-o-x-o-x-o-x-o-"], "O": ["", OFF], "g": [""], "c": 0.2, "p": ["", "o-x-o-x-o-x-o-x-"], "soft": 0.9},
    "house": {"k": [FLOOR, "X...X...X...X...|X...X...X...X.x."], "K": [FLOOR, "X...X...X...X...|X...X...X..xX..."], "s": [""], "claps": BACK, "h": ["..o...o...o...o.", "-.x--.x--.x--.x-", "x-o-x-o-x-o-x-o-"], "H": ["-ox--ox--ox--ox-", "x-o-x-o-x-o-x-o-"], "O": [OFF], "Y": 0.3, "g": [""], "c": 1.0, "p": ["", "...x..x....x..x.", "x-o-x-o-x-o-x-o-"]},
    "techhouse": {"k": [FLOOR, "X...X...X...X...|X...X...X..xX..."], "K": [FLOOR], "s": [""], "claps": BACK, "h": ["-.x--.x--.x--.x-", "..x...x...x..xx."], "H": ["-ox--ox--ox--ox-", "xox-xox-xox-xox-"], "O": [OFF, "..x.......x....."], "g": [""], "c": 1.0, "p": ["...x..x....x..x.|.x....x..x....x.", "..x..x....x..x..", "......x..x......|......x.....x..."]},
    "afrohouse": {"k": [FLOOR, "X...X...X...X...|X...X..xX...X..."], "K": [FLOOR], "s": [""], "claps": "............x...|....x.......x...", "h": ["..x...x...x...x.", "-.x--.x--.x--.x-"], "H": ["-ox--ox--ox--ox-"], "O": ["", OFF], "g": [""], "c": 0.7, "p": ["x..x..x...x.x...|x..x..x.x...x...", "x..o.x..x..o.x..|x..o.x..x.x..x.."]},
    "techno": {"k": [FLOOR], "K": [FLOOR, "X...X...X...X..o|X...X...X.o.X..."], "s": [""], "claps": "............x...|................", "h": ["-.o--.o--.o--.o-", "x-o-x-o-x-o-x-o-", "................"], "H": ["xoxoxoxoxoxoxoxo", "-ox--ox--ox--ox-"], "O": [OFF], "Y": 0.45, "g": [""], "c": 0.8, "p": ["", "......x..x......", "...x......x....."]},
    "synthwave": {"k": [FLOOR, "X.......X.......|X.......X.x.....", "X.....x.X.......|X.....x.X......."], "K": [FLOOR], "s": [BACK], "h": [EIGHT, SIXT, OFF], "H": ["xoxoxoxoxoxoxoxo", SIXT], "O": ["", OFF], "g": [""], "c": 0.6, "p": ["", "....x.......x..."]},
    "dnb": {"k": ["X.........x.....|X.........x.....", "X.x.......x.....|X.........x..x..", "X.........x.....|..x.......x....."], "K": ["X.x.......x.....|X.x.......x..x..", "X.........xx....|X.x.......x....."], "s": [BACK], "h": [EIGHT, "x-o-x-o-x-o-x-o-"], "H": ["xoxoxoxoxoxoxoxo", EIGHT], "Y": 0.5, "O": ["", "..............x."], "g": [".......-.-......|.......-........", ".......-.-.....-", ""], "c": 0.2},
    "halftime": {"k": ["X.........x.....|X..x............", "X..x............|X.........x.....", "X.....x.........|X.........x..x.."], "K": ["X..x......x.....|X.....x...x.....", "X.........x..x..|X..x......x....."], "s": [HALF], "h": [EIGHT, "x...o...x...o..."], "H": ["x-o-x-o-x-o-x-o-", EIGHT], "O": ["", "..............x."], "g": [""], "c": 0.8},
    "breaks": {"k": ["X.x.......xx....|X.x.......x.....", "X.........x.....|..x...x...x.....", "X.x.......x.....|..x.......xx...."], "K": ["X.x.......xx....|X.x...x...x.....", "X.........xx....|X.x.......xx...."], "s": ["....X.......X...|....X..x....X...", BACK, "....X.......X...|....X.......X..x"], "h": ["X.x.X.x.X.x.X.x.", EIGHT], "H": ["x-o-x-o-x-o-x-o-", EIGHT], "O": ["", "..............x."], "Y": 0.3, "g": [".......-.-......|.........-......", ".......-.-.....-|.......-.-......"], "c": 0.1},
    "garage": {"k": ["X.........x.....|X......x..x.....", "X.........x..x..|X.........x.....", "X......x..x.....|X..x......x....."], "K": ["X......x..x.....|X......x..x..x..", "X.........x..x..|X..x......x....."], "s": [BACK], "h": ["..x..ox...x..ox.", "..x...x...x...x.|..x..xx...x..ox."], "H": ["-.x-.ox--.x-.ox-", "..x.-ox...x.-ox."], "O": ["", "......x.......x."], "g": ["", ".......-........|.........-......"], "c": 0.7, "p": ["o-x-o-x-o-x-o-x-", "...x..x....x...."]},
    "dembow": {"k": [FLOOR, "X...X...X...X...|X...X...X...X.x."], "K": [FLOOR], "s": ["...x..X....x..X.", "...x..X....x..X.|...x..X....x..Xx"], "h": [EIGHT, "x-o-x-o-x-o-x-o-", OFF], "H": ["x-o-x-o-x-o-x-o-", EIGHT], "O": ["", "..............x."], "g": [""], "c": 0.35, "p": ["", "..x...x...x...x."]},
    "afro": {"k": ["X.....x...x.....|X.....x...x.....", "X..x......x.....|X..x..x...x.....", "X.......x.x.....|X..x....x......."], "K": ["X..x..x...x.....|X..x..x...x...x.", "X.....x.x.x.....|X..x..x...x....."], "s": ["...x..x.....x...|...x..x.....x...", "......X.....x...|...x..X.....x..."], "v": "r", "h": ["x-ox-ox-x-ox-ox-", EIGHT], "H": ["xoxoxoxoxoxoxoxo", "x-ox-ox-x-ox-ox-"], "O": ["", "..........x....."], "g": [""], "c": 0.4, "p": ["x..x..x...x.x...", "x-o-x-o-x-o-x-o-"]},
    "cine": {"k": ["X...............|X.......x.......", "X.......x.......|X.....x.x......."], "K": ["X.......X...x...|X.....x.X...x.x.", "X..x..x.X..x..x.|X..x..x.X.x.x.x."], "s": ["", HALF], "h": ["................"], "H": ["o.-.o.-.o.-.o.-."], "O": [""], "g": [""], "c": 0.0, "t": ["....o...x...o.o.|....o.o.x..oo.o.", "x..o..x.x..o..x."]},
}
LANDS = ("k", "s", "c", "h", "o", "r", "y", "p", "g", "t4")


def _two(s: str) -> list[str]:
    a = s.split("|") if s else ["." * 16]
    a = a * 2 if len(a) == 1 else a
    return [x.ljust(16, ".")[:16] for x in a[:2]]


def _drop(bars: list, hits: list) -> list:
    return ["".join("." if h[i] != "." else c for i, c in enumerate(b)) for b, h in zip(bars, hits)]


def _pack(lanes: dict, rng: random.Random, soft: float, loose: float) -> dict:
    out: dict = {}
    vel, off = {}, {}
    for ln, bars in lanes.items():
        if not any(c != "." for b in bars for c in b):
            continue
        out[ln] = ["".join("." if c == "." else "x" for c in b) for b in bars]
        vel[ln] = [[0 if c == "." else max(12, min(127, int(BASE[ln] * LEVEL[c] * soft + rng.uniform(-3, 3)))) for c in b] for b in bars]
        push = {"h": 0.0, "s": 0.02, "c": 0.02, "g": 0.03}.get(ln, 0.0)
        off[ln] = [[0.0 if c == "." else round(push + rng.uniform(-loose, loose), 3) for c in b] for b in bars]
    out["_vel"], out["_off"] = vel, off
    return out


def _touch(k: list, back: list, rng: random.Random, four: bool) -> list:
    if four:
        return list(k)
    b = list(k[1])
    free = [i for i in (3, 6, 7, 10, 11, 13, 14) if b[i] == "." and back[1][i] == "." and b[i - 1] == "." and (i == 14 or b[i + 1] == ".")]
    busy = [i for i, c in enumerate(b) if c not in ".X" and i]
    if free and (rng.random() < 0.6 or not busy):
        b[rng.choice(free)] = "x"
    elif busy:
        b[rng.choice(busy)] = "."
    return [k[0], "".join(b)]


def pats(style: str, seed: int) -> list | None:
    b = BOOK.get(style)
    if not b:
        return None
    rng = random.Random(f"{seed}:{style}:beatbook")
    pick = lambda key: rng.choice(b.get(key) or [""])
    soft = b.get("soft", 1.0)
    loose = 0.0 if style in ("house", "techhouse", "techno", "trap", "drill", "phonk", "trap_slow", "newschool", "trapdnb", "drumstep", "rave") else 0.05
    back = _two(pick("s"))
    claps = _two(b["claps"]) if b.get("claps") else back
    k1, k2 = _two(pick("k")), _two(pick("K"))
    if rng.random() < 0.35 and style not in ("metal", "cine"):
        k2 = _touch(k1, back, rng, k1[0] == FLOOR)
    h1, h2 = _two(pick("h")), _two(pick("H"))
    o1, g, p, t = _two(pick("O")), _two(pick("g")), _two(pick("p")), _two(pick("t"))
    ride = rng.random() < b.get("Y", 0.0)
    clap = rng.random() < b.get("c", 0.0)
    calm = b.get("v") == "r" and rng.random() < 0.6
    out = []
    for big in (False, True):
        k, h = (k2, h2) if big else (k1, h1)
        for turn in (False, True):
            kk = _touch(k, back, rng, k[0] == FLOOR and style != "house") if turn else k
            lanes = {"k": kk}
            if calm and not big:
                lanes["r"] = back
            else:
                lanes["s"] = back if not big or not b.get("S") else _two(b["S"][0])
            if clap and (big or b.get("claps") or style in ("trap", "trap_slow", "drill", "phonk", "halftime", "newschool", "trapdnb", "drumstep")):
                lanes["c"] = lanes.get("s", claps) if b.get("S") else claps
            lanes["g"] = _drop(_drop(g, back), kk) if not (calm and not big) else _two("")
            op = o1 if big or b.get("claps") else ["." * 16, o1[1]] if o1[1].count("x") + o1[1].count("o") <= 1 else _two("")
            if big and b.get("OO") and not ride:
                lanes["o"] = h
            else:
                lanes["o"] = op
                top = _drop(h, op)
                if big and ride:
                    lanes["y"] = h if style not in ("house", "techno") else _two("..o...o...o...o.")
                    lanes["h"] = top if style in ("house", "techno", "dnb") else _two("....o.......o...")
                else:
                    lanes["h"] = top
            if turn and rng.random() < 0.5 and lanes["o"][1][14] == "." and style not in ("metal", "cine", "techno"):
                lanes["o"] = [lanes["o"][0], lanes["o"][1][:14] + "x."]
                if "h" in lanes:
                    lanes["h"] = [lanes["h"][0], lanes["h"][1][:14] + ".."]
            if big or style in ("techhouse", "afrohouse", "afro", "garage", "folk"):
                lanes["p"] = p
            lanes["t4"] = t if style == "cine" else _two("")
            out.append(_pack(lanes, rng, soft, loose))
    return out


ROLLS = ("trap", "trap_slow", "drill")


def roll(style: str, rng: random.Random, s16: int, steps: int) -> list:
    kind = rng.choice(("fast", "fast", "trip", "burst") if style != "drill" else ("trip", "burst", "fast"))
    at = rng.choice((12, 14, 6, 10)) if kind != "trip" else rng.choice((12, 4, 8))
    at = min(at, steps - 4)
    span, n = {"fast": (2, 4), "trip": (4, 6), "burst": (2, 6)}[kind]
    up = rng.random() < 0.65
    gap = span * s16 / n
    return [(int(round(at * s16 + i * gap)), int(gap), int(44 + 34 * ((i + 1) / n if up else 1 - i / n))) for i in range(n)]


LIVE = ("rock", "hardrock", "indierock", "punk", "metal", "ballad", "folk", "breaks")


def fill(style: str, rng: random.Random, big: bool) -> tuple[int, list]:
    if style in LIVE:
        opts = [
            (12, [(12, 38, 84), (13, 38, 70), (14, 47, 96), (15, 43, 104)]),
            (8, [(8, 38, 92), (10, 38, 74), (11, 38, 84), (12, 50, 96), (13, 47, 92), (14, 45, 100), (15, 43, 106)]),
            (12, [(12, 38, 92), (14, 38, 98), (15, 38, 106)]),
            (8, [(8, 38, 90), (9, 38, 62), (10, 50, 94), (11, 50, 78), (12, 47, 96), (13, 47, 80), (14, 43, 104), (15, 36, 104)]),
            (10, [(10, 38, 86), (11, 38, 66), (12, 38, 94), (14, 45, 98), (15, 43, 104)]),
        ]
        if style == "ballad":
            opts = [opts[0], opts[2], (12, [(12, 38, 74), (14, 47, 84), (15, 45, 92)])]
        return rng.choice(opts)
    if style in ("house", "techhouse", "techno", "afrohouse", "synthwave"):
        return rng.choice([(12, []), (12, [(12, 39, 84), (14, 39, 94), (15, 39, 102)]), (14, [(14, 38, 88), (15, 38, 100)]), (8, [(12, 38, 74), (13, 38, 82), (14, 38, 92), (15, 38, 102)])])
    opts = [
        (12, []),
        (14, []),
        (14, [(14, 38, 84), (15, 38, 98)]),
        (12, [(12, 38, 92), (14, 38, 80), (15, 38, 96)]),
        (12, [(13, 36, 100), (14, 38, 96), (15, 36, 92)]),
        (10, [(10, 38, 84), (13, 38, 90), (15, 38, 100)]),
    ]
    if big:
        opts.append((8, [(8, 38, 70), (10, 38, 78), (12, 38, 88), (13, 38, 78), (14, 38, 96), (15, 38, 104)]))
    return rng.choice(opts)
