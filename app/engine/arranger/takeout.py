from __future__ import annotations

import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

SITE = "https://musicbrainz.org/ws/2/artist?"
TOP = 180
PACK = 15
TURNS = 45
PATIENCE = 420
SEEN: dict = {}
LIMIT = 500_000_000
TOPIC = re.compile(r"\s+[-–—]\s+(topic|тема|tema|temat|thema|thème|tópico)$", re.I)
NOBODY = {"release", "various artists", "youtube", "youtube music", "music", ""}
MARK = b"youtube.com/watch"
CARD = re.compile(r'mdl-typography--title">\s*([^<]*?)\s*(?:<br\s*/?>)?\s*</p>', re.I)
LINK = re.compile(r'<a href="([^"]+)">(.*?)</a>', re.I | re.S)
YEAR = re.compile(r"\b(20\d\d)\b")
BAD = "У цьому файлі немає історії YouTube Music. Потрібен архів або файл watch-history з Google Takeout."


def _load_json(text: str) -> list:
    try:
        got = json.loads(text)
        return got if isinstance(got, list) else []
    except ValueError:
        pass
    out, dec, i = [], json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            x, i = dec.raw_decode(text, i)
        except ValueError:
            break
        out.append(x)
        i = text.find("{", i)
    return out


def _from_json(text: str) -> list:
    out = []
    for x in _load_json(text):
        if not isinstance(x, dict):
            continue
        subs = x.get("subtitles")
        first = subs[0] if isinstance(subs, list) and subs and isinstance(subs[0], dict) else {}
        out.append((str(x.get("header") or ""), str(x.get("titleUrl") or ""), str(x.get("title") or ""), str(first.get("name") or ""), str(x.get("time") or "")[:10]))
    return out


def _from_html(text: str) -> list:
    out = []
    for part in text.split("outer-cell")[1:]:
        head = CARD.search(part)
        links = LINK.findall(part)
        if not head or not links:
            continue
        clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ").strip()
        url = html.unescape(links[0][0])
        who = next((clean(t) for u, t in links[1:] if "/channel/" in u or "/@" in u), "")
        years = YEAR.findall(re.sub(r"<a .*?</a>", "", part, flags=re.S))
        out.append((clean(head[1]), url, clean(links[0][1]), who, f"{years[0]}-07-01" if years else ""))
    return out


def _decode(raw: bytes) -> list:
    if MARK not in raw:
        return []
    text = raw.decode("utf-8-sig", "replace")
    return _from_html(text) if text.lstrip()[:1] == "<" else _from_json(text)


def rows(path: Path) -> list:
    try:
        if zipfile.is_zipfile(path):
            best: list = []
            with zipfile.ZipFile(path) as z:
                for m in z.infolist():
                    if m.is_dir() or not m.filename.lower().endswith((".json", ".html")) or m.file_size > LIMIT or m.flag_bits & 1:
                        continue
                    with z.open(m) as f:
                        got = _decode(f.read(LIMIT))
                    if len(got) > len(best):
                        best = got
            return best
        if path.stat().st_size > LIMIT:
            raise ValueError("Файл завеликий. Виберіть у Google Takeout лише історію YouTube.")
        return _decode(path.read_bytes())
    except (zipfile.BadZipFile, OSError, NotImplementedError, EOFError):
        raise ValueError("Архів пошкоджено. Завантажте його з Google Takeout ще раз.") from None


def artist(header: str, url: str, title: str, who: str) -> str | None:
    topic = bool(TOPIC.search(who))
    if not (topic or header.strip().lower() == "youtube music" or "music.youtube.com" in url):
        return None
    name = TOPIC.sub("", who).strip()
    if not topic or name.lower() in NOBODY:
        cut = re.split(r"\s+[-–—]\s+", title, maxsplit=1)
        if len(cut) == 2:
            name = re.sub(r"^(watched|ви переглянули|переглянуто|просмотрено|вы посмотрели)[:\s]+", "", cut[0].strip(), flags=re.I)
            name = re.split(r"\s*(?:,|;|&|\bfeat\b\.?|\bft\b\.?|\sx\s)\s*", name, maxsplit=1, flags=re.I)[0]
        else:
            name = re.sub(r"\s*(vevo|official|officiel|офіційний канал)$", "", name, flags=re.I)
    name = re.sub(r"\s+", " ", name.replace('"', " ").replace("\\", " ")).strip()[:80]
    return None if name.lower() in NOBODY or name.startswith("http") else name


def count(items: list) -> dict:
    days = {}
    for d in {r[4] for r in items}:
        try:
            days[d] = datetime.strptime(d, "%Y-%m-%d").toordinal()
        except ValueError:
            pass
    last = max(days.values(), default=0)
    out: dict = {}
    for h, u, t, w, d in items:
        a = artist(h, u, t, w)
        if a:
            x = out.setdefault(_key(a), [a, 0.0, 0])
            x[1] += 1.0 if last - days.get(d, last) <= 366 else 0.5
            x[2] += 1
    return out


def _key(s: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(s)).casefold().replace("’", "'")).strip()


def _ask(names: list) -> list:
    q = " OR ".join(f'artist:"{n}" OR alias:"{n}"' for n in names)
    req = urllib.request.Request(SITE + urllib.parse.urlencode({"query": q, "fmt": "json", "limit": 100}), headers={"User-Agent": "InkBeatStudio (https://github.com/inkbeatstudio/InkBeat_studio)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read(8_000_000)).get("artists") or []


def _patient(names: list, tick) -> list:
    cut = 0
    for k in range(TURNS):
        try:
            return _ask(names)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or k == TURNS - 1:
                raise
        except OSError:
            cut += 1
            if cut >= 4:
                raise
        for _ in range(3):
            tick()
            time.sleep(0.45)
    return []


def genres(names: list, tick=None) -> dict:
    from .listens import of_tag

    say = tick or (lambda f=None: None)
    out: dict = {}
    failed = None
    for n in names:
        if SEEN.get(_key(n)):
            out[_key(n)] = SEEN[_key(n)]
    names = [n for n in names if _key(n) not in SEEN]
    began = time.monotonic()
    for i in range(0, len(names), PACK):
        part = names[i:i + PACK]
        say(i / len(names))
        try:
            got = _patient(part, lambda: say(i / len(names)))
        except (OSError, ValueError) as e:
            failed = e
            break
        want = {_key(n) for n in part}
        best: dict = {}
        for a in got:
            tags = [(str(t.get("name")), int(t.get("count") or 0)) for t in a.get("tags") or [] if int(t.get("count") or 0) > 0]
            if not tags:
                continue
            for k in {_key(a.get("name")), *(_key(x.get("name")) for x in a.get("aliases") or [])} & want:
                rank = (_key(a.get("name")) == k, sum(c for _, c in tags))
                if k not in best or rank > best[k][0]:
                    best[k] = (rank, tags)
        for k, (_, tags) in best.items():
            w: dict = {}
            for t, c in sorted(tags, key=lambda x: -x[1])[:6]:
                g = of_tag(t)
                if g:
                    w[g] = w.get(g, 0) + c
            if w:
                s = sum(w.values())
                out[k] = {g: v / s for g, v in w.items()}
        for n in part:
            SEEN[_key(n)] = out.get(_key(n))
        if time.monotonic() - began > PATIENCE:
            break
        if i + PACK < len(names):
            time.sleep(1.1)
    if failed is not None and not out:
        raise ValueError("Відкрита база жанрів зараз не відповідає. Перевірте інтернет і спробуйте ще раз за кілька хвилин.")
    return out


def study(path: Path, progress=None) -> dict:
    say = progress or (lambda f, m=None: None)
    say(0.03, "Читаю історію…")
    who = count(rows(path))
    if not who:
        raise ValueError(BAD)
    top = sorted(who.items(), key=lambda kv: (-kv[1][1], kv[0]))[:TOP]
    msg = "Дізнаюся жанри виконавців, це може тривати кілька хвилин…"
    say(0.1, msg)
    g = genres([v[0] for _, v in top], lambda f=0.0: say(0.1 + 0.88 * f, msg))
    w: dict = {}
    for k, v in top:
        for pid, part in g.get(k, {}).items():
            w[pid] = w.get(pid, 0.0) + v[1] * part
    if not w:
        raise ValueError("Не вдалося визначити жанри ваших виконавців.")
    total = sum(w.values())
    return {"at": time.time(), "plays": sum(v[2] for v in who.values()), "artists": len(who), "known": len(g), "asked": len(top), "genres": {k: round(v / total, 4) for k, v in sorted(w.items(), key=lambda kv: -kv[1])[:12]}}
