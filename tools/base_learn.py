import argparse
import ast
import io
import json
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FULL = "https://os.unil.cloud.switch.ch/fma/fma_full.zip"
LIST = ROOT / "tools" / "base_songs.json"
WANT = {"boombap": ["Hip-Hop Beats"], "ua_rap": ["Rap", "Hip-Hop"], "house": ["House"], "techno": ["Techno"], "dubstep": ["Dubstep"], "dnb": ["Drum & Bass"], "rnb": ["Soul-RnB"], "ua_pop": ["Pop"], "synthwave": ["Synth Pop"], "rock": ["Rock"], "indierock": ["Indie-Rock"],
        "poppunk": ["Punk", "Power-Pop"], "metal": ["Metal"], "lofi": ["Trip-Hop"], "chillout": ["Downtempo", "Chill-out"], "indie_folk": ["Folk", "Singer-Songwriter"], "cinematic": ["Soundtrack"]}


class Remote(io.RawIOBase):
    def __init__(self, url):
        self.url, self.at = url, 0
        self.size = int(urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60).headers["Content-Length"])

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, off, whence=0):
        self.at = {0: off, 1: self.at + off, 2: self.size + off}[whence]
        return self.at

    def readinto(self, b):
        if self.at >= self.size or not len(b):
            return 0
        end = min(self.size, self.at + len(b)) - 1
        for turn in range(5):
            try:
                d = urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={self.at}-{end}"}), timeout=120).read()
                break
            except OSError:
                if turn == 4:
                    raise
                time.sleep(4 * (turn + 1))
        b[:len(d)] = d
        self.at += len(d)
        return len(d)


def free(x) -> bool:
    x = str(x).lower()
    return not any(k in x for k in ("noncommercial", "non-commercial", "no deriv", "noderiv", "-nc", "-nd", "all rights")) and any(k in x for k in ("attribution", "public domain", "zero", "cc0"))


def select(meta: Path, per: int):
    import pandas as pd

    t = pd.read_csv(meta / "tracks.csv", index_col=0, header=[0, 1], low_memory=False)
    names = pd.read_csv(meta / "genres.csv", index_col=0)["title"]
    t = t[[free(x) for x in t[("track", "license")]]]
    t = t[(t[("track", "duration")] >= 120) & (t[("track", "duration")] <= 330)]
    t = t.sort_values(("track", "listens"), ascending=False)
    rows, used = [], set()
    tags = {i: [names[k] for k in ast.literal_eval(g)] for i, g in zip(t.index, t[("track", "genres")])}
    for gid, words in sorted(WANT.items(), key=lambda kv: sum(any(w in v for w in kv[1]) for v in tags.values())):
        who, n = {}, 0
        for i in t.index:
            a = int(t.loc[i, ("artist", "id")])
            if n >= per or i in used or not any(w in tags[i] for w in words) or len(tags[i]) > 3 or who.get(a, 0) >= 2:
                continue
            used.add(i)
            who[a] = who.get(a, 0) + 1
            n += 1
            rows.append({"id": int(i), "genre": gid, "title": str(t.loc[i, ("track", "title")]), "artist": str(t.loc[i, ("artist", "name")]), "license": str(t.loc[i, ("track", "license")]), "seconds": int(t.loc[i, ("track", "duration")])})
        print(gid, n)
    order = {}
    for r in rows:
        r["n"] = order[r["genre"]] = order.get(r["genre"], 0) + 1
    rows.sort(key=lambda r: (r["n"], r["genre"]))
    for r in rows:
        r.pop("n")
    LIST.write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")


def run(part: str, out: Path, model: str, limit: int, minutes: float):
    import uuid

    from app.engine import project as P
    from app.engine.arranger import commons as CO
    from app.engine.arranger import learn as LN

    i, n = map(int, part.split("/"))
    todo = json.loads(LIST.read_text(encoding="utf-8"))[i::n][:limit or None]
    z = zipfile.ZipFile(io.BufferedReader(Remote(FULL), 1 << 22))
    have = {int(Path(x).stem): x for x in z.namelist() if x.endswith(".mp3")}
    done = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    t0 = time.time()
    for r in todo:
        if str(r["id"]) in done or time.time() - t0 > minutes * 60:
            continue
        a = time.time()
        f = Path.home() / f"base_{r['id']}.mp3"
        pid = None
        try:
            f.write_bytes(z.read(have[r["id"]]))
            job = P.Job(id=uuid.uuid4().hex[:10], inputs=[str(f)], mode="mix", model=model, title=f"base {r['id']}")
            P.analyze(job)
            pid = job.project_id
            LN.add(r["genre"], pid)
            song = LN.load()["genres"][r["genre"]][pid]
            done[str(r["id"])] = {"genre": r["genre"], "pack": CO.pack(r["genre"], song), "song": {k: song.get(k) for k in ("bpm", "bpb", "key", "seconds", "tone", "levels", "groove", "beat", "bass", "sections", "ear", "ear_v")}}
            print(r["genre"], r["id"], round(time.time() - a), "с", "мелодія" if done[str(r["id"])]["pack"] else "без мелодії", flush=True)
        except Exception as e:
            done[str(r["id"])] = {"genre": r["genre"], "error": f"{type(e).__name__}: {e}"[:200]}
            print(r["genre"], r["id"], done[str(r["id"])]["error"], flush=True)
        finally:
            f.unlink(missing_ok=True)
            if pid:
                shutil.rmtree(P.workspace() / Path(pid).name, ignore_errors=True)
        out.write_text(json.dumps(done, ensure_ascii=False), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=("select", "run"))
    ap.add_argument("--meta", type=Path)
    ap.add_argument("--per", type=int, default=18)
    ap.add_argument("--part", default="0/1")
    ap.add_argument("--out", type=Path, default=Path("base_part.json"))
    ap.add_argument("--model", default="4fast")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=300)
    A = ap.parse_args()
    if A.what == "select":
        select(A.meta, A.per)
    else:
        run(A.part, A.out, A.model, A.limit, A.minutes)


if __name__ == "__main__":
    main()
