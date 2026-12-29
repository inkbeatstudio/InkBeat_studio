from __future__ import annotations

import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import profiles as PR

API = "https://api.listenbrainz.org"
FRESH = 7 * 86400
SHARE = 0.75
_LOCK = threading.RLock()
TAGS = (("hyperpop", "dance_pop"), ("cloud rap", "emorap"), ("emo rap", "emorap"), ("pop rap", "ua_poprap"), ("trap", "trap"), ("drill", "drill"), ("phonk", "phonk"), ("boom bap", "boombap"), ("hip hop", "ua_rap"), ("hip-hop", "ua_rap"), ("rap", "ua_rap"),
        ("deep house", "deephouse"), ("tech house", "techhouse"), ("afro house", "afrohouse"), ("uk garage", "ukgarage"), ("slap house", "ua_slap"), ("house", "house"), ("melodic techno", "melodic_techno"), ("techno", "techno"), ("trance", "trance"),
        ("liquid", "liquid"), ("neurofunk", "neuro"), ("drum and bass", "dnb"), ("drum & bass", "dnb"), ("dnb", "dnb"), ("future bass", "future_bass"), ("dubstep", "dubstep"), ("breakbeat", "breakbeat"), ("synthwave", "synthwave"), ("synth-pop", "synthwave"), ("synthpop", "synthwave"),
        ("dance-pop", "dance_pop"), ("k-pop", "kpop"), ("j-pop", "kpop"), ("edm", "edm"), ("electro", "edm"), ("electronic", "edm"), ("lo-fi", "lofi"), ("lofi", "lofi"), ("chillout", "chillout"), ("downtempo", "chillout"), ("ambient", "chillout"),
        ("reggaeton", "reggaeton"), ("latin", "reggaeton"), ("afrobeat", "afrobeats"), ("r&b", "rnb"), ("soul", "rnb"), ("metal", "metal"), ("pop punk", "poppunk"), ("punk", "poppunk"), ("hard rock", "hardrock"), ("indie rock", "indierock"), ("alternative rock", "indierock"),
        ("pop rock", "poprock"), ("rock", "rock"), ("indie folk", "indie_folk"), ("folk", "indie_folk"), ("singer-songwriter", "indie_folk"), ("country", "indie_folk"), ("indie pop", "ua_wave"), ("new wave", "ua_wave"), ("dream pop", "ua_wave"), ("soundtrack", "cinematic"), ("classical", "cinematic"),
        ("ballad", "ballad"), ("jazz", "lofi"), ("pop", "ua_pop"))


def path() -> Path:
    return Path.home() / ".inkbeat" / "listens.json"


def load() -> dict:
    try:
        d = json.loads(path().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and (d.get("name") or d.get("file")) else {}
    except Exception:
        return {}


def _save(d: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def of_tag(tag: str) -> str | None:
    t = str(tag or "").lower().strip()
    for word, pid in TAGS:
        if pid in PR.PROFILES and re.search(rf"(^|[^a-z]){re.escape(word)}($|[^a-z])", t):
            return pid
    return None


def _get(url: str):
    req = urllib.request.Request(API + url, headers={"User-Agent": "InkBeatStudio (inkbeat.mail@gmail.com)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read(4_000_000)
        return json.loads(body) if r.status == 200 and body else None


def _weights(name: str) -> dict:
    u, out = urllib.parse.quote(name, safe=""), {}

    def add(tag, n):
        pid = of_tag(tag)
        if pid:
            out[pid] = out.get(pid, 0.0) + float(n)

    got = _get(f"/1/stats/user/{u}/genre-activity")
    rows = (got or {}).get("result") or ((got or {}).get("payload") or {}).get("result") or []
    for x in rows:
        add(x.get("genre"), x.get("listen_count") or 0)
    if out:
        return out
    for span in ("year", "all_time"):
        got = _get(f"/1/stats/user/{u}/recordings?count=50&range={span}")
        recs = {x["recording_mbid"]: float(x.get("listen_count") or 1) for x in ((got or {}).get("payload") or {}).get("recordings") or [] if x.get("recording_mbid")}
        if not recs:
            continue
        ids = list(recs)
        for i in range(0, len(ids), 25):
            meta = _get("/1/metadata/recording/?inc=tag&recording_mbids=" + ",".join(ids[i:i + 25])) or {}
            for mbid, m in meta.items():
                tags = (m.get("tag") or {})
                every = sorted((t for k in ("recording", "release_group", "artist") for t in tags.get(k) or [] if t.get("genre_mbid")), key=lambda t: -float(t.get("count") or 0))[:3]
                for t in every:
                    add(t.get("tag"), recs.get(mbid, 1.0) / len(every))
        if out:
            return out
    return out


def connect(name: str) -> dict:
    name = str(name or "").strip()
    if not re.match(r"^[^/\\?#\s][^/\\?#]{0,63}$", name):
        raise ValueError("Напишіть своє ім'я користувача ListenBrainz.")
    try:
        w = _weights(name)
    except urllib.error.HTTPError as e:
        raise ValueError("Такого користувача ListenBrainz не знайдено." if e.code == 404 else "ListenBrainz зараз не відповідає. Спробуйте пізніше.") from None
    except (OSError, ValueError):
        raise ValueError("Не вдалося зв'язатися з ListenBrainz: перевірте інтернет і спробуйте ще раз.") from None
    if not w:
        raise ValueError("ListenBrainz ще не порахував статистику цього користувача. Послухайте більше музики й спробуйте за день.")
    total = sum(w.values())
    with _LOCK:
        old = load().get("file")
        _save({**({"file": old} if old else {}), "name": name, "at": time.time(), "genres": {k: round(v / total, 4) for k, v in sorted(w.items(), key=lambda kv: -kv[1])[:12]}})
    return status()


def disconnect() -> dict:
    return _drop("name", "at", "genres")


def _drop(*keys) -> dict:
    with _LOCK:
        d = {k: v for k, v in load().items() if k not in keys}
        if d:
            _save(d)
        else:
            path().unlink(missing_ok=True)
    return status()


def take(file: Path, progress=None) -> dict:
    from . import takeout as TO

    got = TO.study(file, progress)
    with _LOCK:
        _save(dict(load(), file=got))
    return status()


def drop_file() -> dict:
    return _drop("file")


def shares() -> dict:
    d, out = load(), {}
    parts = [x for x in (d.get("genres"), (d.get("file") or {}).get("genres")) if x]
    for part in parts:
        for k, v in part.items():
            if k in PR.PROFILES:
                out[k] = out.get(k, 0.0) + float(v) / len(parts)
    return out


def _rows(g: dict) -> list:
    return [{"id": k, "name": PR.PROFILES[k]["name"], "share": round(v, 3)} for k, v in g.items() if k in PR.PROFILES][:6]


def refresh() -> None:
    d = load()
    if d.get("name") and time.time() - float(d.get("at") or 0) > FRESH and not os.environ.get("INKBEAT_NO_FETCH"):
        try:
            connect(d["name"])
        except Exception:
            pass


def status() -> dict:
    d = load()
    return {"name": d.get("name") or "", "genres": _rows(d.get("genres") or {}), "file": dict(d["file"], genres=_rows(d["file"].get("genres") or {})) if d.get("file") else None}


def pick(seed: int) -> str | None:
    g = shares()
    rng = random.Random(int(seed) ^ 0x115E)
    if not g or rng.random() > SHARE:
        return None
    return rng.choices(sorted(g), weights=[g[k] for k in sorted(g)])[0]
