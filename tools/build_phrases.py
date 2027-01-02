import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.phrases import fit, roots

TAGS = {"guitar": ("guitar", "acoustic guitar", "electric guitar", "ukulele", "banjo", "mandolin"), "keys": ("piano", "rhodes", "organ", "keys", "clavinet", "harpsichord", "wurlitzer", "keyboard"),
        "strings": ("strings", "violin", "cello", "viola", "harp", "orchestral", "orchestra"), "wind": ("flute", "sax", "saxophone", "trumpet", "brass", "horn", "clarinet", "trombone", "harmonica"),
        "voice": ("vocal", "vocals", "voice", "choir", "singing"), "bells": ("bell", "bells", "kalimba", "marimba", "vibraphone", "glockenspiel", "xylophone", "mallet"), "synth": ("synth", "synthesizer", "analog", "arp", "arpeggio", "sequence", "acid", "moog", "juno", "pad", "lead", "pluck", "modular")}
REAL = {"piano", "guitar", "rhodes", "organ", "flute", "sax", "saxophone", "trumpet", "violin", "cello", "strings", "harp", "kalimba", "marimba", "ukulele", "banjo", "mandolin", "harmonica", "accordion", "sitar", "vibraphone"}
FAMOUS = re.compile(r"\b(lil|trippie|redd|drake|travis|skrillex|deadmau5|eminem|kanye|jay-?z|2pac|tupac|biggie|nirvana|metallica|beatles|daft|prodigy|radiohead|hendrix|marley|rihanna|beyonce|kendrick|juice ?wrld|xxx|post malone|zelda|mario|star ?wars|cover|remix|type beat)\b", re.I)
STOP = {"loop", "bpm", "sound", "audio", "wav", "music", "sample", "the", "and", "of", "loops"}


def kind(r: dict, words: set) -> str | None:
    i = r["ins"]
    real = words & REAL and not words & {"bass", "bassline", "drum", "drums", "beat", "kick", "distant"} and not i.get("percussion") and not i.get("bass")
    if real and r["perc"] < 0.6 and r["conf"] > 0.42 and r["low"] < 0.8:
        return "melody"
    tonal = i.get("melody") or i.get("chords")
    if i:
        if i.get("percussion") and not tonal and not i.get("bass"):
            return "drums" if r["perc"] > 0.3 else None
        if tonal and not i.get("percussion"):
            return "melody" if r["conf"] > 0.55 and r["low"] < 0.6 else None
        return None
    if r["perc"] > 0.5 and words & {"drum", "drums", "percussion", "break", "breakbeat", "beat", "hat", "kick", "snare", "shaker", "groove"} and not words & {"bass", "synth", "melody", "guitar", "piano"}:
        return "drums"
    if r["perc"] < 0.35 and r["conf"] > 0.65 and r["low"] < 0.5 and not words & {"drum", "drums", "beat", "percussion", "kick", "fx", "noise"}:
        return "melody"
    return None


def main(src: Path, out: Path, url: str, judge=None) -> None:
    rows = []
    for f in sorted(src.glob("*.json")):
        r = json.loads(f.read_text())
        if FAMOUS.search(" ".join([r["name"], *r["tags"]])):
            continue
        words = {w for t in r["tags"] + [r["name"]] for w in re.findall(r"[a-zа-яіїє0-9&-]{2,}", t.lower())} - STOP
        k = kind(r, words)
        if k:
            rows.append((r, words, k, src / f"{f.stem}.ogg"))
    print("відібрано", len(rows), Counter(x[2] for x in rows), flush=True)
    scores = judge([x[3] for x in rows])
    data, at, got = open(out / "phrases.bin", "wb"), 0, []
    for (r, words, k, f), j in zip(rows, scores):
        floor = (5.9, 6.5) if k == "melody" else (6.0, 6.6)
        if j["joy"] < floor[0] or j["clean"] < floor[1]:
            continue
        inst = "drums" if k == "drums" else next((n for n, ts in TAGS.items() if words & set(" ".join(ts).split())), "other")
        b = f.read_bytes()
        data.write(b)
        known = sorted(w for w in words if len(w) < 16 and not w.isdigit() and not re.fullmatch(r"\d+-?bpm|\d.*", w))[:14]
        line = roots(np.array(r["chroma"]), r["key"], r["mode"]) if k == "melody" else [[0, 3]]
        got.append({"id": r["k"], "name": re.sub(r"\.(wav|aiff?|flac|mp3|ogg)$", "", r["name"], flags=re.I)[:70], "user": r["user"], "lic": r["license"], "kind": k, "inst": inst, "bpm": r["bpm"], "beats": r["beats"], "key": int(r["key"]), "mode": r["mode"],
                    "roots": line, "fit": fit(np.array(r["chroma"]), line) if k == "melody" else 1, "tags": known, "joy": round(j["joy"], 2), "clean": round(j["clean"], 2), "at": at, "len": len(b)})
        at += len(b)
    data.close()
    body = json.dumps({"url": url, "size": at, "rows": got}, ensure_ascii=False, separators=(",", ":")).encode()
    (out / "phrases.json.gz").write_bytes(gzip.compress(body, 9, mtime=0))
    print("у бібліотеці", len(got), Counter((x["kind"], x["lic"]) for x in got), Counter(x["inst"] for x in got), at >> 20, "МБ, перелік", (out / "phrases.json.gz").stat().st_size >> 10, "КБ")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.engine import ear as E

    def judge(files):
        res = []
        for i in range(0, len(files), 60):
            res += E.judge(files[i:i + 60])
            print(i, flush=True)
        return res

    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], judge)
